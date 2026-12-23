"""MS-114 C3 on a synthetic season: point-in-time expected plays, carried values for missed games, team changes,
and news against the previous game."""

import pandas as pd
import pytest

from marketscope_football.ratings.value_history import history, team_games

K = [pd.Timestamp(f"2024-09-{d:02d} 17:00", tz="UTC") for d in (1, 8, 15, 22)]


def _setup():
    games = pd.DataFrame({"game_id": [f"2024_{i + 1:02d}_X_A" for i in range(4)], "season": 2024, "kickoff_utc": K,
                          "home": ["AAA", "AAA", "AAA", "BBB"], "away": ["CCC", "DDD", "EEE", "AAA"],
                          "home_score": [20, 21, 17, 24]})
    # wr1 plays games 0-1, misses 2-3; wr2 plays all four
    pg = pd.DataFrame({"game_id": ["2024_01_X_A", "2024_02_X_A", "2024_01_X_A", "2024_02_X_A", "2024_03_X_A", "2024_04_X_A"], "team": "AAA",
                       "player": ["wr1", "wr1", "wr2", "wr2", "wr2", "wr2"], "group": "WR",
                       "kickoff": [K[0], K[1], K[0], K[1], K[2], K[3]], "snaps": [60, 60, 30, 30, 30, 30],
                       "season": 2024})
    fq = pd.DataFrame({"game_id": ["2024_01_X_A", "2024_02_X_A", "2024_01_X_A", "2024_02_X_A", "2024_03_X_A", "2024_04_X_A"],
                       "player": ["wr1", "wr1", "wr2", "wr2", "wr2", "wr2"], "q": [0.10, 0.12, 0.0, 0.0, 0.0, 0.0]})
    run = {"half_life": 2.0, "replacement_forecast": {"WR": -0.02}, "calibration": [1.0, 1.0]}
    return pg, fq, games, run


def test_history_is_point_in_time_and_carries_missed_games():
    h = history(*_setup())
    w1 = h[h["player"] == "wr1"].set_index("game_id")
    assert "2024_01_X_A" in w1.index and pd.isna(w1.loc["2024_01_X_A", "expected_plays"])  # nothing before his first game
    assert w1.loc["2024_02_X_A", "expected_plays"] == pytest.approx(60)
    assert not w1.loc["2024_03_X_A", "played"] and w1.loc["2024_03_X_A", "q"] == pytest.approx(0.12)  # carried from his last game
    assert w1.loc["2024_03_X_A", "value"] == pytest.approx((0.12 + 0.02) * 60)
    assert set(w1.index) == {"2024_01_X_A", "2024_02_X_A", "2024_03_X_A", "2024_04_X_A"}


def test_news_is_value_lost_against_the_previous_game():
    tg = team_games(history(*_setup())).set_index(["game_id", "team"])
    assert ("2024_01_X_A", "AAA") not in tg.index  # no one has expected plays before the first game
    assert tg.loc[("2024_02_X_A", "AAA"), "news"] == pytest.approx(0.0)
    assert tg.loc[("2024_03_X_A", "AAA"), "news"] == pytest.approx((0.12 + 0.02) * 60)  # wr1 newly out
    assert tg.loc[("2024_04_X_A", "AAA"), "news"] == pytest.approx(0.0)  # still out: no news
    assert tg.loc[("2024_04_X_A", "AAA"), "M"] == pytest.approx((0.12 + 0.02) * 60)


def test_unplayed_games_are_not_absences():
    pg, fq, games, run = _setup()
    games.loc[3, "home_score"] = None  # the fourth game hasn't been played yet
    h = history(pg, fq, games, run)
    assert "2024_04_X_A" not in set(h["game_id"])
