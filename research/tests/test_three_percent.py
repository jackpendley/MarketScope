"""MS-164: the 3% test on the sealed season. All numbers here are synthetic."""

import sys

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import run_three_percent as tp

KICK = pd.Timestamp("2023-10-15T17:00Z")
T0 = KICK - pd.Timedelta(hours=30)
Q = pd.Timedelta(minutes=15)
EVEN = (1.95, 1.95)
GOOD, FAIR, SHORT = (2.08, 1.75), (1.9, 1.9), (2.05, 1.75)  # +4%, no value, +2.5% on the home side


@pytest.fixture(scope="module")
def history():
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 4000), rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)), "points": np.round(total + rng.normal(0, 13, 4000))})


def quote(at, book, d, point=-3.5, game="g", market="spreads"):
    base = {"game_id": game, "event_id": "e", "at": at, "commence": KICK, "book": book, "market": market, "player": None, "updated": at}
    return [{**base, "side": "HOME", "point": point, "price": d[0]}, {**base, "side": "AWAY", "point": -point, "price": d[1]}]


def prices(history, book, pinnacle=None, name="fanduel", step=Q):
    """`book` and `pinnacle`: each snapshot's prices; None is a book that isn't posting."""
    pinnacle = pinnacle or [EVEN] * len(book)
    rows = [x for i, (b, p) in enumerate(zip(book, pinnacle)) for n, d in ((name, b), ("pinnacle", p)) if d for x in quote(T0 + i * step, n, d)]
    return gp.with_pinnacle(gp.quotes(pd.DataFrame(rows)), gp.Converter(history))


def test_three_percent_must_last_to_the_next_snapshot(history):
    assert len(gp.positions(prices(history, [FAIR, GOOD, GOOD]), tp.LEAST)[0]) == 1
    assert gp.positions(prices(history, [FAIR, GOOD, FAIR]), tp.LEAST)[0].empty
    assert gp.positions(prices(history, [FAIR, SHORT, SHORT]), tp.LEAST)[0].empty


@pytest.mark.parametrize("book, step, lasted", [
    ([FAIR, GOOD, GOOD], Q, True), ([FAIR, GOOD, FAIR], Q, False), ([FAIR, GOOD, SHORT], Q, False),
    ([FAIR, GOOD], Q, None), ([FAIR, GOOD, GOOD], pd.Timedelta(hours=1), None)])
def test_the_first_price_seen_lasted_was_gone_or_is_unknown(history, book, step, lasted):
    f = tp.first_seen(prices(history, book, step=step))
    assert len(f) == 1 and f["lasted"].tolist() == [lasted] and f["at"][0] == T0 + step


def test_a_price_taken_down_is_gone_when_another_book_shows_we_were_looking(history):
    rows = [*quote(T0, "pinnacle", EVEN), *quote(T0, "fanduel", GOOD), *quote(T0, "betmgm", FAIR), *quote(T0 + Q, "pinnacle", EVEN), *quote(T0 + Q, "betmgm", FAIR)]
    f = tp.first_seen(gp.with_pinnacle(gp.quotes(pd.DataFrame(rows)), gp.Converter(history)))
    assert f["book"].tolist() == ["fanduel"] and f["lasted"].tolist() == [False]


@pytest.mark.parametrize("book, pinnacle, who", [
    ([FAIR, GOOD], [EVEN, EVEN], "The book"),
    ([GOOD, GOOD], [(2.05, 1.86), EVEN], "Pinnacle"),
    ([FAIR, GOOD], [(1.97, 1.93), EVEN], "Both"),
    ([GOOD], [EVEN], "Unknown")])
def test_who_moved(history, book, pinnacle, who):
    r = prices(history, book, pinnacle)
    f = tp.first_seen(r)
    assert f["at"].tolist() == [T0 + (len(book) - 1) * Q]
    assert tp.moved(f, r).tolist() == [who]


def settled(n, mean, rng):
    d = pd.DataFrame({"game_id": [f"2025_{i // 2:03d}" for i in range(n)], "market": rng.choice(["h2h", "spreads"], n), "exact": rng.normal(mean, 0.08, n),
                      "gap": rng.choice([0.0, 0.5], n), "commence": KICK, "at": KICK - pd.to_timedelta(rng.uniform(1, 160, n), "h")})
    return d.assign(converted=d["exact"], result=0.0, lasted=rng.choice([True, False, None], n), who=rng.choice(["Pinnacle", "The book"], n), decimal=2.08, book="fanduel")


def test_it_passes_on_a_planted_value_and_not_on_none():
    rng = np.random.default_rng(4)
    good, none = settled(300, 0.04, rng), settled(300, 0.0, rng)
    assert tp.study(good, good)["passes"] and not tp.study(none, none)["passes"]
    text = tp.report(tp.study(good, good), "t", "abcdefgh", "now")
    assert "It passes" in text and "2.08" not in text and "+108" not in text
    assert "proves nothing" in tp.report(tp.study(good, good), "t", "abcdefgh", "now", final=False)


def test_2025_stays_shut_until_every_earlier_test_has_run_and_opens_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tp, "STUDIES", tmp_path)
    monkeypatch.setattr(tp, "RECORD", tmp_path / "three-percent.json")
    monkeypatch.setattr(tp, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(sys, "argv", ["x", "--final", "--out", str(tmp_path / "r.md")])

    def refusal():
        with pytest.raises(SystemExit):
            tp.main()
        return capsys.readouterr().err

    for name in tp.FIRST:
        assert name in refusal()
        (tmp_path / f"{name}.json").write_text("{}")
    tp.RECORD.write_text("{}")
    assert "already been run once" in refusal()


def test_the_rehearsal_reads_no_sealed_season():
    assert max(tp.OPENED) < tp.SEALED
    with pytest.raises(tp.api.HistoryError):
        tp.season(2025, pd.DataFrame({"season": [2025], "game_id": ["g"], "kickoff": [KICK]}), final=False)
