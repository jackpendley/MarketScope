"""MS-144: what stands beside the rain and wind test (research/PREREGISTRATION.md Addendum AW). Read-only; never claimed.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_rain_prices --out reports/rain-totals.md     # after run_rain_totals; adds to its report

A second copy of the forecasts, how far totals move after the forecast, the best under on five books in 2020–24, and player unders in 2023–24.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import numpy as np
import pandas as pd

from . import mos_forecasts as mos
from . import props_v2 as pv
from . import run_final_test as ft
from . import run_rain_totals as rt
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table

FIVE = ("draftkings", "fanduel", "betmgm", "williamhill_us", "hardrockbet")
WINDOWS = {"a day out": (23.5, 26.0), "at the last look": (0.0, 1.0)}
MARK = "\n## Real prices and a second copy of the forecasts (never claimed)\n"
PLAYERS = {"Passing": ("pass",), "Receiving": ("rec",), "Rushing": ("rush",)}


def totals(season: int) -> pd.DataFrame:
    d = api.load("main", [season], columns=["game_id", "at", "commence", "book", "market", "side", "point", "price"])
    d = d[(d["market"].astype(str) == "totals") & (d["side"].astype(str) == "UNDER")].astype({"game_id": str, "book": str})
    d = d[d["book"].isin([*FIVE, "pinnacle"])]
    h = (pd.to_datetime(d["commence"], utc=True) - d["at"]) / pd.Timedelta(hours=1)
    return pd.concat([d[h.between(a, b, inclusive="right")].assign(h=h, when=w).sort_values("h").drop_duplicates(["game_id", "book"]) for w, (a, b) in WINDOWS.items()])


def best_under(q: pd.DataFrame) -> pd.DataFrame:
    """The highest total on the five books, ties by price."""
    return q[q["book"].isin(FIVE)].sort_values(["point", "price"], ascending=False).drop_duplicates(["game_id", "when"])


def on_books(g: pd.DataFrame, q: pd.DataFrame) -> tuple[list[list[str]], list[list[str]]]:
    b = best_under(q).merge(g, on="game_id")
    b["under"] = np.where(b["points"] < b["point"], b["price"].astype(float) - 1, np.where(b["points"] > b["point"], -1.0, 0.0))
    bets = [[f"{rt.NAMES[f]}, {w}", f"{len(x):,}", rt.pct(rt.profit(x, 0.95))] for f in ("wet", "windy") for w in WINDOWS for x in [b[(b[f] == True) & (b["when"] == w)]]]  # noqa: E712
    p = q[q["book"] == "pinnacle"].pivot(index="game_id", columns="when", values="point").astype(float)
    p = g.merge((p["at the last look"] - p["a day out"]).rename("miss").dropna().reset_index().rename(columns={"miss": "moved"}), on="game_id")
    move = [[rt.NAMES[f], f"{(p[f] == True).sum():,}", rt.pts(rt.gap(p.assign(miss=p["moved"]), f, 0.95))] for f in ("wet", "windy")]  # noqa: E712
    return bets, move


def player_unders(g: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame) -> list[list[str]]:
    """One bet per player and stat six hours out: the highest line on the five books, ties by price."""
    u = q[(q["h"] == 6.0) & q["book"].isin(FIVE)].sort_values(["line", "under"], ascending=False).drop_duplicates(["game_id", "key", "stat"])
    u = u.merge(actual, on=["game_id", "key", "stat"]).merge(g[["game_id", "wet", "windy"]], on="game_id")
    u["real"] = pv.profit(pd.Series("under", u.index), u["line"], u["under"], u["actual"])
    u = u.dropna(subset=["real"])
    out = []
    for name, starts in PLAYERS.items():
        x = u[u["stat"].str.startswith(starts)]
        out += [[f"{name} unders, {label}", f"{len(y):,}", ft.text(ft.mean(y, "real"))] for label, y in (("rain 50%+", x[x["wet"] == True]), ("wind 10+ mph", x[x["windy"] == True]), ("neither", x[(x["wet"] == False) & (x["windy"] == False)]))]  # noqa: E712
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--second", type=Path, help="hike2vec's history/nfl/weather_mos.parquet")
    args = ap.parse_args()
    if not rt.RECORD.exists():
        ap.error("run_rain_totals runs first")
    g = rt.flags(rt.forecast(rt.settled(mos.outdoor(mos.schedule())), rt.archive(), "day"))
    bets, move = on_books(g, pd.concat([totals(y) for y in range(2020, 2025)]))
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        f = ft.football(conn, ft.OPENED)
    unders = player_unders(g, ft.load(ft.OPENED, f.kickoff, False)[0], f.actual)
    text = [MARK, "The best under on DraftKings, FanDuel, BetMGM, Caesars and Hard Rock, 2020–24:", "", table(["Under when", "Bets", "Profit per unit (95%)"], bets), "",
            "How far Pinnacle's total moved from a day out to the last look, against the season's other outdoor games:", "", table(["Forecast the day before", "Games", "Points (95%)"], move), "",
            "Player unders six hours out, best line on the same books, 2023–24:", "", table(["Bets", "Count", "Profit per unit (95%)"], unders), ""]
    if args.second:
        h = pd.read_parquet(args.second).assign(espn=lambda d: d["event_id"].astype(int))
        both = g[g["espn"].notna()].assign(espn=lambda d: d["espn"].astype(int)).merge(h, on="espn", suffixes=("", "_2"))
        known = both["wet"].notna() & both["windy"].notna()
        both = both[known]
        theirs = both.assign(wet=both["rain_2"] >= 0.5, windy=both["wind_2"] >= rt.WINDY)
        text += [f"A second copy of the archive, 2008–26 ({len(both):,} games in both): mean wind differs by {(both['wind_mph'] - both['wind_2']).abs().mean():.1f} mph, correlation {both['wind_mph'].corr(both['wind_2']):.2f}; rain chance correlation {both['rain'].corr(both['rain_2']):.2f}.", "",
                 table(rt.HEAD, [rt.line(f"{rt.NAMES[c]}, {n}", d, c) for c in ("wet", "windy") for n, d in (("ours", both), ("theirs", theirs))]), ""]
    old = args.out.read_text().split(MARK)[0]
    args.out.write_text(old.rstrip("\n") + "\n" + "\n".join(text))
    print("\n".join(text))


if __name__ == "__main__":
    main()
