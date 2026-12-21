"""Player-level advanced data for MS-066 (design_ms066.py), cached per season like every nflverse input.
Each loader's licence class is registered in data_licenses.py; nothing here writes to the database.

Players are keyed by gsis id (PFR ids are mapped through nflverse's players table; unmapped PFR players are
kept as "pfr:<id>", as the snap counts are). Teams use the franchise codes of nfl_games.
"""

from __future__ import annotations

import nflreadpy as nfl
import pandas as pd
import polars as pl

from ..availability import POSITION_GROUPS
from ..schedules import FRANCHISE
from .availability_adj import GROUPS
from .observations import CACHE_DIR, per_season


def _fr(t):
    return FRANCHISE.get(t, t)


def _pfr_ids() -> pd.DataFrame:
    path = CACHE_DIR / "players_pfr.parquet"
    if not path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        nfl.load_players().select("gsis_id", pl.col("pfr_id").alias("pfr_player_id")).drop_nulls() \
            .unique("pfr_player_id").write_parquet(path)
    return pd.read_parquet(path)


def _with_gsis(df: pd.DataFrame) -> pd.Series:
    ids = _pfr_ids().set_index("pfr_player_id")["gsis_id"]
    return df["pfr_player_id"].map(ids).fillna("pfr:" + df["pfr_player_id"].astype(str))


def snap_counts(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """game_id, team, player, group (availability groups, plus qb/st), offense_snaps, defense_snaps."""
    def fetch(s):
        d = nfl.load_snap_counts([s]).to_pandas()
        g = d["position"].map(POSITION_GROUPS)
        return pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr), "player": _with_gsis(d),
                             "group": g.map(GROUPS).fillna(g.str.lower()), "offense_snaps": d["offense_snaps"].astype(float),
                             "defense_snaps": d["defense_snaps"].astype(float)}).drop_duplicates(["game_id", "player"])
    return per_season("snap_counts", seasons, fetch, refresh)


def pfr_defense(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """PFR defensive advanced stats per player-game (2018+): pressures, tackles, missed tackles, targets,
    yards allowed, interceptions."""
    def fetch(s):
        d = nfl.load_pfr_advstats([s], stat_type="def", summary_level="week").to_pandas()
        out = pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr), "player": _with_gsis(d)})
        for src, dst in (("def_pressures", "pressures"), ("def_tackles_combined", "tackles"),
                         ("def_missed_tackles", "missed"), ("def_targets", "targets"),
                         ("def_yards_allowed", "yards_allowed"), ("def_ints", "ints")):
            out[dst] = pd.to_numeric(d[src], errors="coerce").fillna(0.0)
        return out
    return per_season("pfr_def", [s for s in seasons if s >= 2018], fetch, refresh)


def pfr_passing(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """PFR passing pressure per passer-game (2018+): times pressured and sacked."""
    def fetch(s):
        d = nfl.load_pfr_advstats([s], stat_type="pass", summary_level="week").to_pandas()
        return pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr), "player": _with_gsis(d),
                             "pressured": pd.to_numeric(d["times_pressured"], errors="coerce").fillna(0.0),
                             "sacked": pd.to_numeric(d["times_sacked"], errors="coerce").fillna(0.0)})
    return per_season("pfr_pass", [s for s in seasons if s >= 2018], fetch, refresh)


def pfr_rushing(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """PFR rushing per player-game (2018+): carries and yards before contact."""
    def fetch(s):
        d = nfl.load_pfr_advstats([s], stat_type="rush", summary_level="week").to_pandas()
        return pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr), "player": _with_gsis(d),
                             "carries": pd.to_numeric(d["carries"], errors="coerce").fillna(0.0),
                             "ybc": pd.to_numeric(d["rushing_yards_before_contact"], errors="coerce").fillna(0.0)})
    return per_season("pfr_rush", [s for s in seasons if s >= 2018], fetch, refresh)


def player_stats(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """nflverse player stats per player-game: targets, receiving air yards and EPA, carries, attempts,
    passing CPOE, position."""
    def fetch(s):
        d = nfl.load_player_stats([s]).select(
            "game_id", "team", "player_id", "position", "targets", "receiving_air_yards", "receiving_epa", "carries",
            "attempts", "passing_cpoe").to_pandas()
        d["team"] = d["team"].map(_fr)
        return d.rename(columns={"player_id": "player"}).dropna(subset=["player"])
    return per_season("player_stats_adv", seasons, fetch, refresh)


def ff_opportunity(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Expected fantasy points per player-game (ffverse ff_opportunity): receiving plus rushing."""
    def fetch(s):
        d = nfl.load_ff_opportunity([s]).to_pandas()
        fp = d["rec_fantasy_points_exp"].fillna(0.0) + d["rush_fantasy_points_exp"].fillna(0.0)
        return pd.DataFrame({"game_id": d["game_id"], "team": d["posteam"].map(_fr), "player": d["player_id"],
                             "xfp": fp.astype(float)}).dropna(subset=["player"])
    return per_season("ff_opportunity", seasons, fetch, refresh)


def ngs_rushing(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Next Gen Stats rush yards over expected per weekly qualifying rusher: season, week, team, player,
    attempts, ryoe (total)."""
    def fetch(s):
        d = nfl.load_nextgen_stats([s], stat_type="rushing").to_pandas()
        d = d[d["week"] > 0]
        return pd.DataFrame({"season": d["season"].astype(int), "week": d["week"].astype(int),
                             "team": d["team_abbr"].map(_fr), "player": d["player_gsis_id"],
                             "attempts": d["rush_attempts"].astype(float),
                             "ryoe": pd.to_numeric(d["rush_yards_over_expected"], errors="coerce").fillna(0.0)})
    return per_season("ngs_rush", [s for s in seasons if s >= 2016], fetch, refresh)


def contracts(refresh: bool = False) -> pd.DataFrame:
    """OverTheCap contracts via nflverse: gsis_id, position, year_signed, years, apy_cap_pct, draft_year."""
    path = CACHE_DIR / "contracts.parquet"
    if refresh or not path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        nfl.load_contracts().select("gsis_id", "position", "year_signed", "years", "apy_cap_pct", "draft_year") \
            .drop_nulls(["gsis_id", "year_signed", "apy_cap_pct"]).write_parquet(path)
    return pd.read_parquet(path)


def kicks(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Field-goal attempts with the kicker (full play-by-play; the cached pbp keeps no kicker id)."""
    def fetch(s):
        d = nfl.load_pbp([s]).filter(pl.col("field_goal_attempt") == 1).select(
            "game_id", "posteam", "kicker_player_id", "kick_distance", "field_goal_result").to_pandas()
        return pd.DataFrame({"game_id": d["game_id"], "team": d["posteam"].map(_fr), "player": d["kicker_player_id"],
                             "distance": d["kick_distance"].astype(float),
                             "made": (d["field_goal_result"] == "made").astype(float)}).dropna(subset=["player"])
    return per_season("kicks", seasons, fetch, refresh)
