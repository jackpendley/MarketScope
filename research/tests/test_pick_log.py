"""MS-145: the log of someone else's posted picks. Synthetic posts, players and prices."""

import json

import numpy as np
import pandas as pd
import pytest

from marketscope_research import pick_log as pl

KICK = "2027-01-03T18:00:00Z"
AT = pd.Timestamp("2027-01-03T17:00Z")
POST = str(((int(AT.timestamp() * 1000) - 1288834974657) << 22) + 5)
EVENTS = [{"id": "e1", "home_team": "Synthetic Bears", "away_team": "Synthetic Aces", "commence_time": KICK},
          {"id": "e0", "home_team": "Synthetic Bears", "away_team": "Synthetic Owls", "commence_time": "2026-12-27T18:00:00Z"},
          {"id": "e2", "home_team": "Synthetic Kings", "away_team": "Synthetic Bears", "commence_time": "2027-01-10T18:00:00Z"}]


def prices(at, pinnacle=True, players=20):
    stamp = (pd.Timestamp(at) - pd.Timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    market = lambda key, sides: {"key": key, "last_update": stamp, "outcomes": sides}  # noqa: E731
    yes = lambda who, price: {"name": "Yes", "description": who, "price": price}  # noqa: E731
    crowd = [yes(f"Other Player{chr(97 + i)}", 16.0) for i in range(players - 1)]
    books = [{"key": k, "markets": [market("player_1st_td", [yes("Synthetic Star", p), *crowd])]} for k, p in (("draftkings", 10.0), ("fanduel", 12.0), ("betrivers", 15.0))]
    if pinnacle:
        books.append({"key": "pinnacle", "markets": [market("player_anytime_td", [yes("Synthetic Star", 2.4), {"name": "No", "description": "Synthetic Star", "price": 1.6}]),
                      market("totals", [{"name": "Over", "price": 1.9, "point": 45.0}, {"name": "Under", "price": 1.9, "point": 45.0}])]})
    return {**EVENTS[0], "bookmakers": books}


class Fake:
    def __init__(self, **kw):
        self.asked, self.kw = [], kw

    def get(self, path, params):
        p = dict(params)
        self.asked.append((path, p["date"]))
        data = EVENTS if path == "/events" else prices(p["date"], **self.kw)
        return json.dumps({"timestamp": p["date"], "data": data}).encode(), 1 if path == "/events" else 30, 9000


def test_a_post_holds_its_time():
    for text in (POST, f"https://x.com/someone/status/{POST}", f"https://x.com/someone/status/{POST}?s=20"):
        assert pl.posted_at(text) == (POST, AT)
    with pytest.raises(ValueError):
        pl.posted_at("https://x.com/someone")


def test_the_next_game_of_the_named_team():
    assert pl.next_game(EVENTS, "bears", AT)["id"] == "e1"
    for team in ("lions", "synthetic wolves"):
        with pytest.raises(ValueError):
            pl.next_game(EVENTS, team, AT)
    same = [EVENTS[0], {**EVENTS[0], "id": "e9", "home_team": "Synthetic Cubs"}]
    with pytest.raises(ValueError):
        pl.next_game(same, "synthetic", AT)


def test_add_uses_the_prices_at_the_post_and_asks_once(tmp_path):
    c = Fake()
    row, spent = pl.add(tmp_path, c, "Synthetic Star", 1200, 1, POST, "Bears")
    assert spent == 31 and c.asked[1] == ("/events/e1/odds", "2027-01-03T17:00:00Z")
    r = pl.TD_RULE
    any_ = 1 / 2.4 - r["margin_share"] * (1 / 2.4 + 1 / 1.6 - 1)
    lam, every = -np.log(1 - any_), 45 * r["touchdowns_per_point"]
    assert row["pinnacle"] == pytest.approx(r["scale"] * lam / every * (1 - np.exp(-every)), rel=1e-5)
    each = [p ** -pl.POWER / (p ** -pl.POWER + 19 * 16 ** -pl.POWER) for p in (10, 12, 15)]
    assert row["books"] == pytest.approx(np.median(each), rel=1e-5)
    assert (row["best"], row["best_book"]) == (12.0, "fanduel")  # BetRivers pays more but isn't one of the owner's books
    with pytest.raises(ValueError):
        pl.add(tmp_path, c, "Synthetic Star", 1200, 1, POST, "Bears")
    assert len(c.asked) == 2


def test_posts_from_before_the_log_are_refused(tmp_path):
    old = str((int(pd.Timestamp("2026-12-26T18:00Z").timestamp() * 1000) - 1288834974657) << 22)
    c = Fake()
    with pytest.raises(ValueError):
        pl.add(tmp_path, c, "Synthetic Star", 1200, 1, old, "Bears")
    assert not c.asked


def test_the_close_waits_for_kickoff_and_is_filled_once(tmp_path):
    c = Fake()
    pl.add(tmp_path, c, "Synthetic Star", 1200, 1, POST, "Bears")
    assert pl.close(tmp_path, c, pd.Timestamp("2027-01-03T17:59Z")) == (0, 0)
    assert pl.close(tmp_path, c, pd.Timestamp("2027-01-03T18:01Z")) == (1, 30)
    assert c.asked[-1][1] == "2027-01-03T17:45:00Z"
    assert pl.close(tmp_path, c, pd.Timestamp("2027-01-04T18:01Z")) == (0, 0)


def test_without_pinnacle_the_other_books_are_used_and_a_short_list_is_not(tmp_path):
    row, _ = pl.add(tmp_path, Fake(pinnacle=False), "Synthetic Star", 1200, 2, POST, "Bears")
    assert np.isnan(row["pinnacle"]) and row["books"] > 0
    d = pl.read(tmp_path)
    d["result"] = "won"
    text = pl.report(d)
    assert " *" in text and "1-0, +24.0 units" in text and "too few games" in text
    assert pl.valued(d)["value"].iloc[0] == pytest.approx(row["books"] * 13 - 1)
    short = pl.fair({"timestamp": AT.isoformat(), "data": prices(AT, pinnacle=False, players=10)}, "synthetic star")
    assert np.isnan(short["books"]) and short["best"] == 12.0
    empty = pl.fair({"timestamp": AT.isoformat(), "data": {**EVENTS[0], "bookmakers": []}}, "synthetic star")
    assert np.isnan(empty["books"]) and np.isnan(empty["pinnacle"])


def test_each_account_has_its_own_log(tmp_path):
    assert pl.log_folder(tmp_path, None) == tmp_path / "picks"
    assert pl.log_folder(tmp_path, "second") == tmp_path / "picks-second"
    with pytest.raises(ValueError):
        pl.log_folder(tmp_path, "../other")
