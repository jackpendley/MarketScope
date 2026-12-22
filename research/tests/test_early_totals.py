"""MS-106 (Addendum AI): decision times, offers and the move model."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import early_totals as et
from marketscope_research import sharp_market as sm

KICK = pd.Timestamp("2026-10-11T17:00:00Z")  # a Sunday


def book(*rows):
    return sm.Book(pd.DataFrame([{"changed_at": pd.Timestamp(t), "point": p, "price1": a, "price2": b, "limit1": None}
                                 for t, p, a, b in rows]))


def test_opener_time_is_the_first_quote_inside_two_weeks():
    books = {"draftkings": book(("2026-09-29T20:00:00Z", 45.5, -110, -110)),
             "fanduel": book(("2026-09-29T19:00:00Z", 45.5, -110, -110)),
             "williamhill_us": book(("2026-09-20T00:00:00Z", 44.5, -110, -110))}
    assert et.opener_time(books, KICK) == pd.Timestamp("2026-09-29T19:00:00Z")
    books["draftkings"] = book(("2026-09-01T00:00:00Z", 45.5, -110, -110))
    assert et.opener_time(books, KICK) == KICK - et.WINDOW
    assert et.opener_time({}, KICK) is None


def test_tuesday_is_before_kickoff():
    assert et.tuesday_time(KICK) == pd.Timestamp("2026-10-06T15:00:00Z")
    assert et.tuesday_time(pd.Timestamp("2026-10-06T14:00:00Z")) == pd.Timestamp("2026-09-29T15:00:00Z")


def test_ratings_never_use_an_unfinished_week():
    ends = pd.Series({3: pd.Timestamp("2026-09-29T04:15:00Z"), 4: pd.Timestamp("2026-10-06T04:15:00Z"),
                      5: pd.Timestamp("2026-10-13T04:15:00Z")})
    assert et.weeks_behind(pd.Timestamp("2026-10-06T15:00:00Z"), 5, ends) == 1
    assert et.weeks_behind(pd.Timestamp("2026-09-29T20:00:00Z"), 5, ends) == 2
    assert et.weeks_behind(pd.Timestamp("2026-09-28T20:00:00Z"), 5, ends) == 3


def test_best_offer_takes_the_number_first_then_the_price():
    t = pd.Timestamp("2026-10-01T00:00:00Z")
    books = {"draftkings": book(("2026-09-29T00:00:00Z", 45.5, -110, -110)),
             "fanduel": book(("2026-09-29T00:00:00Z", 45.5, -105, -115)),
             "hardrockbet": book(("2026-09-29T00:00:00Z", 44.5, -130, +105))}
    assert et.best_offer(books, "over", t) == ("fanduel", 45.5, -105)  # Hard Rock's over is worse than -125
    assert et.best_offer(books, "under", t) == ("draftkings", 45.5, -110)


def test_fit_move_matches_sklearn_ridge():
    linear_model = pytest.importorskip("sklearn.linear_model")
    rng = np.random.default_rng(1)
    x = rng.normal(2, 3, 200)
    y = 0.3 * x + rng.normal(0, 1, 200)
    a, b = et.fit_move(x, y)
    z = ((x - x.mean()) / x.std())[:, None]
    m = linear_model.Ridge(alpha=et.PENALTY).fit(z, y)
    assert a + b * 5 == pytest.approx(m.predict([[(5 - x.mean()) / x.std()]])[0])
