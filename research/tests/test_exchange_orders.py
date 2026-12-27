"""MS-151: limit orders and watching on exchanges. All prices here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import exchange_orders as eo

K = 1_000 * eo.HOUR


def side(*rows):
    """rows: (hours before kickoff, price, size); a price of 0 is off."""
    t, p, s = zip(*rows)
    p = np.array(p, float)
    return eo.Side(np.array([K - int(h * eo.HOUR) for h in t]), np.where(p > 0, p, 2.0), p > 0, np.array(s, float))


def even(*hours):
    return eo.sharp(side(*((h, 1.95, 1) for h in hours)), side(*((h, 1.95, 1) for h in hours)))


def test_the_posted_price_is_worth_what_was_asked_after_every_fee():
    for book in eo.NAMES:
        assert float(eo.net(book, eo.gross(book, 2.04))) == pytest.approx(2.04)
    assert eo.gross("prophetx", 2.04) > 2.04 and eo.gross("kalshi", 2.04) > 2.04 and eo.gross("novig", 2.04) == 2.04


def test_an_order_fills_only_when_the_market_comes_to_it():
    p = even(48)
    quiet, comes = side((48, 1.98, 50)), side((48, 1.98, 50), (3, 2.05, 70))
    assert not eo.rest(quiet, p, False, "novig", K, 6.0, 0.02)["filled"]
    r = eo.rest(comes, p, False, "novig", K, 6.0, 0.02)
    assert r["filled"] and r["wait"] == pytest.approx(3) and r["size"] == 70 and r["worth"] == pytest.approx(2.04)


def test_a_price_already_there_is_taken_not_rested():
    r = eo.rest(side((48, 2.10, 50)), even(48), False, "novig", K, 6.0, 0.02)
    assert r["once"] and not r["filled"]


def test_fills_stop_before_kickoff_and_skip_prices_that_are_off():
    p = even(48)
    assert not eo.rest(side((48, 1.98, 5), (0.1, 2.2, 5)), p, False, "novig", K, 6.0, 0.02)["filled"]
    assert not eo.rest(side((48, 1.98, 5), (3, 0, 5)), p, False, "novig", K, 6.0, 0.02)["filled"]


def test_a_computer_catches_what_a_person_misses():
    p = even(80)
    brief = side((80, 1.98, 5), (3, 2.06, 40), (3 - 60 / 3600, 1.98, 5))  # up for a minute
    assert eo.watch(brief, p, False, "novig", K, 0.02, eo.WAITS["computer"])["stood"] == pytest.approx(60, abs=1)
    assert eo.watch(brief, p, False, "novig", K, 0.02, eo.WAITS["person"]) is None


def test_a_price_too_good_to_be_true_is_left_alone():
    assert eo.watch(side((80, 3.0, 5)), even(80), False, "novig", K, 0.02, eo.WAITS["computer"]) is None


def test_the_watcher_uses_pinnacles_price_at_that_moment():
    p = eo.sharp(side((80, 1.95, 1), (5, 1.80, 1)), side((80, 1.95, 1), (5, 2.10, 1)))  # the first side firms five hours out
    r = eo.watch(side((80, 2.0, 5)), p, False, "novig", K, 0.02, eo.WAITS["computer"])
    assert r["lead"] == pytest.approx(5)


def test_the_last_price_must_be_near_kickoff():
    off = eo.sharp(side((80, 1.95, 1), (5, 0, 1)), side((80, 1.95, 1)))
    assert np.isnan(eo.last(off, K)) and eo.last(even(80), K) == pytest.approx(0.5)


def ladder(path):
    """A Pinnacle line that follows `path` and an exchange that shows the same with no margin."""
    rows = []
    for i, p in enumerate(path):
        t = K - int((30 - i * 29 / len(path)) * eo.HOUR)
        for book, m in (("pinnacle", 1.025), ("novig.us", 1.004)):
            rows += [(book, "totals", 44.5, "Over", t, 1 / (p * m), True, 200.0), (book, "totals", 44.5, "Under", t, 1 / ((1 - p) * m), True, 200.0)]
    return pd.DataFrame(rows, columns=["book", "market_type", "handicap", "outcome_name", "t", "price", "active", "limit"])


def test_with_no_edge_fills_are_worth_nothing_however_good_the_price_asked():
    rng, out = np.random.default_rng(3), []
    for g in range(300):
        x = np.clip(0.5 + np.cumsum(rng.normal(0, 0.006, 80)), 0.05, 0.95)
        o, _ = eo.study(ladder(x), K)
        out.append(pd.DataFrame(o).assign(game_id=g))
    o = pd.concat(out)
    o = o[(o["book"] == "novig") & (o["gap"] == 0.02)].assign(value=lambda d: d["close"] * d["worth"] - 1)
    f = eo.fills(o)
    assert len(f) > 100 and abs(eo.interval(f)[0]) < 0.012  # the market fell to our price, so the 2% is gone
    assert eo.interval(o[~o["once"]])[0] == pytest.approx(0.02, abs=0.01)  # the ceiling: all filled


def test_one_fill_per_line_and_side():
    o = pd.DataFrame({"game_id": 1, "book": "novig", "market": "totals", "line": 44.5, "side": "Over", "gap": 0.02, "hour": [24.0, 6.0], "wait": [20.0, 1.0], "filled": True})
    assert eo.fills(o)["hour"].tolist() == [6.0]  # filled five hours out, before the first one was
