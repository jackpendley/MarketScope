"""MS-154: teams that recently fell short of expectations. Synthetic games only."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_shortfall as rs


def season(ats, year=2020):
    """Team A at home every week against B; `ats` is A's margin against the spread."""
    n = len(ats)
    return pd.DataFrame({"game_id": [f"{year}_{i:02d}" for i in range(n)], "season": year, "gameday": [f"{year}-09-{i + 1:02d}" for i in range(n)], "home_team": "A", "away_team": "B",
                         "home_score": [20.0 + x for x in ats], "away_score": 20.0, "spread_line": 0.0, "total_line": 40.0, "home_spread_odds": np.nan, "away_spread_odds": 100.0, "over_odds": np.nan, "under_odds": np.nan})


def test_only_earlier_games_count_and_four_are_needed():
    home, away = rs.before(rs.games(season([4, 8, 0, 4, 99, 0])), "ats")
    assert home[:4].isna().all() and home[4] == 4 and home[5] == 23
    assert away[4] == -4


def test_the_average_restarts_each_season_and_uses_eight_games():
    g = rs.games(pd.concat([season([5] * 9 + [0]), season([5] * 3, 2021)]))
    home, _ = rs.before(g, "ats")
    assert home[9] == 5 and home[10:].isna().all()
    h, _ = rs.before(rs.games(season([100] + [0] * 8 + [0])), "ats")
    assert h[9] == 0  # the ninth game back is forgotten


def test_it_takes_the_team_that_fell_short():
    b = rs.spreads(rs.games(season([-6, -6, -6, -6, 3])), 5)
    assert b["points"].tolist() == [3] and b["value"].tolist() == pytest.approx([100 / 110])  # A, no price listed
    b = rs.spreads(rs.games(season([6, 6, 6, 6, 3])), 5)
    assert b["points"].tolist() == [-3] and b["value"].tolist() == [-1]  # B, who then lost against the spread
    assert rs.spreads(rs.games(season([2, 2, 2, 2, 3])), 5).empty


def test_pushes_and_prices():
    assert rs.paid(pd.Series([1.0, 0.0, -2.0, 3.0]), pd.Series([150, -110, -110, -200])).tolist() == [1.5, 0, -1, 0.5]


def test_2025_is_left_out():
    assert rs.games(season([1, 2], 2025)).empty
