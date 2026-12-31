"""Player-level advanced data for MS-066 (design_ms066.py), cached per season like every nflverse input.
Each loader's license class is registered in data_licenses.py; nothing here writes to the database.

Players are keyed by gsis id (PFR ids are mapped through nflverse's players table; unmapped PFR players are
kept as "pfr:<id>", as the snap counts are). Teams use the franchise codes of nfl_games.
"""

from __future__ import annotations

from pathlib import Path

import nflreadpy as nfl
import numpy as np
import pandas as pd
import polars as pl

from .. import snap_source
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
        d = snap_source.load(s, pl.from_pandas(_pfr_ids())).to_pandas()
        g = d["position"].map(POSITION_GROUPS)
        return pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr),
                             "player": d["gsis_id"].fillna("pfr:" + d["pfr_player_id"].astype(str)),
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


def participation(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """On-field players per play (nflverse participation, 2016-25): game_id, play_id, offense_players,
    defense_players (gsis ids separated by ';'). 2016-22 NGS-sourced; 2023+ FTN-sourced, CC-BY-SA (ADR-088)."""
    def fetch(s):
        d = nfl.load_participation([s]).select(pl.col("nflverse_game_id").alias("game_id"), "play_id",
                                               "offense_players", "defense_players").to_pandas()
        return d[(d["offense_players"].fillna("") != "") & (d["defense_players"].fillna("") != "")]
    return per_season("participation", [s for s in seasons if 2016 <= s <= 2025], fetch, refresh)


def play_values(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per play: wpa and the receiver and rusher ids (the cached play-by-play keeps neither)."""
    def fetch(s):
        return nfl.load_pbp([s]).select("game_id", "play_id", "wpa", "receiver_player_id",
                                        "rusher_player_id").to_pandas()
    return per_season("play_values", seasons, fetch, refresh)


def player_stats_full(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """nflverse player stats per player-game, the columns MS-067's box-score model uses."""
    cols = ["game_id", "team", "player_id", "position", "attempts", "sacks_suffered", "passing_epa", "passing_cpoe",
            "carries", "rushing_epa", "targets", "receiving_air_yards", "receiving_epa", "def_tackles_for_loss",
            "def_sacks", "def_qb_hits", "def_interceptions", "def_pass_defended", "def_tackles_solo",
            "def_tackle_assists"]

    def fetch(s):
        d = nfl.load_player_stats([s]).select(cols).to_pandas()
        d["team"] = d["team"].map(_fr)
        return d.rename(columns={"player_id": "player"}).dropna(subset=["player"])
    return per_season("player_stats_full", seasons, fetch, refresh)


def ftn_charting(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """FTN charting per play (2022+; CC-BY-SA, ADR-088): drops, created receptions, QB-fault sacks."""
    def fetch(s):
        d = nfl.load_ftn_charting([s]).select(pl.col("nflverse_game_id").alias("game_id"),
                                              pl.col("nflverse_play_id").alias("play_id"), "is_drop",
                                              "is_created_reception", "is_qb_fault_sack").to_pandas()
        return d
    return per_season("ftn_charting", [s for s in seasons if s >= 2022], fetch, refresh)


# ---------- MS-106 (design_ms106.py) ----------

def participation_detail(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per play (nflverse participation, 2016-25): was_pressure (1/0, NaN when not recorded) and time_to_throw.
    2016-22 NGS-sourced; 2023+ FTN-sourced, CC-BY-SA (ADR-088)."""
    def fetch(s):
        d = nfl.load_participation([s]).select(pl.col("nflverse_game_id").alias("game_id"), "play_id",
                                               "was_pressure", "time_to_throw").to_pandas()
        d["was_pressure"] = d["was_pressure"].astype(float)
        d["time_to_throw"] = pd.to_numeric(d["time_to_throw"], errors="coerce")
        return d
    return per_season("participation_detail", [s for s in seasons if 2016 <= s <= 2025], fetch, refresh)


def penalty_players(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per accepted penalty: game_id, play_id, player (penalty_player_id), penalty_team, penalty_type (full nflverse
    play-by-play; the cached play-by-play keeps no penalty player)."""
    def fetch(s):
        d = nfl.load_pbp([s]).filter((pl.col("penalty") == 1) & pl.col("penalty_player_id").is_not_null()).select(
            "game_id", "play_id", pl.col("penalty_player_id").alias("player"), "penalty_team",
            "penalty_type").to_pandas()
        d["penalty_team"] = d["penalty_team"].map(_fr)
        return d
    return per_season("penalty_players", seasons, fetch, refresh)


def _pfr_week(s: int, stat_type: str, cols: dict) -> pd.DataFrame:
    d = nfl.load_pfr_advstats([s], stat_type=stat_type, summary_level="week").to_pandas()
    out = pd.DataFrame({"game_id": d["game_id"], "team": d["team"].map(_fr), "player": _with_gsis(d)})
    for src, dst in cols.items():
        out[dst] = pd.to_numeric(d[src], errors="coerce") if src in d else np.nan
    return out


def pfr_full(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """PFR advanced stats per player-game (2018+), every type merged: passing (bad throws, pressures), rushing
    (yards after contact, broken tackles), receiving (drops, broken tackles) and defense (coverage, pass rush,
    tackling). Rates that PFR gives per target are multiplied back to totals (rating_x_tgt)."""
    def fetch(s):
        frames = [
            _pfr_week(s, "pass", {"passing_bad_throws": "bad_throws", "times_pressured": "pressured",
                                  "times_sacked": "sacked_pfr"}),
            _pfr_week(s, "rush", {"carries": "pfr_carries", "rushing_yards_before_contact": "ybc",
                                  "rushing_yards_after_contact": "rush_yac", "rushing_broken_tackles": "rush_bt"}),
            _pfr_week(s, "rec", {"receiving_broken_tackles": "rec_broken_tackles", "receiving_drop": "drops_pfr"}),
            _pfr_week(s, "def", {"def_targets": "def_targets", "def_yards_allowed": "yards_allowed",
                                 "def_air_yards_completed": "air_completed", "def_yards_after_catch": "yac_allowed",
                                 "def_passer_rating_allowed": "rating_allowed", "def_times_blitzed": "blitzes",
                                 "def_times_hurried": "hurries", "def_pressures": "pressures",
                                 "def_tackles_combined": "tackles_pfr", "def_missed_tackles": "missed"}),
        ]
        out = frames[0]
        for f in frames[1:]:
            out = out.merge(f, on=["game_id", "team", "player"], how="outer")
        out["rating_x_tgt"] = out["rating_allowed"] * out["def_targets"]
        return out.drop(columns=["rating_allowed"]).groupby(["game_id", "team", "player"], as_index=False).sum()
    return per_season("pfr_full", [s for s in seasons if s >= 2018], fetch, refresh)


def ngs_pass_rec(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Next Gen Stats per weekly qualifying passer or receiver: season, week, team, player, and totals:
    ngs_pass_att, ttt_x_att (time to throw x attempts), aggr_x_att (aggressiveness % x attempts); ngs_tgt,
    sep_x_tgt (separation x targets), ngs_rec, yacoe_x_rec (YAC above expectation x receptions)."""
    def fetch(s):
        p = nfl.load_nextgen_stats([s], stat_type="passing").to_pandas()
        p = p[p["week"] > 0]
        att = p["attempts"].astype(float)
        pa = pd.DataFrame({"season": p["season"].astype(int), "week": p["week"].astype(int),
                           "team": p["team_abbr"].map(_fr), "player": p["player_gsis_id"], "ngs_pass_att": att,
                           "ttt_x_att": pd.to_numeric(p["avg_time_to_throw"], errors="coerce") * att,
                           "aggr_x_att": pd.to_numeric(p["aggressiveness"], errors="coerce") * att})
        r = nfl.load_nextgen_stats([s], stat_type="receiving").to_pandas()
        r = r[r["week"] > 0]
        tgt, rec = r["targets"].astype(float), r["receptions"].astype(float)
        re = pd.DataFrame({"season": r["season"].astype(int), "week": r["week"].astype(int),
                           "team": r["team_abbr"].map(_fr), "player": r["player_gsis_id"], "ngs_tgt": tgt,
                           "sep_x_tgt": pd.to_numeric(r["avg_separation"], errors="coerce") * tgt, "ngs_rec": rec,
                           "yacoe_x_rec": pd.to_numeric(r["avg_yac_above_expectation"], errors="coerce") * rec})
        out = pa.merge(re, on=["season", "week", "team", "player"], how="outer")
        return out.groupby(["season", "week", "team", "player"], as_index=False).sum()
    return per_season("ngs_pass_rec", [s for s in seasons if s >= 2016], fetch, refresh)


def ngs_extra(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """MS-161: the public Next Gen Stats fields MS-106 did not read, per weekly qualifying player, as totals
    (average x attempts, targets or receptions): season, week, team, player and the columns below."""
    parts = {
        "passing": ("attempts", {"completion_percentage_above_expectation": "ngscpoe_x_att",
                                 "avg_intended_air_yards": "iay_x_att", "avg_air_yards_to_sticks": "sticks_x_att"}),
        "rushing": ("rush_attempts", {"percent_attempts_gte_eight_defenders": "box8_x_att",
                                      "avg_time_to_los": "tlos_x_att", "rush_pct_over_expected": "roe_x_att"}),
        "receiving": ("targets", {"avg_cushion": "cushion_x_tgt",
                                  "percent_share_of_intended_air_yards": "airshare_x_tgt"}),
    }

    def fetch(s):
        frames = []
        for stat, (den, cols) in parts.items():
            d = nfl.load_nextgen_stats([s], stat_type=stat).to_pandas()
            d = d[d["week"] > 0]
            out = pd.DataFrame({"season": d["season"].astype(int), "week": d["week"].astype(int),
                                "team": d["team_abbr"].map(_fr), "player": d["player_gsis_id"]})
            for src, dst in cols.items():
                out[dst] = pd.to_numeric(d[src], errors="coerce") * d[den].astype(float)
            if stat == "receiving":
                out["xyac_x_rec"] = pd.to_numeric(d["avg_expected_yac"], errors="coerce") * d["receptions"].astype(float)
            frames.append(out)
        d = pd.concat(frames, ignore_index=True)
        return d.groupby(["season", "week", "team", "player"], as_index=False).sum()
    return per_season("ngs_extra", [s for s in seasons if s >= 2016], fetch, refresh)


def receiving_yards(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """nflverse player stats per player-game: receiving yards (MS-161)."""
    def fetch(s):
        d = nfl.load_player_stats([s]).select("game_id", "player_id", "receiving_yards").to_pandas()
        return d.rename(columns={"player_id": "player"}).dropna(subset=["player"])
    return per_season("receiving_yards", seasons, fetch, refresh)


def receptions(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """nflverse player stats per player-game: receptions (not in player_stats_full)."""
    def fetch(s):
        d = nfl.load_player_stats([s]).select("game_id", "player_id", "receptions").to_pandas()
        return d.rename(columns={"player_id": "player"}).dropna(subset=["player"])
    return per_season("receptions", seasons, fetch, refresh)


def draft_and_birth(refresh: bool = False) -> pd.DataFrame:
    """gsis_id, draft_year, draft_pick (overall; NaN undrafted), birth_date (nflverse players table)."""
    path = CACHE_DIR / "players_draft.parquet"
    if refresh or not path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        nfl.load_players().select("gsis_id", "draft_year", "draft_pick", "birth_date").drop_nulls("gsis_id") \
            .write_parquet(path)
    return pd.read_parquet(path)


# ---------- MS-113 (design_ms113.py) ----------

OL_SLOTS = ("LT", "LG", "C", "RG", "RT")
SLOTS = OL_SLOTS + ("TE", "FB", "LDE", "RDE", "LOLB", "ROLB")


def depth_slots(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Depth-chart slots for linemen, tight ends, fullbacks and listed edge sides: season, week (weekly charts,
    2016-24), dt (timestamped charts, 2025+; NaT before), team, player, slot, rank (1 = starter)."""
    def fetch(s):
        d = nfl.load_depth_charts([s]).to_pandas()
        if "depth_position" in d:  # weekly charts
            d = d[d["depth_position"].isin(SLOTS) & d["week"].notna()]
            return pd.DataFrame({"season": s, "week": d["week"].astype(int), "dt": pd.NaT,
                                 "team": d["club_code"].map(_fr), "player": d["gsis_id"],
                                 "slot": d["depth_position"],
                                 "rank": pd.to_numeric(d["depth_team"], errors="coerce")}).dropna(subset=["player"])
        d = d[d["pos_abb"].isin(SLOTS)]
        return pd.DataFrame({"season": s, "week": np.nan, "dt": pd.to_datetime(d["dt"], utc=True),
                             "team": d["team"].map(_fr), "player": d["gsis_id"], "slot": d["pos_abb"],
                             "rank": pd.to_numeric(d["pos_rank"], errors="coerce")}).dropna(subset=["player"])
    return per_season("depth_slots", seasons, fetch, refresh)


def pbp_direction(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per play (full nflverse play-by-play): run_location (left/middle/right), run_gap (end/tackle/guard) and the
    defenders credited with a sack, half sacks and QB hits (the cached play-by-play keeps none of these)."""
    cols = ["run_location", "run_gap", "sack_player_id", "half_sack_1_player_id", "half_sack_2_player_id",
            "qb_hit_1_player_id", "qb_hit_2_player_id"]

    def fetch(s):
        d = nfl.load_pbp([s])
        return d.select("game_id", "play_id", *[c for c in cols if c in d.columns]).to_pandas()
    return per_season("pbp_direction", seasons, fetch, refresh)


def special_teams(seasons: list[int], refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per kicking play (field goal, extra point, punt, kickoff; full nflverse play-by-play): game_id, play_id,
    play_type, kick_distance, the kicker, punter and returner ids. No EPA: the runner joins it from the pinned
    play-by-play the ratings read (ADR-122)."""
    cols = ["play_type", "kick_distance", "field_goal_result", "extra_point_result", "kicker_player_id",
            "punter_player_id", "kickoff_returner_player_id", "punt_returner_player_id"]

    def fetch(s):
        d = nfl.load_pbp([s]).filter(pl.col("play_type").is_in(["field_goal", "extra_point", "punt", "kickoff"]))
        return d.select("game_id", "play_id", *[c for c in cols if c in d.columns]).to_pandas()
    return per_season("special_teams", seasons, fetch, refresh)


# NFL Big Data Bowl (Kaggle; ADR-129): Jack's local download, never committed or republished. Non-commercial use only;
# values derived from it are marked in data_licenses.NONCOMMERCIAL_DERIVED.
BDB_DIR = Path(__file__).resolve().parents[5] / "fixtures" / "bdb" / "local"
BDB_2021_COLUMNS = ["gameId", "playId", "nflId", "pff_role", "pff_positionLinedUp", "pff_hit", "pff_hurry",
                    "pff_sack", "pff_hitAllowed", "pff_hurryAllowed", "pff_sackAllowed", "pff_beatenByDefender",
                    "pff_nflIdBlockedPlayer", "pff_blockType"]
BDB_2022_COLUMNS = ["gameId", "playId", "nflId", "wasRunningRoute", "routeRan", "causedPressure",
                    "pressureAllowedAsBlocker", "timeToPressureAllowedAsBlocker", "blockedPlayerNFLId1",
                    "blockedPlayerNFLId2", "blockedPlayerNFLId3", "pff_defensiveCoverageAssignment",
                    "pff_primaryDefensiveCoverageMatchupNflId"]


def _bdb_file(edition: str, name: str) -> Path:
    path = BDB_DIR / edition / name
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: download the NFL Big Data Bowl {edition} data from Kaggle "
                                f"(after accepting the competition rules) and unzip it into {BDB_DIR / edition}")
    return path


def _bdb_keys(edition: str, season: int) -> tuple[pd.DataFrame, pd.Series]:
    """nflverse game_id per BDB gameId, and gsis id per nflId (nflverse players table)."""
    g = pd.read_csv(_bdb_file(edition, "games.csv"))
    games = pd.DataFrame({"gameId": g["gameId"], "game_id": [
        f"{season}_{int(w):02d}_{_fr(a)}_{_fr(h)}" for w, a, h in zip(g["week"], g["visitorTeamAbbr"],
                                                                       g["homeTeamAbbr"])]})
    players = nfl.load_players().select("nfl_id", "gsis_id").drop_nulls().to_pandas()
    gsis = players.assign(nfl_id=pd.to_numeric(players["nfl_id"], errors="coerce")).dropna() \
        .drop_duplicates("nfl_id").set_index("nfl_id")["gsis_id"]
    return games, gsis


def _bdb_frame(edition: str, season: int, name: str, columns: list[str], ids: dict[str, str]) -> pd.DataFrame:
    """The edition's file with nflverse game_id and play_id, and each nflId column in `ids` mapped to a gsis id
    under its new name."""
    d = pd.read_csv(_bdb_file(edition, name), low_memory=False)
    missing = [c for c in columns if c not in d.columns]
    if missing:
        raise ValueError(f"BDB {edition} {name} lacks {missing}: check the edition's data dictionary")
    games, gsis = _bdb_keys(edition, season)
    d = d[columns].merge(games, on="gameId", how="left")
    for src, dst in ids.items():
        d[dst] = pd.to_numeric(d[src], errors="coerce").map(gsis)
    return d.drop(columns=list(ids)).rename(columns={"playId": "play_id"})


def bdb_2021_blocking() -> pd.DataFrame:
    """BDB 2023 edition (2021 weeks 1-8, pass plays): PFF scouting per player-play, with game_id (nflverse),
    play_id, player (gsis), role, alignment, hit/hurry/sack allowed, beaten, the blocked player and block type."""
    return _bdb_frame("2023", 2021, "pffScoutingData.csv", BDB_2021_COLUMNS,
                      {"nflId": "player", "pff_nflIdBlockedPlayer": "blocked_player"})


def bdb_2022_player_play() -> pd.DataFrame:
    """BDB 2025 edition (2022 weeks 1-9, all plays): per player-play route/block flags, pressure allowed as a
    blocker, blocked players and coverage assignments, with game_id (nflverse), play_id and player (gsis)."""
    return _bdb_frame("2025", 2022, "player_play.csv", BDB_2022_COLUMNS,
                      {"nflId": "player", "blockedPlayerNFLId1": "blocked_1", "blockedPlayerNFLId2": "blocked_2",
                       "blockedPlayerNFLId3": "blocked_3", "pff_primaryDefensiveCoverageMatchupNflId": "matchup"})


def bdb_2027_player_play() -> pd.DataFrame:
    """BDB 2027 edition (MS-113 Amendment A; the 2023-25 rookie cohort, every snap, regular season): NGS per
    player-play with game_id (nflverse), season, play_id and player (gsis): alignment, route run, pressure and sack
    allowed, pass rushers met."""
    from .design_ms113a import BDB_2027_COLUMNS

    g = pd.read_csv(_bdb_file("2027", "games.csv"))
    g = g[g["season_type"] == "REG"]
    keys = zip(g["season"], g["week"], g["visitor_team_abbr"], g["home_team_abbr"])
    games = pd.DataFrame({"bdb_game": g["game_id"], "season": g["season"],
                          "game_id": [f"{int(s)}_{int(w):02d}_{_fr(a)}_{_fr(h)}" for s, w, a, h in keys]})
    d = pd.read_csv(_bdb_file("2027", "player_play.csv"), low_memory=False)
    missing = [c for c in BDB_2027_COLUMNS if c not in d.columns]
    if missing:
        raise ValueError(f"BDB 2027 player_play.csv lacks {missing}: check the edition's data dictionary")
    players = nfl.load_players().select("nfl_id", "gsis_id").drop_nulls().to_pandas()
    gsis = players.assign(nfl_id=pd.to_numeric(players["nfl_id"], errors="coerce")).dropna() \
        .drop_duplicates("nfl_id").set_index("nfl_id")["gsis_id"]
    d = d[list(BDB_2027_COLUMNS)].rename(columns={"game_id": "bdb_game"}).merge(games, on="bdb_game", how="inner")
    d["player"] = pd.to_numeric(d["nfl_id"], errors="coerce").map(gsis)
    return d.drop(columns=["bdb_game", "nfl_id"])


def bdb_2027_cohort() -> set[str]:
    """The 2027 edition's rookie cohort (players.csv) as gsis ids (Amendment B1 labels only these players)."""
    ids = pd.read_csv(_bdb_file("2027", "players.csv"))["nfl_id"]
    players = nfl.load_players().select("nfl_id", "gsis_id").drop_nulls().to_pandas()
    gsis = players.assign(nfl_id=pd.to_numeric(players["nfl_id"], errors="coerce")).dropna() \
        .drop_duplicates("nfl_id").set_index("nfl_id")["gsis_id"]
    return set(pd.to_numeric(ids, errors="coerce").map(gsis).dropna())
