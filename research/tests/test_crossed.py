"""MS-174: crossed prices (Addendum BM). All prices, players and results here are synthetic."""

import json
import gzip

import numpy as np
import pandas as pd
import pytest

from marketscope_research import check_crossed as cc
from marketscope_research import crossed as cr
from marketscope_research import crossed_exchanges as ce
from marketscope_research import run_crossed as rc
from marketscope_research import small_markets as sm
from marketscope_research.lake import exchange_props as ep

GAME, KICK = "2023_06_AAA_BBB", pd.Timestamp("2023-10-15T17:00Z")
WHO = "Synthetic Player"
REC = "player_receptions"
SIDES = {"h2h_h1": ("HOME", "AWAY"), "spreads_h1": ("HOME", "AWAY"), "alternate_spreads": ("HOME", "AWAY"), "player_anytime_td": ("YES", "NO")}


def pair(h, book, one, two, market=REC, point=4.5, player=WHO):
    a, b = SIDES.get(market, ("OVER", "UNDER"))
    other = -point if point is not None and "spread" in market else point
    player = player if market.startswith("player_") else None
    return [(h, book, market, a, player, point, one), (h, book, market, b, player, other, two)]


def quoted(rows, late=0):
    d = pd.DataFrame(rows, columns=["h", "book", "market", "side", "player", "point", "price"])
    at = KICK - pd.to_timedelta(d.pop("h"), unit="h")
    d = d.assign(game_id=GAME, at=at, updated=at - pd.to_timedelta([late if b == "draftkings" else 2 for b in d["book"]], unit="min"))
    return cr.quotes(d, pd.Series({GAME: KICK}))


def result(market=REC, who="synthetic player", n=6.0):
    return pd.DataFrame([(GAME, market, who, n)], columns=["game_id", "market", "who", "result"])


# --- the rule -------------------------------------------------------------------------------------------------------------

def test_worked_example():
    # Over at 2.10 and Pinnacle's under at 2.00: 1 / (0.47619 + 0.5) - 1 = 2.44%.
    b = cr.bets(quoted(pair(24, "pinnacle", 1.85, 2.00) + pair(24, "draftkings", 2.10, 1.75)))
    assert b[["book", "side1", "line", "price", "opposite"]].values.tolist() == [["draftkings", True, 4.5, 2.10, 2.00]]
    assert b["locked"].iloc[0] == pytest.approx(1 / (1 / 2.1 + 1 / 2) - 1)


@pytest.mark.parametrize("mine,opposite,found", [
    (2.00, 2.00, False),  # break-even
    (1.40, 3.50, False), (3.50, 1.40, False),  # break-even, but not in binary
    (2.01, 2.00, True), (2.25, 2.00, True), (2.26, 2.00, False),  # 5.88% and 6.10%
    (1.50, 3.10, True), (1.48, 3.20, False), (5.00, 1.27, True), (5.10, 1.26, False)])  # -200 to +400
def test_limits(mine, opposite, found):
    q = quoted([(24, "pinnacle", REC, "UNDER", WHO, 4.5, opposite), (24, "fanduel", REC, "OVER", WHO, 4.5, mine)])
    assert len(cr.bets(q)) == found


def test_same_line_same_player_same_look_only():
    pin = pair(24, "pinnacle", 1.85, 2.00)
    assert cr.bets(quoted(pin + pair(24, "draftkings", 2.10, 1.75, point=5.5))).empty
    assert cr.bets(quoted(pin + pair(24, "draftkings", 2.10, 1.75, player="Another Player"))).empty
    assert cr.bets(quoted(pin + pair(6, "draftkings", 2.10, 1.75))).empty
    assert cr.bets(quoted(pin + pair(24, "draftkings", 2.10, 1.75, market="player_reception_yds"))).empty


def test_names_spelled_differently_still_match():
    # The bug in the first exploration: main stats were compared by raw name.
    q = quoted(pair(24, "pinnacle", 1.85, 2.00, player="Kenneth Gainwell") + pair(24, "draftkings", 2.10, 1.75, player="Kenny Gainwell Jr."))
    assert cr.bets(q)["who"].tolist() == ["kenny gainwell"]


