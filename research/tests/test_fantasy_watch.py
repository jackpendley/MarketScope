"""Synthetic games, players and prices."""

import json

import pandas as pd
import pytest

from marketscope_research import fantasy_live as f
from marketscope_research import fantasy_watch as w

NOW = pd.Timestamp("2027-01-03T12:00Z")
YARDS = "player_reception_yds"


def at(minutes):
    return NOW + pd.Timedelta(minutes=minutes)


def test_looks_are_hourly_then_every_ten_minutes():
    assert w.due(at(48 * 60 + 1), NOW) is None and w.due(at(0), NOW) is None
    assert w.due(at(48 * 60), NOW) == 2880 and w.due(at(47 * 60 + 1), NOW) == 2880 and w.due(at(47 * 60), NOW) == 2820
    assert w.due(at(360), NOW) == 360 and w.due(at(351), NOW) == 360 and w.due(at(3), NOW) == 10
    assert len(w.LOOKS) == len(set(w.LOOKS)) == 42 + 36
    assert w.wait([at(365), at(3000)], NOW) == 5 * 60 and w.wait([at(9)], NOW) is None


def test_only_january_has_credits():
    assert w.MOST == {"2027-01": 75_000} and w.COST == 24


def event(line=50.5, app=True, prices=(2.5, 1.6)):
    def market(key, over, under, point):
        return {"key": key, "last_update": "2027-01-03T11:55:00Z", "outcomes": [{"name": n, "description": "Al Synthetic", "point": point, "price": x} for n, x in (("Over", over), ("Under", under))]}

    books = [{"key": b, "markets": [market(YARDS, *prices, 50.5)]} for b in ("pinnacle", "novig")]
    if app:
        books.append({"key": "prizepicks", "markets": [market(YARDS, 1.73, 1.73, line)]})
    return {"away_team": "New Owls", "home_team": "Old Hawks", "commence_time": "2027-01-03T18:00:00Z", "bookmakers": books}


def rows(e):
    return pd.DataFrame(f.read(e), columns=f.COLUMNS)


def test_a_kept_pick_is_followed_after_the_app_moves():
    sides, first = w.kept(rows(event()), [], NOW)
    assert sides == 2 and [(x["side"], x["line"], x["offered"]) for x in first] == [("less", 50.5, True)]
    assert w.kept(rows(event()), first, NOW)[1] == first
    _, later = w.kept(rows(event(line=47.5)), first, NOW)
    gone = next(x for x in later if x["line"] == 50.5)
    assert gone["offered"] is False and gone["chance"] == first[0]["chance"] and gone["same"] == 2
    _, pulled = w.kept(rows(event(app=False)), first, NOW)
    assert len(pulled) == 1 and not pulled[0]["offered"] and pulled[0]["chance"] is not None
    json.dumps(later)


def test_a_followed_pick_stays_when_its_chance_falls():
    _, first = w.kept(rows(event()), [], NOW)
    _, later = w.kept(rows(event(prices=(1.9, 1.9))), first, NOW)
    assert len(later) == 1 and later[0]["offered"] and later[0]["chance"] < w.BAR


class FakeStore:
    def __init__(self, claims=True):
        self.claims, self.saved = claims, []

    def games(self, now):
        return [("e1", "f1", at(100)), ("e2", "f2", at(5000))]

    def claim(self, event, look, now):
        return self.claims

    def followed(self, event):
        return []

    def save(self, *row):
        self.saved.append(row)


class FakeClient:
    def __init__(self, left=90_000, fail=False):
        self.left, self.fail, self.calls = left, fail, 0

    def get(self, path, params):
        self.calls += 1
        if self.fail:
            raise RuntimeError("synthetic")
        return json.dumps(event()).encode(), 21, self.left


def test_a_look_is_claimed_before_it_is_paid_for():
    store, client = FakeStore(), FakeClient()
    assert w.look(store, client, NOW) == {"looks": 1, "picks": 1, "credits": 21, "failed": 0} and store.saved[0][:4] == ("e1", 100, 21, 2)
    idle = FakeClient()
    assert w.look(FakeStore(claims=False), idle, NOW)["looks"] == 0 and idle.calls == 0
    failed = FakeStore()
    assert w.look(failed, FakeClient(fail=True), NOW)["failed"] == 1 and failed.saved == []
    with pytest.raises(SystemExit):
        w.look(FakeStore(), FakeClient(left=4_999), NOW)
