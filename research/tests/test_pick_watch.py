"""Synthetic posts, players and prices."""

import json

import pandas as pd
import pytest

from marketscope_research import pick_watch as w

NOW = pd.Timestamp("2027-01-03T17:30Z")


def picks(text):
    return [(p.player, p.market, round(w.lp.american(p.price) and p.price, 2), p.units, p.team, p.book) for p in w.read_post(text)]


def test_the_first_accounts_format():
    text = "1st Touchdown Scorers\n\n1 o’clocks:\nAl Synthetic +1100 (1u)\nT.J. Made-Up III +275 (3u)\n\nSeason: 1-2 (+3.0u)\n\nBest lines:\nSynthetic +1200 (Some Book)"
    assert picks(text) == [("Al Synthetic", "first", 12.0, 1.0, None, None), ("T.J. Made-Up III", "first", 3.75, 3.0, None, None)]


def test_the_second_accounts_format():
    text = ("Sunday plays!\n1.25U Al Synthetic (LAR) +1150 via BetMGM 1U Bo Made-Up (TAM) +2800 via DraftKings\n0.5U Cy Invented first Jets team TD scorer +5000 via BetMGM\n"
            "1U Di Invented anytime TD scorer +1400 via BetRivers\n1U Ed Invented, played at +1500 via DraftKings, best line now is +1400 via DraftKings")
    assert picks(text) == [("Al Synthetic", "first", 12.5, 1.25, "LA", "BetMGM"), ("Bo Made-Up", "first", 29.0, 1.0, "TB", "DraftKings"),
                           ("Cy Invented", "team_first", 51.0, 0.5, None, "BetMGM"), ("Ed Invented", "first", 16.0, 1.0, None, "DraftKings")]


def test_headings_decide_the_bets_below_them():
    text = "First Team TD scorers (all via BetMGM):\n0.5U Al Synthetic (CAR) +1100 1U Bo Made-Up (SEA) +1300\n1U Cy Invented Titans +1200\nAnytime TD Scorer:\n1U Di Invented (ATL) +1400 via BetRivers"
    assert picks(text) == [("Al Synthetic", "team_first", 12.0, 0.5, "CAR", "BetMGM"), ("Bo Made-Up", "team_first", 14.0, 1.0, "SEA", "BetMGM"), ("Cy Invented", "team_first", 13.0, 1.0, "TEN", "BetMGM")]


@pytest.mark.parametrize("text", ["Live play\n1U Al Synthetic +800 via FanDuel", "1U Al Synthetic 3rd TD scorer +1300 via FanDuel", "1U Al Synthetic next TD scorer +900 via FanDuel",
                                  "0.25U Panthers D/ST +17000 via DraftKings", "Hit a +500 today", "I had Al Synthetic +950 all day"])
def test_other_bets_and_talk_are_left_out(text):
    assert w.read_post(text) == []


def test_long_prices_need_a_bigger_gap():
    assert w.worth(0.10, 10.5) == pytest.approx(0.05)
    assert w.worth(0.08, 13.0) < 0 < w.worth(0.08, 20.0)
    for fair in (0.3, 0.12, 0.096, 0.095, 0.08, 0.02):
        low = w.lowest(fair)
        assert w.worth(fair, low + 1e-9) >= w.WORTH - 1e-9
        assert w.worth(fair, low * 0.99) < w.WORTH


def test_a_misspelled_name_finds_its_one_player():
    teams = {"trevor synthetic": "JAX", "tyler synthetic": "MIA", "bo madeup": "SEA"}
    assert w.spelled(w.Pick("Trevor Synthetci", "first", 20.0, 1.0), teams).player == "Trevor Synthetic"
    assert w.spelled(w.Pick("Someone Else", "first", 20.0, 1.0), teams).player == "Someone Else"
    assert w.spelled(w.Pick("Trevor Synthetci", "first", 20.0, 1.0, "MIA"), teams).player != "Trevor Synthetic"


class FakeStore:
    def __init__(self):
        self.rows, self.state, self.closed = [], {}, {}

    def last(self, account): return self.state.get(account)
    def spent(self, now): return 0
    def seen(self, account, last, credits, now): self.state[account] = last or self.state.get(account)
    def teams(self): return {"al synthetic": "KC"}
    def closing(self, now): return []
    def open(self, now): return [(7, "f2", "Al Synthetic", "first", 10.0)] if self.rows else []
    def update(self, pick, p, now): self.updated = (pick, p["alert"])
    def add(self, account, post, game, pick, p, now): self.rows.append((account, post, game, pick.player, pick.market, p["alert"]))

    def games(self, now):
        return [{"id": "g1", "feed": "f1", "home": "DEN", "away": "LV", "lead": pd.Timedelta(hours=1)}, {"id": "g2", "feed": "f2", "home": "KC", "away": "LAC", "lead": pd.Timedelta(hours=5)}]


class FakeClient:
    def __init__(self): self.asked = []

    def get(self, path, params):
        self.asked.append(path)
        return json.dumps({"id": path}).encode(), 4, 100


def test_a_look_prices_each_game_once_and_keeps_its_place(monkeypatch):
    monkeypatch.setattr(w, "priced", lambda event, pick, now, teams: {"fair": 0.1, "best": 12.0, "book": "fanduel", "lowest": 10.5, "alert": pick.market == "first"})
    store, client = FakeStore(), FakeClient()

    class Posts:
        def since(self, account, last, now):
            if account == "down" or last:
                return []
            return [{"id": "2139000000000000000", "text": "1U Al Synthetic +900 via FanDuel"}, {"id": "2139000000000000001", "text": "1U Al Synthetic first team TD scorer +500 via FanDuel"}]

    found = w.look(store, Posts(), client, ["one", "down"], NOW)
    assert found == {"posts": 2, "picks": 2, "unplaced": 0, "alerts": 2, "credits": 4}
    assert store.updated == (7, True)
    assert client.asked == ["/events/f2/odds"]
    assert store.rows == [(1, "2139000000000000000", "g2", "Al Synthetic", "first", True), (1, "2139000000000000001", "g2", "Al Synthetic", "team_first", False)]
    assert store.state[1] == "2139000000000000001"
    assert w.look(store, Posts(), client, ["one", "down"], NOW)["posts"] == 0


def test_the_monthly_limit_stops_paid_calls():
    client = FakeClient()
    assert w.Prices(client, 3).game("f1") is None and client.asked == []
    p = w.Prices(client, 4)
    assert p.game("f1") and p.game("f1") and p.game("f2") is None and len(client.asked) == 1


def test_results_come_from_the_plays():
    pbp = pd.DataFrame([("g1", 0.0, None, None), ("g1", 1.0, "SEA", "id-b"), ("g1", 1.0, "KC", "id-a")], columns=["game_id", "touchdown", "td_team", "td_player_id"])
    snaps = ["Al Synthetic|id-a|KC", "Bo Made-Up|id-b|SEA"]
    d = pd.DataFrame([(1, "al synthetic", "first", "g1", 2026, snaps), (2, "al synthetic", "team_first", "g1", 2026, snaps), (3, w.player_key("Bo Made-Up"), "first", "g1", 2026, snaps),
                      (4, "cy invented", "first", "g1", 2026, snaps), (5, "al synthetic", "first", "g2", 2026, snaps), (6, "al synthetic", "first", "g1", 2026, [])], columns=["id", "key", "market", "game_id", "season", "snaps"])
    assert w.graded(d, pbp) == {1: "lost", 2: "won", 3: "won", 4: "void"}