def test_only_these_books_and_fresh_quotes():
    pin = pair(24, "pinnacle", 1.85, 2.00)
    assert cr.bets(quoted(pin + pair(24, "betrivers", 2.10, 1.75))).empty
    assert len(cr.bets(quoted(pin + pair(24, "betrivers", 2.10, 1.75)), sm.US)) == 1
    assert cr.bets(quoted(pin + pair(24, "draftkings", 2.10, 1.75), late=21)).empty


def test_first_look_then_largest_then_name_and_a_mistake_is_skipped():
    q = quoted(pair(24, "pinnacle", 1.85, 2.00) + pair(24, "fanduel", 2.06, 1.7) + pair(24, "draftkings", 2.06, 1.7) + pair(24, "betmgm", 2.90, 1.7)
               + pair(6, "pinnacle", 1.85, 2.00) + pair(6, "hardrockbet", 2.20, 1.7))
    b = cr.bets(q)
    assert b[["h", "book", "price"]].values.tolist() == [[24.0, "draftkings", 2.06]]


def test_nothing_after_the_look_is_read():
    early = pair(24, "pinnacle", 1.85, 2.00) + pair(24, "draftkings", 2.10, 1.75)
    late = pair(6, "pinnacle", 1.2, 5.0) + pair(6, "fanduel", 2.12, 1.75) + pair(0.25, "pinnacle", 1.5, 2.6)
    pd.testing.assert_frame_equal(cr.bets(quoted(early)), cr.bets(quoted(early + late)), check_dtype=False)


def test_spreads_use_one_home_line():
    q = quoted(pair(24, "pinnacle", 1.90, 2.00, "alternate_spreads", -3.5) + pair(24, "draftkings", 2.05, 1.8, "alternate_spreads", -3.5) + pair(24, "fanduel", 1.6, 2.4, "alternate_spreads", 3.5))
    assert cr.bets(q)[["book", "side1", "line"]].values.tolist() == [["draftkings", True, -3.5]]


# --- judging ----------------------------------------------------------------------------------------------------------------

def judged(rows, r=None, n=6.0, market=REC, who="synthetic player"):
    q = quoted(rows)
    return cr.settle(cr.bets(q), q, result(market, who, n), r or {}).iloc[0]


BASE = pair(24, "pinnacle", 1.85, 2.00) + pair(24, "draftkings", 2.10, 1.75)


def test_value_on_the_same_line():
    x = judged(BASE + pair(0.25, "pinnacle", 1.90, 1.95))
    chance = 0.5 + (1 / 1.90 - 1 / 1.95) / 2
    assert x["value"] == pytest.approx(chance * 2.10 - 1) and x["exact"] == x["value"] and x["real"] == pytest.approx(1.10)


def test_a_moved_line_uses_the_spread_of_results():
    r = {REC: np.linspace(0, 2, 2001)}  # results fall evenly from 0 to twice the line
    x = judged(BASE + pair(0.25, "pinnacle", 1.90, 1.90, point=5.0), r)  # an even chance at 5.0
    assert np.isnan(x["exact"]) and x["listed"]
    assert x["value"] == pytest.approx((1 - 0.45) * 2.10 - 1, abs=1e-3)  # P(result > 4.5) = 1 - 4.5 / 10


def test_a_moved_spread_shifts_by_points():
    r = np.linspace(-20, 20, 4001)
    assert cr.shifted(0.5, -3.5, -3.5, r) == pytest.approx(0.5, abs=1e-3)
    assert cr.shifted(0.5, -3.5, -1.5, r) == pytest.approx(0.55, abs=1e-3)  # two more points for the home side, of 40
    assert cr.shifted(0.5, -3.5, -5.5, r) == pytest.approx(0.45, abs=1e-3)


def test_no_value_when_the_market_is_gone_or_the_bet_is_at_the_last_look():
    gone = judged(BASE)
    assert np.isnan(gone["value"]) and not gone["listed"] and gone["real"] == pytest.approx(1.10)
    last = judged(pair(0.25, "pinnacle", 1.85, 2.00) + pair(0.25, "draftkings", 2.10, 1.75))
    assert np.isnan(last["value"]) and last["real"] == pytest.approx(1.10)


