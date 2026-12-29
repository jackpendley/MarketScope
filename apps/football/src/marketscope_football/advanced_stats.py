"""Advanced season stats for the player, game and player-stats pages (MS-160, MS-161, ADR-168 and 169): what happened,
never a forecast.

One row per player, season and role (passing, rushing, receiving) in nfl_advanced_stats, regular season only: everyone
Next Gen Stats lists, and anyone else with LISTED attempts, carries or targets a week. A missing player means "not
enough plays", not zero, and a listed player can lack the Next Gen part. Rates from play-by-play, lineups and charting
come from play_stats.py. Each stat carries the average of the listed players at his position and,
where more is better, his rank among them. The license class of every source is in data_licenses.SITE_DISPLAY:
derived values are shown, the raw tables are never republished.
"""

from __future__ import annotations

import nflreadpy as nfl
import numpy as np
import pandas as pd

from . import play_stats
from .schedules import FRANCHISE

FIRST_SEASON = 2016
PFR_FIRST_SEASON = 2018
LISTED = {"passing": 6.0, "rushing": 3.0, "receiving": 2.0}  # a week of the season so far
OFFICIAL = {"passing": "attempts", "rushing": "carries", "receiving": "targets"}
POSITIONS = {"passing": ("QB",), "rushing": ("QB", "RB", "WR"), "receiving": ("RB", "WR", "TE")}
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
for _role, _keys in play_stats.RATES.items():
    RANKED[_role] |= {k for k, up in _keys.items() if up}


def after_contact(week: pd.DataFrame, pfr_ids: pd.Series) -> pd.Series:
    """Yards after contact per carry by gsis id, from PFR's weekly rushing rows (totals first, then the rate)."""
    d = week[week["game_type"] == "REG"].assign(player=lambda x: x["pfr_player_id"].map(pfr_ids))
    d = d.dropna(subset=["player", "carries", "rushing_yards_after_contact"])
    t = d.groupby("player")[["rushing_yards_after_contact", "carries"]].sum()
    return (t["rushing_yards_after_contact"] / t["carries"].where(t["carries"] > 0)).rename("afterContact")


def touches(stats: pd.DataFrame) -> pd.DataFrame:
    """Per gsis id: name, position, team, games, official attempts, carries, targets and receiving yards, and yards
    per touch (carries plus receptions)."""
    num = ["attempts", "carries", "targets", "receptions", "rushing_yards", "receiving_yards"]
    d = stats[stats["season_type"] == "REG"].fillna(dict.fromkeys(num, 0)).sort_values("week")
    g = d.groupby("player_id")
    t = g[num].sum().join(g.agg(games=("week", "nunique"), name=("player_display_name", "last"),
                                position=("position", "last"), team=("team", "last")))
    n = t["carries"] + t["receptions"]
    t["yardsPerTouch"] = (t["rushing_yards"] + t["receiving_yards"]) / n.where(n > 0)
    t["position"] = t["position"].replace(POSITION)
    return t


def season_rows(role: str, season: int, ngs: pd.DataFrame, per_touch: pd.DataFrame, contact: pd.Series | None,
                rates: pd.DataFrame, weeks: int) -> list[dict]:
    """The rows of one role and season. `ngs` is Next Gen Stats for that season; week 0 is its season line. `rates` is
    play_stats' table for the role; `weeks` is how many weeks the season has had."""
    volume, spec = NGS[role]
    d = ngs[(ngs["week"] == 0) & (ngs["season_type"] == "REG")].dropna(subset=["player_gsis_id"])
    d = d.drop_duplicates("player_gsis_id").set_index("player_gsis_id")
    busy = per_touch[(per_touch[OFFICIAL[role]] >= LISTED[role] * weeks) & per_touch["position"].isin(POSITIONS[role])]
    idx = d.index.append(busy.index.difference(d.index, sort=False))
    if idx.empty:
        return []
    t, d = per_touch.reindex(idx), d.reindex(idx)
    who = pd.DataFrame({"name": d["player_display_name"].fillna(t["name"]),
                        "position": d["player_position"].replace(POSITION).fillna(t["position"]),
                        "team": d["team_abbr"].fillna(t["team"]).replace(FRANCHISE),
                        "games": t["games"].fillna(0).astype(int),
                        "volume": d[volume].fillna(t[OFFICIAL[role]]).astype(int)})
    vals = pd.DataFrame({k: pd.to_numeric(d[c], errors="coerce") for k, (c, _) in spec.items()})
    if role == "rushing":
        vals["yardsPerTouch"] = t["yardsPerTouch"]
        vals["afterContact"] = contact.reindex(idx) if contact is not None else np.nan
    for k in play_stats.RATES[role]:
        if k in rates:
            vals[k] = rates[k].reindex(idx).astype(float)
    avg, rank, of = {}, {}, {}
    for k in vals:
        g = vals[k].groupby(who["position"])
        n = g.transform("count")
        avg[k] = g.transform("mean").where(n >= MIN_GROUP)
        of[k] = n
        if k in RANKED[role]:
            rank[k] = g.rank(ascending=False, method="min").where(n >= MIN_GROUP)
    rows = []
    for p, r in who.iterrows():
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
        if metrics:
            rows.append({"gsis_id": p, "season": season, "role": role, "player_name": r["name"],
                         "position": r["position"], "team": r["team"], "games": r["games"], "volume": r["volume"],
                         "metrics": metrics})
    return rows


def build(seasons: list[int]) -> list[dict]:
    """Every row of `seasons`, downloaded fresh from nflverse. A season not yet published gives no rows."""
    seasons = [s for s in seasons if s >= FIRST_SEASON]
    ids = play_stats.pfr_ids()
    ngs = {role: nfl.load_nextgen_stats(seasons, stat_type=role).to_pandas() for role in NGS}
    newest = nfl.get_current_season()
    rows = []
    for s in seasons:
        if not any((d["season"] == s).any() for d in ngs.values()):
            continue
        stats = nfl.load_player_stats([s]).to_pandas()
        per_touch = touches(stats)
        weeks = int(stats.loc[stats["season_type"] == "REG", "week"].nunique())
        contact = None
        if s >= PFR_FIRST_SEASON:
            contact = after_contact(nfl.load_pfr_advstats([s], stat_type="rush", summary_level="week").to_pandas(), ids)
        rates = play_stats.rates(s, ids, per_touch["receiving_yards"], newest)
        for role, d in ngs.items():
            if (d["season"] == s).any():
                rows += season_rows(role, s, d[d["season"] == s], per_touch, contact, rates[role], weeks)
        nfl.clear_cache()  # ten seasons of play-by-play don't fit in memory together
    return rows
