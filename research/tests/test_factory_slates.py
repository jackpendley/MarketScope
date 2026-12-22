"""MS-109: conditions and values are built from the bettor's side and never look ahead."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import sharp_market as sm
from marketscope_research.factory import slates as sl

KICK = pd.Timestamp("2026-10-11T17:00:00Z")


def book(*rows):
    return sm.Book(pd.DataFrame([{"changed_at": pd.Timestamp(t), "point": p, "price1": a, "price2": b, "limit1": lim}
                                 for t, p, a, b, lim in rows]))


@pytest.fixture(scope="module")
def tables():
    rng = np.random.default_rng(0)
    g = pd.DataFrame({"season": 2020, "game_type": "REG", "close_spread": rng.choice([-10, -6, -3, -1, 1, 3], 2000).astype(float),
                      "close_total": rng.choice([38, 43, 47, 51], 2000).astype(float)})
    g["margin"] = (-g["close_spread"] + rng.normal(0, 13, 2000)).round()
    g["points"] = (g["close_total"] + rng.normal(0, 13, 2000)).round()
    return sl.outcome_tables(g)


def test_quotes_are_read_from_the_bettors_side(tables):
    books = {"pinnacle": book(("2026-10-05T00:00:00Z", -2.5, -110, -110, 1000), ("2026-10-11T10:00:00Z", -3.5, -110, -110, 5000)),
             "draftkings": book(("2026-10-05T00:00:00Z", -2.5, -110, -110, None))}
    rows = pd.DataFrame(sl.quote_rows(books, KICK, "spreads", tables))
    home, away = (rows[(rows["hours"] == 6) & (rows["side"] == s)].iloc[0] for s in (0, 1))
    assert (home["line"], away["line"]) == (-2.5, 2.5)
    assert (home["edge"], away["edge"]) == (1.0, -1.0)      # -2.5 beats Pinnacle's -3.5 for the home side
    assert (home["pin24"], away["pin24"]) == (1.0, -1.0)    # Pinnacle moved toward the home side
    assert home["value"] > away["value"] + 0.04
    assert home["limit_up"] == 4000


def test_nothing_after_the_decision_is_used(tables):
    before = {"pinnacle": book(("2026-10-05T00:00:00Z", 44.5, -110, -110, 1000)),
              "fanduel": book(("2026-10-05T00:00:00Z", 45.5, -110, -110, None))}
    after = {"pinnacle": book(("2026-10-05T00:00:00Z", 44.5, -110, -110, 1000), ("2026-10-11T16:30:00Z", 48.5, -110, -110, 9000)),
             "fanduel": book(("2026-10-05T00:00:00Z", 45.5, -110, -110, None), ("2026-10-11T16:30:00Z", 48.5, -110, -110, None))}
    a, b = (pd.DataFrame(sl.quote_rows(x, KICK, "totals", tables)).drop(columns="value") for x in (before, after))
    pd.testing.assert_frame_equal(a, b)


def test_a_total_that_rose_moved_toward_the_over(tables):
    books = {"pinnacle": book(("2026-10-05T00:00:00Z", 44.5, -110, -110, 1000), ("2026-10-11T00:00:00Z", 46.5, -110, -110, 1000)),
             "fanduel": book(("2026-10-05T00:00:00Z", 44.5, -110, -110, None))}
    rows = pd.DataFrame(sl.quote_rows(books, KICK, "totals", tables))
    over = rows[(rows["hours"] == 6) & (rows["side"] == 0)].iloc[0]
    assert (over["edge"], over["pin24"]) == (2.0, 2.0)
    assert over["prior"] > 0.05


def test_a_price_too_good_to_be_true_is_left_out(tables):
    books = {"pinnacle": book(("2026-10-05T00:00:00Z", 44.5, -110, -110, 1000)),
             "fanduel": book(("2026-10-05T00:00:00Z", 54.5, -110, -110, None))}
    assert pd.DataFrame(sl.quote_rows(books, KICK, "totals", tables))["side"].eq(0).all()


def test_last_game_facts_come_from_earlier_games_only():
    g = pd.DataFrame({"season": 2024, "home": ["KC", "KC"], "away": ["BUF", "DEN"], "margin": [10.0, -3.0],
                      "close_spread": [-3.0, -7.0], "points": [50.0, 30.0], "close_total": [45.0, 44.0]})
    r = sl.add_recent(g)
    assert np.isnan(r.loc[0, "home_last"])
    assert (r.loc[1, "home_last"], r.loc[1, "home_last_ats"], r.loc[1, "home_last_ou"]) == (10, 7, 5)
    assert np.isnan(r.loc[1, "away_last"])


def test_ratings_are_only_used_once_their_week_is_over():
    r = sl.Ratings.__new__(sl.Ratings)
    r.ready = {(2026, 4): pd.Timestamp("2026-10-06T17:15:00Z"), (2026, 5): pd.Timestamp("2026-10-13T17:15:00Z")}
    assert r.week_at(2026, 5, pd.Timestamp("2026-10-06T12:00:00Z")) == 0
    assert r.week_at(2026, 5, pd.Timestamp("2026-10-06T18:00:00Z")) == 4
    assert r.week_at(2026, 5, pd.Timestamp("2026-10-20T00:00:00Z")) == 4


def test_family_is_the_most_specific_information_used():
    assert sl.family(["side", "rest"]) == "situation"
    assert sl.family(["side", "value"]) == "price"
    assert sl.family(["value", "Pinnacle in a day"]) == "movement"
    assert sl.family(["model", "Pinnacle in a day"]) == "model"
