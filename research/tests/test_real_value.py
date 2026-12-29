"""MS-168: the corrected value of a price. All numbers here are synthetic."""

import json
import sys

import numpy as np
import pandas as pd
import pytest

from marketscope_research import good_prices as gp
from marketscope_research import real_value as rv
from marketscope_research import run_real_value as run

KICK = pd.Timestamp("2023-10-15T17:00Z")
Q = pd.Timedelta(minutes=15)
BOOKS = ("pinnacle", "betonlineag", "lowvig", "draftkings", "fanduel", "betmgm", "betrivers")


@pytest.fixture(scope="module")
def conv():
    rng = np.random.default_rng(0)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), 4000), rng.choice(np.arange(38, 52.5, 0.5), 4000)
    return gp.Converter(pd.DataFrame({"home_line": line, "total": total, "margin": np.round(-line + rng.normal(0, 13, 4000)), "points": np.round(total + rng.normal(0, 13, 4000))}))


def quotes(seed=1, games=3, days=4.0):
    """Every book posting every 15 minutes, each a noisy walk around one another."""
    rng, rows = np.random.default_rng(seed), []
    for g in range(games):
        for k in range(int(days * 96), 0, -1):
            at = KICK - k * Q
            for b in BOOKS:
                for market, point in (("h2h", 0.0), ("spreads", -3.0 - 0.5 * rng.integers(0, 2)), ("totals", 44.0 + 0.5 * rng.integers(0, 2))):
                    p = 0.5 + rng.normal(0, 0.02)
                    rows.append({"game_id": f"2023_{g}", "at": at, "commence": KICK, "book": b, "market": market, "point": point, "d1": 1 / (p + 0.02), "d2": 1 / (1.02 - p), "updated": at})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def q():
    return quotes()


KICKOFF = pd.Series({f"2023_{g}": KICK for g in range(3)})
FUTURE = ["target", "stays1", "stays2"]  # describe what came later, and only fits and reports read them


def test_nothing_after_a_snapshot_changes_what_was_known(conv, q):
    cut = KICK - pd.Timedelta(hours=30)
    after = q["at"] > cut
    changed = q.assign(d1=q["d1"].where(~after, q["d1"] * 1.07), point=q["point"].where(~after | (q["market"] == "h2h"), q["point"] + 1.0))
    a, b = (rv.known(x, conv, KICKOFF) for x in (q, changed))
    old = lambda d: d[d["at"] <= cut].drop(columns=FUTURE).reset_index(drop=True)  # noqa: E731
    assert len(old(a)) > 500
    pd.testing.assert_frame_equal(old(a), old(b))
    assert not np.allclose(a.loc[a["at"] <= cut, "target"], b.loc[b["at"] <= cut, "target"])


def test_the_value_uses_no_column_from_the_future(conv, q):
    d = rv.known(q, conv, KICKOFF)
    first = rv.fit_first(d)
    s = rv.sides(d, first, conv)
    second = {"weights": list(np.linspace(-1, 1, 11)), "base": 0.2}
    blind = rv.sides(d.assign(target=np.nan, stays1=False, stays2=False), first, conv)
    np.testing.assert_allclose(rv.predict(s, second), rv.predict(blind, second))


def test_what_was_known(conv):
    d = rv.known(quotes(2, games=1, days=2.0), conv)
    x = d[(d["market"] == "h2h") & (d["book"] == "fanduel")].iloc[-1]
    raw = quotes(2, games=1, days=2.0)
    raw = raw[(raw["market"] == "h2h")].assign(p=lambda t: gp.fair(t["d1"], t["d2"])).set_index(["at", "book"])["p"]
    at = x["at"]
    assert x["own"] == pytest.approx(raw[at, "fanduel"]) and x["p_pin"] == pytest.approx(raw[at, "pinnacle"])
    assert x["second"] == pytest.approx((raw[at, "betonlineag"] + raw[at, "lowvig"]) / 2)
    assert x["others"] == pytest.approx(np.mean([raw[at, b] for b in ("draftkings", "betmgm", "betrivers")]))  # not itself, not the sharper two
    assert x["pin15"] == pytest.approx(raw[at - Q, "pinnacle"]) and x["pin60"] == pytest.approx(raw[at - 4 * Q, "pinnacle"])
    assert x["pin24"] == pytest.approx(raw[at - 96 * Q, "pinnacle"]) and x["own15"] == pytest.approx(raw[at, "fanduel"] - raw[at - Q, "fanduel"])
    assert set(d["book"]) == {"draftkings", "fanduel", "betmgm"} and d["days"].between(1 / 24 - 1e-9, 3).all()


