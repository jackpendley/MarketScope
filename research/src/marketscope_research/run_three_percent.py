"""MS-164: prices 3% or more better than Pinnacle's, on the sealed 2025 season (research/PREREGISTRATION.md Addendum BH, test BH-1). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_three_percent --rehearse                               # 2020-24, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_three_percent --final --out reports/three-percent.md   # once, after the final tests

The rule is Addendum AK's code at 3% and at five books. Analysis of historical prices, not betting advice; reports never carry prices.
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
from . import run_final_test as ft
from . import run_good_prices as rg
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_next_tests import once
from .small_markets import MINE

STUDIES = ft.RECORD.parent
RECORD = STUDIES / "three-percent.json"
FIRST = ("final-test", "follow-ups", "next-tests", "rain-unders", "short-firsts")  # each must have run before 2025 is opened here
OPENED, SEALED = (2020, 2021, 2022, 2023, 2024), 2025
LEAST = 0.03
ALERT_DAYS = 3


def waiting() -> list[str]:
    """The registered tests that haven't written their record yet."""
    return [n for n in FIRST if not (STUDIES / f"{n}.json").exists()]


# --- prices -----------------------------------------------------------------------------------------------------------

def moved(first: pd.DataFrame, r: pd.DataFrame) -> pd.Series:
    """Whose line or price changed between the snapshot before a 3% price first showed and that one."""
    pin = r.assign(pin1=r["p"], pin_line=r["point_pin"])[[*gp.KEYS, "book", "at", "point", "decimal", "pin1", "pin_line"]].sort_values("at", kind="stable")
    by = pin.groupby([*gp.KEYS, "book"], sort=False, observed=True)
    old = by.shift()
    seen = old["at"].notna() & (pin["at"] - old["at"] <= gp.NEXT)
    ours = (pin["point"] != old["point"]) | (pin["decimal"] != old["decimal"])
    theirs = (pin["pin_line"] != old["pin_line"]) | ((pin["pin1"] - old["pin1"]).abs() > 1e-9)
    pin["who"] = np.select([~seen, ours & theirs, theirs, ours], ["Unknown", "Both", "Pinnacle", "The book"], "Unknown")
    on = [*gp.KEYS, "book", "at"]
    return first[on].merge(pin[[*on, "who"]].drop_duplicates(on), on=on, how="left")["who"].fillna("Unknown").set_axis(first.index)


def first_seen(r: pd.DataFrame, least: float = LEAST) -> pd.DataFrame:
    """The first 3% price on each game, market and side, and whether it lasted to the next snapshot (None: no snapshot in 20 minutes)."""
    r = r.sort_values([*gp.KEYS, "book", "at"], kind="stable").reset_index(drop=True)
    r["good"] = gp.usable(r) & r["value"].between(least, gp.MAX_VALUE)
    after = r.groupby([*gp.KEYS, "book"], sort=False, observed=True)[["at", "point", "decimal", "good"]].shift(-1)
    stood = (after["at"] - r["at"] <= gp.NEXT) & (after["good"] == True) & (after["point"] == r["point"]) & (after["decimal"] == r["decimal"])  # noqa: E712
    # The book taking the price down is an answer; our having no snapshot isn't.
    snapshots = {g: pd.DatetimeIndex(x.unique()).sort_values() for g, x in r.groupby("game_id")["at"]}

    def watched(game: str, at: pd.Timestamp) -> bool:
        i = snapshots[game].searchsorted(at, side="right")
        return i < len(snapshots[game]) and snapshots[game][i] - at <= gp.NEXT

    f = r.assign(lasted=stood)[r["good"]].sort_values(["at", "value", "book"], ascending=[True, False, True], kind="stable").drop_duplicates(gp.KEYS)
    f["lasted"] = [bool(k) if watched(g, t) else None for k, g, t in zip(f["lasted"], f["game_id"], f["at"])]
    return f.drop(columns="good").reset_index(drop=True)


def part(job: tuple) -> dict[str, pd.DataFrame]:
    d, exact, history, kickoff = job
    conv = gp.Converter(history)
    q = gp.quotes(d)
    r = gp.with_pinnacle(q, conv)
    e = gp.quotes(exact) if len(exact) else q.iloc[:0]
    # Pinnacle's own line 15 minutes before kickoff counts as exact too, as in run_good_prices.study_part.
    main = q[(q["book"] == "pinnacle") & (q["game_id"].map(kickoff) - q["at"]).between(pd.Timedelta(minutes=15), pd.Timedelta(minutes=35))]
    e = pd.concat([e, main.sort_values("at").drop_duplicates(["game_id", "market"], keep="last")], ignore_index=True)
    tested, seen = gp.positions(r, LEAST)[0], first_seen(r)
    if len(seen):
        seen["who"] = moved(seen, r)
    return {k: gp.settle(p, q, e, kickoff, conv) if len(p) else p for k, p in (("tested", tested), ("seen", seen))}


