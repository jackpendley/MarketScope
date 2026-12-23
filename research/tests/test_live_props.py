"""MS-131: the live list. Synthetic prices."""

import gzip
import json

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
    text = lp.shown(s.assign(n=7))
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
    assert "first touchdown" in lp.shown(s.assign(n=1))
    assert lp.first_touchdowns(touchdown_event(1.02 / fair), NOW).empty
    assert lp.first_touchdowns(touchdown_event(1.10 / fair, total=False), NOW).empty


def test_the_lowest_price_still_fits_the_rule():
    s = lp.gaps(event(), NOW)  # fair is 50%, so 2.04 is the least that is 2% better
    assert s["lowest"].iloc[0] == pytest.approx(2.04) and lp.at_least(2.04) == "+104"
    assert [lp.at_least(x) for x in (2.041, 1.95, 2.0, 1.999)] == ["+105", "-105", "-100", "-100"]
    for x in np.linspace(1.4, 4, 400):
        a = int(lp.at_least(x))
        assert lp.decimal(a) >= x - 1e-9 and (a in (-100, 100, 101) or lp.decimal(a - 1 if a > 0 else a - 1) < x)
    with pytest.raises(ValueError):
        lp.decimal(50)


def test_it_says_what_moved_when_the_gap_opened():
    def at(dk, pin=1.9):
        e = event(dk=dk)
        e["bookmakers"][0]["markets"][0]["outcomes"][0]["price"] = pin
        return lp.board(e, NOW)
    now = lp.gaps(event(), NOW)
    row = next(now.itertuples())
    say = lambda *b: lp.why(row, list(b))  # noqa: E731
    assert say() == "first look" and now["why"].tolist() == ["first look"]
    assert say(at(2.0)) == "book moved" and say(at(2.1, 2.1)) == "Pinnacle moved" and say(at(2.0, 2.02)) == "both moved"
    assert say(at(2.1)) == "open since our first look" and say(at(2.0), at(2.1)) == "book moved"
    assert say(at(2.1), at(2.1).query("book != 'draftkings'")) == "new price or line"


def test_betmgm_and_hard_rock_come_first_and_checks_are_kept(tmp_path):
    s = pd.DataFrame({"book": ["draftkings", "betmgm", "hardrockbet"], "gap": [0.09, 0.02, 0.05]})
    assert lp.ordered(s)["book"].tolist() == ["hardrockbet", "betmgm", "draftkings"]
    pd.DataFrame({"n": [1, 2, 3], "book": "betmgm", "price": [2.1, 1.95, 2.0], "lowest": [2.04, 1.92, 1.95]}).to_csv(tmp_path / "list.csv", index=False)
    lp.record(tmp_path, ["1", "+110", "250"])
    lp.record(tmp_path, ["2", "-110", "50"])
    assert lp.record(tmp_path, ["3", "gone"]) == "3 checked: 1 at the listed price or better, 1 still fit the rule, 1 gone. Median largest bet: $150."
    assert lp.record(tmp_path, ["2", "-105"]).startswith("3 checked: 2 at the listed price")  # a second check replaces the first
    with pytest.raises(ValueError, match="no price number 9"):
        lp.record(tmp_path, ["9", "gone"])


def test_saved_answers_are_read_back_oldest_first(tmp_path):
    for name, dk in (("20270103T1159", 2.1), ("20270103T1155", 2.0)):
        (tmp_path / f"e1_{name}.json.gz").write_bytes(gzip.compress(json.dumps(event(dk=dk, updated="2027-01-03T11:54:00Z")).encode()))
    (tmp_path / "e1_20270103T1150.json.gz").write_bytes(gzip.compress(json.dumps({**event(), "bookmakers": []}).encode()))
    (tmp_path / "e2_20270103T1150.json.gz").write_bytes(b"another game")
    b = lp.looks(tmp_path, "e1")
    assert len(b) == 2 and lp.gaps(event(), NOW, b)["why"].tolist() == ["book moved"]
