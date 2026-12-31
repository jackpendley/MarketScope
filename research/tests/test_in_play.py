"""MS-176 (Addendum BO): gaps, waits, suspensions, silence, judging and the parser. Synthetic prices only."""

import io
import json

import numpy as np
import pandas as pd
import pytest

from marketscope_research import in_play as ip
from marketscope_research.lake.in_play import parse

S = 1000
CLK = ip.Clock(kickoff=0, end=3 * 3600 * S, half=(5400 * S, 6200 * S), plays=np.arange(0, 3 * 3600 + 1, 40) * S)


def ladder(rows):
    """rows: (book, market, handicap, second, price1, price2, active)."""
    out = []
    for book, market, h, sec, a, b, up in rows:
        for name, price in zip(ip.SIDES[market], (a, b)):
            out.append((book, market, float(h), name, int(sec * S), price, up))
    d = pd.DataFrame(out, columns=["book", "market_type", "handicap", "outcome_name", "t", "price", "active"])
    return d.sort_values("t", kind="stable")


def make(rows, heard=None, margin=3.0, total=40.0, every=5, silence=ip.SILENCE):
    d = ladder(rows)
    heard = heard or {}
    h = pd.concat([pd.DataFrame({"book": b, "t": heard.get(b, np.arange(0, 3 * 3600, every) * S)}) for b in d["book"].unique()])
    return ip.game("g", d, h, CLK, margin, total, silence)


PIN = ("pinnacle", "moneyline", 0, 10, 1.95, 1.95, True)          # 50% fair
GOOD = ("draftkings", "moneyline", 0, 200, 2.10, 1.75, True)      # home worth +5%
FLAT = ("draftkings", "moneyline", 0, 10, 1.91, 1.91, True)


def test_a_gap_is_bet_after_the_wait_at_the_price_shown_then():
    g = make([PIN, FLAT, GOOD])
    (b,) = ip.bets(g)
    assert (b["opened"], b["t"], b["price"], b["side"]) == (200 * S, 230 * S, 2.10, 0)
    assert b["claimed"] == pytest.approx(0.05)
    assert ip.bets(g, wait=120)[0]["t"] == 320 * S


def test_a_gap_that_ends_before_the_wait_never_counts():
    g = make([PIN, FLAT, GOOD, ("draftkings", "moneyline", 0, 229, 1.91, 1.91, True)])
    assert ip.bets(g) == [] and len(ip.bets(g, wait=10)) == 1


@pytest.mark.parametrize("book", ["draftkings", "pinnacle"])
def test_a_price_is_never_carried_across_a_suspension(book):
    p = {"draftkings": (2.10, 1.75), "pinnacle": (1.95, 1.95)}[book]
    g = make([PIN, FLAT, GOOD, (book, "moneyline", 0, 215, *p, False), (book, "moneyline", 0, 220, *p, True)])
    (b,) = ip.bets(g)
    assert b["opened"] == 220 * S and b["t"] == 250 * S


def test_a_silent_feed_is_a_closed_book():
    talk = np.array([10, 200, 400, 410, 420, 430, 440]) * S
    g = make([PIN, FLAT, GOOD], heard={"draftkings": talk})
    found = ip.gaps(g, ip.MINE)
    assert (found[0]["opened"], found[0]["closed"]) == (200 * S, 260 * S + 1)
    assert found[1]["opened"] == 400 * S                       # speaks again: a new gap
    assert [b["t"] for b in ip.bets(g)] == [430 * S]           # nothing was said in the first wait
    assert ip.gaps(make([PIN, FLAT, GOOD], heard={"draftkings": talk}, silence=1000), ip.MINE)[0]["closed"] > 400 * S


def test_prices_left_over_from_before_the_game_never_count():
    before = ("draftkings", "moneyline", 0, -100, 2.10, 1.75, True)
    assert ip.bets(make([PIN, before])) == []
    assert len(ip.bets(make([PIN, before, ("draftkings", "moneyline", 0, 300, 2.12, 1.75, True)]))) == 1


def test_one_line_only_at_exactly_the_same_number():
    a = ("pinnacle", "spreads", -3, 10, 1.95, 1.95, True)
    assert ip.bets(make([a, ("draftkings", "spreads", -2.5, 200, 2.10, 1.75, True)])) == []
    assert len(ip.bets(make([a, ("draftkings", "spreads", -3, 200, 2.10, 1.75, True)]))) == 1


