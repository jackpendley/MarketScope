"""MS-168: does the corrected value of a sportsbook price hold at Pinnacle's close? (research/PREREGISTRATION.md Addendum BJ). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_real_value --rehearse [--out F]                  # 2023 and 2024, each from earlier seasons only
    STUDY_DATABASE_URL=... python -m marketscope_research.run_real_value --freeze                              # fits the rule on 2020-24, once -> real_value_rule.json
    STUDY_DATABASE_URL=... python -m marketscope_research.run_real_value --final --out reports/real-value.md   # BJ-1 on the sealed 2025 season, once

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

import pandas as pd

from . import good_prices as gp
from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from .data import connect
from .run_early_totals import table
from .run_next_tests import once

RULE = Path(__file__).parent / "real_value_rule.json"
RECORD = ft.RECORD.parent / "real-value.json"
OPENED, SEALED = (2020, 2021, 2022, 2023, 2024), 2025
TESTED = (2023, 2024)
WORKERS = 5


def season(job: tuple) -> dict:
    year, games, final = job
    kickoff = games[games["season"] == year].set_index("game_id")["kickoff"]
    history = rg.history_before(games, year)
    d, pin, exact = rv.rows_for(year, list(kickoff.index), kickoff, history, final)
    return {"rows": d, "pin": pin, "exact": exact, "history": history, "kickoff": kickoff}


def seasons(years: tuple[int, ...], games: pd.DataFrame, final: bool = False) -> dict[int, dict]:
    with ProcessPoolExecutor(min(WORKERS, len(years)), mp_context=mp.get_context("spawn")) as pool:
        return dict(zip(years, pool.map(season, [(y, games, final) for y in years])))


def candidates(s: dict, first: dict, scores: pd.DataFrame) -> pd.DataFrame:
    """Every price at least 0.5% good at step 1's fair price, with its value at the close and its result."""
    conv = gp.Converter(s["history"])
    c = gp.settle(rv.sides(s["rows"], first, conv).assign(p=0.0), s["pin"], s["exact"], s["kickoff"], conv)
    return c.assign(result=gp.result(c, scores))


def others(year: int) -> list[int]:
    """The seasons that step 1 learns from when it prices `year`: the earlier ones, or for 2020-22 the other two."""
    return [y for y in OPENED if y < year] if year in TESTED else [y for y in (2020, 2021, 2022) if y != year]


def cross_fitted(s: dict[int, dict], scores: pd.DataFrame) -> dict[int, pd.DataFrame]:
    return {y: candidates(s[y], rv.fit_first(pd.concat([s[o]["rows"] for o in others(y)])), scores) for y in OPENED}


def cuts(a: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    return [("**All alerts (the test)**", a), *((f"Season {y}", x) for y, x in a.groupby(a["game_id"].str[:4])),
            ("Price still there at the next snapshot", a[a["stays"]]), ("Gone by the next snapshot", a[~a["stays"]]),
            *((n, a[a["market"] == m]) for m, n in (("h2h", "Moneylines"), ("spreads", "Spreads"), ("totals", "Totals"))),
            ("Under 6 hours before kickoff", a[a["days"] < 0.25]), ("6 to 24 hours", a[a["days"].between(0.25, 1, inclusive="left")]), ("1 to 3 days", a[a["days"] >= 1]),
            ("Predicted 1 to 1.5%", a[a["value"] < 0.015]), ("Predicted 1.5 to 2%", a[a["value"].between(0.015, 0.02, inclusive="left")]), ("Predicted 2% or more", a[a["value"] >= 0.02]),
            ("Raw value 3% or more", a[a["raw"] >= 0.03]), ("Raw value under 3%", a[a["raw"] < 0.03]), *((f"Book: {b}", x) for b, x in a.groupby("book"))]


def report(a: pd.DataFrame, title: str, verdict: str, commit: str, now: str) -> str:
    rows = [[k, len(x), f"{100 * x['value'].mean():+.2f}%" if len(x) else "–", *rg.row(k, x)[2:]] for k, x in cuts(a)]
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_real_value`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BJ. Values are expected profit per unit at Pinnacle's close; 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        verdict, "", table(["Alerts", "Count", "Predicted value", "With an exact close", "Exact value", "Converted value", "Actual results"], rows), "",
        "Only the first row is a test. The rest is shown beside it and never claimed.", "", "_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "freeze", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.freeze and RULE.exists():
        ap.error(f"{RULE.name} is frozen")
    if args.final:
        if not RULE.exists():
            ap.error("--freeze comes first")
        once(RECORD, args.out, ap)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, SEALED if args.final else OPENED[-1], final_test=args.final)
    scores = games.set_index("game_id")[["margin", "points"]]
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if args.final:
        rule = json.loads(RULE.read_text())
        s = candidates(seasons((SEALED,), games, True)[SEALED], rule["first"], scores)
        a = rv.alerts(s.assign(value=rv.predict(s, rule["second"])))
        b = rg.interval(a, "exact")
        passes = bool(b and b.low > 0)
        verdict = f"**BJ-1, alerts in the last 3 days of the 2025 season: {rg.show(b)} per unit on {int(a['exact'].notna().sum()):,} prices with an exact close. {'It passes' if passes else 'Not proven'}.**"
        RECORD.write_text(json.dumps({"BJ-1": {"passes": passes, "alerts": len(a), "exact": int(a["exact"].notna().sum()), "predicted": float(a["value"].mean()), "value": b.__dict__ if b else None}}, indent=1))
        out = report(a, "The corrected value on the sealed 2025 season (MS-168)", verdict, commit, now)
    else:
        s = seasons(OPENED, games)
        c = cross_fitted(s, scores)
        if args.freeze:
            rule = {"first": rv.fit_first(pd.concat([s[y]["rows"] for y in OPENED])), "second": rv.fit_second(pd.concat(c.values()))}
            RULE.write_text(json.dumps({"addendum": "BJ", "seasons": list(OPENED), "alert": rv.ALERT, "signals": list(rv.FIRST), **rule}, indent=1) + "\n")
            print(f"wrote {RULE.name} (commit {commit[:7]})")
            return
        got = []
        for y in TESTED:
            second = rv.fit_second(pd.concat([c[o] for o in OPENED if o < y]))
            got.append(c[y].assign(value=rv.predict(c[y], second)))
        a = rv.alerts(pd.concat(got, ignore_index=True))
        verdict = f"**Rehearsal on opened seasons, each priced from earlier ones only: {rg.show(rg.interval(a, 'exact'))} per unit on {int(a['exact'].notna().sum()):,} prices with an exact close. The method was chosen on these seasons, so this proves nothing.**"
        out = report(a, "Rehearsal of the corrected value, 2023–24 (MS-168)", verdict, commit, now)
    if args.out:
        args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
