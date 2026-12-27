"""National Weather Service station forecasts (MOS) for outdoor games since 2000, as issued before each game.

    python -m marketscope_research.mos_forecasts     # one file per airport and stretch of years; free, resumes

From the Iowa Environmental Mesonet archive: AVN MOS until 2003-12-16, then GFS MOS. One request at a time on one connection.
Files go to fixtures/mos/local (gitignored) and hold forecasts, never results.
"""

from __future__ import annotations

import gzip
import http.client
import io
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[3]
FOLDER = REPO / "fixtures/mos/local"
SCHEDULE = FOLDER / "games.csv"
SCHEDULE_URL = "https://github.com/nflverse/nfldata/raw/master/data/games.csv"
HOST, PATH = "mesonet.agron.iastate.edu", "/cgi-bin/request/mos.py?"
GFS_FROM = pd.Timestamp("2003-12-16T12:00Z")
FIRST_SEASON = 2000
PAUSE = 2  # seconds; the connection closes if it is idle for long
STRETCHES = (("AVN", "2000-08-30", "2003-12-16T11:00"), ("GFS", "2003-12-16T12:00", "2011-02-10"), ("GFS", "2011-08-30", "2019-02-10"), ("GFS", "2019-08-30", "2026-12-24"))
COLUMNS = ["station", "model", "runtime", "ftime", "tmp", "wsp", "p06", "p12"]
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


class Unavailable(SystemExit):
    """The archive gave no answer in the tries or time allowed."""


class Archive:
    """One connection for every request, because the service ignores a computer that keeps opening new ones. A refusal means a long wait.
    Those waits suit the one-time download. A live job passes `within`: the most seconds all its requests may take together, waits included."""

    def __init__(self, waits: tuple[int, ...] = (60, 900, 900, 1800, 3600), timeout: float = 240, within: float | None = None) -> None:  # a minute first: a long connection is sometimes just closed
        self.link: http.client.HTTPSConnection | None = None
        self.waits, self.timeout = waits, timeout
        self.ends = None if within is None else time.monotonic() + within

    def left(self) -> float:
        return float("inf") if self.ends is None else self.ends - time.monotonic()

    def get(self, station: str, model: str, start: pd.Timestamp, end: pd.Timestamp) -> bytes:
        q = urllib.parse.urlencode({"station": station, "model": model, "sts": start.strftime("%Y-%m-%dT%H:%MZ"), "ets": end.strftime("%Y-%m-%dT%H:%MZ"), "format": "csv"})
        for wait in (*self.waits, None):
            if self.left() <= 0:
                raise Unavailable(f"{station} {model}: out of time")
            try:
                self.link = self.link or http.client.HTTPSConnection(HOST, timeout=min(self.timeout, self.left()))
                self.link.request("GET", PATH + q, headers={"User-Agent": "python-client"})
                r = self.link.getresponse()
                body = r.read()
                if r.status == 200:
                    return body
                why = f"HTTP {r.status}"
                if r.status not in (429, 500, 502, 503):
                    raise SystemExit(f"{station} {model}: {why}")
            except (OSError, http.client.HTTPException) as e:
                why = repr(e)
                if self.ends is None and wait == 60 and not isinstance(e, http.client.RemoteDisconnected):
                    wait = 900
            self.link = None
            if wait is None or wait >= self.left():
                raise Unavailable(f"{station} {model}: {why}; giving up")
            print(f"{station} {model}: {why}; waiting {wait}s", flush=True)
            time.sleep(wait)
        raise AssertionError


def slim(body: bytes) -> pd.DataFrame:
    """The 06:00 and 12:00 UTC runs, out to 48 hours."""
    d = pd.read_csv(io.BytesIO(body), low_memory=False)
    if not len(d):
        return pd.DataFrame(columns=COLUMNS)
    run, valid = (pd.to_datetime(d[c], utc=True, format="ISO8601") for c in ("runtime", "ftime"))  # midnight comes without a time
    keep = run.dt.hour.isin([6, 12]) & (valid - run <= pd.Timedelta(hours=48))
    return d.assign(runtime=run, ftime=valid).reindex(columns=COLUMNS)[keep].drop_duplicates(["station", "runtime", "ftime"])


def main() -> None:
    g = outdoor(schedule())
    g = g[g["kickoff"] < pd.Timestamp.now(tz="UTC")]
    FOLDER.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, (model, start, end) in enumerate(STRETCHES):
        a, b = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
        for station, k in g[g["kickoff"].between(a, b + pd.Timedelta(days=1))].groupby("station")["kickoff"]:
            jobs.append((FOLDER / f"{station}-{i}.parquet", station, model, max(a, k.min().floor("D") - pd.Timedelta(days=2)), min(b, k.max().ceil("D"))))
    print(f"{len(g)} games, {len(jobs)} requests", flush=True)
    archive = Archive()
    for path, station, model, start, end in jobs:  # download first: unpacking between requests leaves the connection idle and it closes
        raw = path.with_suffix(".csv.gz")
        if path.exists() or raw.exists():
            continue
        raw.write_bytes(gzip.compress(archive.get(station, model, start, end), 1))
        print(raw.name, raw.stat().st_size, flush=True)
        time.sleep(PAUSE)
    for path, *_ in jobs:
        if not path.exists():
            slim(gzip.decompress(path.with_suffix(".csv.gz").read_bytes())).to_parquet(path, index=False)
    print("done", flush=True)


if __name__ == "__main__":
    main()
