"""Paid price history from The Odds API, kept as local files (MS-115, ADR-133).

    STUDY_DATABASE_URL=... python -m marketscope_research.lake.theoddsapi plan
    ODDS_API_KEY=... STUDY_DATABASE_URL=... python -m marketscope_research.lake.theoddsapi fetch --pull pilot --cap 5000
    STUDY_DATABASE_URL=... python -m marketscope_research.lake.theoddsapi build --pull main
    python -m marketscope_research.lake.theoddsapi status

Only `fetch` spends credits, and only with an explicit --cap on everything ever spent by this tool. Before each call
the most it can cost is reserved against the cap; the provider's own count is recorded afterwards. A response whose
real cost is above that maximum stops the run. Answered jobs are in the ledger, so a rerun resumes and never pays twice.

Layout (ODDS_HISTORY_DIR, default fixtures/the-odds-api/local/history; gitignored, never committed):
  raw/<pull>/<season>/<job>.json.gz   the response as received: it cost money, so it is kept
  ledger.jsonl                        one line per answered call: job, credits, credits left, time
  <pull>/season=<s>/<part>.parquet    long rows: one price per snapshot, book, market, side (and player)

The 2025 season is the sealed final test (Addendum AK), and since MS-126 so is all of 2026 except the pilot week:
`load` refuses both unless told this is that test.
Each row's `at` is the provider's snapshot time, never the import time. The key travels in the query string, so URLs are
never logged and errors are redacted.
"""

from __future__ import annotations

import argparse
import fcntl
import gzip
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import store

BASE = "https://api.the-odds-api.com/v4/historical/sports/americanfootball_nfl"
DEFAULT_DIR = store.REPO / "fixtures/the-odds-api/local/history"
SEALED_SEASON = 2025
LAST_SEASON = 2026  # bought as it is played, hourly instead of every 15 minutes; sealed too
CALLS_PER_SECOND = 20  # the documented limit is 30
WORKERS = 16
PER_MARKET = 10  # credits per market per region; up to ten named books count as one region

# At most ten each, so a call costs one region. Pinnacle, Circa, BetOnline and LowVig are the reference books.
BOOKS_EARLY = ("pinnacle", "betonlineag", "lowvig", "draftkings", "fanduel", "williamhill_us", "betmgm", "betrivers",
               "pointsbetus", "barstool")
BOOKS = ("pinnacle", "circasports", "betonlineag", "draftkings", "fanduel", "williamhill_us", "betmgm", "betrivers",
         "hardrockbet", "espnbet")
# Addendum BL: the other books and exchanges Arizona has, and books that may price better than most. 2026 only.
BOOKS_ARIZONA = ("fanatics", "ballybet", "prophetx", "kalshi", "novig", "lowvig", "matchbook", "betfair_ex_eu", "bovada", "betus")
MAIN = ("h2h", "spreads", "totals")
PROPS = ("player_receptions", "player_reception_yds", "player_rush_yds", "player_rush_attempts", "player_pass_yds",
         "player_pass_attempts", "player_pass_completions", "player_pass_tds", "player_anytime_td", "player_reception_longest")
EXTRA = ("team_totals", "alternate_spreads", "alternate_totals", "h2h_h1", "spreads_h1", "totals_h1")
EXTRA_FROM = pd.Timestamp("2023-05-03T05:30Z")  # props, alternates and periods start here
PROP_HOURS = (48, 24, 12, 6, 1.5, 0.25)
# Addendum BR: fantasy apps' main lines, 2024 only. Up to ten books cost the same, so Underdog comes along free.
FANTASY_BOOKS = ("prizepicks", "underdog")
FANTASY, FANTASY_HOURS, FANTASY_SEASON = ("player_receptions", "player_reception_yds", "player_rush_yds", "player_pass_yds"), (6, 1.5), 2024
HOURLY = PROPS[:8]  # the stats Addendum AL-3 used
# Addendum BS: every fantasy app the source has, in all eight stats; 2024 only needs the three it lacks.
APPS = ("prizepicks", "underdog", "pick6", "dabble_us_dfs", "parlayplay")
APPS_2024 = ("player_pass_attempts", "player_pass_completions", "player_pass_tds")
MULTIPLIERS = (("includeMultipliers", "true"),)
HOURLY_HOURS = tuple(float(h) for h in range(23, 0, -1) if h not in PROP_HOURS)
# Prop types not bought yet. The probe asks for them in a few games to see whether Pinnacle prices them.
NEW_PROPS = ("player_rush_reception_yds", "player_pass_rush_yds", "player_pass_interceptions", "player_rush_longest",
             "player_pass_longest_completion", "player_kicking_points", "player_field_goals", "player_tackles_assists",
             "player_solo_tackles", "player_sacks", "player_receptions_alternate", "player_reception_yds_alternate",
             "player_rush_yds_alternate", "player_pass_yds_alternate")
