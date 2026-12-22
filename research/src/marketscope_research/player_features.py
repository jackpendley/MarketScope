"""MS-105 player projections (research/PREREGISTRATION.md Addendum AG): one row per player-game with only what
was known a day before kickoff. Pure functions over nflverse frames; no prices are read here."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .props import name_key

MOVED = {"OAK": "LV", "SD": "LAC", "STL": "LA"}
POSITIONS = ("QB", "RB", "WR", "TE")
HALF_LIVES = (3, 10)
RECENT = 5
# stat -> (opportunity, minimum average over the last five games)
STATS = {"receptions": ("targets", 2.0), "receiving_yards": ("targets", 2.0),
         "rushing_yards": ("carries", 4.0), "passing_yards": ("attempts", 15.0)}
COUNTS = ("targets", "carries", "attempts", *STATS)
ABSENT = ("Out", "Doubtful")
CONTEXT = ("games", "position_code", "home", "indoor", "week", "team_spread", "total")


def played(stats: pd.DataFrame, snaps: pd.DataFrame) -> pd.DataFrame:
    """Every game a skill player took part in. Someone who played and recorded nothing has no nflverse stat row;
    his offensive snaps say he was there, and leaving him out would make every average too high."""
    keep = ["season", "week", "game_id", "player_id", "player_display_name", "position", "team", "opponent_team"]
    s = stats[stats["position"].replace("FB", "RB").isin(POSITIONS)][[*keep, *COUNTS]].copy()
    s["key"] = s["player_display_name"].map(name_key)
    for c in ("team", "opponent_team"):
        s[c] = s[c].replace(MOVED)
    known = s.drop_duplicates(["key", "team", "season", "player_id"])
    known = known[~known.duplicated(["key", "team", "season"], keep=False)]
    n = snaps[snaps["offense_snaps"] > 0].copy()
    n["team"] = n["team"].replace(MOVED)
    n["opponent_team"] = n["opponent"].replace(MOVED)
    n["key"] = n["player"].map(name_key)
    n = n.merge(known[["key", "team", "season", "player_id", "player_display_name", "position"]],
                on=["key", "team", "season"], suffixes=("_pfr", ""))
    n = n.merge(s[["game_id", "player_id"]], on=["game_id", "player_id"], how="left", indicator=True)
    n = n[n["_merge"] == "left_only"].drop_duplicates(["game_id", "player_id"])
    zeros = n[[*keep, "key"]].assign(**{c: 0 for c in COUNTS})
    out = pd.concat([s, zeros], ignore_index=True)
    out["position"] = out["position"].replace("FB", "RB")
    out[list(COUNTS)] = out[list(COUNTS)].fillna(0).astype(float)
    return out.sort_values(["season", "week", "game_id", "player_id"], ignore_index=True)


def _before(d: pd.DataFrame, by: list[str], col: str, half_life: int) -> pd.Series:
    """Weighted average over the group's earlier rows only."""
    return d.groupby(by, sort=False)[col].transform(lambda x: x.ewm(halflife=half_life).mean().shift(1))


def absent_share(d: pd.DataFrame, injuries: pd.DataFrame) -> pd.DataFrame:
    """Per game and team: the share of its last five games' targets and carries that belongs to players listed Out
    or Doubtful. A player counts only for the team he is listed with."""
    team = d.groupby(["season", "week", "game_id", "team"], as_index=False)[["targets", "carries"]].sum()
    team = team.sort_values(["team", "season", "week"])
    team["no"] = team.groupby("team").cumcount()
    out = injuries[injuries["report_status"].isin(ABSENT)][["season", "week", "team", "player_id"]].copy()
    out["team"] = out["team"].replace(MOVED)
    listed = team.merge(out.drop_duplicates(), on=["season", "week", "team"])[["game_id", "team", "no", "player_id"]]
    own = d.merge(team[["game_id", "team", "no"]], on=["game_id", "team"])[["team", "player_id", "no", "targets", "carries"]]
    x = listed.merge(own, on=["team", "player_id"], suffixes=("", "_past"))
    x = x[(x["no_past"] < x["no"]) & (x["no_past"] >= x["no"] - RECENT)]
    got = x.groupby(["game_id", "team"])[["targets", "carries"]].sum().rename(columns=lambda c: f"out_{c}")
    for c in ("targets", "carries"):
        team[f"last_{c}"] = team.groupby("team")[c].transform(lambda s: s.rolling(RECENT, min_periods=1).sum().shift(1))
    team = team.merge(got, on=["game_id", "team"], how="left")
    for c in ("targets", "carries"):
        team[f"absent_{c}"] = (team[f"out_{c}"].fillna(0) / team[f"last_{c}"].clip(lower=1)).fillna(0)
    return team[["game_id", "team", "absent_targets", "absent_carries"]]


