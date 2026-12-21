"""Archive of the exchanges' full line moves, taken before they were thinned in Postgres (ADR-106).

    STUDY_DATABASE_URL=... python -m marketscope_research.lake.archive_moves export [--out DIR]
    STUDY_DATABASE_URL=... python -m marketscope_research.lake.archive_moves verify --archive FILE

MS-051 (Addenda K and L) read every Novig, ProphetX and Kalshi change from `line_moves`. The table now keeps
one row per 15 minutes for them, so that study reads this file instead (`run_exchanges --exchange-moves`).
`verify` rebuilds each phase's input and compares its hash with the one in the committed run record.
Provider data: the file stays under the gitignored `fixtures/oddspapi/local/` and is never published.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .. import provenance
from .. import sharp_market as sm
from ..data import _frame, connect
from . import store

EXCHANGES = ("novig", "prophetx", "kalshi")
DEFAULT_DIR = store.REPO / "fixtures/oddspapi/local/archives"
REPORTS = store.REPO / "research/reports"


def export(conn, out: Path) -> Path:
    df = _frame(conn, """
        SELECT event_id::text, bookmaker_key, market_type::text AS market_type, changed_at, point::float8 AS point,
               price1, price2, limit1::float8 AS limit1, limit2::float8 AS limit2, source, ingested_at
        FROM line_moves WHERE bookmaker_key = ANY(%s)
        ORDER BY event_id, bookmaker_key, market_type, changed_at""", (list(EXCHANGES),))
    for c in ("changed_at", "ingested_at"):
        df[c] = pd.to_datetime(df[c], utc=True)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"line-moves-exchanges-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.parquet"
    df.to_parquet(path, compression="zstd", index=False)
    meta = {"file": path.name, "sha256": store.sha256_file(path), "rows": len(df),
            "rows_by_book": {k: int(v) for k, v in df.groupby("bookmaker_key").size().items()},
            "events": int(df["event_id"].nunique()), "last_change": df["changed_at"].max().isoformat()}
    path.with_suffix(".manifest.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return path


def verify(conn, archive: Path) -> bool:
    """Does the archive reproduce the exact input of both MS-051 phases?"""
    from .. import run_exchanges as rx

    ok = True
    for phase, start, end in (("discovery", pd.Timestamp("2026-09-01", tz="UTC"), sm.DISCOVERY_END),
                              ("confirmation", sm.DISCOVERY_END, sm.CONFIRMATION_END)):
        _, moves, _ = rx.load(conn, start, end, archive)
        got = provenance.frame_sha256(moves)
        record = REPORTS / f"exchanges-{phase}.run.json"
        if not record.exists():
            print(f"{phase}: {len(moves):,} rows, sha256 {got[:16]} (no committed run record to compare)")
            continue
        want = json.loads(record.read_text())["inputs"][0]
        same = got == want["sha256"]
        ok &= same
        print(f"{phase}: {len(moves):,} rows (recorded {want['rows']:,}), hash {'matches' if same else 'DIFFERS'}")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["export", "verify"])
    ap.add_argument("--out", type=Path, default=DEFAULT_DIR)
    ap.add_argument("--archive", type=Path)
    args = ap.parse_args()
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    if args.command == "verify" and not args.archive:
        raise SystemExit("verify needs --archive FILE")
    with connect(dsn) as conn:
        if args.command == "export":
            export(conn, args.out)
        elif not verify(conn, args.archive):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
