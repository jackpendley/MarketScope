"""Game-day timing (ratings-v1.2's timing addendum, design_v1_2_timing.py; ADR-084): which games need a
post-inactives estimate now, and which are ready for it.

Inactives are announced 90 minutes before kickoff. ESPN's injuries feed marks them (fantasy status
INACTIVE) within minutes, and `kickoff.yml` polls it every 10 minutes while a game is inside
POLL_MINUTES of kickoff. A game is ready once ESPN shows inactives for both teams dated at or after
kickoff - INACTIVES_FROM_MINUTES, or at kickoff - LATEST_MINUTES regardless. Every live version is then
estimated in one run (`ingest predictions --games ...`), so the versions stay paired in time.

Light on purpose: only psycopg and the standard library, so the workflow's check step needs no other
dependencies.

    DATABASE_URL=... python -m marketscope_football.kickoff due      # games to poll for (ids)
    DATABASE_URL=... python -m marketscope_football.kickoff ready    # games ready to estimate (ids)
    DATABASE_URL=... python -m marketscope_football.kickoff next     # minutes to the next kickoff (the watcher)
    DATABASE_URL=... python -m marketscope_football.kickoff odds     # the odds collection to start now (a job key)

GitHub drops most high-frequency scheduled runs (2026-12-21: 3 of about 110 ten-minute triggers fired in 19
hours), so kickoff.yml is a game-day watcher: one run loops every 10 minutes while a kickoff is within
WATCH_MINUTES, and hands over to a fresh run (workflow_dispatch, which the workflow's own token may trigger)
before the job's time limit. Any trigger that does fire starts it.
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone

from .db import connect
from .ratings.design_v1_2_timing import INACTIVE_STATUS, INACTIVES_FROM_MINUTES, LATEST_MINUTES

POLL_MINUTES = 120
SAME_WINDOW_MINUTES = 25  # kickoffs this close together (4:05 and 4:25) share their collections
EARLY_MINUTES = (95, 30)  # a collection for game-day placement, only if the last one is older than EARLY_AGE_HOURS
LAST_MINUTES = (25, 5)  # the last collection before kickoff
EARLY_AGE_HOURS = 4
WATCH_MINUTES = 12 * 60  # the watcher keeps running while a kickoff is this close
SHOWN_VERSION = "ratings-v1.1"  # a game is done once the shown version has a post-inactives estimate


def due(conn, now: datetime) -> list[tuple[str, datetime, str, str]]:
    """Games kicking off within POLL_MINUTES that have no post-inactives estimate yet: (game_id, kickoff,
    home, away). Only an estimate written as post_inactives (`ingest predictions --games`) closes a window:
    a scheduled or post-game run that happens to land after kickoff - INACTIVES_FROM_MINUTES, possibly
    before the inactive lists are out, does not (found 2026-12-21)."""
    return conn.execute(
        """SELECT g.game_id, g.kickoff_utc, g.home_team, g.away_team
           FROM nfl_games g
           WHERE g.home_score IS NULL AND g.kickoff_utc > %(now)s
             AND g.kickoff_utc <= %(now)s + make_interval(mins => %(poll)s)
             AND NOT EXISTS (SELECT 1 FROM model_predictions p
                             WHERE p.game_id = g.game_id AND p.model_version = %(v)s
                               AND p.estimate_kind = 'post_inactives'
                               AND p.predicted_at >= g.kickoff_utc - make_interval(mins => %(from)s))
           ORDER BY g.kickoff_utc, g.game_id""",
        {"now": now, "poll": POLL_MINUTES, "v": SHOWN_VERSION, "from": INACTIVES_FROM_MINUTES}).fetchall()


def ready(conn, games: list[tuple[str, datetime, str, str]], now: datetime) -> list[str]:
    """Of `games`, those whose inactives are out for both teams (ESPN, latest poll) or that have reached
    kickoff - LATEST_MINUTES."""
    out = []
    for gid, kickoff, home, away in games:
        opens = kickoff - timedelta(minutes=INACTIVES_FROM_MINUTES)
        if now < opens:
            continue
        if now >= kickoff - timedelta(minutes=LATEST_MINUTES):
            out.append(gid)
            continue
        teams = {t for (t,) in conn.execute(
            """WITH poll AS (SELECT max(polled_at) AS at FROM nfl_news_polls WHERE source = 'espn')
               SELECT DISTINCT n.team FROM nfl_news_status n, poll
               WHERE n.source = 'espn' AND n.last_seen_at = poll.at AND n.fantasy_status = %s
                 AND n.source_updated_at >= %s AND n.team IN (%s, %s)""",
            (INACTIVE_STATUS, opens, home, away)).fetchall()}
        if teams == {home, away}:
            out.append(gid)
    return out


def next_kickoff_minutes(conn, now: datetime) -> int | None:
    """Whole minutes until the next kickoff of a game without a final score (None if none is scheduled)."""
    row = conn.execute("SELECT min(kickoff_utc) FROM nfl_games WHERE home_score IS NULL AND kickoff_utc > %s",
                       (now,)).fetchone()
    return None if row is None or row[0] is None else int((row[0] - now).total_seconds() // 60)


def odds_due(conn, now: datetime) -> str | None:
    """The job key of the odds collection to start now, if any (MS-136). GitHub drops about 40% of the scheduled
    collections, so many games had no price within hours of kickoff. A key that ran, is running or was refused by
    the credit budget isn't returned again; a failed one is."""
    kicks = [k for (k,) in conn.execute(
        """SELECT DISTINCT kickoff_utc FROM nfl_games WHERE kickoff_utc > %s AND kickoff_utc <= %s ORDER BY 1""",
        (now - timedelta(minutes=SAME_WINDOW_MINUTES), now + timedelta(minutes=EARLY_MINUTES[0]))).fetchall()]
    windows: list[datetime] = []
    for k in kicks:
        if not windows or k - windows[-1] > timedelta(minutes=SAME_WINDOW_MINUTES):
            windows.append(k)
    for k in windows:
        left = (k - now).total_seconds() / 60
        if LAST_MINUTES[1] < left <= LAST_MINUTES[0]:
            kind = "last"
        elif EARLY_MINUTES[1] < left <= EARLY_MINUTES[0]:
            recent = conn.execute(
                """SELECT 1 FROM ingestion_runs WHERE request_type = 'live' AND provider = 'the-odds-api' AND status = 'completed'
                     AND started_at > %s LIMIT 1""", (now - timedelta(hours=EARLY_AGE_HOURS),)).fetchone()
            if recent:
                continue
            kind = "early"
        else:
            continue
        key = f"live:kickoff:{k.astimezone(timezone.utc):%Y-%m-%dT%H:%MZ}:{kind}"
        if not conn.execute("SELECT 1 FROM ingestion_runs WHERE job_key = %s AND status <> 'failed'", (key,)).fetchone():
            return key
    return None


def _emit(name: str, ids: list[str]) -> None:
    value = ",".join(ids)
    print(f"{name}: {value or '(none)'}")
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a") as f:
            f.write(f"{name}={value}\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["due", "ready", "next", "odds"])
    args = ap.parse_args()
    now = datetime.now(timezone.utc)
    with connect() as conn:
        if args.command == "next":
            m = next_kickoff_minutes(conn, now)
            _emit("next", [] if m is None else [str(m)])
            return
        if args.command == "odds":
            key = odds_due(conn, now)
            _emit("odds", [key] if key else [])
            return
        games = due(conn, now)
        if args.command == "due":
            _emit("due", [g[0] for g in games])
        else:
            _emit("ready", ready(conn, games, now))


if __name__ == "__main__":
    main()