# MS-134: touchdown markets besides anytime. First and last scorer list every player as "Yes"; 2+ is an over at 1.5.
TOUCHDOWNS = ("player_1st_td", "player_last_td", "player_tds_over")
TOUCHDOWN_PULL, TOUCHDOWN_HOURS = ("player_1st_td", "player_tds_over"), (24, 6, 1.5, 0.25)
PROBE_GAMES = 6
MINUTE_GAMES = 20  # MS-131: how long prop gaps last, from 5-minute snapshots over the last three hours
MINUTE_HOURS = tuple(round(m / 60, 4) for m in range(180, 0, -5))
EXTRA_HOURS = (24, 6, 0.25)
AHEAD = pd.Timedelta(days=7)
STEP_MINUTES = 15
PILOT_WEEK = (2026, 5)  # inside weeks 1-9, already read, and in the free feed: a check on both providers

RENAMED = {"Washington Football Team": "Washington Commanders", "Washington Redskins": "Washington Commanders"}


class HistoryError(RuntimeError):
    pass


def books_for(season: int) -> tuple[str, ...]:
    return BOOKS_EARLY if season <= 2022 else BOOKS


def root_dir() -> Path:
    return Path(os.environ.get("ODDS_HISTORY_DIR", DEFAULT_DIR))


# --- what to ask for -------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Job:
    pull: str
    season: int
    name: str            # unique within the pull and season; also the file name
    path: str            # below BASE
    params: tuple[tuple[str, str], ...]
    most: int            # credits this call can cost at most

    @property
    def key(self) -> str:
        return f"{self.pull}/{self.season}/{self.name}"


def iso(t: pd.Timestamp) -> str:
    return t.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp(t: pd.Timestamp) -> str:
    return t.tz_convert("UTC").strftime("%Y%m%dT%H%M")


def main_times(kickoffs: pd.Series, step: int = STEP_MINUTES) -> list[pd.Timestamp]:
    """Every `step` minutes while a game is within AHEAD, plus one minute before each kickoff."""
    k = pd.DatetimeIndex(sorted(kickoffs.unique()))
    grid = pd.date_range((k[0] - AHEAD).ceil(f"{step}min"), k[-1], freq=f"{step}min")
    after = k.searchsorted(grid, side="right")
    near = [t for t, i in zip(grid, after) if i < len(k) and k[i] - t <= AHEAD]
    return sorted(set(near) | set(k - pd.Timedelta(minutes=1)))


def snapshot_job(pull: str, season: int, t: pd.Timestamp, books: tuple[str, ...] | None = None) -> Job:
    """Every listed game's main lines as they stood at `t`."""
    return Job(pull, season, stamp(t), "/odds", (
        ("bookmakers", ",".join(books or books_for(season))), ("markets", ",".join(MAIN)), ("oddsFormat", "decimal"),
        ("date", iso(t)), ("commenceTimeFrom", iso(t)), ("commenceTimeTo", iso(t + AHEAD))), PER_MARKET * len(MAIN))


def main_jobs(games: pd.DataFrame, pull: str = "main", step: int = STEP_MINUTES) -> list[Job]:
    return [snapshot_job(pull, int(season), t) for season, g in games.groupby("season") for t in main_times(g["kickoff"], step)]