def test_step_one_learns_who_leads(conv, q):
    d = rv.known(q, conv, KICKOFF)
    d["target"] = d["p_pin"] + 0.6 * (d["second"] - d["p_pin"])
    first = rv.fit_first(d)
    assert set(first) == {f"{m}|{b}" for m in gp.FIRST_SIDE for b in (0, 1)}
    for w in first.values():
        assert w[rv.FIRST.index("second")] == pytest.approx(0.6, abs=0.03) and np.abs(np.delete(w, rv.FIRST.index("second"))).max() < 0.03
    small = (rv.signals(d).abs() < rv.CLIP1).all(axis=1)  # larger differences are capped
    assert small.mean() > 0.5
    np.testing.assert_allclose(rv.fair_price(d, first)[small], d["target"][small], atol=0.004)


def test_step_two_is_a_ridge_regression():
    from sklearn.linear_model import Ridge
    rng = np.random.default_rng(3)
    n = 6000
    s = pd.DataFrame({c: 0.5 + rng.normal(0, 0.02, n) for c in ("p_pin", "own", "others", "second", "pin15", "pin60", "pin24")}).assign(
        own15=rng.normal(0, 0.01, n), corrected=rng.uniform(0.005, 0.05, n), raw=rng.uniform(-0.01, 0.06, n), side1=rng.random(n) < 0.5, market=rng.choice(["h2h", "spreads", "totals"], n),
        game_id=rng.integers(0, 60, n).astype(str), at=KICK)
    s["converted"] = 0.4 * s["corrected"] + rng.normal(0, 0.05, n)
    b = rv.fit_second(s)
    x, w = rv.inputs(s), 1 / np.sqrt(s.groupby(gp.KEYS)["at"].transform("size"))
    mu, sd = x.mean(axis=0), x.std(axis=0) + 1e-9
    want = Ridge(alpha=rv.SHRINK2).fit((x - mu) / sd, s["converted"].clip(-0.15, 0.15) * 100, sample_weight=w).predict((x - mu) / sd) / 100
    np.testing.assert_allclose(rv.predict(s, b), want, atol=1e-9)


def test_an_alert_is_the_first_moment_at_the_best_book_and_never_waits():
    s = pd.DataFrame([("g", "h2h", True, 0, "fanduel", 0.009), ("g", "h2h", True, 1, "fanduel", 0.011), ("g", "h2h", True, 1, "betmgm", 0.013), ("g", "h2h", True, 2, "fanduel", 0.05),
                      ("g", "h2h", False, 2, "fanduel", 0.02)], columns=["game_id", "market", "side1", "k", "book", "value"])
    a = rv.alerts(s.assign(at=KICK + s["k"] * Q))
    assert a[["book", "value"]].to_numpy().tolist() == [["betmgm", 0.013], ["fanduel", 0.02]]


def test_bad_prices_are_left_out(conv, q):
    d = rv.known(q[q["at"] >= KICK - pd.Timedelta(days=1)], conv)
    zero = {k: [0.0] * 7 for k in ("h2h|0", "spreads|0", "totals|0")}
    s = rv.sides(d.assign(d1=np.where(d["book"] == "fanduel", 2.95, d["d1"])), zero, conv)  # near +45%: an error
    assert not ((s["book"] == "fanduel") & s["side1"]).any()
    assert s["raw"].between(rv.POOL, 0.10).all() and s["decimal"].between(1.5, 3.0).all()
    np.testing.assert_allclose(s["raw"], s["corrected"])


def test_the_final_run_needs_the_frozen_rule_and_runs_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(run, "RULE", tmp_path / "rule.json")
    monkeypatch.setattr(run, "RECORD", tmp_path / "record.json")

    def refusal(*argv):
        monkeypatch.setattr(sys, "argv", ["x", *argv])
        with pytest.raises(SystemExit):
            run.main()
        return capsys.readouterr().err

    assert "--freeze comes first" in refusal("--final", "--out", "r.md")
    run.RULE.write_text(json.dumps({}))
    assert "frozen" in refusal("--freeze") and "--out is needed" in refusal("--final")
    run.RECORD.write_text("{}")
    assert "already been run once" in refusal("--final", "--out", "r.md")


def test_each_season_is_priced_without_itself_or_later_ones():
    assert run.others(2023) == [2020, 2021, 2022] and run.others(2024) == [2020, 2021, 2022, 2023]
    assert run.others(2021) == [2020, 2022]
    with pytest.raises(rv.api.HistoryError):
        rv.rows_for(2025, ["g"], pd.Series({"g": KICK}), pd.DataFrame(), False)


def test_the_live_checker_uses_the_frozen_rule_and_todays_code():
    from marketscope_research import export_real_value as ex
    rule = json.loads(run.RULE.read_text())
    assert json.loads(ex.OUT.read_text()) == rule and rule["signals"] == list(rv.FIRST) and rule["alert"] == rv.ALERT
    assert json.loads(ex.CASES.read_text())["cases"] == json.loads(json.dumps(ex.cases(rule)))
