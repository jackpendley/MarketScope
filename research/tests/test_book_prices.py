"""MS-171: the best price among books. All numbers here are synthetic."""

import pandas as pd
import pytest

from marketscope_research import book_prices as bp


def quotes(book, market, *prices):
    return [{"fixture_id": "g", "hours": 6, "market_type": "spreads", "market_id": market, "outcome_id": market * 10 + i, "book": book, "price": p} for i, p in enumerate(prices)]


def test_prices_are_compared_at_pinnacles_most_even_line_only():
    w = bp.at_main_line(pd.DataFrame([*quotes("pinnacle", 1, 1.9, 1.95), *quotes("pinnacle", 2, 1.5, 2.6), *quotes("pinnacle", 3, 1.92), *quotes("fanduel", 1, 1.95, 1.87),
                                      *quotes("fanduel", 2, 9.0, 1.4)]))
    assert w.index.get_level_values("market_id").unique().tolist() == [1]
    assert w["fanduel"].tolist() == [1.95, 1.87]


def test_a_book_adds_only_where_it_beats_the_best():
    w = pd.DataFrame({"a": [2.0, 1.9], "b": [1.8, 1.95], "c": [2.1, None]})
    gain, share = bp.adds(w, ["a", "b"], ["c"])
    assert share == 0.5 and gain == pytest.approx(0.025)
    assert bp.same(pd.DataFrame({"a": [1.95, 2.0, None], "b": [1.952, 2.1, 1.9]}), "a", "b") == (2, 0.5)
