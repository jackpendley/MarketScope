"""MS-065 usage shares on a synthetic game: target share for WR/TE, touch share for RBs."""

import pandas as pd
import polars as pl
import pytest

from marketscope_football.ratings import ms065


def test_usage_shares_are_shares_of_the_teams_targets_and_touches(monkeypatch):
    stats = pl.DataFrame({"game_id": ["g"] * 5, "team": ["LA"] * 4 + ["SEA"],
                          "player_id": ["wr1", "wr2", "rb1", "qb1", "wr9"],
                          "position": ["WR", "TE", "RB", "QB", "WR"],
                          "targets": [8, 2, 0, 0, 5], "carries": [0, 0, 15, 5, 0]})
    monkeypatch.setattr(ms065.nfl, "load_player_stats", lambda seasons: stats)
    monkeypatch.setattr(ms065, "per_season", lambda name, seasons, fetch, refresh=False: fetch(seasons[0]))
    u = ms065.load_usage([2026]).set_index("player")
    assert u.loc["wr1", "share"] == pytest.approx(0.8) and u.loc["wr1", "group"] == "skill"
    assert u.loc["wr2", "share"] == pytest.approx(0.2)
    assert u.loc["rb1", "share"] == pytest.approx(15 / 30) and u.loc["rb1", "group"] == "rb"  # 10 targets + 20 carries
    assert u.loc["wr9", "share"] == pytest.approx(1.0)  # his own team's targets
    assert "qb1" not in u.index
