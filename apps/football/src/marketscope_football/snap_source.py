"""Snap counts per player and game, ready for nflverse's change of source (MS-178, ADR-186).

nflverse's snap counts come from Pro Football Reference (PFR). In the offseason it switches to counts it builds
from the NFL's official game books, already published beside the current ones as `snap_counts_new_<season>`. For
2025-26 they agree on 99.9% of player-games (ADR-186). Their rows differ in three ways that matter
here: they carry the player's NFL id (`gsis_id`), they can lack a PFR id, and names follow the NFL's spelling.

`normalize` turns a file from either source into the same table and stops on one it doesn't recognize, so a change we
didn't plan for fails the job instead of quietly dropping players. `behind` finds a source that stopped updating.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import nflreadpy as nfl
import polars as pl

from .availability import POSITION_GROUPS
from .schedules import FRANCHISE

PFR, GAME_BOOKS = "PFR", "NFL game books"
SIDES = ("offense", "defense", "st")
COUNTS = [f"{s}_snaps" for s in SIDES]
SHARES = [f"{s}_pct" for s in SIDES]
NEEDED = ["game_id", "season", "week", "game_type", "player", "pfr_player_id", "position", "team", *COUNTS, *SHARES]
TEAMS = {"ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN", "DET", "GB", "HOU", "IND", "JAX", "KC", "LA",
         "LAC", "LV", "MIA", "MIN", "NE", "NO", "NYG", "NYJ", "PHI", "PIT", "SEA", "SF", "TB", "TEN", "WAS", *FRANCHISE}
MAX_ODD = 0.05  # share of odd rows a file may have. The worst so far: 2.5% of PFR's 2020 positions ("RB/W")
MAX_BEHIND = timedelta(days=7)  # nflverse adds a game within a day or two


class SnapSourceError(RuntimeError):
    """nflverse's snap counts aren't in a form we know, or stopped updating."""


def player_ids(players: pl.DataFrame) -> pl.DataFrame:
    """PFR id -> NFL id, from nflverse's players table."""
    return players.select("gsis_id", pl.col("pfr_id").alias("pfr_player_id")).drop_nulls().unique("pfr_player_id")


def normalize(snaps: pl.DataFrame, ids: pl.DataFrame) -> pl.DataFrame:
    """The file's rows with `source`, and `gsis_id` filled: the file's own id first, then the PFR id's match in `ids`.
    A player without a PFR id gets "gsis:<NFL id>" there, because (game_id, pfr_player_id) is the key everywhere."""
    if missing := [c for c in NEEDED if c not in snaps.columns]:
        raise SnapSourceError(f"nflverse's snap counts have no column {', '.join(missing)}: the source changed (ADR-186)")
    out = snaps.join(ids.rename({"gsis_id": "mapped"}), on="pfr_player_id", how="left", maintain_order="left")
    game_books = "gsis_id" in snaps.columns  # only they carry the player's NFL id
    own = [pl.col("gsis_id")] if game_books else []
    out = out.with_columns(pl.coalesce(*own, pl.col("mapped")).alias("gsis_id"),
                           pl.lit(GAME_BOOKS if game_books else PFR).alias("source")).drop("mapped")
    out = out.with_columns(pl.coalesce(pl.col("pfr_player_id"), pl.lit("gsis:") + pl.col("gsis_id")).alias("pfr_player_id"))
    if n := out["pfr_player_id"].null_count():
        raise SnapSourceError(f"{n} snap-count rows have neither a PFR id nor an NFL id (ADR-186)")
    if odd := sorted(set(out["team"].unique().to_list()) - TEAMS, key=str):
        raise SnapSourceError(f"unknown teams in nflverse's snap counts: {odd} (ADR-186)")
    for what, bad in (("a position we don't know", ~pl.col("position").is_in(list(POSITION_GROUPS)).fill_null(False)),
                      ("no NFL id", pl.col("gsis_id").is_null()),
                      ("a snap share above 1", pl.max_horizontal(SHARES) > 1.0)):  # a percentage, not a fraction
        rows = out.filter(bad)
        if rows.height > MAX_ODD * out.height:
            raise SnapSourceError(f"{rows.height} of {out.height} snap-count rows have {what}, "
                                  f"such as {rows.select('player', 'position').head(3).rows()} (ADR-186)")
    return out


def load(season: int, ids: pl.DataFrame) -> pl.DataFrame:
    """One season, downloaded from nflverse and normalized."""
    return normalize(nfl.load_snap_counts([season]), ids)


def behind(last_game: datetime | None, last_counted: datetime | None) -> timedelta | None:
    """How far the newest game with snap counts trails the newest final game, or None while that is normal.
    A single missing game doesn't count: only a source that stopped does."""
    if last_game is None:
        return None
    gap = last_game - last_counted if last_counted else MAX_BEHIND * 2
    return gap if gap > MAX_BEHIND else None
