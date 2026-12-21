"""Ratings refreshed as soon as games end (ADR-084): `postgame.yml` checks every 15 minutes on game days
whether nflverse has published new play-by-play since we last processed it. nflverse rebuilds
`play_by_play_<season>` within about 15-35 minutes of each game window ending; when its timestamp moves,
the workflow runs schedules, team-stats, ratings, projections and predictions (`complete_slots` lets a
partial week count), then marks that timestamp processed.

Light on purpose: psycopg and the standard library only.

    DATABASE_URL=... python -m marketscope_football.postgame due    # prints the release key, if new
    DATABASE_URL=... python -m marketscope_football.postgame done --key K
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import datetime, timezone

from .db import claim_run, connect, finish_run

RELEASE = "https://api.github.com/repos/nflverse/nflverse-data/releases/tags/pbp"


def season_of(now: datetime) -> int:
    return now.year if now.month >= 3 else now.year - 1


def pbp_updated_at(season: int) -> str | None:
    """nflverse's last rebuild of this season's play-by-play (the release asset's updated_at)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "MarketScope"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(RELEASE, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (fixed https URL)
        assets = json.load(r).get("assets", [])
    name = f"play_by_play_{season}.parquet"
    return next((a["updated_at"] for a in assets if a.get("name") == name), None)


def key_for(season: int, updated_at: str) -> str:
    return f"postgame:{season}:{updated_at}"


def processed(conn, key: str) -> bool:
    row = conn.execute("SELECT status FROM nfl_ingest_runs WHERE job_key = %s", (key,)).fetchone()
    return row is not None and row[0] == "completed"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["due", "done"])
    ap.add_argument("--key")
    args = ap.parse_args()
    with connect() as conn:
        if args.command == "done":
            claim = claim_run(conn, args.key, "postgame")
            if claim.run_id:
                finish_run(conn, claim.run_id, 0, "nflverse pbp release")
            conn.commit()
            print(f"marked {args.key}")
            return
        season = season_of(datetime.now(timezone.utc))
        updated = pbp_updated_at(season)
        key = key_for(season, updated) if updated else ""
        new = bool(updated) and not processed(conn, key)
        print(f"pbp {season} updated {updated}; {'new: refresh' if new else 'already processed'}")
        if path := os.environ.get("GITHUB_OUTPUT"):
            with open(path, "a") as f:
                f.write(f"key={key if new else ''}\n")


if __name__ == "__main__":
    main()
