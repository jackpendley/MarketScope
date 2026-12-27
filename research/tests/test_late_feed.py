"""MS-149 on made-up prices (Addendum BA)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import run_late_feed as lf
from marketscope_research import sharp_market as sm

KICK = pd.Timestamp("2023-10-15T17:00Z")
START = KICK - pd.Timedelta(hours=10)
Q = pd.Timedelta(minutes=15)
KICKOFF = pd.Series({"g": KICK})


@pytest.fixture(scope="module")
def conv():
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 4000), rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return gp.Converter(pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)),
                                      "points": np.round(total + rng.normal(0, 13, 4000))}))


def prices(book, lines, home=1.91, away=1.91, start=START, age=0, game="g"):
    """One home spread per snapshot from `start`; None means the book wasn't there."""
    out = []
    for i, x in enumerate(lines):
        if x is not None:
            base = {"game_id": game, "at": start + i * Q, "commence": KICK, "book": book, "market": "spreads", "updated": start + i * Q - pd.Timedelta(minutes=age)}
            out += [{**base, "side": "HOME", "point": x, "price": home}, {**base, "side": "AWAY", "point": -x, "price": away}]
    return out


def look(*books):
    q = lf.spreads(pd.DataFrame([r for b in books for r in b]), KICKOFF)
    return q, *lf.panel(q)


def test_the_registered_numbers():
    assert (lf.SEASONS, lf.LEVEL, lf.MIN_PAIRS, lf.MIN_CASES) == ((2020, 2021, 2022, 2023, 2024), 0.975, 200, 100)
    assert (lf.FRESH, lf.NEXT, lf.NOT_LATE, lf.AHEAD) == (pd.Timedelta("20min"), pd.Timedelta("20min"), pd.Timedelta("15min"), pd.Timedelta("7D"))
    assert set(lf.NAMES) == set(sm.RETAIL)


@pytest.mark.parametrize("retail, first", [([-3, -3, -3.5], 1.0), ([-3.5, -3.5, -3.5], None), ([-3, -3.5, -3.5], np.nan)])
def test_who_was_first(retail, first):
    _, books, _ = look(prices("pinnacle", [-3, -3.5, -3.5]), prices("fanduel", retail))
    p = lf.pairs(books, KICKOFF)
    assert len(p) == (0 if first is None else 1)
    if first is not None:
        assert p["first"].tolist() == pytest.approx([first], nan_ok=True)  # NaN: the same snapshot, a tie


def test_retail_first_and_too_late_to_be_a_pair():
    _, books, _ = look(prices("pinnacle", [-3, -3, -3.5]), prices("fanduel", [-3, -3.5, -3.5]), prices("draftkings", [-3] * 7 + [-3.5]))
    p = lf.pairs(books, KICKOFF).set_index("book")["first"]
    assert p.to_dict() == {"fanduel": 0.0}  # DraftKings followed 75 minutes later


def test_old_quotes_and_the_wrong_games_are_left_out():
    q, _, _ = look(prices("pinnacle", [-3]), prices("fanduel", [-3], age=21), prices("betmgm", [-3]), prices("draftkings", [-3], game="playoff"),
                   prices("hardrockbet", [-3], start=KICK - pd.Timedelta(days=8)), prices("williamhill_us", [-3], start=KICK))
    assert q["book"].tolist() == ["pinnacle"]


def test_an_old_number_is_taken_at_the_next_snapshot_on_the_side_pinnacle_moved_toward(conv):
    q, books, times = look(prices("pinnacle", [-3, -3.5, -3.5]), prices("fanduel", [-3, -3, -3], home=1.95, away=1.87),
                           prices("draftkings", [-3, -3, -3.5]), prices("hardrockbet", [-3, -3.5, -3.5]))
    m = lf.moves(books, times, KICKOFF).set_index("book")
    assert m["had"].all() and m["first"].to_dict() == {"draftkings": True, "fanduel": True, "hardrockbet": False}
    c = lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv)
    assert c[["book", "side1", "point", "decimal"]].values.tolist() == [["fanduel", True, -3.0, 1.95]]
    assert c["at"].iloc[0] == START + 2 * Q
    assert m.loc["draftkings", "stayed"] == 15


def test_the_away_side_when_pinnacle_moves_the_other_way(conv):
    q, books, times = look(prices("pinnacle", [-3.5, -3, -3]), prices("fanduel", [-3.5] * 3, home=1.80, away=2.00))
    c = lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv)
    assert not c["side1"].iloc[0] and c["decimal"].iloc[0] == 2.00


def test_price_limits():
    c = pd.DataFrame({"decimal": [1.80, 1.90, 1.909, 1.91, 2.0]})
    assert lf.standard(c)["decimal"].tolist() == [1.909, 1.91, 2.0]


def test_no_case_after_a_gap_or_just_before_kickoff(conv):
    q, books, times = look(prices("pinnacle", [-3, -3.5, None, -3.5]), prices("fanduel", [-3, -3, None, -3]))
    assert lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv).empty  # 30 minutes to the next snapshot
    late = KICK - pd.Timedelta(minutes=40)
    q, books, times = look(prices("pinnacle", [-3, -3.5, -3.5], start=late), prices("fanduel", [-3] * 3, start=late))
    assert lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv).empty  # taken 10 minutes before kickoff


