"""National Weather Service station forecasts (MOS) for outdoor games since 2000, as issued before each game.

    python -m marketscope_research.mos_forecasts --lead day      # the 12:00 UTC run the day before kickoff
    python -m marketscope_research.mos_forecasts --lead morning  # the 12:00 UTC run on game day (06:00 for early kickoffs)

Free, from the Iowa Environmental Mesonet archive: AVN MOS until 2003-12-16, then GFS MOS. One polite request at a time, resumable.
Files go to fixtures/mos/local (gitignored) and hold forecasts only, never results.
"""

from __future__ import annotations

import argparse
import io
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
FOLDER = REPO / "fixtures/mos/local"
SCHEDULE = FOLDER / "games.csv"
SCHEDULE_URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"
URL = "https://mesonet.agron.iastate.edu/api/1/mos.txt?"
GFS_FROM = pd.Timestamp("2003-12-16T12:00Z")
FIRST_SEASON = 2000
PAUSE = 1.2
# nflverse stadium_id -> the nearest airport with a forecast for the whole period.
STATIONS = {"BAL00": "KBWI", "BUF00": "KBUF", "CAR00": "KCLT", "CHI98": "KMDW", "CHI99": "KCMI", "CIN00": "KCVG", "CLE00": "KCLE", "DAL99": "KDFW", "DEN99": "KDEN", "DEN00": "KDEN",
            "GNB00": "KGRB", "JAX00": "KJAX", "KAN00": "KMCI", "LAX97": "KLAX", "LAX99": "KLAX", "MIA00": "KMIA", "MIN98": "KMSP", "BOS99": "KPVD", "BOS00": "KPVD", "NYC00": "KEWR",
            "NYC01": "KEWR", "OAK00": "KOAK", "PHI99": "KPHL", "PHI00": "KPHL", "PHO99": "KPHX", "PIT99": "KPIT", "PIT00": "KPIT", "SDG00": "KSAN", "SEA99": "KSEA", "SEA00": "KSEA",
            "SFO00": "KSFO", "SFO01": "KSJC", "TAM00": "KTPA", "NAS00": "KBNA", "WAS00": "KDCA", "BRG00": "KBTR"}


def schedule() -> pd.DataFrame:
    """Every game since 2000 with its kickoff in UTC. nflverse times are Eastern."""
    if not SCHEDULE.exists():
        SCHEDULE.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(SCHEDULE_URL, SCHEDULE)
    g = pd.read_csv(SCHEDULE, low_memory=False)
    g = g[(g["season"] >= FIRST_SEASON) & g["gametime"].notna()].copy()
    g["kickoff"] = pd.to_datetime(g["gameday"] + " " + g["gametime"]).dt.tz_localize("America/New_York").dt.tz_convert("UTC")
    return g


def outdoor(g: pd.DataFrame) -> pd.DataFrame:
    """Open-air stadiums in the United States. Retractable roofs are out: whether one is open is decided on the weather."""
    g = g[g["roof"] == "outdoors"]
    return g.assign(station=g["stadium_id"].map(STATIONS)).dropna(subset=["station"])


def run_time(kickoff: pd.Series, lead: str) -> pd.Series:
    """The forecast run used: 12:00 UTC on the Eastern day before, or the last 12:00 or 06:00 UTC run at least four hours before kickoff."""
    if lead == "day":
        day = kickoff.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
        return (day - pd.Timedelta(hours=12)).dt.tz_localize("UTC")
    late = kickoff - pd.Timedelta(hours=4)
    return late.dt.floor("6h").where(late.dt.floor("6h").dt.hour.isin([6, 12]), late.dt.floor("D") + pd.Timedelta(hours=12))


def get(run: pd.Timestamp, stations: list[str]) -> bytes:
    q = urllib.parse.urlencode([("station", s) for s in stations] + [("model", "GFS" if run >= GFS_FROM else "AVN"), ("runtime", run.strftime("%Y-%m-%dT%H:%MZ"))])
    for wait in (5, 15, 45, 120, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + q, headers={"User-Agent": "python-client"}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or wait is None:
                raise
        except (urllib.error.URLError, TimeoutError):
            if wait is None:
                raise
        time.sleep(wait)
    raise AssertionError


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lead", choices=("day", "morning"), required=True)
    args = ap.parse_args()
    g = outdoor(schedule())
    g = g[g["kickoff"] < pd.Timestamp.now(tz="UTC")]
    g["run"] = run_time(g["kickoff"], args.lead)
    folder = FOLDER / args.lead
    folder.mkdir(parents=True, exist_ok=True)
    groups = [(r, sorted(x["station"].unique())) for r, x in g.groupby("run")]
    print(f"{len(g)} games, {len(groups)} runs", flush=True)
    for i, (run, stations) in enumerate(groups):
        path = folder / f"{run:%Y%m%dT%H}.csv"
        if path.exists():
            continue
        body = get(run, stations)
        pd.read_csv(io.BytesIO(body))  # an error page is not saved as data
        path.write_bytes(body)
        if i % 100 == 0:
            print(i, run, flush=True)
        time.sleep(PAUSE)
    print("done", len(list(folder.glob("*.csv"))), flush=True)


if __name__ == "__main__":
    main()
