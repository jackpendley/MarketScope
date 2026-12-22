"""MS-094 crossed prices and Pinnacle leans (PREREGISTRATION.md Addendum AC). Synthetic prices only."""

import pandas as pd
import pytest

from marketscope_research import arizona_value as av
from marketscope_research import cross_market as cm
from marketscope_research import run_arizona_value as run
from tests.test_cross_market import ladder, rows

KICK = pd.Timestamp("2026-10-18T17:00Z")
T0 = "2026-10-16T12:00Z"


def cands(*groups):
    return av.Board(cm.book_candidates(ladder(*groups)))


def limited(rs, limit):
    return [{**r, "limit": limit} for r in rs]


SHARP_EVEN = rows("pinnacle", "spreads", -3.0, 1.95, 1.95, T0)


def test_fair_uses_only_sharp_books_at_the_exact_line():
    c = cands(SHARP_EVEN, rows("circasports", "spreads", -3.5, 2.1, 1.8, T0), rows("bet365", "spreads", -3.0, 3, 1.4, T0))
    assert av.fair(c, "spreads", -3.0, KICK) == pytest.approx(0.5)
    assert av.fair(c, "spreads", -3.5, KICK) < 0.5
    assert av.fair(c, "spreads", -4.0, KICK) is None


def test_crossed_takes_the_best_price_once_and_scores_it_at_the_close():
    c = cands(SHARP_EVEN, rows("draftkings", "spreads", -3.0, 1.91, 1.91, T0),
              rows("bet365", "spreads", -3.0, 2.06, 1.80, T0),
              # Pinnacle moves toward home late: the price was worth more than it looked.
              rows("pinnacle", "spreads", -3.0, 1.80, 2.12, "2026-10-18T16:30Z"))
    (p,), errors = av.crossed(c, KICK)
    assert (p["book"], p["side"], p["h"], errors) == ("bet365", "home", 48, 0)
    assert p["value_d"] == pytest.approx(0.03) and p["value"] > p["value_d"]
    assert av.crossed(c, KICK, min_edge=0.04)[0] == []


def test_prices_that_do_not_count():
    def home(book_rows, market="spreads"):
        got, err = av.offers(cands(SHARP_EVEN, book_rows), market, "home", KICK - pd.Timedelta(hours=24))
        return len(got), err
    assert home(rows("bet365", "spreads", -3.0, 2.06, 1.80, T0)) == (1, 0)
    assert home(rows("bet365", "spreads", -3.0, 2.30, 1.70, T0)) == (0, 1)  # 15% edge: an error, counted
    assert home(rows("bet365", "spreads", -7.0, 2.00, 1.86, T0)) == (0, 0)  # 4 points from Pinnacle
    # The price goes within five minutes.
    gone = rows("bet365", "spreads", -3.0, 2.06, 1.80, T0) + rows("bet365", "spreads", -3.0, 1.95, 1.90,
                                                                   "2026-10-17T17:03Z")
    assert home(gone) == (0, 0)
    # The book kept updating its total for days while this spread stood still: a dead market.
    dead = rows("bet365", "spreads", -3.0, 2.06, 1.80, "2026-10-14T12:00Z") + rows("bet365", "totals", 44.5, 1.9, 1.9,
                                                                                    "2026-10-17T12:00Z")
    assert home(dead) == (0, 0)


def test_exchanges_pay_fees_and_stay_out_of_the_primaries():
    at = KICK - pd.Timedelta(hours=24)
    c = cands(SHARP_EVEN, rows("kalshi", "spreads", -3.0, 2.06, 1.85, T0))
    assert av.offers(c, "spreads", "home", at)[0] == []
    (o,), _ = av.offers(c, "spreads", "home", at, av.BOOKS + av.EXCHANGES)
    assert o.decimal == 2.06 and o.net == pytest.approx(av.net_decimal("kalshi", 2.06)) and o.net < 2.0
    assert av.net_decimal("prophetx", 2.0) == pytest.approx(1.98)


def test_lean_needs_the_move_the_window_and_the_limit():
    before = limited(rows("pinnacle", "spreads", -3.0, 1.95, 1.95, T0), 1000.0)
    def lean(at, limit, d1=1.87, d2=2.04):
        return av.first_lean(cands(before, limited(rows("pinnacle", "spreads", -3.0, d1, d2, at), limit)), "spreads", KICK)
    t, side, rise = lean("2026-10-18T12:00Z", 1000.0)
    assert (t, side) == (pd.Timestamp("2026-10-18T12:00Z"), "home") and rise > 0.015
    assert lean("2026-10-18T12:00Z", 500.0) is None            # limit cut
    assert lean("2026-10-18T12:00Z", 1000.0, 1.93, 1.97) is None  # too small
    assert lean("2026-10-18T16:55Z", 1000.0) is None           # under 10 minutes to kickoff
    assert lean("2026-10-18T12:00Z", 1000.0, 2.04, 1.87)[1] == "away"


