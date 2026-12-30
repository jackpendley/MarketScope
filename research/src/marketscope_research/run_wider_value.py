"""MS-169: BJ's frozen value rule earlier in the week and at longer odds (research/PREREGISTRATION.md Addendum BK). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_wider_value --rehearse [--out F]                  # 2023 and 2024, each from earlier seasons only
    STUDY_DATABASE_URL=... python -m marketscope_research.run_wider_value --final --out reports/wider-value.md  # BK-1 to BK-3 on 2025, once

Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import good_prices as gp
from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from . import run_real_value as rr
from .data import connect
from .run_early_totals import table
from .run_next_tests import once

RECORD = ft.RECORD.parent / "wider-value.json"
DAYS, ODDS = 7, (1.25, 5.0)             # -400 to +400
EARLY = 0.02
WORKERS = 3                             # a full week of one season takes about 3 GB
KINDS = {"A": "A. Longer odds, last 3 days", "B": "B. Early, 3 to 7 days"}


def kind(s: pd.DataFrame) -> np.ndarray:
    """BJ for a price BJ-1's rule could alert on, A or B for the new kinds, and nothing for any other."""
    late, usual = s["days"] <= rv.DAYS, s["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6)
    return np.select([late & usual, late, usual], ["BJ", "A", "B"], "")


def alerts(s: pd.DataFrame) -> pd.DataFrame:
    """The first moment each game, market and side meets the bar of its kind, BJ's own alerts included."""
    s = s.assign(kind=kind(s))
    return rv.alerts(s[(s["kind"] != "") & (s["value"] >= np.where(s["kind"] == "B", EARLY, rv.ALERT))])


def new(a: pd.DataFrame) -> pd.DataFrame:
    return a[a["kind"].isin(list(KINDS))]


def season(job: tuple) -> dict:
    year, games, final = job
    kickoff = games[games["season"] == year].set_index("game_id")["kickoff"]
    history = rg.history_before(games, year)
    d, pin, exact = rv.rows_for(year, list(kickoff.index), kickoff, history, final, DAYS)
    return {"rows": d, "pin": pin, "exact": exact, "history": history, "kickoff": kickoff}


def candidates(job: tuple) -> pd.DataFrame:
    s, first, scores = job
    conv = gp.Converter(s["history"])
    c = gp.settle(rv.sides(s["rows"], first, conv, ODDS).assign(p=0.0), s["pin"], s["exact"], s["kickoff"], conv)
    return c.assign(result=gp.result(c, scores))


def verdicts(a: pd.DataFrame) -> dict[str, dict]:
    """BK-1 on all new alerts; BK-2 and BK-3 count only if it passes."""
    n, out = new(a), {}
    for name, x in (("BK-1", n), ("BK-2", n[n["kind"] == "A"]), ("BK-3", n[n["kind"] == "B"])):
        b = rg.interval(x, "exact")
        clear = bool(b and b.low > 0)
        out[name] = {"passes": clear and (name == "BK-1" or out["BK-1"]["passes"]), "alerts": len(x), "exact": int(x["exact"].notna().sum()),
                     "predicted": float(x["value"].mean()) if len(x) else None, "value": b.__dict__ if b else None}
    return out


def cuts(a: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    n, kinds = new(a), []
    for k, label in KINDS.items():
        x = n[n["kind"] == k]
        kinds += [(f"**{label}**", x), *((f"{k}: {m}", y) for m, y in x.groupby("market")), *((f"{k}: {b}", y) for b, y in x.groupby("book"))]
    b = n[n["kind"] == "B"]
    return [("**All new alerts (BK-1)**", n), *kinds, ("B: 3 to 5 days", b[b["days"] < 5]), ("B: 5 to 7 days", b[b["days"] >= 5]),
            ("New, still there at the next snapshot", n[n["stays"]]), ("New, gone by the next snapshot", n[~n["stays"]]),
            ("BJ-1's kind, within the wider rule", a[a["kind"] == "BJ"]), ("The whole wider rule", a)]


def report(a: pd.DataFrame, title: str, verdict: str, commit: str, now: str) -> str:
    rows = [[k, len(x), f"{100 * x['value'].mean():+.2f}%" if len(x) else "–", *rg.row(k, x)[2:]] for k, x in cuts(a)]
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_wider_value`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BK. Values are expected profit per unit at Pinnacle's close; 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        verdict, "", table(["Alerts", "Count", "Predicted value", "With an exact close", "Exact value", "Converted value", "Actual results"], rows), "",
        "Only the bold rows are tests. The rest is shown beside them and never claimed.", "", "_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._", ""])


def rehearse(games: pd.DataFrame, scores: pd.DataFrame, pool: ProcessPoolExecutor) -> pd.DataFrame:
    """2023 and 2024, each with both steps fitted on earlier seasons, and only on the prices BJ's rule was fitted on."""
    s = dict(zip(rr.OPENED, pool.map(season, [(y, games, False) for y in rr.OPENED])))
    late = {y: x["rows"][x["rows"]["days"] <= rv.DAYS] for y, x in s.items()}
    jobs = [(s[y], rv.fit_first(pd.concat([late[o] for o in rr.others(y)])), scores) for y in rr.OPENED]
    c = dict(zip(rr.OPENED, pool.map(candidates, jobs)))
    got = []
    for y in rr.TESTED:
        past = pd.concat([c[o] for o in rr.OPENED if o < y])
        got.append(c[y].assign(value=rv.predict(c[y], rv.fit_second(past[kind(past) == "BJ"]))))
    return alerts(pd.concat(got, ignore_index=True))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--rehearse", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final:
        once(RECORD, args.out, ap)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, rr.SEALED if args.final else rr.OPENED[-1], final_test=args.final)
    scores = games.set_index("game_id")[["margin", "points"]]
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.final:
        rule = json.loads(rr.RULE.read_text())
        c = candidates((season((rr.SEALED, games, True)), rule["first"], scores))
        a = alerts(c.assign(value=rv.predict(c, rule["second"])))
        v = verdicts(a)
        RECORD.write_text(json.dumps(v, indent=1))
        said = [f"- **{k}, {n}:** {rg.show(rg.interval(x, 'exact'))} per unit on {v[k]['exact']:,} prices with an exact close. {'It passes' if v[k]['passes'] else 'Not proven'}."
                for k, n, x in (("BK-1", "all new alerts", new(a)), ("BK-2", "longer odds", a[a["kind"] == "A"]), ("BK-3", "early prices", a[a["kind"] == "B"]))]
        out = report(a, "The corrected value earlier and at longer odds, 2025 (MS-169)", "\n".join(said), commit, now)
    else:
        with ProcessPoolExecutor(WORKERS, mp_context=mp.get_context("spawn")) as pool:
            a = rehearse(games, scores, pool)
        out = report(a, "Rehearsal of the wider rule, 2023–24 (MS-169)",
                     f"**New alerts on opened seasons, each priced from earlier ones only: {rg.show(rg.interval(new(a), 'exact'))} per unit on {int(new(a)['exact'].notna().sum()):,} prices with an exact close. The rule was chosen on these seasons, so this proves nothing.**", commit, now)
    if args.out:
        args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
