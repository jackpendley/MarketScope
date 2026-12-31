"""MS-177, Addendum BP-1: boosted parlays on invented prices."""

from itertools import combinations

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_parlay_check as pc


def test_the_plans_table_for_even_chances():
    want = {1 + 100 / 110: (6.8, 7.6, 5.6), 1 + 100 / 105: (9.5, 12.9, 13.2), 2.04: (15.0, 23.8, 29.5)}
    for d, row in want.items():
        for n, x in enumerate(row, 1):
            legs = np.full((1, n), d)
            assert round(100 * pc.average(legs / 2 - 1, np.zeros((1, n)), legs, 0.25)[0], 1) == x


def test_a_push_drops_out_of_the_parlay():
    # One leg at 2.0 wins 45%, pushes 10%; one at 2.0 wins half. By hand, with a 50% boost.
    value, push, d = np.array([[0.0, 0.0]]), np.array([[0.1, 0.0]]), np.array([[2.0, 2.0]])
    by_hand = 0.45 * 0.5 * 3 * 1.5 + 0.1 * 0.5 * 1 * 1.5 - (1 - 0.55 * 0.5)
    assert pc.average(value, push, d, 0.5)[0] == pytest.approx(by_hand)
    assert pc.paid(np.array([0.0, 1.0]), np.array([2.0, 2.0]), 0.5) == pytest.approx(1.5)
    assert pc.paid(np.array([1.0, -1.0]), np.array([2.0, 2.0]), 0.5) == -1


def test_finds_the_best_set_with_one_leg_a_game():
    rng = np.random.default_rng(1)
    games, value = np.repeat(np.arange(9), 6), rng.normal(-0.04, 0.02, 54)
    d, push = rng.uniform(1.5, 3, 54), np.where(rng.random(54) < 0.3, 0.05, 0)
    got = pc.best(games, value, push, d, 0.25)
    for n in (1, 2, 3):
        sets = np.array([c for c in combinations(range(54), n) if len({games[i] for i in c}) == n])
        assert pc.average(value[got[n]], push[got[n]], d[got[n]], 0.25) == pytest.approx(pc.average(value[sets], push[sets], d[sets], 0.25).max())
    assert len(set(games[got[4]])) == 4


def test_the_look_is_90_minutes_before_the_first_kickoff_and_reads_nothing_later():
    k = pd.Series(pd.to_datetime(["2023-10-08T17:00Z", "2023-10-08T17:00Z", "2023-10-08T20:25Z", "2023-10-10T00:15Z"]), ["a", "b", "c", "d"])
    at = pd.Series(pd.date_range("2023-10-08T12:00Z", "2023-10-08T17:00Z", freq="15min"))
    got = pc.looks(k, at)
    assert list(got.values()) == [pd.Timestamp("2023-10-08T15:30Z")]
    assert pc.looks(k, at[at < pd.Timestamp("2023-10-08T14:45Z")]) == {}


def test_the_correction_never_raises_a_value():
    legs = pd.DataFrame({"day": ["a", "b", "c"], "legs": 3, "predicted": [0.01, 0.01, 0.01], "close": [0.004, 0.004, 0.004]})
    assert pc.shortfall(legs)[1] == pytest.approx(0.006)
    assert pc.shortfall(legs.assign(close=0.0035))[1] == pytest.approx(0.007)
    assert pc.shortfall(legs.assign(close=0.02))[1] == 0


def test_prices_that_hold_nothing_but_a_margin_lose_it_on_every_leg():
    rng, rows = np.random.default_rng(4), []
    for day in range(150):
        for game in range(8):
            fair = rng.uniform(0.4, 0.6)
            for side, p in ((True, fair), (False, 1 - fair)):
                d = 0.955 / p
                rows.append({"day": day, "book": "fanduel", "game_id": f"{day}-{game}", "side1": side, "decimal": d, "push": 0.0, "value": -0.045, "close": -0.045,
                             "result": d - 1 if rng.random() < p else -1.0})
    d, _ = pc.choose((pd.DataFrame(rows), "value", 0.0))
    assert d["predicted"].mean() == pytest.approx(np.mean([0.955**n - 1 for n in (1, 2, 3, 4)]), abs=1e-6)
    assert d[d["legs"] == 1]["real"].mean() < 0.2
