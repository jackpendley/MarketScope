"""MS-074 (Addendum Z): the pure pieces of the middles runner, on hand-made SYNTHETIC lines. Not real prices."""

import pandas as pd
import pytest

from marketscope_research import cross_market as cm
from marketscope_research import run_middles as rm


def L(point: float, d1: float, d2: float) -> cm.Line:
    return cm.Line(point, d1, d2)


def test_best_price_hold_takes_the_best_side_from_each_book():
    hold, i, j = rm.best_price_hold([L(-3.5, 1.91, 1.91), L(-3.5, 1.95, 1.87), L(-3.5, 1.88, 1.96)])
    assert (i, j) == (1, 2)
    assert hold == pytest.approx(1 / 1.95 + 1 / 1.96 - 1)


def test_a_lock_is_a_negative_hold():
    hold, _, _ = rm.best_price_hold([L(0, 2.10, 1.80), L(0, 1.80, 2.05)])
    assert hold < 0
    assert 1 / (hold + 1) - 1 == pytest.approx(1 / (1 / 2.10 + 1 / 2.05) - 1)


def test_middle_gaps_and_key_numbers():
    # Totals: over 44.5 at A, under 46.5 at B -> both win on 45 or 46.
    assert rm.middle_gap("totals", L(44.5, 1.9, 1.9), L(46.5, 1.9, 1.9)) == 2
    assert rm.spans_key("totals", 44.5, 46.5)
    assert not rm.spans_key("totals", 48.5, 49.5)
    # Spreads (home points): home +3.5 at A, away -2.5 at B (home +2.5) -> both win when home loses by 3.
    assert rm.middle_gap("spreads", L(3.5, 1.9, 1.9), L(2.5, 1.9, 1.9)) == 1
    assert rm.spans_key("spreads", 3.5, 2.5)
    assert not rm.spans_key("spreads", 5.5, 4.5)
    assert rm.middle_gap("spreads", L(2.5, 1.9, 1.9), L(3.5, 1.9, 1.9)) < 0  # no middle the other way round


def test_legs_grade_with_pushes():
    assert rm.leg_outcome("spreads", "home", 3.5, -3, 40) == 1
    assert rm.leg_outcome("spreads", "away", 2.5, -3, 40) == 1  # away -2.5 when away wins by 3
    assert rm.leg_outcome("spreads", "home", 3.0, -3, 40) == 0
    assert rm.leg_outcome("totals", "over", 44.5, 0, 45) == 1
    assert rm.leg_outcome("totals", "under", 45.0, 0, 45) == 0
    assert rm.leg_return(1, 1.91) == pytest.approx(0.91)
    assert rm.leg_return(0, 1.91) == 0 and rm.leg_return(-1, 1.91) == -1


def test_grading_a_middle_that_lands_and_one_that_does_not():
    m = pd.DataFrame([
        {"fixture_id": "g1", "market": "totals", "point_a": 44.5, "point_b": 46.5, "d_a": 1.91, "d_b": 1.91},
        {"fixture_id": "g2", "market": "totals", "point_a": 44.5, "point_b": 46.5, "d_a": 1.91, "d_b": 1.91},
    ])
    res = pd.DataFrame([{"fixture_id": "g1", "margin": 3, "total": 45}, {"fixture_id": "g2", "margin": 3, "total": 51}])
    g = rm.grade_middles(m, res)
    assert g["landed"].tolist() == [True, False]
    assert g["return"].tolist() == pytest.approx([0.91, (0.91 - 1) / 2])


def test_pairs_count_once_at_their_earliest_time():
    base = {"fixture_id": "g", "market": "totals", "book_a": "draftkings", "book_b": "fanduel", "point_a": 44.5,
            "point_b": 45.5, "d_a": 1.91, "d_b": 1.91}
    m = pd.DataFrame([{**base, "h": 6}, {**base, "h": 48}, {**base, "h": 1, "d_b": 1.95}])
    d = rm.dedupe_middles(m)
    assert sorted(d["h"].tolist()) == [1, 48]


def test_clustered_interval_is_reproducible_and_needs_two_games():
    f = pd.DataFrame({"fixture_id": ["a", "a", "b", "c"], "x": [0.1, -0.2, 0.3, 0.0]})
    assert rm.cluster_ci(f, "x") == rm.cluster_ci(f, "x")
    assert rm.cluster_ci(f[f.fixture_id == "a"], "x") is None


def test_a_middle_needs_a_whole_number_result_where_both_win():
    assert rm.both_can_win("totals", 44.5, 45.5)  # 45
    assert not rm.both_can_win("totals", 44.5, 45.0)  # 45: under pushes
    assert not rm.both_can_win("totals", 44.0, 45.0)  # 44 over pushes, 45 under pushes
    assert rm.both_can_win("totals", 44.0, 46.0)  # 45
    assert rm.both_can_win("spreads", 3.5, 2.5)  # home loses by 3
    assert not rm.both_can_win("spreads", 3.5, 3.0)  # away -3 pushes on 3
    assert not rm.both_can_win("spreads", 2.5, 3.5)
