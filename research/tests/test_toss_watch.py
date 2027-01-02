"""MS-187: the coin-toss recorder keeps to its budget, stops when the bet closes, and never mixes teams up."""

import json

import pandas as pd

from marketscope_research import toss_watch as tw

KICKOFF = pd.Timestamp("2027-01-03T18:00:00Z")
GAME = {"id": "e1", "commence_time": KICKOFF.isoformat(), "home_team": "Jacksonville Jaguars", "away_team": "Washington Commanders"}


def body(books=("fanduel",), price=9.0):
    return json.dumps({**GAME, "bookmakers": [{"key": b, "markets": [{"key": tw.MARKET, "last_update": None, "outcomes": [
        {"name": "Yes", "description": "Jayden Daniels", "price": price}, {"name": "Yes", "description": "Travis Etienne", "price": 7.0}]}]} for b in books]}).encode()


class Clock:
    def __init__(self, minutes=-25.0):
        self.t = KICKOFF + pd.Timedelta(minutes=minutes)

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.t += pd.Timedelta(seconds=seconds)


class Feed:
    def __init__(self, clock, closes=None, fails=False):
        self.clock, self.closes, self.fails, self.at = clock, closes, fails, []

    def get(self, path, params):
        self.at.append((KICKOFF - self.clock.t) / pd.Timedelta(minutes=1))
        if self.fails:
            raise RuntimeError("no")
        gone = self.closes is not None and self.at[-1] <= self.closes
        return body(() if gone else ("fanduel",)), 1, 90_000


def run(tmp_path, cap=100, **kw):
    clock = Clock()
    feed = Feed(clock, **kw)
    return tw.watch(feed, [GAME], tmp_path, cap, clock.now, clock.sleep, lambda: None), feed


def test_looks_speed_up_near_the_toss_and_stay_within_a_games_most(tmp_path):
    (spent, looks), feed = run(tmp_path)
    assert feed.at[0] == 20 and min(feed.at) > tw.END and spent == looks["e1"] == len(feed.at) <= tw.MOST_A_GAME
    assert len(list(tmp_path.glob("*.json.gz"))) == spent  # two looks in one minute don't overwrite each other
    assert sum(0 <= x <= 3 for x in feed.at) >= 6


def test_it_stops_at_its_cap_even_when_looks_fail(tmp_path):
    assert run(tmp_path, cap=5)[0][0] == 5
    (spent, _), feed = run(tmp_path, cap=7, fails=True)
    assert spent == 7 and len(feed.at) == 7


def test_it_stops_once_the_bet_has_closed_after_kickoff(tmp_path):
    _, feed = run(tmp_path, closes=0.0)
    assert -2 < min(feed.at) < 0


def test_price_changes_are_split_by_who_received():
    rows = [("fanduel", "jayden daniels", p, lead) for p, lead in ((10.0, 15), (8.0, 1), (5.0, -3))] + [("fanduel", "travis etienne", p, lead) for p, lead in ((7.0, 15), (7.0, 1))]
    d = pd.DataFrame(rows, columns=["book", "key", "price", "lead"]).assign(event="e1", home=GAME["home_team"], away=GAME["away_team"])
    x = tw.changes(d, {"jayden daniels": "WAS", "travis etienne": "JAX"}, {"WAS"}).set_index("key")
    assert x.loc["jayden daniels", "change"] == 0.25 and x.loc["travis etienne", "change"] == 0  # the price after kickoff isn't used
    text = tw.report(d, {"jayden daniels": "WAS", "travis etienne": "JAX"}, {"WAS", "ZZZ"})
    assert "Not in these games: ZZZ." in text and "+25.0%" in text


def test_waiting_follows_the_clock_even_if_the_computer_slept():
    clock, naps = Clock(), []

    def nap(seconds):
        naps.append(seconds)
        clock.sleep(seconds + (600 if len(naps) == 2 else 0))  # asleep for ten minutes during the second nap

    start = clock.t
    tw.rest(620, clock.now, nap)
    assert len(naps) == 2 and max(naps) <= 20 and clock.t - start == pd.Timedelta(seconds=640)
