"""MS-176 (Addendum BO): the runner's verdict, placebo, lag rule and refusals. Synthetic numbers only."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import in_play as ip
from marketscope_research import run_in_play as run
from marketscope_research.lake import in_play as store


def bets(value, games=30, each=3, side=0, handicap=-3.0, worth=1.9):
    rng = np.random.default_rng(0)
    rows = [{"game": f"g{g}", "market": "spreads", "side": side, "handicap": handicap, "worth": worth, "claimed": 0.04, "margin": float(rng.integers(-20, 21)), "total": 40.0} for g in range(games) for _ in range(each)]
    d = pd.DataFrame(rows)
    d["value"] = value + rng.normal(0, 0.05, len(d))
    d["profit"] = [ip.settle(r.market, r.side, r.handicap, r.worth, r.margin, r.total) for r in d.itertuples()]
    return d


def test_a_pass_needs_every_row():
    good = bets(0.04).assign(profit=0.1)
    assert all(ok for _, ok in run.verdict(good, good))
    assert not run.verdict(good, bets(0.0))[2][1]              # gone once the clocks are moved
    assert not run.verdict(bets(-0.01), good)[0][1]
    assert not run.verdict(good.assign(profit=-0.1), good)[1][1]
    assert not run.verdict(bets(0.04, games=15, each=4), good)[3][1]
    assert not any(ok for _, ok in run.verdict(good.iloc[:0], good.iloc[:0]))


def test_results_from_other_games_never_use_the_games_own_score():
    """A side that won every one of its own games earns only the average of everyone else's scores."""
    d = pd.DataFrame([{"game": f"g{i}", "market": "moneyline", "side": 0, "handicap": 0.0, "worth": 2.0, "margin": 7.0 if i == 0 else -7.0, "total": 40.0} for i in range(12)])
    only = d[d["game"] == "g0"]
    alone = run.dealt(pd.concat([only, d.iloc[1:].assign(worth=2.0)]))
    assert alone[0] == pytest.approx(2 / 12 - 1, abs=1e-9)     # each deal moves the one win to another game
    lucky = pd.concat([only] * 50 + [d.iloc[1:]])
    assert run.dealt(lucky)[0] < 0                             # its own 50 wins are gone


def test_the_clock_check_uses_the_longer_lag_and_never_under_ten_seconds():
    lag = pd.DataFrame({"after": [4.0, 25.0, np.nan], "best": [2.0, 19.0, 14.0]}, index=["draftkings", "caesars", "betmgm"])
    assert run.rule_lag(lag) == {"draftkings": 10.0, "fanduel": 10.0, "betmgm": 14.0, "caesars": 25.0, "hardrockbet": 10.0}


def test_lags_are_paired_by_play():
    react = pd.DataFrame([{"game": "g", "play": p, "book": b, "after": a} for p, x, y in ((1, 5, 12), (2, 9, 20), (3, np.nan, 3)) for b, a in (("pinnacle", x), ("caesars", y))])
    line = pd.DataFrame({"game": "g", "book": "caesars", "other": "pinnacle", "shift": [0, 8], "xy": [1.0, 3.0], "xx": [4.0, 4.0], "yy": [4.0, 4.0]})
    got = run.lags(react, line).loc["caesars"]
    assert (got["plays"], got["after"], got["best"]) == (2, 9.0, 8.0)


def test_the_confirmation_refuses_without_a_frozen_rule_or_a_second_time(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.argv", ["x", "--phase", "confirm", "--out", str(tmp_path / "out.md")])
    monkeypatch.setattr(run.provenance, "git_state", lambda *_: ("0" * 40, False))
    monkeypatch.setattr(run, "RULE", tmp_path / "missing.json")
    monkeypatch.setattr(run.store, "REPO", tmp_path)
    monkeypatch.setattr(run, "schedule", lambda *_: pytest.fail("prices were read"))
    with pytest.raises(SystemExit, match="Commit in_play_rule.json"):
        run.main()
    (tmp_path / "research/reports").mkdir(parents=True)
    (tmp_path / "research/reports/live-betting-confirm.md").write_text("done")
    with pytest.raises(SystemExit, match="already run"):
        run.main()


def test_the_later_weeks_are_a_separate_phase():
    assert store.PHASES == {"explore": (1, 9), "confirm": (10, 17)}


def test_the_confirmation_waits_for_every_game(tmp_path, monkeypatch):
    out = tmp_path / "research/reports/live-betting-confirm.md"
    (tmp_path / "rule.json").write_text("{}")
    monkeypatch.setattr("sys.argv", ["x", "--phase", "confirm", "--out", str(out)])
    monkeypatch.setenv("STUDY_DATABASE_URL", "x")
    monkeypatch.setattr(run.provenance, "git_state", lambda *_: ("0" * 40, False))
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    monkeypatch.setattr(run, "RULE", tmp_path / "rule.json")
    monkeypatch.setattr(run.store, "REPO", tmp_path)
    monkeypatch.setattr(run, "schedule", lambda *_: [("f", None, 0, 0, None, 10)] * 100)
    monkeypatch.setattr(run, "planned", lambda *_: 120)
    monkeypatch.setattr(run, "one_game", lambda *_: pytest.fail("prices were read"))
    with pytest.raises(SystemExit, match="20 games of weeks 10-17"):
        run.main()


def test_the_checks_ask_only_sources_outside_the_gap():
    from marketscope_research import run_in_play_checks as rc
    from test_in_play import FLAT, GOOD, PIN, S, make

    more = [(b, "moneyline", 0, 10, 1.80, 2.00, True) for b in ("fanduel", "caesars", "betrivers")]
    g = make([PIN, FLAT, GOOD, *more, ("kalshi", "moneyline", 0, 10, 2.0, 1.98, True)])
    x = {"book": "draftkings", "market": "moneyline", "handicap": 0.0, "side": 0}
    q = 0.5 + (1 / 1.80 - 1 / 2.00) / 2
    assert rc.others(g, x, 300 * S) == pytest.approx(q) and rc.others(g, x | {"side": 1}, 300 * S) == pytest.approx(1 - q)
    assert rc.kalshi(g, x, 300 * S) == pytest.approx(0.5 + (1 / 2.0 - 1 / 1.98) / 2)
    assert np.isnan(rc.others(make([PIN, FLAT, GOOD, *more[:2]]), x, 300 * S))
    d = pd.DataFrame([{"game": a, "market": "moneyline", "side": 0, "handicap": 0.0, "worth": 2.0, "margin": m, "total": 40.0} for a, m in (("a", 7.0), ("b", -7.0), ("c", -7.0))])
    assert list(rc.elsewhere(d)) == [-1.0, 0.0, 0.0]
