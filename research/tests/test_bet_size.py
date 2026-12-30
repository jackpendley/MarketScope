import numpy as np
import pytest

from marketscope_research import bet_size as bs


def test_the_site_stakes_half_of_kelly_up_to_two_percent():
    v, d = np.array([0.015, 0.03, 0.09, -0.01]), np.array([1 + 100 / 110, 3.0, 2.0, 2.0])
    site = next(rule for name, rule in bs.RULES.items() if "the site" in name)
    assert site(v, d) == pytest.approx([0.00825, 0.0075, 0.02, 0.0])


def test_the_average_result_is_the_stake_times_the_value_times_the_bets():
    v, d = np.full(50, 0.02), np.full(50, 2.0)
    r = bs.play(v, d, lambda v, d: np.full_like(v, 0.001), 1.0, 100, sims=40_000)
    assert r["mean"] == pytest.approx(10_000 * 0.001 * 0.02 * 100, abs=2.0)
    assert bs.play(v, d, lambda v, d: np.full_like(v, 0.001), 0.0, 100, sims=40_000)["mean"] == pytest.approx(0, abs=2.0)


def test_a_bigger_stake_brings_bigger_drops():
    v, d = np.full(50, 0.02), np.full(50, 2.0)
    small, big = (bs.play(v, d, lambda v, d, s=s: np.full_like(v, s), 1.0, 130, sims=4_000) for s in (0.005, 0.02))
    assert small["drop"] < big["drop"] and small["low"] > big["low"]