def build(d: pd.DataFrame, games: pd.DataFrame, injuries: pd.DataFrame) -> pd.DataFrame:
    """Features for every row of `played`. `games` has game_id, home_team, neutral_site, roof, and the spread
    (home team's, negative when favored) and total to use."""
    d = d.copy()
    g = games.assign(home_team=games["home_team"].replace(MOVED))
    d = d.merge(g, on="game_id", how="inner")
    is_home = d["team"] == d["home_team"]
    d["home"] = np.where(d["neutral_site"].astype(bool), 0, np.where(is_home, 1, -1))
    d["indoor"] = d["roof"].isin(["dome", "closed"]).astype(int)
    d["team_spread"] = np.where(is_home, d["spread"], -d["spread"]).astype(float)
    d["total"] = d["total"].astype(float)
    d["position_code"] = d["position"].map({p: i for i, p in enumerate(POSITIONS)})
    d["games"] = d.groupby("player_id").cumcount()

    team = d.groupby(["season", "week", "game_id", "team"], as_index=False)[["targets", "carries", "attempts"]].sum()
    team = team.sort_values(["season", "week", "game_id", "team"], ignore_index=True)
    for c in ("attempts", "carries"):
        for h in HALF_LIVES:
            team[f"team_{c}_{h}"] = _before(team, ["team"], c, h)
    totals = team[["game_id", "team", "targets", "carries", "attempts"]].rename(
        columns={c: f"all_{c}" for c in ("targets", "carries", "attempts")})
    d = d.merge(totals, on=["game_id", "team"])
    d = d.merge(team[["game_id", "team", *[c for c in team if c.startswith("team_")]]], on=["game_id", "team"])

    # What each defense gave up to each position, before this game.
    cells = d.groupby(["season", "week", "game_id", "opponent_team", "position"], as_index=False)[list(STATS)].sum()
    cells = cells.sort_values(["season", "week", "game_id"], ignore_index=True)
    for s in STATS:
        for h in HALF_LIVES:
            cells[f"allowed_{s}_{h}"] = _before(cells, ["opponent_team", "position"], s, h)
    d = d.merge(cells[["game_id", "opponent_team", "position", *[c for c in cells if c.startswith("allowed_")]]],
                on=["game_id", "opponent_team", "position"])
    d = d.merge(absent_share(d, injuries), on=["game_id", "team"], how="left")

    d = d.sort_values(["season", "week", "game_id", "player_id"], ignore_index=True)
    for c in ("targets", "carries", "attempts"):
        d[f"share_{c}"] = d[c] / d[f"all_{c}"].clip(lower=1)
        d[f"recent_{c}"] = d.groupby("player_id")[c].transform(lambda x: x.rolling(RECENT, min_periods=1).mean().shift(1))
    for h in HALF_LIVES:
        for c in COUNTS:
            d[f"{c}_{h}"] = _before(d, ["player_id"], c, h)
        for c in ("targets", "carries", "attempts"):
            d[f"share_{c}_{h}"] = _before(d, ["player_id"], f"share_{c}", h)
        for s, (opp, _) in STATS.items():
            d[f"rate_{s}_{h}"] = d[f"{s}_{h}"] / d[f"{opp}_{h}"].where(d[f"{opp}_{h}"] > 0)
    return d


def features(stat: str) -> list[str]:
    opp = STATS[stat][0]
    out = list(CONTEXT) + ["absent_targets", "absent_carries"]
    for h in HALF_LIVES:
        out += [f"{opp}_{h}", f"share_{opp}_{h}", f"{stat}_{h}", f"rate_{stat}_{h}", f"allowed_{stat}_{h}",
                f"team_attempts_{h}", f"team_carries_{h}"]
    return out


def eligible(d: pd.DataFrame, stat: str) -> pd.DataFrame:
    opp, least = STATS[stat]
    return d[d[f"recent_{opp}"] >= least]
