"""MS-106 site values (player_values_ms106.live_values) on a synthetic season: who is ranked, role from recent
games, and the precision-weighted blend of the prior and this season."""

from __future__ import annotations

import numpy as np
import pandas as pd

from marketscope_football.ratings.design_ms106 import ROLE_FEATURES
from marketscope_football.ratings.player_values_ms106 import live_values


def doc() -> dict:
    rel = {("RB", "carries_per_snap"): (0.3, 20.0)}
    cols = ["carries_per_snap", *ROLE_FEATURES]
    zeros = pd.Series(0.0, index=cols)
    ones = pd.Series(1.0, index=cols)
    coef = np.zeros(len(cols) + 1)
    coef[0] = 0.01  # every carry worth +0.01 points over average
    return {"rel": rel, "models": {("RU", "car", "RB"): (cols, zeros, ones, coef)},
            "role_df": pd.DataFrame(0.0, index=["a", "b", "c"], columns=list(ROLE_FEATURES)),
            "window": {"a": [0.02, 900]}, "kappa": {"RB": 0.25}, "half_life": 2.0,
            "replacement_season": {"RB": 0.0}, "replacement_current": {"RB": 0.0},
            "exposure_share": {"RB": {"pass_snaps": 0.5, "run_snaps": 0.5, "targets": 0.05, "carries": 0.3}}}


def season() -> pd.DataFrame:
    """Team X, five games. a: the starter who loses his job after game 2; b: takes over; c: a backup who last
    played in game 1."""
    rows = []
    kick = pd.date_range("2026-09-10", periods=5, freq="7D", tz="UTC")
    snaps = {"a": [60, 60, 15, 10, 10], "b": [10, 10, 55, 60, 60], "c": [40, 0, 0, 0, 0]}
    for p, ss in snaps.items():
        for i, s in enumerate(ss):
            rows.append({"game_id": f"g{i}", "team": "X", "player": p, "group": "RB", "season": 2026, "week": i + 1,
                         "kickoff": kick[i], "snaps": float(s), "carries": 0.3 * s, "targets": 0.0,
                         "pass_snaps": 0.5 * s, "run_snaps": 0.5 * s, "pen_epa": 0.0})
    return pd.DataFrame(rows)


def test_role_and_ranks():
    v = live_values(season(), doc())
    assert v.loc["b", "expected_plays"] > 45 and v.loc["a", "expected_plays"] < 25  # half-life 2: recent games dominate
    assert not v.loc["c", "recent"] and np.isnan(v.loc["c", "current_rank"])  # out of the team's last 3 games
    assert v.loc[["a", "b"], "current_rank"].notna().all()  # both played in the last 3 games
    assert v["season_rank"].notna().sum() == 0  # nobody has 200 plays yet
    assert v.loc["a", "games"] == 5 and v.loc["c", "games"] == 1


def test_prior_blend():
    v = live_values(season(), doc())
    # a: window value 0.02 on 900 plays (kappa 0.25 -> 225), this season 0.003 per play (0.01 x 0.3) on 155 plays.
    cur = 0.01 * 0.3
    expect = (225 * 0.02 + 155 * cur) / (225 + 155)
    assert abs(v.loc["a", "q"] - expect) < 1e-9
    # b has no window value: the role-and-market prior at typical exposures (300 plays) is 0.01 x 0.3 too.
    assert abs(v.loc["b", "q"] - cur) < 1e-9
