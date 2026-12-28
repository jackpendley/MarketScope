"""MS-153: passing and rushing unders in rain, on the sealed seasons (research/PREREGISTRATION.md Addendum BE). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_rain_unders --rehearse                             # 2023-24, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_rain_unders --final --out reports/rain-unders.md   # once, after the final test

`--final` needs the forecasts through week 18 of 2026 (mos_forecasts) and refuses to run before the final test has. Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import mos_forecasts as mos
from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from . import run_final_test as ft
from . import run_rain_totals as rt
from .data import connect
from .run_early_totals import table
from .run_next_tests import once
from .run_rain_prices import FIVE, PLAYERS

RECORD = ft.RECORD.parent / "rain-unders.json"
TESTED = (*PLAYERS["Passing"], *PLAYERS["Rushing"])
LEVEL = 0.95


def unders(g: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame) -> pd.DataFrame:
    """run_rain_prices.player_unders' bets, kept row by row: six hours out, the highest line on the five books, ties by price."""
    u = q[(q["h"] == 6.0) & q["book"].isin(FIVE)].sort_values(["line", "under"], ascending=False).drop_duplicates(["game_id", "key", "stat"])
    u = u.merge(actual, on=["game_id", "key", "stat"]).merge(g[["game_id", "wet", "windy"]], on="game_id")
    u = u.assign(side="under", price=u["under"])
    return u.assign(real=pv.profit(u["side"], u["line"], u["price"], u["actual"])).dropna(subset=["real"])


def group(u: pd.DataFrame, starts: tuple[str, ...]) -> pd.DataFrame:
    return u[u["stat"].str.startswith(starts)]


def study(u: pd.DataFrame) -> dict:
    tested = group(u, TESTED)
    b = tested[tested["wet"] == True]  # noqa: E712
    r = ft.mean(b, "real", LEVEL)
    return {"bets": b, "all": u, "real": r, "passes": r is not None and r.low > 0}


def report(s: dict, title: str, commit: str, now: str) -> str:
    u, b = s["all"], s["bets"]
    line = lambda n, d: [n, f"{len(d):,}", f"{d['game_id'].nunique()}", ft.text(ft.mean(d, "real", LEVEL)), ft.text(ft.mean(d.dropna(subset=["value"]), "value", LEVEL))]  # noqa: E731
    wet, dry = u[u["wet"] == True], u[(u["wet"] == False) & (u["windy"] == False)]  # noqa: E712
    rows = [line("Passing and rushing, rain (the test)", b), *(line(f"Rain, {y}", x) for y, x in b.groupby(b["game_id"].str[:4])), *(line(f"{n}, rain", group(wet, k)) for n, k in PLAYERS.items()),
            line("Passing and rushing, neither rain nor wind", group(dry, TESTED))]
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_rain_unders`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BE. 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        f"**BE-1, passing and rushing unders when the day-before forecast gives 50% or more rain: {ft.text(s['real'])} per unit on {len(b):,} bets. {'It passes' if s['passes'] else 'Not proven'}.**", "",
        table(["Bets", "Count", "Games", "Profit per unit", "Value at Pinnacle's last price"], rows), "", "Only the first row is a test. The rest is shown beside it and never claimed.", "",
        "_Forecasts: NOAA MOS via the Iowa Environmental Mesonet; stats: nflverse (CC-BY 4.0)._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    seasons = ft.SEALED if args.final else ft.OPENED
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if args.final:
            if not ft.RECORD.exists():
                ap.error("the final test runs first (Addendum BE)")
            once(RECORD, args.out, ap)
        old = ft.football(conn, ft.OPENED)
        f = ft.football(conn, seasons) if args.final else old
    if args.final:
        f.games = f.games[(f.games["season"] < ft.SEALED[1]) | (f.games["game_type"] == "REG")]
    g = rt.flags(rt.forecast(rt.settled(mos.outdoor(mos.schedule())), rt.archive(), "day"))
    mine = g[g["game_id"].isin(set(f.games["game_id"]))]
    if args.final and mine["wet"].isna().mean() > 0.05:
        ap.error(f"{mine['wet'].isna().sum()} of {len(mine)} outdoor games have no forecast: refresh mos_forecasts first")
    old_q = ft.load(ft.OPENED, old.kickoff, False)[0]
    q = ft.load(seasons, f.kickoff, True)[0] if args.final else old_q
    u = unders(mine, q, f.actual)
    u["value"] = pg.closing(u, q, pg.ratios(old.actual, pg.last_prices(old_q))) * u["price"] - 1
    s = study(u)
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(s, "Passing and rushing unders in rain, 2025–26 (MS-153)" if args.final else "Rehearsal of the rain unders on opened seasons, 2023–24 (MS-153)", commit, now)
    if args.rehearse:
        out += "\nThe idea came from these seasons, so this figure is flattering.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        RECORD.write_text(json.dumps({"BE-1": {"passes": s["passes"], "bets": len(s["bets"]), "real": s["real"].__dict__}}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
