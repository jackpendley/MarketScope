"""Exchange prices and sizes for player stats, 2026 weeks 1-9 only (MS-174, Addendum BM, Amendment 1), kept beside the lake.

    ODDSPAPI_API_KEY=... python -m marketscope_research.lake.exchange_props [--limit N]

Layout: exchange_props/fixture=<id>.parquet next to the lake directory: what each side of each line showed at each look. History calls are free.
A fixture's file is written only when every exchange answered, so a rerun resumes. Raw responses are deleted once read. Week 10 on is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from . import addons, props, store
from .oddspapi import Client, OddsPapiError
from .parse import parse_utc

EXCHANGES = ("novig.us", "prophetx", "kalshi")
LOOKS = (24.0, 12.0, 6.0, 1.5, 0.25)
COLUMNS = ["book", "player_id", "stat", "line", "side", "h", "price", "size"]


def directory() -> Path:
    return store.lake_dir().parent / "exchange_props"


def at_looks(response: dict, known: dict, kickoff: pd.Timestamp) -> list[tuple]:
    """The price and size in effect at each look, where the offer was open."""
    when, out = [(h, kickoff - pd.Timedelta(hours=h)) for h in LOOKS], []
    for book, b in response.get("bookmakers", {}).items():
        for market, m in b.get("markets", {}).items():
            for outcome, o in m.get("outcomes", {}).items():
                info = known.get((int(market), int(outcome)))
                if info is None:
                    continue
                for player, entries in o.get("players", {}).items():
                    if player == "0":
                        continue
                    states = [(pd.Timestamp(parse_utc(e["createdAt"])), e) for e in entries if e.get("price") is not None and e.get("createdAt") is not None]
                    for h, t in when:
                        now = next((e for at, e in reversed(states) if at <= t), None)
                        if now is not None and now.get("active", True) and float(now["price"]) > 1:
                            out.append((book, player, *info, h, float(now["price"]), None if now.get("limit") is None else float(now["limit"])))
    return out


def read(path: Path, kickoff: str) -> list[tuple]:
    known = props.outcomes(json.loads((store.lake_dir().parent / "markets.json").read_text()))
    found = at_looks(json.loads(path.read_bytes()), known, pd.Timestamp(kickoff))
    path.unlink()
    return found


def todo(limit: int | None = None) -> pd.DataFrame:
    m = store.read_manifest(store.lake_dir())
    m["kickoff"] = pd.to_datetime(m["kickoff"], utc=True)
    m = m[m["kickoff"] < props.DISCOVERY_END].sort_values("kickoff")
    return m[[not (directory() / f"fixture={f}.parquet").exists() for f in m["fixture_id"]]][:limit]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    raw = directory() / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    client, left, failed = Client(os.environ["ODDSPAPI_API_KEY"]), todo(args.limit), 0
    with ProcessPoolExecutor(3) as pool:
        for i, f in enumerate(left.itertuples()):
            start = time.monotonic()
            try:
                paths, missing = addons.fetch_groups(client, f.fixture_id, [[e] for e in EXCHANGES], raw)
            except OddsPapiError as err:
                failed += 1
                print(json.dumps({"event": "exchange_props.failed", "id": f.fixture_id, "error": str(err)[:200]}), flush=True)
                continue
            got = [r for x in [pool.submit(read, p, f.kickoff.isoformat()) for p in paths] for r in x.result()]
            tmp = directory() / f"{f.fixture_id}.part"
            pd.DataFrame(got, columns=COLUMNS).to_parquet(tmp, index=False)
            tmp.replace(directory() / f"fixture={f.fixture_id}.parquet")
            print(json.dumps({"event": "exchange_props.fixture", "n": i + 1, "of": len(left), "rows": len(got), "missing": missing, "seconds": round(time.monotonic() - start)}), flush=True)
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
