"""MS-187: the opening-kickoff forecast uses earlier games only; moves, roles and the room to spread bets are read from our side (Addendum BW)."""

import numpy as np
import pandas as pd

from marketscope_research import limits_and_kickoff as lk


def games(received):
    return pd.DataFrame({"home": ["A"] * len(received), "away": ["B"] * len(received), "home_received": received})


def test_forecast_starts_even_and_learns_only_from_earlier_games():
    p = lk.receive_forecast(games([1, 1, 1, 0]))
    assert p[0] == 0.5 and p[0] < p[1] < p[2] < p[3]
    assert np.allclose(p, lk.receive_forecast(games([1, 1, 1, 1])))  # the last result can't change its own forecast


def test_forecast_forgets_after_its_window():
    assert lk.receive_forecast(games([0] * 30 + [1] * 17), games=16)[-1] > 0.9


def test_moves_are_read_from_our_side():
    s = pd.DataFrame({"p_pin": 0.5, "pin15": [0.49, 0.49, 0.5, 0.51], "own15": [-0.01, 0.0, -0.01, 0.01], "side1": [True, True, True, False],
                      "own": 0.5, "others": 0.5, "second": 0.5, "pin60": 0.5, "pin24": 0.5})
    assert list(lk.moves(s)) == ["both", "pinnacle", "book", "both"]


def test_receiving_team_effect_is_found():
    rng = np.random.default_rng(1)
    got = rng.integers(0, 2, 6000).astype(float)
    first = (rng.random(6000) < np.where(got == 1, 0.6, 0.4)).astype(float)
    even, low, high = lk.first_score_fit(pd.DataFrame({"home_received": got, "home_first": first, "spread_line": 0.0}))
    assert abs(even - 0.6) < 0.02 and low < even < high


def test_roles_rank_within_team_and_position():
    who = pd.DataFrame({"game_id": "g", "key": list("abcde"), "team": ["X"] * 4 + ["Y"], "position": ["RB", "RB", "FB", "TE", "RB"]})
    r = lk.roles(pd.DataFrame({"game_id": "g", "h": 0.25, "who": list("abcde"), "p": [0.4, 0.2, 0.1, 0.3, 0.05]}), who).set_index("who")["role"]
    assert r.to_dict() == {"a": "Back, first", "b": "Back, second", "c": "Back, third or lower", "d": "Tight ends", "e": "Back, first"}


def test_room_counts_a_second_book_at_the_same_moment():
    base = {"game_id": "g", "market": "h2h", "side1": True}
    s = pd.DataFrame([{**base, "at": 1, "book": "x", "value": 0.02}, {**base, "at": 1, "book": "y", "value": 0.006}, {**base, "at": 2, "book": "z", "value": 0.02}])
    assert lk.room(s.iloc[:1], s, 0.01) == 0 and lk.room(s.iloc[:1], s, 0.005) == 1


def test_after_the_toss_each_season_uses_the_other_ones_ratios():
    d = pd.DataFrame({"game_id": ["2023_a", "2023_b", "2024_a", "2024_b"], "p": 0.1, "first": [0.2, 0.05, 0.1, 0.1], "received": [True, False, True, False]})
    p = lk.after_toss(d).set_index("game_id")["p"]
    assert np.allclose(p[["2024_a", "2024_b", "2023_a", "2023_b"]], [0.2, 0.05, 0.1, 0.1])
