"""MS-131: the live list. Synthetic prices."""

import pandas as pd
import pytest

from marketscope_research import live_props as lp

NOW = pd.Timestamp("2027-01-03T12:00Z")


def event(start="2027-01-03T18:00:00Z", dk=2.1, updated="2027-01-03T11:59:00Z"):
    def book(key, over, under):
        out = [{"name": n, "description": "Synthetic Player", "price": p, "point": 4.5} for n, p in (("Over", over), ("Under", under))]
        return {"key": key, "markets": [{"key": "player_receptions", "last_update": updated, "outcomes": out}]}
    return {"id": "e1", "home_team": "Synthetic Bears", "away_team": "Synthetic Aces", "commence_time": start,
            "bookmakers": [book("pinnacle", 1.9, 1.9), book("draftkings", dk, 1.7), book("fanduel", 2.06, 1.72), book("betrivers", 2.15, 1.65)]}


def test_it_lists_the_best_price_on_the_registered_books_only():
    s = lp.gaps(event(), NOW)
    assert s[["book", "side", "line"]].values.tolist() == [["draftkings", "over", 4.5]]
    assert s["gap"].iloc[0] == pytest.approx(0.05)
    text = lp.shown(s)
    assert "+110" in text and "over 4.5 receptions" in text and "BetRivers" not in text


def test_too_good_too_small_and_old_prices_are_left_out():
    assert lp.gaps(event(dk=2.3), NOW)["book"].tolist() == ["fanduel"]  # 15% better is more likely an error
    assert lp.gaps(event(updated="2027-01-03T11:00:00Z"), NOW).empty
    assert lp.gaps({**event(), "bookmakers": []}, NOW).empty


def test_only_games_still_to_start_and_soon():
    late, started = event("2027-01-05T18:00:00Z"), event("2027-01-03T11:00:00Z")
    assert lp.soon([late, started, event()], NOW, 24) == [event()]


def test_american_prices():
    assert [lp.american(x) for x in (2.1, 2.0, 1.5)] == ["+110", "+100", "-200"]
