"""In-play prices beside the research lake (MS-176, Addendum BO, ADR-184).

    ODDSPAPI_API_KEY=... STUDY_DATABASE_URL=... python -m marketscope_research.lake.in_play fetch --phase explore [--limit N]
    python -m marketscope_research.lake.in_play status

The lake drops everything from kickoff on. This keeps that part, in its own folder so the lake's dataset ID never changes:

  <IN_PLAY_DIR>/entries/fixture=<id>.parquet   the lake's columns, from an hour before kickoff, with each side's state at that moment
  <IN_PLAY_DIR>/heard/fixture=<id>.parquet     book, t: every instant the feed said anything about the game, in any market
  <IN_PLAY_DIR>/play_by_play_2026.parquet      nflverse play-by-play, for the time of every play (downloaded afresh by each fetch)
  <IN_PLAY_DIR>/manifest.parquet               fixture_id, week, kickoff, home, away, event_id, rows, books, missing, file_sha256, built_at

History calls are free: nine a game, 5 seconds apart. Weeks 1-9 need no billable request, because the lake already lists the games. Weeks 10-17 stay
closed until the confirmation run (`--phase confirm`), which lists the season's games once (1 billable request) for those the lake lacks.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO

import ijson
import pandas as pd

from ..data import _frame, connect
from . import addons, store
from .__main__ import REQUEST_GROUPS, event_map, log, match_event
from .oddspapi import Client, OddsPapiError
from .parse import ITEM, parse_utc, split_path

FOLDER = Path(os.environ.get("IN_PLAY_DIR", store.lake_dir().parent / "inplay"))
GROUPS = REQUEST_GROUPS + addons.VENUES["arizona"]["groups"]
PHASES = {"explore": (1, 9), "confirm": (10, 17)}
BEFORE = timedelta(hours=1)
PACE = 5.3  # seconds between calls; the endpoint's cooldown is 5
GAMES_AT_ONCE = 4
PLAYS = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_2026.parquet"  # nflverse, CC-BY 4.0


class Paced:
    """The lake's client for several threads: calls start at least PACE seconds apart, downloads may overlap."""

    def __init__(self, key: str):
        self.key, self.lock, self.next = key, threading.Lock(), 0.0

    def historical_to_file(self, fixture_id: str, books: list[str], dest: Path) -> Path:
        for attempt in range(4):
            with self.lock:
                time.sleep(max(0.0, self.next - time.monotonic()))
                self.next = time.monotonic() + PACE
            try:
                return Client(self.key).historical_to_file(fixture_id, books, dest)
            except OddsPapiError as err:
                if attempt == 3 or addons.no_history(err):
                    raise
                time.sleep(20 * (attempt + 1))
        raise AssertionError("unreachable")


def parse(fh: BinaryIO, markets: set[int], kickoff: str) -> tuple[list[tuple], set[tuple[str, int]]]:
    """(entries, heard). Entries are (book, market, outcome, time, price, active, limit, seq) where the price or the active flag changed, from an
    hour before kickoff, plus each side's last state before that. Heard is every (book, time in ms), whatever the market."""
    start = parse_utc(kickoff) - BEFORE
    from_text = start.strftime("%Y-%m-%dT%H:%M:%S")
    rows: list[tuple] = []
    heard: set[tuple[str, int]] = set()
    state: dict[tuple, tuple] = {}
    before: dict[tuple, tuple] = {}
    seen: dict[tuple, datetime] = {}
    cur: dict = {}
    seq = 0
    for prefix, event, value in ijson.parse(fh, use_float=True):
        if event == "start_map" and prefix.endswith(ITEM):
            cur = {}
        elif event == "end_map" and prefix.endswith(ITEM):
            created, price = cur.get("createdAt"), cur.get("price")
            if created is None:
                continue
            book, market, outcome = split_path(prefix)
            main = int(market) in markets
            # Text is a safe shortcut only for the feed's own "...Z" form; anything else is parsed.
            if not main and created.endswith("Z") and created < from_text:
                continue
            t = parse_utc(created)
            if t >= start:
                heard.add((book, int(t.timestamp() * 1000)))
            if not main or price is None:
                continue
            key = (book, int(market), int(outcome))
            if key in seen and t < seen[key]:
                raise ValueError(f"entries out of time order for {key}: {created} after {seen[key].isoformat()}")
            seen[key] = t
            seq += 1
            now = (float(price), bool(cur.get("active", True)))
            limit = cur.get("limit")
            row = (*key, t, *now, None if limit is None else float(limit), seq)
            if t < start:
                before[key], state[key] = row, now
            elif state.get(key) != now:
                state[key] = now
                rows.append(row)
        elif prefix.endswith((".createdAt", ".price", ".active", ".limit")):
            cur[prefix.rsplit(".", 1)[1]] = value
    return [*before.values(), *rows], heard


COLUMNS = ["book", "market_id", "outcome_id", "created_at", "price", "active", "limit", "seq"]