def arizona_jobs(games: pd.DataFrame) -> list[Job]:
    """Addendum BL: `BOOKS_ARIZONA` at every time the other seasons have."""
    return [snapshot_job("arizona", int(season), t, BOOKS_ARIZONA) for season, g in games.groupby("season") for t in main_times(g["kickoff"])]


def quarter_jobs(games: pd.DataFrame) -> list[Job]:
    """Addendum BL: the 15-minute times that `main` leaves out of its hourly season. A pull of its own, so `main` stays what other tests read."""
    have = {j.name for j in main_jobs(games, step=60)}
    return [j for j in main_jobs(games, "quarter") if j.name not in have]


def event_jobs(games: pd.DataFrame, ids: pd.DataFrame, pull: str, markets: tuple[str, ...], hours: tuple[float, ...],
               books: tuple[str, ...] | None = None, also: tuple[tuple[str, str], ...] = ()) -> list[Job]:
    """`ids`: game_id, event_id, at, as seen in the main pull. The ID used is the last one seen by the request time."""
    seen = {k: v.sort_values("at") for k, v in ids.groupby("game_id")}
    out = []
    for r in games[games["kickoff"] >= EXTRA_FROM].itertuples():
        if r.game_id not in seen:
            continue
        for h in hours:
            t = r.kickoff - pd.Timedelta(hours=h)
            known = seen[r.game_id]
            known = known[known["at"] <= t]
            if known.empty:
                continue
            out.append(Job(pull, int(r.season), f"{r.game_id}_{h:g}h", f"/events/{known['event_id'].iloc[-1]}/odds", (
                ("bookmakers", ",".join(books or books_for(r.season))), ("markets", ",".join(markets)), ("oddsFormat", "decimal"),
                ("date", iso(t)), *also), PER_MARKET * len(markets)))
    return out


# --- spending ----------------------------------------------------------------------------------------------

