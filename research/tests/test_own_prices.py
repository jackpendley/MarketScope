"""MS-146: AD-1 on our own snapshots (Addenda AD, AY). Synthetic prices only."""

import pandas as pd
import pytest

from marketscope_research import own_prices as op
from tests.test_cross_market import ladder, rows

KICK = pd.Timestamp("2027-01-03T18:00Z")
NOW = KICK - pd.Timedelta(hours=30)
GAMES = pd.DataFrame({"event_id": ["e"], "week": [17], "game_type": ["REG"], "kickoff": [KICK], "margin": [4.0], "points": [40.0]})


def quote(feed, home, away, line=-3.0, at=NOW, age=5, market="spreads", event="e"):
    names, points = {"spreads": (("home", "away"), (line, -line)), "totals": (("over", "under"), (line, line)),
                     "h2h": (("home", "away"), (None, None))}[market]
    return [{"event_id": event, "feed": feed, "market": market, "side": s, "point": p, "american_price": a, "observed_at": at,
             "bookmaker_updated_at": at - pd.Timedelta(minutes=age)} for s, p, a in zip(names, points, (home, away))]


def ready(*groups, games=GAMES):
    return op.prepare(pd.DataFrame([r for g in groups for r in g]).astype({"point": float}), games)


def found(*groups, **kw):
    return op.positions(ready(*groups), **kw)


PIN = quote("pinnacle", -105, -105)


def test_a_planted_price_is_found_once_at_its_first_snapshot():
    later = NOW + pd.Timedelta(hours=6)
    d, errors = found(PIN, quote("draftkings", 104, -125), quote("fanduel", 106, -128), quote("espnbet", -110, -110),
                      quote("pinnacle", -105, -105, at=later), quote("draftkings", 109, -130, at=later))
    (r,) = d.itertuples()
    assert (r.book, r.side, r.line, r.decided_at, errors) == ("fanduel", "home", -3.0, NOW, 0)
    assert r.value_d == pytest.approx(0.03)


def test_the_away_side_is_valued_at_the_home_line():
    d, _ = found(PIN, quote("draftkings", -125, 104))
    assert (d["side"][0], d["line"][0]) == ("away", -3.0)
    assert found(PIN, quote("draftkings", -125, 104, line=3.0))[0].empty


@pytest.mark.parametrize("offer", [
    quote("draftkings", -103, -103),                      # worth less than 1%
    quote("draftkings", 104, -125, line=-3.5),            # another line
    quote("draftkings", 104, -125, age=25 * 60),          # the book's quote is more than a day old
    quote("draftkings", 104, -125, at=NOW + pd.Timedelta(hours=1)),  # no Pinnacle in that snapshot
    quote("kalshi", 104, -125),                           # reported beside, never part of the test
])
def test_what_does_not_count(offer):
    assert found(PIN, offer)[0].empty


def test_errors_old_pinnacle_and_the_window():
    good = quote("draftkings", 104, -125)
    d, errors = found(PIN, quote("draftkings", 125, -150))
    assert d.empty and errors == 1
    assert found(quote("pinnacle", -105, -105, age=61), good)[0].empty
    for wait, n in ((pd.Timedelta(minutes=9), 0), (pd.Timedelta(minutes=10), 1), (pd.Timedelta(days=7), 1), (pd.Timedelta(days=7, minutes=1), 0)):
        t = KICK - wait
        assert len(found(quote("pinnacle", -105, -105, at=t), quote("draftkings", 104, -125, at=t))[0]) == n


def test_long_odds_are_left_out_and_exchange_fees_are_taken():
    assert found(quote("pinnacle", 230, -270, market="h2h"), quote("draftkings", 240, -300, market="h2h"))[0].empty
    (r,) = found(PIN, quote("prophetx", 106, -128), feeds=("prophetx",))[0].itertuples()
    assert r.net == pytest.approx(1 + 1.06 * 0.98) and r.value_d < 0.02  # 3% before the fee


def test_scored_at_the_sharp_close_with_history_next_snapshot_and_result():
    later = NOW + pd.Timedelta(hours=6)
    q = ready(PIN, quote("draftkings", 104, -125), quote("draftkings", 104, -125, at=later), quote("fanduel", 100, -120, at=later))
    d, _ = op.positions(q)
    early = "2026-12-30T12:00Z"
    lad = ladder(rows("pinnacle", "spreads", -3.0, 1.952, 1.952, early), rows("pinnacle", "spreads", -3.0, 1.80, 2.12, "2027-01-03T17:30Z"),
                 rows("pinnacle", "spreads", -3.0, 3.0, 1.3, "2027-01-03T18:00Z"),  # after kickoff: never read
                 rows("draftkings", "spreads", -3.0, 2.04, 1.8, early))
    (r,) = op.score(d, {"e": lad}, GAMES).itertuples()
    assert 0.08 < r.value < 0.12 and r.in_history and r.realized == pytest.approx(1.04)
    assert list(op.stood(d, q)) == [True]
    moved = ladder(rows("pinnacle", "spreads", -3.5, 1.95, 1.95, early), rows("draftkings", "spreads", -3.0, 1.9, 1.9, early))
    (r,) = op.score(d, {"e": moved}, GAMES).itertuples()
    assert pd.isna(r.value) and not r.in_history
    # A three-point win pushes.
    assert op.score(d, {"e": lad}, GAMES.assign(margin=3.0))["realized"][0] == 0


def many(n, value):
    return pd.DataFrame({"event_id": [f"g{i}" for i in range(n)], "value": [value + 0.01 * (-1) ** i for i in range(n)], "value_d": 0.02,
                         "market": "spreads", "side": "home", "book": "draftkings", "kickoff": KICK, "decided_at": NOW, "realized": 0.0,
                         "stood": pd.array([True] * n, dtype="boolean"), "in_history": pd.array([pd.NA] * n, dtype="boolean")})


def test_verdict_needs_enough_positions_and_an_interval_above_zero():
    assert op.verdict(many(28, 0.05))[0].startswith("inconclusive")
    assert op.verdict(many(40, 0.05))[0] == "claim"
    assert op.verdict(many(40, 0.0))[0] == "no claim"
    text = op.report(many(40, 0.05), {"Minimum value 2%": many(3, 0.05)}, 2, "abcdefgh", "now")
    assert "**AD-1:** claim" in text and "40 of 40" in text and "0 of 0" in text
    assert op.verdict(op.score(found(PIN)[0], {}, GAMES))[0].startswith("inconclusive: 0")
