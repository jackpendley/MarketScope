"""ratings-v1.4 wiring on synthetic data: the version's feature list, the frozen values file's shape, and the
availability term's arithmetic (no real player values)."""

import pandas as pd

from marketscope_football.ratings import player_values_v1_4 as P
from marketscope_football.ratings.v1_2 import COLS, cols_for
from marketscope_football.ratings.version import V1_2, V1_4


def test_v1_4_replaces_the_four_memory_features_with_one_value_term():
    assert cols_for(V1_2) == COLS
    v14 = cols_for(V1_4)
    assert "avail_value" in v14 and not any(c.startswith("avail_mem_") for c in v14)
    assert [c for c in COLS if not c.startswith("avail_mem_")] == [c for c in v14 if c != "avail_value"]


def test_the_frozen_values_cover_every_value_season_with_the_ms067b_choices():
    doc = P.load()
    assert doc["license"] == "CC-BY-SA-4.0" and "FTN Data via nflverse" in doc["notice"]
    for s, (dec, lam) in P.CHOICE.items():
        e = doc["seasons"][str(s)]
        assert (e["decay"], e["lambda"]) == (dec, lam) and len(e["c1"]) > 1000 and "WR" in e["replacement"]


def test_team_term_is_p_minus_learned_share_times_value(monkeypatch):
    # Two players on one team: a starter newly out (p 1, never missed before: a 0) worth 2 points, and a player
    # who has missed the last game already (a > 0) worth 1 point.
    pg = pd.DataFrame({"game_id": ["g", "g"], "team": ["A", "A"], "season": [2026, 2026], "player": ["x", "y"],
                       "p": [1.0, 1.0], "missed_idx": [(), (4,)], "idx": [5, 5]})
    games = pd.DataFrame({"game_id": ["g"], "kickoff_utc": [pd.Timestamp("2026-12-25T18:00Z")]})
    monkeypatch.setattr(P, "point_values", lambda doc, s, q, gs, pos: pd.Series([2.0, 1.0], index=q.index))
    term = P.team_terms(pg, games, pd.DataFrame(), {}, {"seasons": {}})
    from marketscope_football.ratings.ms064 import learned
    a = learned((4,), 5, 2)
    assert abs(term[("g", "A")] - (2.0 + (1 - a) * 1.0)) < 1e-12
