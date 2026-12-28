"""Advanced season stats for the player and game pages (MS-160, ADR-168): what happened, never a forecast.

One row per player, season and role (passing, rushing, receiving) in nfl_advanced_stats, regular season only.
Next Gen Stats publishes a player's season line only once he has enough attempts, carries or targets, so a missing
player means "not enough plays", not zero. Each stat carries the average of the listed players at his position and,
where more is better, his rank among them. The license class of every source is in data_licenses.SITE_DISPLAY:
derived values are shown, the raw tables are never republished.
"""

from __future__ import annotations

import nflreadpy as nfl
import numpy as np
import pandas as pd

from .schedules import FRANCHISE

FIRST_SEASON = 2016
PFR_FIRST_SEASON = 2018
MIN_GROUP = 10  # fewer listed players at a position than this: no average and no rank

# role -> (volume column, {our key: (Next Gen Stats column, more is better)})
NGS = {
    "passing": ("attempts", {
        "timeToThrow": ("avg_time_to_throw", False),
        "airYards": ("avg_intended_air_yards", False),
        "tightWindow": ("aggressiveness", False),
        "cpoe": ("completion_percentage_above_expectation", True),
    }),
    "rushing": ("rush_attempts", {
        "ryoe": ("rush_yards_over_expected_per_att", True),
        "stackedBox": ("percent_attempts_gte_eight_defenders", False),
        "timeToLine": ("avg_time_to_los", False),
    }),
    "receiving": ("targets", {
        "separation": ("avg_separation", True),
        "cushion": ("avg_cushion", False),
        "airYards": ("avg_intended_air_yards", False),
        "airShare": ("percent_share_of_intended_air_yards", True),
        "yacOverExpected": ("avg_yac_above_expectation", True),
    }),
}
POSITION = {"HB": "RB", "FB": "RB"}
RANKED = {role: {k for k, (_, up) in m.items() if up} for role, (_, m) in NGS.items()}
RANKED["rushing"] |= {"afterContact", "yardsPerTouch"}


def after_contact(week: pd.DataFrame, pfr_ids: pd.Series) -> pd.Series:
    """Yards after contact per carry by gsis id, from PFR's weekly rushing rows (totals first, then the rate)."""
    d = week[week["game_type"] == "REG"].assign(player=lambda x: x["pfr_player_id"].map(pfr_ids))
    d = d.dropna(subset=["player", "carries", "rushing_yards_after_contact"])
    t = d.groupby("player")[["rushing_yards_after_contact", "carries"]].sum()
    return (t["rushing_yards_after_contact"] / t["carries"].where(t["carries"] > 0)).rename("afterContact")


def touches(stats: pd.DataFrame) -> pd.DataFrame:
    """Games and yards per touch (carries plus receptions) by gsis id."""
    d = stats[stats["season_type"] == "REG"].fillna({c: 0 for c in ("carries", "receptions", "rushing_yards",
                                                                     "receiving_yards")})
    t = d.groupby("player_id").agg(games=("week", "nunique"), c=("carries", "sum"), r=("receptions", "sum"),
                                   ry=("rushing_yards", "sum"), cy=("receiving_yards", "sum"))
    n = t["c"] + t["r"]
    return pd.DataFrame({"games": t["games"], "yardsPerTouch": (t["ry"] + t["cy"]) / n.where(n > 0)})


def season_rows(role: str, ngs: pd.DataFrame, per_touch: pd.DataFrame, contact: pd.Series | None) -> list[dict]:
    """The rows of one role and season. `ngs` is Next Gen Stats for that season; week 0 is its season line."""
    volume, spec = NGS[role]
    d = ngs[(ngs["week"] == 0) & (ngs["season_type"] == "REG")].dropna(subset=["player_gsis_id"])
    d = d.drop_duplicates("player_gsis_id").set_index("player_gsis_id")
    d["player_position"] = d["player_position"].replace(POSITION)
    if d.empty:
        return []
    vals = pd.DataFrame({k: pd.to_numeric(d[c], errors="coerce") for k, (c, _) in spec.items()})
    if role == "rushing":
        vals["yardsPerTouch"] = per_touch["yardsPerTouch"].reindex(d.index)
        vals["afterContact"] = contact.reindex(d.index) if contact is not None else np.nan
    avg, rank, of = {}, {}, {}
    for k in vals:
        g = vals[k].groupby(d["player_position"])
        n = g.transform("count")
        avg[k] = g.transform("mean").where(n >= MIN_GROUP)
        of[k] = n
        if k in RANKED[role]:
            rank[k] = g.rank(ascending=False, method="min").where(n >= MIN_GROUP)
    rows = []
    for p, r in d.iterrows():
        metrics = {}
        for k in vals:
            if pd.isna(vals.at[p, k]):
                continue
            m = {"v": round(float(vals.at[p, k]), 3)}
            if not pd.isna(avg[k][p]):
                m |= {"avg": round(float(avg[k][p]), 3), "of": int(of[k][p])}
            if k in rank and not pd.isna(rank[k][p]):
                m["rank"] = int(rank[k][p])
            metrics[k] = m
        games = per_touch["games"].get(p, 0)
        if metrics:
            rows.append({"gsis_id": p, "season": int(r["season"]), "role": role, "player_name": r["player_display_name"],
                         "position": r["player_position"], "team": FRANCHISE.get(r["team_abbr"], r["team_abbr"]),
                         "games": int(games), "volume": int(r[volume]), "metrics": metrics})
    return rows


def build(seasons: list[int]) -> list[dict]:
    """Every row of `seasons`, downloaded fresh from nflverse. A season not yet published gives no rows."""
    seasons = [s for s in seasons if s >= FIRST_SEASON]
    ids = nfl.load_players().select("pfr_id", "gsis_id").drop_nulls().unique("pfr_id").to_pandas()
    ids = ids.set_index("pfr_id")["gsis_id"]
    ngs = {role: nfl.load_nextgen_stats(seasons, stat_type=role).to_pandas() for role in NGS}
    rows = []
    for s in seasons:
        if not any((d["season"] == s).any() for d in ngs.values()):
            continue
        per_touch = touches(nfl.load_player_stats([s]).to_pandas())
        contact = None
        if s >= PFR_FIRST_SEASON:
            contact = after_contact(nfl.load_pfr_advstats([s], stat_type="rush", summary_level="week").to_pandas(), ids)
        for role, d in ngs.items():
            if (d["season"] == s).any():
                rows += season_rows(role, d[d["season"] == s], per_touch, contact)
    return rows