@dataclass
class Ledger:
    """What has been paid for. Thread-safe; appends one line per answered call."""

    path: Path
    cap: int
    spent: int = 0
    reserved: int = 0
    done: set[str] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        for e in read_ledger(self.path):
            self.spent += e["credits"]
            self.done.add(e["job"])

    def reserve(self, job: Job) -> bool:
        with self.lock:
            if self.spent + self.reserved + job.most > self.cap:
                return False
            self.reserved += job.most
            return True

    def settle(self, job: Job, credits: int | None, left: int | None, answered: bool = True) -> None:
        """An unknown cost counts at its maximum, so the cap can only be reached early, never passed."""
        cost = job.most if credits is None else credits
        with self.lock:
            self.reserved -= job.most
            self.spent += cost
            if answered:
                self.done.add(job.key)
            if answered or cost:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "a") as f:
                    f.write(json.dumps({"job": job.key if answered else f"failed:{job.key}", "credits": cost, "left": left,
                                        "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}) + "\n")


def read_ledger(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def number(x: str | None) -> int | None:
    return None if x is None or x == "" else int(float(x))


class Client:
    def __init__(self, api_key: str, per_second: float = CALLS_PER_SECOND, base: str = BASE):
        self.key, self.gap, self.base = api_key, 1 / per_second, base
        self.next, self.lock = 0.0, threading.Lock()

    def _wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            self.next = at + self.gap
        time.sleep(max(0.0, at - now))

    def get(self, path: str, params: Iterable[tuple[str, str]]) -> tuple[bytes, int | None, int | None]:
        """(body, credits this call cost, credits left)."""
        url = f"{self.base}{path}?{urllib.parse.urlencode([*params, ('apiKey', self.key)])}"
        for attempt in range(4):
            self._wait()
            try:
                request = urllib.request.Request(url, headers={"Accept-Encoding": "gzip"})
                with urllib.request.urlopen(request, timeout=60) as r:
                    body = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        body = gzip.decompress(body)
                    return body, number(r.headers.get("x-requests-last")), number(r.headers.get("x-requests-remaining"))
            except urllib.error.HTTPError as e:
                text = e.read().decode(errors="replace")[:300].replace(self.key, "[REDACTED]")
                if (e.code == 429 or e.code >= 500) and "OUT_OF_USAGE_CREDITS" not in text and attempt < 3:
                    time.sleep(2 ** (attempt + 1))
                    continue
                raise HistoryError(f"GET {path} failed: HTTP {e.code} {text}") from None
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                # The call may have been charged. It is retried once a rerun finds it missing from the ledger.
                raise HistoryError(f"GET {path} failed: network error") from None
        raise HistoryError(f"GET {path} failed after retries")


def missing_event(err: HistoryError) -> bool:
    return "EVENT_NOT_FOUND" in str(err) or "HTTP 404" in str(err)


def raw_path(job: Job, root: Path) -> Path:
    return root / "raw" / job.pull / str(job.season) / f"{job.name}.json.gz"


def fetch(jobs: list[Job], client, cap: int, root: Path | None = None, floor: int = 0, workers: int = WORKERS,
          log: Callable[..., None] = print) -> dict:
    """Answer every job not yet in the ledger, within `cap` credits in total and leaving at least `floor`."""
    root = root or root_dir()
    root.mkdir(parents=True, exist_ok=True)
    with open(root / "ledger.lock", "w") as only:  # a second run would count the same spending and buy the same jobs
        try:
            fcntl.flock(only, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise HistoryError("another fetch is running") from None
        return _fetch(jobs, client, cap, root, floor, workers, log)


def _fetch(jobs: list[Job], client, cap: int, root: Path, floor: int, workers: int, log: Callable[..., None]) -> dict:
    ledger = Ledger(root / "ledger.jsonl", cap)
    for j in jobs:  # saved, but interrupted before it was recorded: paid for, so count it at its most
        if j.key not in ledger.done and raw_path(j, root).exists():
            ledger.reserved += j.most
            ledger.settle(j, None, None)
    todo = [j for j in jobs if j.key not in ledger.done]
    halt, why, failed, count = threading.Event(), [], [], Counter()

    def stop(reason: str) -> None:
        if not halt.is_set():
            why.append(reason)
        halt.set()

    def one(job: Job) -> None:
        if halt.is_set():
            return
        if not ledger.reserve(job):
            return stop(f"the cap of {cap:,} credits would be passed")
        try:
            body, cost, left = client.get(job.path, job.params)
        except HistoryError as e:
            if missing_event(e):  # nothing to buy; don't ask again
                ledger.settle(job, 0, None)
                count["missing"] += 1
                return
            ledger.settle(job, None if "network error" in str(e) else 0, None, answered=False)
            failed.append((job.key, str(e)))
            if len(failed) >= 20 or "HTTP 401" in str(e) or "OUT_OF_USAGE_CREDITS" in str(e):
                stop(f"calls are failing: {e}")
            return
        path = raw_path(job, root)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(gzip.compress(body, 6))
        tmp.replace(path)
        ledger.settle(job, cost, left)
        count["answered"] += 1
        if cost is None or cost > job.most:
            stop(f"{job.key} cost {cost} credits, more than the {job.most} expected")
        elif left is not None and left < floor + job.most * workers:
            stop(f"only {left:,} credits are left on the plan")
        if count["answered"] % 1000 == 0:
            log(f"{count['answered']:,}/{len(todo):,} calls, {ledger.spent:,} credits spent in total")

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    return {"asked": len(todo), "answered": count["answered"], "missing": count["missing"], "failed": failed,
            "spent": ledger.spent, "stopped": why[0] if why else None}


# --- reading what was bought ----------------------------------------------------------------------------------

COLUMNS = ["game_id", "event_id", "at", "commence", "book", "market", "side", "player", "point", "price", "updated"]


def match_games(games: pd.DataFrame) -> Callable[[str, str, str], str | None]:
    """(home, away, start time) -> the game with exactly those teams at home and away, nearest in time within 10 days."""
    table: dict[tuple[str, str], list] = {}
    for r in games.itertuples():
        table.setdefault((r.home_name, r.away_name), []).append((r.kickoff, r.game_id))

    def find(home: str, away: str, start: str) -> str | None:
        t = pd.Timestamp(start)
        near = [(abs(k - t), g) for k, g in table.get((RENAMED.get(home, home), RENAMED.get(away, away)), [])]
        near = [x for x in near if x[0] <= pd.Timedelta(days=10)]
        return min(near)[1] if near else None

    return find


def side_of(name: str, home: str, away: str) -> str | None:
    """HOME and AWAY only by exact equality with the event's own team names."""
    if name == home:
        return "HOME"
    if name == away:
        return "AWAY"
    return {"Over": "OVER", "Under": "UNDER", "Yes": "YES", "No": "NO"}.get(name)


def parse(response: dict, find: Callable[[str, str, str], str | None], misses: Counter | None = None) -> list[tuple]:
    """Pregame prices in a featured-odds or single-event response. Everything unplaced is counted, never guessed."""
    misses = Counter() if misses is None else misses
    at, data = response["timestamp"], response.get("data") or []
    out = []
    for e in [data] if isinstance(data, dict) else data:
        home, away, start = e["home_team"], e["away_team"], e["commence_time"]
        if pd.Timestamp(start) <= pd.Timestamp(at):
            misses["started"] += 1
            continue
        game = find(home, away, start)
        if game is None:
            misses[f"no game: {away} at {home}"] += 1
            continue
        for b in e.get("bookmakers", []):
            for m in b.get("markets", []):
                for o in m.get("outcomes", []):
                    player = o.get("description")
                    side = side_of(o["name"], home, away)
                    if side is None or o.get("price") is None:
                        misses[f"outcome: {m['key']}"] += 1
                        continue
                    if o.get("multiplier") not in (None, 1):  # a fantasy pick that doesn't pay the standard table
                        misses["not the standard payout"] += 1
                        continue
                    out.append((game, e["id"], at, start, b["key"], m["key"], side, player, o.get("point"), o["price"],
                                m.get("last_update") or b.get("last_update")))
    return out


def frame(rows: list[tuple]) -> pd.DataFrame:
    d = pd.DataFrame(rows, columns=COLUMNS)
    for c in ("at", "commence", "updated"):
        d[c] = pd.to_datetime(d[c], utc=True).astype("datetime64[ms, UTC]")
    for c in ("game_id", "event_id", "book", "market", "side", "player"):
        d[c] = d[c].astype("string").astype("category")
    return d.assign(point=d["point"].astype("float32"), price=d["price"].astype("float32"))


def part_of(name: str) -> str:
    """Main snapshots are grouped by UTC day, event pulls by game."""
    return name[:8] if name[:8].isdigit() and name[8:9] == "T" else name.rsplit("_", 1)[0]


def build(pull: str, games: pd.DataFrame, root: Path | None = None) -> dict:
    """Raw responses to Parquet, one file per day or game. A part is rewritten when it has newer responses."""
    root = root or root_dir()
    folders = sorted((root / "raw" / pull).glob("*"))
    if not folders:
        return {"files": 0, "rows": 0, "unplaced": {}}
    with ProcessPoolExecutor(min(6, len(folders))) as pool:
        got = list(pool.map(build_season, folders, [pull] * len(folders), [games] * len(folders), [root] * len(folders)))
    return {"files": sum(g[0] for g in got), "rows": sum(g[1] for g in got),
            "unplaced": dict(sum((g[2] for g in got), Counter()).most_common(20))}


def build_season(folder: Path, pull: str, games: pd.DataFrame, root: Path) -> tuple[int, int, Counter]:
    find, misses, written, rows = match_games(games), Counter(), 0, 0
    parts: dict[str, list[Path]] = {}
    for f in sorted(folder.glob("*.json.gz")):
        parts.setdefault(part_of(f.name.removesuffix(".json.gz")), []).append(f)
    for part, files in parts.items():
        dest = root / pull / f"season={folder.name}" / f"{part}.parquet"
        if dest.exists() and dest.stat().st_mtime >= max(f.stat().st_mtime for f in files):
            continue
        got = [x for f in files for x in parse(json.loads(gzip.decompress(f.read_bytes())), find, misses)]
        # Two requests can be answered by the same provider snapshot; keep it once.
        d = frame(got).drop_duplicates(["event_id", "at", "book", "market", "side", "player", "point"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        d.to_parquet(tmp, compression="zstd", index=False)
        tmp.replace(dest)
        written, rows = written + 1, rows + len(d)
    return written, rows, misses


def load(pull: str, seasons: Iterable[int], *, final_test: bool = False, columns: list[str] | None = None,
         root: Path | None = None) -> pd.DataFrame:
    """Prices for the given seasons. 2025 and 2026 are sealed until the one registered final test."""
    seasons = [int(s) for s in seasons]
    sealed = [s for s in seasons if s >= SEALED_SEASON]
    if sealed and pull != "pilot" and not final_test:
        raise HistoryError(f"{sealed[0]} is sealed for the final test (Addendum AK)")
    root = root or root_dir()
    files = [f for s in seasons for f in sorted((root / pull / f"season={s}").glob("*.parquet"))]
    if not files:
        return pd.DataFrame(columns=columns or COLUMNS)
    d = pd.concat([pd.read_parquet(f, columns=columns) for f in files], ignore_index=True)
    return d.astype({c: "category" for c in d.columns if d[c].dtype == object})


def event_ids(root: Path | None = None) -> pd.DataFrame:
    """Which provider ID each game had, and since when. Reads names and times only, so 2025 may be included."""
    root = root or root_dir()
    keep = ["game_id", "event_id", "at"]
    parts = [pd.read_parquet(f, columns=keep).drop_duplicates() for f in sorted((root / "main").glob("season=*/*.parquet"))]
    if not parts:
        return pd.DataFrame(columns=keep)
    d = pd.concat(parts, ignore_index=True)
    d[["game_id", "event_id"]] = d[["game_id", "event_id"]].astype(str)
    return d.groupby(["game_id", "event_id"], as_index=False)["at"].min()


# --- the plan and the command line ------------------------------------------------------------------------------

def load_games(conn, seasons: Iterable[int]) -> pd.DataFrame:
    """Schedule only: no scores."""
    from ..data import _frame

    g = _frame(conn, """
        SELECT g.game_id, g.season, g.week, g.game_type, g.kickoff_utc AS kickoff,
               h.odds_api_name AS home_name, a.odds_api_name AS away_name
        FROM nfl_games g JOIN nfl_teams h ON h.abbr = g.home_team JOIN nfl_teams a ON a.abbr = g.away_team
        WHERE g.season = ANY(%s) ORDER BY g.kickoff_utc, g.game_id""", (list(seasons),))
    g["kickoff"] = pd.to_datetime(g["kickoff"], utc=True)
    return g


def played(games: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Games already under way. History can't be asked about the future."""
    return games[games["kickoff"] <= (now or pd.Timestamp.now(tz="UTC"))]


def probe_games(games: pd.DataFrame, count: int = PROBE_GAMES) -> pd.DataFrame:
    """A few 2024 games spread over the season."""
    g = games[(games["season"] == 2024) & (games["game_type"] == "REG")].sort_values(["kickoff", "game_id"])
    return g.iloc[[round(i * (len(g) - 1) / (count - 1)) for i in range(count)]] if len(g) else g


def jobs_for(pull: str, games: pd.DataFrame, root: Path | None = None, step: int = STEP_MINUTES,
             ids: pd.DataFrame | None = None, now: pd.Timestamp | None = None) -> list[Job]:
    if pull == "pilot":
        season, week = PILOT_WEEK
        return main_jobs(games[(games["season"] == season) & (games["week"] == week)], "pilot", step)
    past = played(games, now)
    if pull == "main":
        return main_jobs(past[past["season"] <= SEALED_SEASON], step=step) + main_jobs(past[past["season"] == LAST_SEASON], step=max(step, 60))
    if pull in ("quarter", "arizona"):
        return {"quarter": quarter_jobs, "arizona": arizona_jobs}[pull](past[past["season"] == LAST_SEASON])
    ids = event_ids(root) if ids is None else ids
    if pull == "props":
        return event_jobs(past, ids, "props", PROPS, PROP_HOURS)
    if pull == "hourly":
        return event_jobs(past, ids, "hourly", HOURLY, HOURLY_HOURS)
    if pull == "extra":
        return event_jobs(past, ids, "extra", EXTRA, EXTRA_HOURS)
    if pull == "probe":
        return event_jobs(probe_games(past), ids, "probe", NEW_PROPS, (1.5,))
    if pull == "tdprobe":
        return event_jobs(probe_games(past), ids, "tdprobe", TOUCHDOWNS, (1.5,))
    if pull == "touchdowns":
        return event_jobs(past, ids, "touchdowns", TOUCHDOWN_PULL, TOUCHDOWN_HOURS)
    if pull == "minutes":
        return event_jobs(probe_games(past, MINUTE_GAMES), ids, "minutes", HOURLY, MINUTE_HOURS)
    if pull == "fantasy":
        return event_jobs(past[past["season"] == FANTASY_SEASON], ids, "fantasy", FANTASY, FANTASY_HOURS, FANTASY_BOOKS)
    if pull == "apps":
        old, new = past[past["season"] == FANTASY_SEASON], past[past["season"] >= SEALED_SEASON]
        return [j for g, m in ((old, APPS_2024), (new, HOURLY)) for j in event_jobs(g, ids, "apps", m, FANTASY_HOURS, APPS, MULTIPLIERS)]
    raise ValueError(f"unknown pull: {pull}")


PULLS = ("pilot", "main", "props", "hourly", "extra", "probe", "tdprobe", "touchdowns", "minutes", "quarter", "arizona", "fantasy", "apps")


def planned(games: pd.DataFrame, step: int = STEP_MINUTES, done: set[str] = frozenset(), now: pd.Timestamp | None = None) -> list[dict]:
    """Calls not yet answered and the most they can cost, by pull and season. Event pulls assume every game was listed in time."""
    every = pd.DataFrame({"game_id": games["game_id"], "event_id": games["game_id"], "at": games["kickoff"] - pd.Timedelta(days=30)})
    out = []
    for name in PULLS:
        left: dict[int, list[Job]] = {}
        for j in jobs_for(name, games, step=step, ids=every, now=now):
            if j.key not in done:
                left.setdefault(j.season, []).append(j)
        out += [{"pull": name, "season": s, "calls": len(jobs), "most": sum(j.most for j in jobs)} for s, jobs in sorted(left.items())]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["plan", "fetch", "build", "status"])
    ap.add_argument("--pull", choices=PULLS)
    ap.add_argument("--seasons", type=int, nargs="+", help="only these seasons")
    ap.add_argument("--cap", type=int, help="the most credits this tool may ever have spent, earlier runs included")
    ap.add_argument("--floor", type=int, default=0, help="stop while at least this many credits are left on the plan")
    ap.add_argument("--limit", type=int, help="ask for at most this many calls")
    ap.add_argument("--step", type=int, default=STEP_MINUTES, help="minutes between main-line snapshots")
    args = ap.parse_args()
    if args.command == "status":
        got = read_ledger(root_dir() / "ledger.jsonl")
        by = Counter()
        for e in got:
            by[e["job"].removeprefix("failed:").split("/")[0]] += e["credits"]
        print(json.dumps({"calls": len(got), "credits": sum(by.values()), "by_pull": dict(by)}))
        return
    from ..data import connect

    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, range(2020, LAST_SEASON + 1))
    if args.command == "plan":
        total = 0
        done = {e["job"] for e in read_ledger(root_dir() / "ledger.jsonl")}
        for p in planned(games, args.step, done):
            total += p["most"]
            print(f"{p['pull']:6s} {p['season']} {p['calls']:7,} calls not yet bought  at most {p['most']:9,} credits")
        print(f"total           at most {total:,} credits, if ten named books count as one region")
        return
    if args.pull is None:
        ap.error(f"{args.command} needs --pull")
    if args.command == "build":
        print(json.dumps(build(args.pull, games), indent=1))
        return
    if args.cap is None:
        ap.error("fetch spends credits: set --cap")
    jobs = jobs_for(args.pull, games, step=args.step)
    jobs = [j for j in jobs if args.seasons is None or j.season in args.seasons][: args.limit]
    out = fetch(jobs, Client(os.environ["ODDS_API_KEY"]), args.cap, floor=args.floor)
    print(json.dumps({**out, "failed": out["failed"][:5], "failures": len(out["failed"])}, indent=1))


if __name__ == "__main__":
    main()