def test_push_and_void():
    whole = pair(24, "pinnacle", 1.85, 2.00, point=6.0) + pair(24, "draftkings", 2.10, 1.75, point=6.0)
    assert judged(whole)["real"] == 0
    assert np.isnan(judged(BASE, who="someone else")["real"])


def test_spread_of_results_is_kept_by_market():
    q = quoted(pair(0.25, "pinnacle", 1.9, 1.9, point=5.0) + pair(0.25, "pinnacle", 1.9, 1.9, "alternate_spreads", -3.0))
    r = cr.spread_out(q, pd.concat([result(n=7.0), result("alternate_spreads", "", 10.0)]))
    assert r[REC].tolist() == [1.4] and r["alternate_spreads"].tolist() == [7.0]


# --- checks and the runner ---------------------------------------------------------------------------------------------------

def test_still_there_needs_the_same_line_and_price():
    q = quoted(BASE + pair(12, "draftkings", 2.10, 1.75))
    assert cr.still_there(cr.bets(q), q).tolist() == [True]
    for after in (pair(12, "draftkings", 2.05, 1.75), pair(12, "draftkings", 2.10, 1.75, point=5.5), pair(6, "draftkings", 2.10, 1.75)):
        q = quoted(BASE + after)
        assert cr.still_there(cr.bets(q), q).tolist() == [False]


def test_american_behind_a_rounded_decimal():
    assert cr.american(np.array([1.91, 1.87, 2.15, 1.5, 1.95])) == pytest.approx([1 + 100 / 110, 1 + 100 / 115, 2.15, 1.5, 1 + 100 / 105])


def test_final_waits_for_every_earlier_run(tmp_path):
    assert rc.waiting(tmp_path) == list(rc.BEFORE)
    for f in rc.BEFORE.values():
        (tmp_path / f).write_text("{}")
    assert rc.waiting(tmp_path) == []


def test_final_refuses_early_and_twice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["run_crossed", "--final", "--out", str(tmp_path / "x.md")])
    monkeypatch.setattr(rc, "waiting", lambda: ["the final test"])
    with pytest.raises(SystemExit):
        rc.main()
    assert "the final test must run first" in capsys.readouterr().err
    monkeypatch.setattr(rc, "waiting", lambda: [])
    monkeypatch.setattr(rc, "RECORD", tmp_path / "record.json")
    rc.RECORD.write_text("{}")
    with pytest.raises(SystemExit):
        rc.main()
    assert "already been run once" in capsys.readouterr().err


# --- the second calculation ----------------------------------------------------------------------------------------------------