def season(year: int, games: pd.DataFrame, final: bool, workers: int = 6, size: int = 24) -> dict[str, pd.DataFrame]:
    d = api.load("main", [year], final_test=final, columns=rg.READ)
    d = d[d["book"].astype(str).isin([*MINE, "pinnacle"])]
    extra = api.load("extra", [year], final_test=final, columns=rg.READ)
    kickoff = games[games["season"] == year].set_index("game_id")["kickoff"]
    if len(extra):
        lead = extra["game_id"].astype(str).map(kickoff) - extra["at"]
        extra = extra[(extra["book"].astype(str) == "pinnacle") & extra["market"].isin(list(gp.ALTERNATE)) & (lead <= pd.Timedelta(hours=1))]
    ids = kickoff.sort_values().index
    group = pd.Series(range(len(ids)), ids) // size
    of, of_extra = d["game_id"].astype(str).map(group), extra["game_id"].astype(str).map(group)
    jobs = [(d[of == i], extra[of_extra == i], rg.history_before(games, year), kickoff) for i in range(group.max() + 1)]
    with ProcessPoolExecutor(workers, mp_context=mp.get_context("fork")) as pool:
        got = list(pool.map(part, jobs))
    return {k: pd.concat([g[k] for g in got], ignore_index=True) for k in ("tested", "seen")}


# --- the test and the report --------------------------------------------------------------------------------------------

def study(tested: pd.DataFrame, seen: pd.DataFrame) -> dict:
    b = rg.interval(tested, "exact")
    return {"tested": tested, "seen": seen, "value": b, "passes": bool(b and b.low > 0)}


def cuts(s: dict) -> list[tuple[str, pd.DataFrame]]:
    d, f = s["tested"], s["seen"]
    days = lambda x: (x["commence"] - x["at"]) / pd.Timedelta(days=1)  # noqa: E731
    kind = lambda x: (x["gap"] == 0) & (days(x) <= ALERT_DAYS)  # noqa: E731
    lasted, gone = f[f["lasted"] == True], f[f["lasted"] == False]  # noqa: E712
    return [("**All that lasted (the test)**", d), *((f"Season {y}", x) for y, x in d.groupby(d["game_id"].str[:4])),
            ("Under a day before kickoff", d[days(d) < 1]), ("1 to 3 days before", d[(days(d) >= 1) & (days(d) < 3)]), ("3 to 7 days before", d[days(d) >= 3]),
            ("Moneylines", d[d["market"] == "h2h"]), ("Spreads and totals", d[d["market"] != "h2h"]),
            ("On Pinnacle's exact line", d[d["gap"] == 0]), ("On another line", d[d["gap"] != 0]),
            ("The first one seen, if it lasted", lasted), ("The first one seen, if it was gone", gone),
            ("The alert's kind: exact line, within 3 days, lasted", lasted[kind(lasted)]), ("The same, but gone", gone[kind(gone)]),
            *((f"Lasted, moved to 3% by: {w}", lasted[lasted["who"] == w]) for w in ("Pinnacle", "The book", "Both", "Unknown"))]


def report(s: dict, title: str, commit: str, now: str, final: bool = True) -> str:
    n = int(s["tested"]["exact"].notna().sum())
    verdict = ("It passes" if s["passes"] else "Not proven") if final else "Rehearsal only: this proves nothing"
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_three_percent`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BH. Values are expected profit per unit at Pinnacle's close; 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        f"**BH-1, prices 3% or more better than Pinnacle's that lasted to the next snapshot: {rg.show(s['value'])} per unit on {n:,} prices with an exact close. {verdict}.**", "",
        table(["Prices", "Count", "With an exact close", "Exact value", "Converted value", "Actual results"], [rg.row(k, x) for k, x in cuts(s)]), "",
        "Only the first row is a test. The rest is shown beside it and never claimed.", "",
        f"- **First prices with no snapshot in the next 20 minutes, left out:** {int(s['seen']['lasted'].isna().sum()):,}.", "",
        "_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final:
        if left := waiting():
            ap.error(f"these run first (Addendum BH): {', '.join(left)}")
        once(RECORD, args.out, ap)
    seasons = (SEALED,) if args.final else OPENED
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, seasons[-1], final_test=args.final)
    parts = [season(y, games, args.final) for y in seasons]
    scores = games.set_index("game_id")[["margin", "points"]]
    tested, seen = (pd.concat([p[k] for p in parts], ignore_index=True) for k in ("tested", "seen"))
    s = study(*(d.assign(result=gp.result(d, scores)) for d in (tested, seen)))
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(s, "Prices 3% or more better than Pinnacle's, 2025 (MS-164)" if args.final else "Rehearsal of the 3% prices on opened seasons, 2020–24 (MS-164)", commit, now, args.final)
    if args.rehearse:
        out += "\nThe idea came from these seasons, so these figures are flattering. Before 2023 an exact close exists only when Pinnacle's own line finished on the bet's number.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        RECORD.write_text(json.dumps({"BH-1": {"passes": s["passes"], "prices": int(tested["exact"].notna().sum()), "value": s["value"].__dict__ if s["value"] else None}}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
