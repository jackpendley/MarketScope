"""MS-176 question 2 (Addendum BO): the averaged sharp price and its target. Synthetic prices only."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import sharp_average as sa

H = 3600 * 1000
K = 100 * H


def rows(book, q, t, market="moneyline", h=0.0, margin=0.02, up=True):
    names = sa.SIDES[market]
    return [(book, market, h, names[0], t, 1 / (q + margin), up), (book, market, h, names[1], t, 1 / (1 - q + margin), up)]


def frame(*groups):
    d = pd.DataFrame([r for g in groups for r in g], columns=["book", "market_type", "handicap", "outcome_name", "t", "price", "active"])
    return d.sort_values("t", kind="stable")


def base(end=0.60):
    out = [rows("pinnacle", 0.52, K - 10 * H), rows("novig.us", 0.55, K - 10 * H, margin=0.001), rows("kalshi", 0.58, K - 10 * H, margin=0.01)]
    return out + [rows(b, end, K - 60_000) for b in ("draftkings", "fanduel", "caesars")]


def test_the_average_is_judged_by_books_outside_it():
    r = [x for x in sa.compare(frame(*base()), K, 3, 40) if x["hour"] == 3][0]
    assert r["average"] == pytest.approx(0.55) and r["target"] == pytest.approx(0.60) and r["books"] == 3 and r["won"] == 1.0
    d = pd.DataFrame([r | {"game": str(i)} for i in range(12)])
    assert sa.closer(d, "average")[0] == pytest.approx(8**2 - 5**2)
    assert not set(sa.TARGET) & {*sa.SHARP, "polymarket"}


def test_nothing_after_the_look_reaches_the_candidates():
    later = [rows(b, 0.9, K - 2 * H) for b in sa.SHARP]
    a, b = ([x for x in sa.compare(frame(*g), K, 3, 40) if x["hour"] == 3][0] for g in (base(), base() + later))
    assert (a["pinnacle"], a["average"]) == (b["pinnacle"], b["average"]) and b["own"] == pytest.approx(0.9)


def test_all_three_must_be_open_and_close_together_with_three_books_to_judge():
    assert sa.compare(frame(*base()[1:]), K, 3, 40) == []
    assert sa.compare(frame(*base()[:-1]), K, 3, 40) == []
    assert sa.compare(frame(*base(), rows("kalshi", 0.58, K - 9 * H, up=False)), K, 3, 40) == []
    assert sa.compare(frame(*base(), rows("novig.us", 0.55, K - 9 * H, margin=0.06)), K, 3, 40) == []


def test_a_book_that_closed_early_is_not_in_the_target():
    shut = [rows(b, 0.60, K - 20 * 60_000, up=False) for b in ("draftkings",)]
    early = [rows("draftkings", 0.60, K - 5 * H)]
    assert sa.compare(frame(*[g for g in base() if g[0][0] != "draftkings"], *early, *shut), K, 3, 40) == []


def test_uses_pinnacles_main_line():
    g = [rows("pinnacle", 0.50, K - 10 * H, "spreads", -3.0), rows("pinnacle", 0.70, K - 10 * H, "spreads", 3.0)]
    g += [rows(b, 0.5, K - 10 * H, "spreads", h) for b in ("novig.us", "kalshi") for h in (-3.0, 3.0)]
    g += [rows(b, 0.5, K - 60_000, "spreads", -3.0) for b in ("draftkings", "fanduel", "caesars")]
    r = sa.compare(frame(*g), K, 3, 40)
    assert {x["line"] for x in r} == {-3.0} and all(np.isnan(x["won"]) for x in r)   # a push
