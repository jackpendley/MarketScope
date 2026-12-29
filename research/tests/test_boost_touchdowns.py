"""MS-163, Addendum BI: the boost finder's choices on invented prices."""

import pandas as pd
import pytest

from marketscope_research import run_boost_touchdowns as bt


def quotes(rows):
    return pd.DataFrame([{"game_id": g, "h": 1.5, "who": w, "market": "any", "yes": True, "book": b, "price": p} for g, w, b, p in rows])


def chance(rows):
    return pd.DataFrame([{"game_id": g, "h": 1.5, "who": w, "p": p} for g, w, p in rows])


DAY = pd.Series({"2023_01_A_B": "sun", "2023_01_C_D": "sun"})
G, H = DAY.index


def test_ranks_each_day_and_book_by_average_profit_with_the_boost():
    q = quotes([(G, "short", "fanduel", 2.0), (H, "long", "fanduel", 5.0), (G, "short", "draftkings", 2.0)])
    d = bt.choices(q, chance([(G, "short", 0.5), (H, "long", 0.2)]), DAY)
    assert list(d[d["book"] == "fanduel"].sort_values("rank")["who"]) == ["long", "short"]
    # Both are fair, so the boost is worth 25% x (1 - p).
    assert d.set_index(["book", "who"]).loc[("fanduel", "long"), "average"] == pytest.approx(0.2)
    assert d.set_index(["book", "who"]).loc[("draftkings", "short"), "rank"] == 1


def test_leaves_out_longshots_error_prices_and_other_books():
    q = quotes([(G, "longshot", "fanduel", 12.0), (G, "error", "fanduel", 2.6), (G, "other", "betmgm", 2.0), (G, "ok", "fanduel", 2.3)])
    d = bt.choices(q, chance([(G, "longshot", 0.09), (G, "error", 0.5), (G, "other", 0.5), (G, "ok", 0.5)]), DAY)
    assert list(d["who"]) == ["ok"]


def test_the_boost_adds_to_winnings_and_players_without_a_snap_are_void():
    q = quotes([(G, "yes", "fanduel", 3.0), (G, "no", "fanduel", 3.0), (G, "out", "fanduel", 3.0)])
    d = bt.choices(q, chance([(G, w, 0.3) for w in ("yes", "no", "out")]), DAY)
    actual = pd.DataFrame({"game_id": [G, G], "who": ["yes", "no"], "any": [1.0, 0.0]})
    s = bt.settle(d, actual, 0.5).set_index("who")["real"]
    assert s.to_dict() == {"yes": 3.0, "no": -1.0}
