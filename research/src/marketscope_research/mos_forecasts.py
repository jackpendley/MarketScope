"""National Weather Service station forecasts (MOS) for outdoor games since 2000, as issued before each game.

    python -m marketscope_research.mos_forecasts     # one file per airport and season; free, resumes

From the Iowa Environmental Mesonet archive: AVN MOS until 2003-12-16, then GFS MOS. One request at a time with a long pause, because
the service stops answering a computer that asks too fast. Files go to fixtures/mos/local (gitignored) and hold forecasts, never results.
"""

from __future__ import annotations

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
URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/mos.py?"
GFS_FROM = pd.Timestamp("2003-12-16T12:00Z")
FIRST_SEASON = 2000
PAUSE = 5
COLUMNS = ["station", "model", "runtime", "ftime", "tmp", "wsp", "p06", "p12", "typ"]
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


def get(station: str, model: str, start: pd.Timestamp, end: pd.Timestamp) -> bytes:
    q = urllib.parse.urlencode({"station": station, "model": model, "sts": start.strftime("%Y-%m-%dT%H:%MZ"), "ets": end.strftime("%Y-%m-%dT%H:%MZ"), "format": "csv"})
    for wait in (600, 900, 1800, 3600, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + q, headers={"User-Agent": "python-client"}), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or wait is None:
                raise
        except (urllib.error.URLError, TimeoutError):
            if wait is None:
                raise
        print(f"waiting {wait}s", flush=True)
        time.sleep(wait)
    raise AssertionError


def slim(body: bytes) -> pd.DataFrame:
    """The 06:00 and 12:00 UTC runs, out to 48 hours."""
    d = pd.read_csv(io.BytesIO(body), low_memory=False)
    if not len(d):
        return pd.DataFrame(columns=COLUMNS)
    run, valid = (pd.to_datetime(d[c], utc=True) for c in ("runtime", "ftime"))
    keep = run.dt.hour.isin([6, 12]) & (valid - run <= pd.Timedelta(hours=48))
    return d.assign(runtime=run, ftime=valid).loc[keep, COLUMNS].drop_duplicates(["station", "runtime", "ftime"])


def main() -> None:
    g = outdoor(schedule())
    g = g[g["kickoff"] < pd.Timestamp.now(tz="UTC")]
    FOLDER.mkdir(parents=True, exist_ok=True)
    groups = list(g.groupby(["season", "station"])["kickoff"].agg(["min", "max"]).itertuples())
    print(f"{len(g)} games, {len(groups)} airport seasons", flush=True)
    for i, ((season, station), first, last) in enumerate(groups):
        path = FOLDER / f"{season}-{station}.parquet"
        if path.exists() and season < groups[-1][0][0]:
            continue
        start, end = first.floor("D") - pd.Timedelta(days=2), last.ceil("D")
        spans = [("AVN", start, min(end, GFS_FROM - pd.Timedelta(hours=1)))] if start < GFS_FROM else []
        spans += [("GFS", max(start, GFS_FROM), end)] if end > GFS_FROM else []
        parts = []
        for span in spans:
            parts.append(slim(get(station, *span)))
            time.sleep(PAUSE)
        pd.concat(parts).to_parquet(path, index=False)
        if i % 25 == 0:
            print(i, season, station, sum(map(len, parts)), flush=True)
    print("done", len(list(FOLDER.glob("*.parquet"))), flush=True)


if __name__ == "__main__":
    main()
