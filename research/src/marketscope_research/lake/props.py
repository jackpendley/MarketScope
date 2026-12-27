"""Player-prop price histories (MS-096, Addendum AE), stored beside the lake, never inside it:
the lake reads every file under its addons folder as main-market prices.

    ODDSPAPI_API_KEY=... python -m marketscope_research.lake.props [--limit N] [--confirmation | --snapshotted]

Layout: props/fixture=<id>.parquet next to the lake directory, one row per change of price or active
flag of a player's over or under, from 25 hours before kickoff (plus the state standing then) to kickoff.
A fixture's file is written only when every group of books answered, so a rerun resumes. History calls are
free. Raw responses are deleted once parsed.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from . import addons, store
from .oddspapi import Client, OddsPapiError
from .parse import parse_utc

STATS = {"playertotals-receptions": "receptions", "playertotals-receivingyards": "receiving_yards",
         "playertotals-rushyards": "rushing_yards", "playertotals-passyards": "passing_yards"}
GROUPS = [["pinnacle", "circasports", "bookmaker.eu"], ["draftkings", "fanduel", "betmgm"],
          ["caesars", "hardrockbet", "bet365"], ["fanatics", "thescore", "betrivers"]]
KEEP = pd.Timedelta(hours=25)
DISCOVERY_END = pd.Timestamp("2026-11-10T12:00Z")  # after week 9's Monday game
COLUMNS = ["book", "player_id", "stat", "line", "side", "at", "price", "active"]


def outcomes(catalog: list[dict]) -> dict[tuple[int, int], tuple[str, float, str]]:
    """(market id, outcome id) -> (stat, line, side) for full-game football player totals."""
    return {(m["marketId"], o["outcomeId"]): (STATS[m["marketType"]], float(m["handicap"]), o["outcomeName"].lower())
            for m in catalog
            if m.get("sportId") == 14 and m.get("period") == "result" and m.get("marketType") in STATS
            for o in m["outcomes"]}


def rows(response: dict, known: dict, kickoff: pd.Timestamp) -> list[tuple]:
    """Changes of price or active flag before kickoff, with the state standing KEEP before it."""
    out = []
    start = kickoff - KEEP
    for book, b in response.get("bookmakers", {}).items():
        for market, m in b.get("markets", {}).items():
            for outcome, o in m.get("outcomes", {}).items():
                info = known.get((int(market), int(outcome)))
                if info is None:
                    continue
                for player, entries in o.get("players", {}).items():
                    if player == "0":
                        continue
                    last, before, previous = None, None, None
                    for e in entries:
                        if e.get("price") is None or e.get("createdAt") is None:
                            continue
                        t = pd.Timestamp(parse_utc(e["createdAt"]))
                        if previous is not None and t < previous:
                            raise ValueError(f"entries out of time order for {book} {market} {outcome} {player}")
                        previous = t
                        if t >= kickoff:
                            break
                        state = (float(e["price"]), bool(e.get("active", True)))
                        if state == last:
                            continue
                        last = state
                        row = (book, player, *info, t, *state)
                        if t < start:
                            before = row
                            continue
                        if before is not None:
                            out.append(before)
                            before = None
                        out.append(row)
                    if before is not None:
                        out.append(before)
    return out


def parse_file(path: Path, kickoff: str) -> list[tuple]:
    known = outcomes(json.loads((store.lake_dir().parent / "markets.json").read_text()))
    found = rows(json.loads(path.read_bytes()), known, pd.Timestamp(kickoff))
    path.unlink()
    return found


def directory() -> Path:
    return store.lake_dir().parent / "props"


def build(client: Client, before: pd.Timestamp, limit: int | None = None, only: set[str] | None = None) -> int:
    d = directory()
    raw = d / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    m = store.read_manifest(store.lake_dir())
    m["kickoff"] = pd.to_datetime(m["kickoff"], utc=True)
    m = m[(m["kickoff"] < before) & (only is None or m["event_id"].isin(only or ()))].sort_values("kickoff")
    todo = [f for f in m.itertuples() if not (d / f"fixture={f.fixture_id}.parquet").exists()][:limit]
    print(json.dumps({"event": "props.fixtures", "todo": len(todo), "of": len(m)}), flush=True)
    failed = 0
    with ProcessPoolExecutor(4) as pool:
        pending = {}

        def finish(fid: str) -> None:
            parts, missing = pending.pop(fid)
            data = pd.DataFrame([r for p in parts for r in p.result()], columns=COLUMNS)
            tmp = d / f"{fid}.part"
            data.to_parquet(tmp, index=False)
            tmp.replace(d / f"fixture={fid}.parquet")
            print(json.dumps({"event": "props.fixture", "id": fid, "rows": len(data),
                              "books": sorted(data["book"].unique()), "no_history": missing}), flush=True)

        for f in todo:
            try:
                paths, missing = addons.fetch_groups(client, f.fixture_id, GROUPS, raw)
            except OddsPapiError as err:
                failed += 1
                print(json.dumps({"event": "props.failed", "id": f.fixture_id, "error": str(err)[:200]}), flush=True)
                continue
            pending[f.fixture_id] = ([pool.submit(parse_file, p, f.kickoff.isoformat()) for p in paths], missing)
            while len(pending) > 2:  # keeps few raw files on disk
                finish(next(iter(pending)))
        for fid in list(pending):
            finish(fid)
    return failed


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    # Addendum AE: later weeks are downloaded once, after the last game of the season.
    ap.add_argument("--confirmation", action="store_true")
    # Addendum AF's exception: final games with one of our own snapshots, for prop_check only.
    ap.add_argument("--snapshotted", action="store_true")
    a = ap.parse_args()
    if a.confirmation and a.snapshotted:
        ap.error("choose one of --confirmation and --snapshotted")
    only = None
    if a.snapshotted:
        from ..data import connect
        from ..prop_check import stored

        with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
            only = set(stored(conn)["event_id"])
    end = pd.Timestamp.now(tz="UTC") if a.confirmation or a.snapshotted else DISCOVERY_END
    raise SystemExit(1 if build(Client(os.environ["ODDSPAPI_API_KEY"]), end, a.limit, only) else 0)