def build_one(game: dict, paths: list[Path], markets: set[int], folder: Path) -> dict:
    rows, heard = [], set()
    for i, path in enumerate(paths):
        with open(path, "rb") as fh:
            r, h = parse(fh, markets, game["kickoff"])
        rows += r
        heard |= h
    e = pd.DataFrame(rows, columns=COLUMNS)
    e["created_at"] = pd.to_datetime(e["created_at"], utc=True).dt.as_unit("ms")
    e = e.sort_values(["book", "market_id", "outcome_id", "created_at", "seq"], kind="stable").drop(columns="seq").reset_index(drop=True)
    b = pd.DataFrame(sorted(heard), columns=["book", "t"])
    for name, d in (("entries", e), ("heard", b)):
        (folder / name).mkdir(parents=True, exist_ok=True)
        store._atomic_parquet(d, folder / name / f"fixture={game['fixture_id']}.parquet")
    for path in paths:
        path.unlink()
    return {**game, "rows": len(e), "books": ",".join(sorted(b["book"].unique())),
            "file_sha256": store.sha256_file(folder / "entries" / f"fixture={game['fixture_id']}.parquet")}


def read_manifest(folder: Path = FOLDER) -> pd.DataFrame:
    path = folder / "manifest.parquet"
    return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["fixture_id", "week", "file_sha256"])


def games(dsn: str, phase: str, key: str | None) -> list[dict]:
    """The phase's finished games. Weeks 1-9 come from the lake's own list; later ones are listed by the provider (1 billable request)."""
    m = store.read_manifest()[["fixture_id", "event_id", "kickoff", "home", "away"]]
    if phase == "confirm":
        events = event_map(dsn)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        listed = [{"fixture_id": f["fixtureId"], "event_id": match_event(events, f), "kickoff": f["startTime"], "home": f["participant1Name"], "away": f["participant2Name"]}
                  for f in Client(key).fixtures("2026-12-17T00:00:00Z", now)]
        m = pd.concat([m, pd.DataFrame(listed)]).drop_duplicates("fixture_id")
    with connect(dsn) as conn:
        g = _frame(conn, """SELECT event_id::text, week FROM nfl_games
                            WHERE season = 2026 AND game_type = 'REG' AND event_id IS NOT NULL AND home_score IS NOT NULL""")
    m = m.merge(g, on="event_id")
    low, high = PHASES[phase]
    return m[m["week"].between(low, high)].sort_values("kickoff").to_dict("records")


def fetch(phase: str, limit: int | None = None, folder: Path = FOLDER) -> int:
    key, dsn = os.environ.get("ODDSPAPI_API_KEY"), os.environ.get("STUDY_DATABASE_URL")
    if not key or not dsn:
        raise SystemExit("Set ODDSPAPI_API_KEY and STUDY_DATABASE_URL.")
    todo = games(dsn, phase, key)
    done = set(read_manifest(folder)["fixture_id"])
    todo = [g for g in todo if g["fixture_id"] not in done][:limit]
    markets = set(pd.read_parquet(store.lake_dir() / "markets.parquet")["market_id"])
    folder.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(PLAYS, folder / ".plays.part")
    (folder / ".plays.part").replace(folder / "play_by_play_2026.parquet")
    raw = folder / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    client, keep, failed = Paced(key), threading.Lock(), []
    log("in_play.games", phase=phase, count=len(todo), already=len(done))

    def one(game: dict) -> None:
        try:
            paths, missing = addons.fetch_groups(client, game["fixture_id"], GROUPS, raw)
            row = pool.submit(build_one, game, paths, markets, folder).result()
            with keep:
                m = read_manifest(folder)
                row |= {"missing": ",".join(missing), "built_at": datetime.now(timezone.utc).isoformat()}
                store._atomic_parquet(pd.concat([m, pd.DataFrame([row])], ignore_index=True) if len(m) else pd.DataFrame([row]), folder / "manifest.parquet")
            log("in_play.game", fixture=game["fixture_id"], week=int(game["week"]), rows=row["rows"], missing=row["missing"])
        except (OddsPapiError, ValueError) as err:
            failed.append(game["fixture_id"])
            log("in_play.failed", fixture=game["fixture_id"], error=str(err)[:300])

    with ProcessPoolExecutor(4) as pool, ThreadPoolExecutor(GAMES_AT_ONCE) as threads:
        list(threads.map(one, todo))
    log("in_play.summary", games=len(todo), failed=len(failed))
    return 1 if failed else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--phase", choices=sorted(PHASES), required=True)
    f.add_argument("--limit", type=int)
    sub.add_parser("status")
    args = ap.parse_args()
    if args.command == "fetch":
        sys.exit(fetch(args.phase, args.limit))
    m = read_manifest()
    print(json.dumps({"games": len(m), "by_week": {int(k): int(v) for k, v in m["week"].value_counts().sort_index().items()}}))


if __name__ == "__main__":
    main()
