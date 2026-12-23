"""MS-131: the live list. Synthetic prices."""

import numpy as np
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


def touchdown_event(price, total=True):
    def book(key, market, sides):
        return {"key": market, "last_update": "2027-01-03T11:59:00Z", "outcomes": [{"name": n, "description": "Synthetic Player", "price": p} for n, p in sides]}
    pin = [book("pinnacle", "player_anytime_td", [("Yes", 2.4), ("No", 1.6)])]
    if total:
        pin.append({"key": "totals", "last_update": "2027-01-03T11:59:00Z", "outcomes": [{"name": "Over", "price": 1.9, "point": 45.0}, {"name": "Under", "price": 1.9, "point": 45.0}]})
    return {**event(), "bookmakers": [{"key": "pinnacle", "markets": pin}, {"key": "betmgm", "markets": [book("betmgm", "player_1st_td", [("Yes", price)])]}]}


def test_first_touchdowns_use_the_frozen_formula():
    r = lp.TD_RULE
    chance = 1 / 2.4 - r["margin_share"] * (1 / 2.4 + 1 / 1.6 - 1)
    lam, every = -np.log(1 - chance), 45 * r["touchdowns_per_point"]
    fair = r["scale"] * lam / every * (1 - np.exp(-every))
    s = lp.first_touchdowns(touchdown_event(1.10 / fair), NOW)
    assert s["fair"].iloc[0] == pytest.approx(fair) and s["gap"].iloc[0] == pytest.approx(0.10, abs=1e-4)
    assert "first touchdown" in lp.shown(s)
    assert lp.first_touchdowns(touchdown_event(1.02 / fair), NOW).empty
    assert lp.first_touchdowns(touchdown_event(1.10 / fair, total=False), NOW).empty
