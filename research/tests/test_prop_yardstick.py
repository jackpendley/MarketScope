import numpy as np
import pandas as pd
import pytest

from marketscope_research import prop_yardstick as py


def rows(chances: dict[float, dict[str, float]], game: str = "2024_01_A_B", line: float = 50.5) -> pd.DataFrame:
    return pd.DataFrame([{"game_id": game, "key": "p", "stat": "rushing_yards", "line": line, "h": h, **c} for h, c in chances.items()])


def test_closer_is_below_zero_for_the_book_nearer_the_result_and_skips_pushes():
    w = rows({1.5: {"fanduel": 0.7, "pinnacle": 0.5}}).assign(actual=60.0)
    assert py.closer(w, "fanduel")["diff"].iloc[0] == pytest.approx(1000 * (np.log(0.5) - np.log(0.7)))
    assert py.closer(w.assign(actual=50.5), "fanduel").empty
    assert py.closer(w.assign(actual=np.nan), "fanduel").empty


def test_the_follower_closes_the_gap_and_the_leader_does_not():
    games = [rows({1.5: {"fanduel": 0.50 + g, "pinnacle": 0.50}, 0.25: {"fanduel": 0.50 + g, "pinnacle": 0.50 + 0.6 * g}}, f"g{i}")
             for i, g in enumerate((0.02, 0.04, -0.03))]
    x = py.follows(pd.concat(games), "fanduel")
    assert x["n"] == 3
    assert x["a"][0] == pytest.approx(0)
    assert x["b"][0] == pytest.approx(0.6)


def test_first_movers_counts_who_had_moved_when_half_had():
    still = dict.fromkeys(("pinnacle", "fanduel", "draftkings", "betmgm"), 0.50)
    w = rows({10 / 60: still, 5 / 60: {**still, "fanduel": 0.53, "draftkings": 0.53}, 0.0: dict.fromkeys(still, 0.53)})
    m, n = py.first_movers(w)
    assert n == 1
    assert m.set_index("book")["moved"].to_dict() == {"pinnacle": 0, "fanduel": 1, "draftkings": 1, "betmgm": 0}


def test_a_line_that_never_moves_counts_nothing():
    still = dict.fromkeys(("pinnacle", "fanduel", "draftkings", "betmgm"), 0.50)
    assert py.first_movers(rows({10 / 60: still, 5 / 60: still, 0.0: still}))[1] == 0
    assert py.first_movers(rows({2.0: still, 0.0: dict.fromkeys(still, 0.6)}))[1] == 0  # away for two hours: not a timed move


def test_each_yardstick_buys_what_it_calls_good():
    q = pd.DataFrame([{"game_id": "g", "h": 1.5, "key": "p", "stat": "rushing_yards", "book": "betmgm", "line": 50.5, "over": 2.0, "under": 1.8, "p": 0.47}])
    w = rows({1.5: {"fanduel": 0.53, "pinnacle": 0.50}}, "g")
    got = {y: len(py.bought(q, w, y)) for y in ("pinnacle", "fanduel", "average", "both")}
    assert got == {"pinnacle": 0, "fanduel": 1, "average": 1, "both": 0}


def test_the_weight_finds_the_book_that_was_right():
    rng = np.random.default_rng(1)
    p = rng.uniform(0.35, 0.65, 20000)
    d = pd.DataFrame({"fanduel": p, "pinnacle": 0.5, "line": 0.5, "actual": (rng.uniform(size=20000) < p).astype(float)})
    assert py.weight(d, "fanduel") >= 0.8
