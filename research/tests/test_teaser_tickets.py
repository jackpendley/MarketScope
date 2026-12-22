"""MS-102: a teaser ticket must be a bet that could really have been placed."""

import pandas as pd

from marketscope_research import teaser_tickets as tt

T = pd.Timestamp
WINDOW, LEAD = pd.Timedelta(hours=6, minutes=10), pd.Timedelta(minutes=10)


def legs(*rows):
    return pd.DataFrame([{"strategy": "wong-V0", "game_id": g, "kickoff": T(k), "team": g.upper(), "line": 2.5,
                          "teased": 8.5} for g, k in rows], columns=tt.LEG_COLUMNS)


def games(pairs):
    return [(a.game_id, b.game_id) for a, b in pairs]


THU, SUN1, SUN4 = "2026-11-13T01:15Z", "2026-11-15T18:00Z", "2026-11-15T21:25Z"


def test_due_legs_pair_in_kickoff_order_then_by_team():
    p = tt.pair(legs(("d", SUN4), ("b", SUN1), ("a", SUN1), ("c", SUN1)), T("2026-11-15T16:00Z"), set(), WINDOW, LEAD)
    assert games(p) == [("a", "b"), ("c", "d")]


def test_a_lone_leg_takes_the_weeks_next_leg_at_this_snapshot():
    p = tt.pair(legs(("t", THU), ("b", SUN4), ("a", SUN1)), T("2026-11-12T23:30Z"), set(), WINDOW, LEAD)
    assert games(p) == [("t", "a")]


def test_a_lone_leg_with_no_partner_waits_and_used_or_started_games_never_return():
    assert tt.pair(legs(("t", THU)), T("2026-11-12T23:30Z"), set(), WINDOW, LEAD) == []
    x = legs(("a", SUN1), ("b", SUN1), ("c", SUN4))
    assert games(tt.pair(x, T("2026-11-15T16:00Z"), {"a"}, WINDOW, LEAD)) == [("b", "c")]
    assert tt.pair(x, T("2026-11-15T17:55Z"), set(), WINDOW, LEAD) == []  # only c is still open


def quotes(event, at, home, total=44.0, book=tt.BOOK):
    return [{"event_id": event, "bookmaker_key": book, "market_type": m, "selection": s, "point": p, "price": -110,
             "observed_at": T(at)} for m, s, p in (("spreads", "HOME", home), ("spreads", "AWAY", -home),
                                                   ("totals", "OVER", total), ("totals", "UNDER", total))]


def test_lines_come_from_the_ticket_book_at_or_before_the_snapshot_and_go_stale():
    q = pd.DataFrame(quotes("e1", "2026-11-15T12:00Z", -7.5) + quotes("e1", "2026-11-15T18:00Z", -9.5)
                     + quotes("e2", "2026-11-14T12:00Z", 2.5) + quotes("e3", "2026-11-15T12:00Z", 2.5, book="williamhill_us"))
    s = tt.snapshot_lines(q, T("2026-11-15T12:05Z"))
    assert s.to_dict("records") == [{"event_id": "e1", "home_line": -7.5, "total": 44.0}]


def test_week_tickets_use_each_game_once_per_strategy(monkeypatch):
    monkeypatch.setattr(tt.tm, "select_upcoming", lambda g, engine: pd.DataFrame(
        columns=["game_id", "team", "side", "line", "teased", "p"]))
    g = pd.DataFrame([{"game_id": f"g{i}", "event_id": f"e{i}", "season": 2026, "week": 11, "kickoff": T(k),
                       "home": f"H{i}", "away": f"A{i}", "margin": 3.0} for i, k in enumerate((THU, SUN1, SUN4))])
    snaps = ["2026-11-12T23:30Z", "2026-11-15T16:00Z"]
    q = pd.DataFrame([r for at in snaps for i in range(3) for r in quotes(f"e{i}", at, 2.5 if i < 2 else -8.0)])
    t = tt.week_tickets(g, q, [T(x) for x in snaps], None, WINDOW, LEAD)
    v0 = t[t["strategy"] == "wong-V0"]
    # Thursday's leg takes Sunday's line as it stood on Thursday; the third leg has no partner left.
    assert v0[["game1", "side1", "teased1", "game2", "quote_observed_at"]].to_numpy().tolist() == [
        ["g0", "H0", 8.5, "g1", T(snaps[0])]]