def test_second_calculation_reads_raw_answers_and_agrees(tmp_path):
    kick = "2023-10-15T17:00:00Z"
    taken = {"24": "2023-10-14T16:55:40Z", "0.25": "2023-10-15T16:40:40Z"}

    def market(key, last, *offers):
        return {"key": key, "last_update": last, "outcomes": [{"name": a, "description": w, "price": p, "point": x} for a, w, p, x in offers]}

    for h, at in taken.items():
        books = [{"key": "pinnacle", "markets": [market(REC, at, ("Over", "Kenneth Gainwell (BBB)", 1.85, 4.5), ("Under", "Kenneth Gainwell (BBB)", 2.0, 4.5), ("Under", "Kenneth Gainwell (BBB)", 2.4, 4.5))]}]
        if h == "24":
            books.append({"key": "draftkings", "markets": [market(REC, at, ("Over", "Kenny Gainwell", 2.1, 4.5), ("Under", "Kenny Gainwell", 1.75, 4.5))]})
        d = tmp_path / "raw/props/2023"
        d.mkdir(parents=True, exist_ok=True)
        body = {"timestamp": at, "data": {"commence_time": kick, "home_team": "Home Team", "away_team": "Away Team", "bookmakers": books}}
        (d / f"{GAME}_{h}h.json.gz").write_bytes(gzip.compress(json.dumps(body).encode()))
    one = {"game_id": GAME, "player_id": "p1", "position": "RB", "player_display_name": "Kenny Gainwell Jr.", "receiving_yards": 30, "rushing_yards": 0, "passing_yards": 0, "carries": 0, "attempts": 0, "completions": 0, "passing_tds": 0, "receptions": 6}
    pd.DataFrame([one]).to_parquet(tmp_path / "stats_player_week_2023.parquet")
    pd.DataFrame([{"game_id": GAME, "player": "Kenneth Gainwell", "offense_snaps": 20}]).to_parquet(tmp_path / "snap_counts_2023.parquet")
    play = {"game_id": GAME, "receiver_player_id": "p1", "receiving_yards": 30.0, "complete_pass": 1.0, "td_player_id": "p1", "touchdown": 1.0, "home_score": 20, "away_score": 17, "qtr": 1, "total_home_score": 7, "total_away_score": 0}
    pd.DataFrame([play]).to_parquet(tmp_path / "play_by_play_2023.parquet")
    b = cc.run(tmp_path, tmp_path, (2023,))
    assert b[["who", "h", "book", "opposite"]].values.tolist() == [["kenny gainwell", 24.0, "draftkings", 2.0]]  # the doubled 2.40 is ignored
    assert b["real"].iloc[0] == pytest.approx(1.10)
    assert b["exact"].iloc[0] == pytest.approx((0.5 + (1 / 1.85 - 1 / 2.0) / 2) * 2.1 - 1)
    with pytest.raises(ValueError):
        cc.run(tmp_path, tmp_path, (2025,))


# --- exchanges ---------------------------------------------------------------------------------------------------------------------

def test_exchange_confirms_only_with_money_and_after_fees():
    b = pd.DataFrame({"price": [2.10, 2.10, 2.10], "ex250": [2.0, 1.85, np.nan]})
    assert ce.confirmed(b, 250.0).tolist() == ["yes", "no", "none"]


def test_exchange_state_at_each_look():
    e = lambda day, price, active=True, limit=300: {"createdAt": f"2026-10-{day}T12:00:00.000Z", "price": price, "active": active, "limit": limit}  # noqa: E731
    answer = {"bookmakers": {"kalshi": {"markets": {"7": {"outcomes": {"8": {"players": {"0": [e(20, 9)], "55": [e(20, 1.9), e(24, 2.1), e(25, 2.2, False)]}}}}}}}}
    got = ep.at_looks(answer, {(7, 8): ("receptions", 4.5, "over")}, pd.Timestamp("2026-10-25T17:00Z"))
    assert [(r[1], r[5], r[6], r[7]) for r in got] == [("55", 24.0, 2.1, 300.0), ("55", 12.0, 2.1, 300.0), ("55", 6.0, 2.1, 300.0)]


def test_player_stats_on_an_exchange():
    kick = pd.Timestamp("2026-10-25T17:00Z")
    row = lambda book, side, hours, price: (book, "55", "receptions", 4.5, side, kick - pd.Timedelta(hours=hours), price, True)  # noqa: E731
    d = pd.DataFrame([row("pinnacle", "over", 25, 1.85), row("pinnacle", "under", 25, 2.0), row("draftkings", "over", 25, 2.1), row("draftkings", "under", 25, 1.75),
                      row("draftkings", "over", 20, 1.8), row("pinnacle", "over", 1, 1.9), row("pinnacle", "under", 1, 1.95)], columns=["book", "player_id", "stat", "line", "side", "at", "price", "active"])
    ex = pd.DataFrame([("novig.us", "55", "receptions", 4.5, "under", 24.0, 2.0, 400.0), ("prophetx", "55", "receptions", 4.5, "under", 24.0, 2.2, 50.0),
                       ("novig.us", "55", "receptions", 4.5, "under", 12.0, 9.0, 9000.0)], columns=ep.COLUMNS)
    b = ce.props_game(d, ex, kick)
    assert b[["h", "book", "side", "ex250"]].values.tolist() == [[24.0, "draftkings", "over", 2.0]] and b["ex1000"].isna().all()
    assert b["value"].iloc[0] == pytest.approx((0.5 + (1 / 1.9 - 1 / 1.95) / 2) * 2.1 - 1)
