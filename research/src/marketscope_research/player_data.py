"""Loads the frames MS-105 needs: nflverse files (downloaded once, gitignored) and the database, read-only."""

from __future__ import annotations

import urllib.request
from pathlib import Path

import pandas as pd

from .data import _frame
from .lake import store
from .player_features import COUNTS

BASE = "https://github.com/nflverse/nflverse-data/releases/download"
FILES = {"stats": "stats_player/stats_player_week_{y}.parquet", "snaps": "snap_counts/snap_counts_{y}.parquet",
         "injuries": "injuries/injuries_{y}.parquet"}
SEASONS = range(2016, 2026)
STAT_COLS = ["season", "week", "game_id", "player_id", "player_display_name", "position", "team", "opponent_team", *COUNTS]


def directory() -> Path:
    return store.lake_dir().parents[2] / "nflverse" / "local"


def path(kind: str, season: int) -> Path:
    out = directory() / FILES[kind].split("/")[1].format(y=season)
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(f"{BASE}/{FILES[kind].format(y=season)}", out)
    return out


def files() -> list[Path]:
    return [path(k, y) for y in SEASONS for k in FILES] + [path("stats", 2026)]


PBP_COLS = ["game_id", "qtr", "total_home_score", "total_away_score", "complete_pass", "receiver_player_id", "receiving_yards", "touchdown", "td_player_id"]


def plays(seasons) -> pd.DataFrame:
    """Play-by-play with the columns MS-127 settles bets from. The football app's own cache leaves these out."""
    out = []
    for y in seasons:
        f = directory() / f"play_by_play_{y}.parquet"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(f"{BASE}/pbp/play_by_play_{y}.parquet", f)
        out.append(pd.read_parquet(f, columns=PBP_COLS))
    return pd.concat(out, ignore_index=True)


def read(kind: str, seasons) -> pd.DataFrame:
    cols = STAT_COLS if kind == "stats" else None
    return pd.concat([pd.read_parquet(path(kind, y), columns=cols) for y in seasons], ignore_index=True)


def games(conn) -> pd.DataFrame:
    """Schedule with nflverse's closing spread and total. 2026 gets Pinnacle's 24-hour line from `market_24h`."""
    return _frame(conn, """SELECT game_id, event_id::text, season, week, game_type, kickoff_utc AS kickoff, home_team,
                                  neutral_site, roof, home_score IS NOT NULL AS final,
                                  nflverse_close_home_spread::float AS spread, nflverse_close_total::float AS total
                           FROM nfl_games WHERE season >= 2016""")


def market_24h(conn) -> pd.DataFrame:
    """Pinnacle's main spread and total 24 hours before each 2026 kickoff."""
    d = _frame(conn, """SELECT DISTINCT ON (g.game_id, l.market_type) g.game_id, l.market_type, l.point::float AS point
                        FROM nfl_games g JOIN line_moves l USING (event_id)
                        WHERE g.season = 2026 AND l.bookmaker_key = 'pinnacle' AND l.market_type IN ('spreads', 'totals')
                          AND l.changed_at <= g.kickoff_utc - interval '24 hours'
                        ORDER BY g.game_id, l.market_type, l.changed_at DESC""")
    return (d.pivot(index="game_id", columns="market_type", values="point")
            .rename(columns={"spreads": "spread", "totals": "total"}).reset_index())


def snaps_2026(conn) -> pd.DataFrame:
    return _frame(conn, """SELECT s.game_id, g.season, g.week, s.player, s.team, s.offense_snaps,
                                  CASE WHEN s.team = g.home_team THEN g.away_team ELSE g.home_team END AS opponent
                           FROM nfl_player_game_snaps s JOIN nfl_games g USING (game_id) WHERE g.season = 2026""")


def injuries_2026(conn) -> pd.DataFrame:
    """Each player's last report known 24 hours before kickoff. Weeks played before this project began have only
    the final report (first_seen_at is null)."""
    return _frame(conn, """SELECT DISTINCT ON (r.season, r.week, r.team, r.gsis_id) r.season, r.week, r.team,
                                  r.gsis_id AS player_id, r.report_status
                           FROM nfl_injury_reports r JOIN nfl_games g USING (game_id)
                           WHERE r.season = 2026
                             AND (r.first_seen_at IS NULL OR r.first_seen_at <= g.kickoff_utc - interval '24 hours')
                           ORDER BY r.season, r.week, r.team, r.gsis_id, r.first_seen_at DESC NULLS LAST""")
