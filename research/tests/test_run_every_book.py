"""MS-170 and MS-179: the 2026 run of the value rule. All numbers here are synthetic."""

import json
import sys

import numpy as np
import pandas as pd
import pytest
from test_real_value import KICKOFF, quotes

from marketscope_research import good_prices as gp
from marketscope_research import real_value as rv
from marketscope_research import run_every_book as run

T0 = pd.Timestamp("2026-10-11T17:00Z")


@pytest.fixture(scope="module")
def conv():
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 4000), rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return gp.Converter(pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)), "points": np.round(total + rng.normal(0, 13, 4000))}))


def priced(*rows):
    """(game, days before kickoff, decimal odds, predicted value, book, move in side 1's chance)"""
    s = pd.DataFrame(rows, columns=["game_id", "days", "decimal", "value", "book", "move"])
    return s.assign(market="h2h", side1=True, exact=0.01, at=T0 + pd.to_timedelta(7 - s["days"], unit="D"))


def test_every_alert_belongs_to_one_group():
    s = priced(("a", 2, 2.0, 0.02, "fanduel", 0), ("b", 2, 4.0, 0.02, "fanduel", 0), ("c", 5, 2.0, 0.03, "fanduel", 0), ("d", 2, 2.0, 0.02, "fanatics", 0), ("e", 5, 2.0, 0.03, "ballybet", 0), ("f", 5, 2.0, 0.015, "ballybet", 0))
    a = run.alerts(s)
    assert a.set_index("game_id")["group"].to_dict() == {"a": "BJ", "b": "A", "c": "B", "d": "C", "e": "C"}
    assert set(run.new(a)["game_id"]) == {"b", "c", "d", "e"}


def test_waiting_for_the_move_can_send_an_alert_later():
    s = priced(("a", 2.5, 2.0, 0.02, "fanduel", -0.01), ("a", 1.0, 2.0, 0.03, "fanduel", 0.01), ("b", 1.0, 2.0, 0.03, "fanduel", 0.0))
    assert run.alerts(s)["days"].tolist() == [2.5, 1.0]
    moved = run.alerts(s[run.toward(s)])
    assert moved[["game_id", "days"]].values.tolist() == [["a", 1.0]]  # no move is not a move toward
    assert not run.toward(s.assign(side1=False)).tolist()[1] and run.toward(s.assign(side1=False)).tolist()[0]


def test_the_move_reads_only_the_first_price_and_the_present_one(conv):
    at = [T0 + pd.Timedelta(hours=h) for h in range(3)]
    pin = pd.DataFrame({"game_id": "g", "market": "h2h", "at": at, "point": 0.0, "d1": [2.0, 1.8, 1.9], "d2": [1.9, 2.1, 2.0]})
    m = run.move_since_first(pin, conv)["move"].to_numpy()
    p = gp.fair(pin["d1"], pin["d2"])
    assert m == pytest.approx(np.asarray(p - p[0]))
    assert run.move_since_first(pin[:2], conv)["move"].to_numpy() == pytest.approx(m[:2])


def settled(group, mean, move, games=60):
    noise = np.tile([-0.01, 0.01], games // 2)
    decimal, days = {"A": (4.0, 2), "B": (2.0, 5), "BJ": (2.0, 2)}[group]
    return priced(*((f"{group}{move}{i}", days, decimal, 0.03, "fanduel", move) for i in range(games))).assign(exact=mean + noise)


def test_the_claims_and_what_they_wait_for():
    v = run.verdicts(pd.concat([settled("A", 0.03, 0.01), settled("B", 0.02, -0.01)], ignore_index=True))
    assert v["BL-1"]["passes"] and v["BL-2"]["passes"] and v["BL-3"]["passes"] and not v["BL-4"]["passes"]
    assert v["BQ-1"]["passes"] and v["BQ-2"]["passes"] and v["BQ-2"]["value"][0] == pytest.approx(0.01)
    v = run.verdicts(pd.concat([settled("A", -0.01, 0.01), settled("B", -0.05, -0.01)], ignore_index=True))
    assert v["BQ-2"]["value"][1] > 0 and not any(x["passes"] for x in v.values())  # better than the rest isn't enough
    v = run.verdicts(settled("A", 0.03, 0.01))
    assert v["BQ-2"]["value"] is None and not v["BQ-2"]["passes"]


def test_exchange_prices_lose_their_fees():
    d = run.after_fees(pd.DataFrame({"book": ["prophetx", "kalshi", "fanduel"], "d1": [2.0, 2.0, 2.0], "d2": [2.0, 1.25, 2.0]}))
    assert d["d1"].tolist() == pytest.approx([1.98, 1 / (0.5 + 0.07 * 0.25), 2.0]) and d.loc[1, "d2"] == pytest.approx(1 / (0.8 + 0.07 * 0.16))


def test_a_book_outside_the_nine_feeds_changes_nobody_elses_answer(conv):
    q = quotes(3, games=1, days=1.0)
    feeds = ("pinnacle", "betonlineag", "draftkings", "fanduel", "betmgm", "betrivers")
    q = q[q["book"].isin(feeds)]
    odd = q[q["book"] == "fanduel"].assign(book="fanatics", d1=lambda x: x["d1"] * 1.1)
    books = (*rv.MINE, "fanatics")
    a, b = (rv.known(x, conv, KICKOFF, books=books, feeds=feeds) for x in (q, pd.concat([q, odd], ignore_index=True)))
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b[b["book"] != "fanatics"].reset_index(drop=True))
    f = b[b["book"] == "fanatics"].set_index(["market", "at"])
    voices = b[b["book"] != "fanatics"].pivot(index=["market", "at"], columns="book", values="own")
    river = rv.known(q, conv, KICKOFF, books=("betrivers",), feeds=feeds).set_index(["market", "at"])["own"]
    mean = pd.concat([voices, river.rename("betrivers")], axis=1).mean(axis=1)
    pd.testing.assert_series_equal(f["others"].sort_index(), mean.reindex(f.index).sort_index(), check_names=False)  # all of the feeds, none left out for itself


def test_the_feeds_are_the_live_checkers():
    source = (run.ft.REPO / "packages/shared/src/bookmakers.ts").read_text()
    listed = source.split("export const RULE_FEEDS")[1].split("];")[0]
    tested = [x.split('feed: "')[1].split('"')[0] for x in source.splitlines() if "tested: true" in x]
    assert set(run.FEEDS) == {*tested, *(x.strip().strip('",') for x in listed.splitlines() if x.strip().startswith('"'))}


def test_the_final_run_happens_once_and_needs_its_prices(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(run, "RECORD", tmp_path / "record.json")
    monkeypatch.setattr(run.api, "root_dir", lambda: tmp_path)
    for argv, says in ((["--final"], "--out is needed"), (["--final", "--out", "r.md"], "haven't been bought"), (["--final", "--out", "r.md"], "already been run once")):
        monkeypatch.setattr(sys, "argv", ["x", *argv])
        with pytest.raises(SystemExit):
            run.main()
        assert says in capsys.readouterr().err
        if "bought" in says:
            run.RECORD.write_text(json.dumps({}))
