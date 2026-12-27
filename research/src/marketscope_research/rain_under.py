"""MS-144: the rain rule on upcoming games (research/PREREGISTRATION.md Addendum AW, Amendment 2).

`paper.py place-rain` calls this after every odds collection. The rule is run_rain_totals' own code, so the forward test can't drift from the study.
Nothing is wagered: positions are hypothetical.
"""

from __future__ import annotations

import time
from datetime import timedelta

import pandas as pd

from . import mos_forecasts as mos
from . import run_rain_totals as rt

STRATEGY = "rain-under"
BOOKS = ("draftkings", "fanduel", "betmgm", "williamhill_us", "hardrockbet")
STARTS = pd.Timestamp("2026-12-24T00:00Z")
ISSUED_AFTER = timedelta(hours=4)  # the 12:00 UTC run is archived a few hours later
WITHIN = 120  # seconds for every forecast together: the job that runs this has 15 minutes and other work to do


def ready(games: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """Upcoming open-air US games whose forecast run is out. `games`: game_id, kickoff, roof, stadium_id."""
    g = mos.outdoor(games[(games["kickoff"] > now) & (games["kickoff"] >= STARTS)])
    return g[mos.run_time(g["kickoff"], "day") + ISSUED_AFTER <= now] if len(g) else g


def wet(games: pd.DataFrame, archive: mos.Archive | None = None) -> tuple[set[str], list[str]]:
    """Games the rule fits, and games whose forecast is missing. One small request per airport and run, on one connection.
    An airport that can't be reached leaves its own games unknown and the others as they are."""
    if games.empty:
        return set(), []
    pause = mos.PAUSE if archive is None else 0  # the service refuses requests less than about a second apart
    archive = archive or mos.Archive(waits=(5, 20), timeout=20, within=WITHIN)
    runs = games.assign(run=mos.run_time(games["kickoff"], "day"))[["station", "run"]].drop_duplicates()
    hour, got = pd.Timedelta(hours=1), []
    for r in runs.itertuples():
        try:
            got.append(mos.slim(archive.get(r.station, "GFS", r.run - hour, r.run + hour)))
        except mos.Unavailable as e:
            print(f"no forecast: {e}", flush=True)
        time.sleep(pause)
    if not got:
        return set(), sorted(games["game_id"])
    f = rt.flags(rt.forecast(games, pd.concat(got, ignore_index=True), "day"))
    return set(f.loc[f["wet"] == True, "game_id"]), sorted(f.loc[f["wet"].isna(), "game_id"])  # noqa: E712


def best_under(quotes: pd.DataFrame) -> pd.DataFrame:
    """Per game, the highest total on Jack's five books from each book's latest snapshot, ties by price.
    `quotes`: game_id, book, point, price (American), observed_at."""
    q = quotes[quotes["book"].isin(BOOKS)]
    q = q[q["observed_at"] == q.groupby(["game_id", "book"])["observed_at"].transform("max")]
    pays = q["price"].where(q["price"] > 0, 10000 / q["price"].abs())
    return q.assign(pays=pays).sort_values(["point", "pays"], ascending=False).drop_duplicates("game_id").drop(columns="pays")