def test_mistakes_long_odds_and_books_without_a_margin_are_left_out():
    assert ip.bets(make([PIN, ("draftkings", "moneyline", 0, 200, 2.25, 1.60, True)])) == []   # +12.5%
    assert ip.bets(make([PIN, ("draftkings", "moneyline", 0, 200, 2.10, 1.95, True)])) == []   # adds to under 100%
    long = [("pinnacle", "moneyline", 0, 10, 3.9, 1.28, True), ("draftkings", "moneyline", 0, 200, 4.4, 1.2, True)]
    assert ip.bets(make(long)) == [] and len(ip.bets(make(long), odds=(1.0, 99.0))) == 1


def test_a_leftover_line_out_of_order_with_the_rest_is_dropped():
    rows = [("pinnacle", "spreads", -3, 10, 1.95, 1.95, True), ("draftkings", "spreads", -3, 200, 2.10, 1.75, True)]
    rows += [("draftkings", "spreads", -4, 215, 1.80, 2.00, True)]    # a harder line priced likelier, and newer
    assert ip.bets(make(rows)) == []


def test_counted_once_at_the_best_book_and_again_only_after_five_minutes():
    rows = [PIN, FLAT, GOOD, ("fanduel", "moneyline", 0, 10, 1.91, 1.91, True), ("fanduel", "moneyline", 0, 190, 2.06, 1.77, True)]
    rows += [("fanduel", "moneyline", 0, 300, 1.91, 1.91, True), ("fanduel", "moneyline", 0, 330, 2.06, 1.77, True)]   # inside five minutes
    rows += [("fanduel", "moneyline", 0, 900, 1.91, 1.91, True), ("fanduel", "moneyline", 0, 930, 2.06, 1.77, True)]
    b = ip.bets(make(rows))
    assert [(x["t"] // S, x["book"]) for x in b] == [(220, "fanduel"), (960, "draftkings")]


def test_judged_at_five_minutes_then_late_then_by_the_result():
    moved = ("pinnacle", "moneyline", 0, 500, 1.80, 2.13, True)
    on_time = ip.judged(make([PIN, FLAT, GOOD, moved]), ip.bets(make([PIN, FLAT, GOOD, moved]))).iloc[0]
    q = 0.5 + (1 / 1.80 - 1 / 2.13) / 2
    assert on_time["by"] == "on time" and on_time["value"] == pytest.approx(q * 2.10 - 1)
    shut = ("pinnacle", "moneyline", 0, 400, 1.95, 1.95, False)
    g = make([PIN, FLAT, GOOD, shut, ("pinnacle", "moneyline", 0, 700, 1.80, 2.13, True)])
    late = ip.judged(g, ip.bets(g)).iloc[0]
    assert late["by"] == "late" and late["value"] == pytest.approx(q * 2.10 - 1)
    for margin, profit in ((3.0, 1.10), (-3.0, -1.0), (0.0, 0.0)):
        g = make([PIN, FLAT, GOOD, shut], margin=margin)
        r = ip.judged(g, ip.bets(g)).iloc[0]
        assert r["by"] == "result" and r["value"] == pytest.approx(profit) == pytest.approx(r["profit"])


def test_settling():
    assert ip.settle("spreads", 0, -3.0, 1.9, 7, 40) == pytest.approx(0.9)
    assert ip.settle("spreads", 1, -3.0, 1.9, 7, 40) == -1
    assert ip.settle("spreads", 0, -7.0, 1.9, 7, 40) == 0
    assert ip.settle("totals", 0, 39.5, 1.9, 7, 40) == pytest.approx(0.9)
    assert ip.settle("totals", 1, 39.5, 1.9, 7, 40) == -1


def test_a_late_feed_makes_a_false_gap_and_the_clock_check_removes_it():
    """The book moves with Pinnacle, but its feed is 40 seconds late, so its old price looks good."""
    rows = [PIN, FLAT, ("pinnacle", "moneyline", 0, 500, 1.72, 2.25, True), ("draftkings", "moneyline", 0, 540, 1.68, 2.18, True)]
    g = make(rows)
    b = ip.bets(g)
    assert len(b) == 1 and ip.judged(g, b)["value"].iloc[0] > 0.02
    assert ip.moved(g, b, 5) == b and ip.moved(g, b, 10) == [] and ip.moved(g, b, {"draftkings": 40.0}) == []
    assert ip.bets(g, shift=40) == []


def test_nothing_after_the_bet_is_read():
    rng = np.random.default_rng(1)
    rows, a, b = [], 0.5, 0.5
    for sec in range(70, 4000, 7):
        a = float(np.clip(a + rng.normal(0, 0.01), 0.4, 0.6))
        rows.append(("pinnacle", "moneyline", 0, sec, 1 / (a + 0.02), 1 / (1.02 - a), bool(rng.random() > 0.03)))
        if rng.random() < 0.15:
            b = a
        rows.append(("draftkings", "moneyline", 0, sec + 2, 1 / (b + 0.02), 1 / (1.02 - b), bool(rng.random() > 0.03)))
    full = ip.bets(make(rows))
    assert len(full) >= 3
    for x in full:
        cut = ip.bets(make([r for r in rows if r[3] * S <= x["t"]], heard={k: np.arange(0, x["t"] // S + 1, 5) * S for k in ("pinnacle", "draftkings")}))
        assert [(y["t"], y["price"], y["side"]) for y in cut][-1] == (x["t"], x["price"], x["side"])


def test_halftime_is_by_the_time_of_the_bet():
    g = make([PIN, FLAT, ("draftkings", "moneyline", 0, 5380, 2.10, 1.75, True)])
    assert ip.bets(g, half=True)[0]["t"] == 5410 * S and ip.bets(g)[0]["when"] == "halftime"
    assert ip.bets(make([PIN, FLAT, GOOD, ("draftkings", "moneyline", 0, 300, 1.91, 1.91, True)]), half=True) == []


def test_clock_reads_halftime_from_the_plays():
    c = ip.clock(pd.DataFrame({"qtr": [1, 2, 2, 3, 4], "t": [5 * S, 100 * S, np.nan, 900 * S, 2000 * S]}))
    assert (c.kickoff, c.half, c.end) == (5 * S, (130 * S, 900 * S), 2000 * S)


def test_a_person_sees_refreshes_and_can_be_refused():
    g = make([PIN, FLAT, GOOD])
    (b,) = ip.person(g, phase=0)
    assert (b["t"] - g.clock.start) % (40 * S) == 23 * S and b["t"] >= 200 * S
    seen = b["t"] // S - 23
    gone = make([PIN, FLAT, GOOD, ("draftkings", "moneyline", 0, seen + 20, 2.00, 1.80, True)])
    assert ip.person(gone, phase=0) == []


def test_reaction_and_alignment_find_a_feed_that_runs_late():
    rng = np.random.default_rng(3)
    rows, q = [], 0.5
    for sec in range(60, 5000, 20):
        q = float(np.clip(q + rng.normal(0, 0.02), 0.3, 0.7))
        rows += [("pinnacle", "moneyline", 0, sec, 1 / (q + 0.02), 1 / (1.02 - q), True), ("caesars", "moneyline", 0, sec + 9, 1 / (q + 0.02), 1 / (1.02 - q), True)]
    g = make(rows)
    shifts = np.arange(-30, 31)
    a = ip.alignment(g, "caesars", "pinnacle", shifts)
    assert shifts[np.argmax(a[:, 0] / np.sqrt(a[:, 1] * a[:, 2]))] == 9
    jump = make([PIN, FLAT, ("pinnacle", "moneyline", 0, 105, 1.7, 2.2, True), ("draftkings", "moneyline", 0, 112, 1.91, 1.91, False)])
    m = np.array([100 * S])
    assert ip.reaction(jump, "pinnacle", m)[0] == 5 and ip.reaction(jump, "draftkings", m)[0] == 12


def test_exchanges_are_valued_after_fees():
    g = make([PIN, ("kalshi", "moneyline", 0, 200, 2.06, 1.9, True)])
    assert ip.bets(g, books=("kalshi",)) == [] and len(ip.bets(g, books=("kalshi",), low=0.0)) == 0
    g = make([PIN, ("kalshi", "moneyline", 0, 200, 2.15, 1.8, True)])
    (b,) = ip.bets(g, books=("kalshi",))
    p = 1 / 2.15
    assert b["claimed"] == pytest.approx(0.5 / (p + 0.07 * p * (1 - p)) - 1)


def test_the_parser_keeps_play_and_the_state_before_it():
    def e(t, price, active=True):
        return {"createdAt": t, "price": price, "limit": None, "active": active}
    body = {"fixtureId": "f", "bookmakers": {"novig.us": {"markets": {
        "141": {"outcomes": {"141": {"players": {"0": [e("2026-10-11T10:00:00.000Z", 1.8), e("2026-10-11T12:00:00.000Z", 1.9), e("2026-10-11T18:00:00.000Z", 1.9),
                                                       e("2026-10-11T18:00:05.000Z", 2.0), e("2026-10-11T18:00:06.000Z", 2.0, False)]}}}},
        "999": {"outcomes": {"1": {"players": {"0": [e("2026-10-11T09:00:00.000Z", 5.0), e("2026-10-11T18:30:00.000Z", 5.0)]}}}}}}}}
    rows, heard = parse(io.BytesIO(json.dumps(body).encode()), {141}, "2026-10-11T17:00:00.000Z")
    assert [(r[4], r[5]) for r in rows] == [(1.9, True), (2.0, True), (2.0, False)]
    assert len(heard) == 4 and {b for b, _ in heard} == {"novig.us"}
