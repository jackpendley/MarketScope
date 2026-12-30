"""MS-169: the same rule earlier and at longer odds. All numbers here are synthetic."""

import json
import sys

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import real_value as rv
from marketscope_research import run_wider_value as run

T0 = pd.Timestamp("2023-10-08T17:00Z")


def priced(*rows):
    """(game, days before kickoff, decimal odds, predicted value)"""
    s = pd.DataFrame(rows, columns=["game_id", "days", "decimal", "value"])
    return s.assign(market="h2h", side1=True, book="fanduel", at=T0 + pd.to_timedelta(7 - s["days"], unit="D"))


def test_kinds_and_their_edges():
    s = priced(("a", 3.0, 3.0, 0), ("a", 3.0, 3.05, 0), ("a", 3.01, 3.0, 0), ("a", 6.9, 3.05, 0), ("a", 0.1, 1.45, 0), ("a", 5, 1.5, 0))
    assert run.kind(s).tolist() == ["BJ", "A", "B", "", "A", "B"]


def test_early_prices_need_two_percent_and_each_side_alerts_once():
    a = run.alerts(priced(("g", 5, 2.0, 0.019), ("g", 4, 2.0, 0.021), ("g", 2, 2.0, 0.05), ("h", 5, 2.0, 0.019), ("h", 2, 2.0, 0.011), ("i", 2, 4.0, 0.012), ("j", 5, 4.0, 0.09)))
    assert a.set_index("game_id")["kind"].to_dict() == {"g": "B", "h": "BJ", "i": "A"}  # an early long price is never an alert
    assert set(run.new(a)["game_id"]) == {"g", "i"}


def settled(kind, mean, games=60):
    noise = np.tile([-0.01, 0.01], games // 2)
    return pd.DataFrame({"game_id": [f"{kind}{i}" for i in range(games)], "kind": kind, "value": 0.02, "exact": mean + noise})


def test_a_kind_is_claimed_only_if_all_new_alerts_pass_together():
    v = run.verdicts(pd.concat([settled("A", 0.02), settled("B", 0.01), settled("BJ", -0.5)]))
    assert [v[k]["passes"] for k in ("BK-1", "BK-2", "BK-3")] == [True, True, True] and v["BK-1"]["alerts"] == 120
    v = run.verdicts(pd.concat([settled("A", 0.02), settled("B", -0.05)]))
    assert v["BK-2"]["value"]["low"] > 0 and not any(x["passes"] for x in v.values())


def test_a_wider_look_leaves_the_tested_window_alone():
    from test_real_value import KICK, KICKOFF, quotes
    q = quotes(5, games=2, days=6.0)
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 3000), rng.choice(np.arange(38, 52.5, 0.5), 3000)
    conv = gp.Converter(pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 3000)), "points": np.round(total + rng.normal(0, 13, 3000))}))
    three, week = rv.known(q, conv, KICKOFF), rv.known(q, conv, KICKOFF, 7)
    assert week["days"].max() > 5.9 and three["days"].max() <= 3
    inside = lambda d: d[d["at"] > KICK - pd.Timedelta(days=2.9)].reset_index(drop=True)  # noqa: E731
    pd.testing.assert_frame_equal(inside(three), inside(week))
    rule = {k: [0.1] * 7 for m in gp.FIRST_SIDE for k in (f"{m}|0", f"{m}|1")}
    usual, wide = rv.sides(three, rule, conv), rv.sides(three, rule, conv, run.ODDS)
    keep = wide[wide["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6)].reset_index(drop=True)
    pd.testing.assert_frame_equal(usual, keep)


def test_the_final_run_happens_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(run, "RECORD", tmp_path / "record.json")
    for argv, says in ((["--final"], "--out is needed"), (["--final", "--out", "r.md"], "already been run once")):
        monkeypatch.setattr(sys, "argv", ["x", *argv])
        with pytest.raises(SystemExit):
            run.main()
        assert says in capsys.readouterr().err
        run.RECORD.write_text(json.dumps({}))