def closing(book, line, **kw):
    return prices(book, [line], start=KICK - Q, **kw)


def test_value_and_points_at_pinnacles_last_line(conv):
    q, books, times = look(prices("pinnacle", [-3, -3.5, -3.5]), closing("pinnacle", -4), prices("fanduel", [-3] * 3, home=2.0))
    c = lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv).iloc[0]
    assert (c["points"], c["start"], c["later"]) == (1.0, 0.5, 0.5)
    win, push = conv.side1("spreads", np.array([-4.0]), np.array([0.5]), np.array([-3.0]))
    assert c["value"] == pytest.approx(win[0] * 1.0 - (1 - win[0] - push[0]))
    assert c["value"] > 0


def test_without_a_late_pinnacle_line_there_is_no_value(conv):
    q, books, times = look(prices("pinnacle", [-3, -3.5, -3.5]), prices("fanduel", [-3] * 3))
    c = lf.cases(lf.moves(books, times, KICKOFF), q, KICKOFF, conv)
    assert len(c) == 1 and c[["value", "points"]].isna().all().all()


def test_the_free_feed_is_read_as_it_stood_at_each_moment():
    rows = pd.DataFrame({"event_id": "g", "bookmaker_key": "fanduel", "changed_at": [START, START + 1.5 * Q, START + 2.5 * Q], "point": [-3.0, -3.5, np.nan],
                         "price1": [-110, 120, np.nan], "price2": [-110, -140, np.nan], "limit1": np.nan})
    got = lf.free_at(sm.timelines(rows), {"g": [START - Q, START, START + Q, START + 2 * Q, START + 3 * Q]})
    assert got["point"].tolist() == [-3.0, -3.0, -3.5]
    assert got["d1"].tolist() == pytest.approx([1 + 100 / 110, 1 + 100 / 110, 2.2])


def test_a_late_feed_makes_pinnacle_look_first():
    """The reason for the retest: the same moves, with one book's quotes arriving half an hour late."""
    pin, retail = prices("pinnacle", [-3, -3, -3.5, -3.5, -3.5]), [-3, -3.5, -3.5, -3.5, -3.5]
    on_time, late = look(pin, prices("fanduel", retail))[1], look(pin, prices("fanduel", [-3, -3, *retail[:3]]))[1]
    assert lf.pairs(on_time, KICKOFF)["first"].tolist() == [0.0] and lf.pairs(late, KICKOFF)["first"].tolist() == [1.0]


def test_verdicts():
    boot = lambda low: type("B", (), {"low": low})()  # noqa: E731
    assert lf.verdict(boot(0.51), 200, 200, 0.5) == "holds"
    assert lf.verdict(boot(0.50), 200, 200, 0.5) == "does not hold"
    assert lf.verdict(boot(0.90), 199, 200, 0.5) == lf.verdict(None, 500, 200, 0.5) == "inconclusive"


def test_the_whole_report(conv):
    parts, kick = [], {}
    for i in range(30):
        g = f"2023_{i % 18 + 1:02d}_{i}"
        kick[g] = KICK
        parts += prices("pinnacle", [-3, -3.5, -3.5, -3.5], game=g) + closing("pinnacle", -3.5, game=g)
        parts += prices("fanduel", [-3, -3, -3, -3.5], game=g) + prices("draftkings", [-3, -3.5, -3.5, -3.5], game=g)
    kick = pd.Series(kick)
    s = lf.study(lf.spreads(pd.DataFrame(parts), kick), kick, conv)
    s |= {"kickoff": kick, "tests": lf.tests(s)}
    assert s["tests"]["BA-1"]["count"] == s["tests"]["BA-2"]["count"] == 30
    text = lf.report(s, [{"name": "x", "pairs": s["pairs"], "moves": s["moves"], "games": 30}, {"name": "y", "pairs": s["pairs"], "moves": None, "games": 30}], "abcdefgh", "now")
    assert "**inconclusive**" in text and "| **All** | 30 | 50% | 100.0% (100.0 to 100.0) |" in text and "nan" not in text


def test_the_line_check_tells_a_different_label_from_a_late_price(conv):
    """The paid feed keeps -3 and moves its price; the free feed moves to -3.5 near even. The prices agree, the lines don't."""
    win, push = conv.side1("spreads", np.array([-3.5]), np.array([0.5]), np.array([-3.0]))
    p = win[0] / (1 - push[0])
    q, _, _ = look(prices("pinnacle", [-3], home=1 / (p + 0.01), away=1 / (1 - p + 0.01)))
    row = {"event_id": "g", "bookmaker_key": "pinnacle", "changed_at": START - Q, "point": -3.5, "price1": -104, "price2": -104, "limit1": np.nan}
    m = lf.line_check(q, sm.timelines(pd.DataFrame([row])), conv)
    assert not m["same"].iloc[0] and m["gap"].iloc[0] == pytest.approx(0, abs=0.01)
    late = lf.line_check(q, sm.timelines(pd.DataFrame([{**row, "point": -6.0}])), conv)
    assert late["gap"].iloc[0] > 3
    text = lf.line_report(m, m, "abcdefgh", "now")
    assert "| Pinnacle | 1 | 0% | – | 0.00 | 0.00 | 0.00 |" in text and "nan" not in text.replace("Finance", "")