def test_lean_position_is_taken_five_minutes_after_the_move():
    c = cands(limited(SHARP_EVEN, 1000.0),
              limited(rows("pinnacle", "spreads", -3.0, 1.87, 2.04, "2026-10-18T12:00Z"), 1000.0),
              rows("betmgm", "spreads", -3.0, 1.95, 1.87, T0),
              rows("bet365", "spreads", -3.0, 2.00, 1.83, T0),
              rows("bet365", "spreads", -3.0, 1.85, 2.0, "2026-10-18T12:03Z"))  # already moved
    (p,) = av.leans(c, KICK)
    assert (p["book"], p["side"]) == ("betmgm", "home")
    assert p["decided_at"] == pd.Timestamp("2026-10-18T12:05Z")


def test_kaunitz_counts_suppliers_once_and_needs_a_big_outlier():
    pin = rows("pinnacle", "moneyline", 0, 1.98, 1.98, T0)
    def bets(best, *books):
        prices = [rows(b, "moneyline", 0, 1.91, 1.91, T0) for b in books]
        return av.kaunitz(cands(pin, rows("bet365", "moneyline", 0, best, 1.75, T0), *prices), KICK)
    big = bets(2.25, "draftkings", "fanduel", "betmgm")
    assert {b["book"] for b in big[0]} == {"bet365"} and big[1] == 4
    assert bets(2.02, "draftkings", "fanduel", "betmgm")[0] == []
    # Three of these four share one supplier: only two opinions.
    assert bets(2.25, "betrivers", "ballybet", "desertdiamond")[1] == 0


def test_hold_compares_only_the_same_line():
    c = cands(SHARP_EVEN, rows("draftkings", "spreads", -3.0, 1.95, 1.87, T0),
              rows("fanduel", "spreads", -3.0, 1.87, 1.95, T0), rows("betmgm", "spreads", -3.5, 2.0, 1.83, T0),
              rows("pinnacle", "spreads", -3.5, 2.02, 1.88, T0))
    hs = av.holds(c, KICK)
    assert len(hs) == 4 and hs[0]["hold"] == pytest.approx(2 / 1.95 - 1)


# --- the runner's joins ------------------------------------------------------------------------------------

EVENTS = pd.Series({"f1": "e1"})


def position(**over):
    return {"event_id": "f1", "market": "spreads", "side": "away", "book": "thescore", "line": -3.0, "price": -105,
            "net": 1.95, "decided_at": KICK - pd.Timedelta(hours=24), **over}


def test_seen_compares_the_same_line_and_price_from_the_sides_view():
    obs = pd.DataFrame([{"event_id": "e1", "bookmaker_key": "espnbet", "market_type": "spreads", "selection": "AWAY",
                         "point": 3.0, "american_price": -105, "observed_at": KICK - pd.Timedelta(hours=22)}])
    d = pd.DataFrame([position(), position(price=-110), position(line=-3.5), position(book="bet365"),
                      position(decided_at=KICK - pd.Timedelta(hours=48))])
    assert run.seen(d, obs, EVENTS).tolist() == [True, False, False, pd.NA, pd.NA]


def test_price_check_looks_only_inside_the_window_the_price_stood():
    at = KICK - pd.Timedelta(hours=24)
    snap = {"event_id": "e1", "bookmaker_key": "espnbet", "market_type": "spreads", "selection": "AWAY", "point": 3.0}
    obs = pd.DataFrame([{**snap, "american_price": -120, "observed_at": at + pd.Timedelta(hours=1)},
                        {**snap, "american_price": -105, "observed_at": at + pd.Timedelta(hours=2)}])
    d = pd.DataFrame([position(since=at - pd.Timedelta(hours=1), until=at + pd.Timedelta(hours=h), p_fair=0.52)
                      for h in (0.5, 1.5)])
    pc = run.price_check(d, obs, EVENTS)
    assert len(pc) == 1 and not pc["same"][0] and pc["line"][0]
    assert pc["value"][0] == pytest.approx(0.52 * (1 + 100 / 120) - 1)


def test_settle_grades_from_home_points():
    scores = pd.DataFrame([{"event_id": "e1", "margin": 3.0, "points": 44.0}])
    d = pd.DataFrame([position(), position(side="home", line=-2.5), position(side="away", line=-2.5),
                      position(market="totals", side="over", line=43.5), position(market="moneyline", line=0.0)])
    assert run.settle(d, scores, EVENTS).tolist() == pytest.approx([0.0, 0.95, -1.0, 0.95, -1.0])
    assert run.settle(d, scores.assign(margin=float("nan")), EVENTS).isna().all()
