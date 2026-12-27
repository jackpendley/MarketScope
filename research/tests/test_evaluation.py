"""Addendum V: evaluation boundaries, the MS-057 baseline, the confirmation family."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import evaluation as ev
from marketscope_research import model_open as mo


def planted(n=400, seed=0):
    """Noisy early line L = T + e, close = T. The 'model' knows nothing about T; the baseline knows T roughly."""
    rng = np.random.default_rng(seed)
    t = rng.normal(0, 6, n)
    early = t + rng.normal(0, 1.0, n)
    model = rng.normal(0, 6, n)            # useless
    baseline = t + rng.normal(0, 0.5, n)   # the market's own earlier information
    return pd.DataFrame({"event_id": [f"g{i}" for i in range(n)], "week": np.arange(n) % 12, "pin_d": early,
                         "model_line": model, "x": model - early, "xb": baseline - early, "y": t - early})


def test_a_useless_model_gets_a_positive_slope_from_the_shared_line():
    f = planted()
    slope = ev.ols_ci(f, "y", ["x"])[0]
    assert slope.low > 0  # the trap Addendum V describes
    perm = mo.permutation_slopes(f, n=200)
    assert np.nanmean(perm) > 0 and np.nanquantile(perm, 0.025) > 0


def test_a_noisy_baseline_leaves_a_small_bias_that_the_permutation_null_catches():
    f = planted()
    model, base = ev.ols_ci(f, "y", ["x", "xb"])
    assert base.low > 0.5 and abs(model.value) < 0.02  # almost all of the slope was the shared line
    null = mo.joint_permutation(f, n=300)
    assert model.value <= np.quantile(null, 0.975)  # Addendum W: not credited


def test_an_informative_model_beats_the_permutation_null():
    f = planted()
    rng = np.random.default_rng(5)
    t = f["y"] + f["pin_d"]
    informed = t + rng.normal(0, 2, len(f))  # knows T better than the early line's error suggests
    g = f.assign(model_line=informed, x=informed - f["pin_d"])
    model, _ = ev.ols_ci(g, "y", ["x", "xb"])
    assert model.low > 0 and model.value > np.quantile(mo.joint_permutation(g, n=300), 0.975)


def test_mean_bootstrap_clusters_and_p_value():
    df = pd.DataFrame({"event_id": ["a", "a", "b", "c"], "week": [1, 1, 1, 2], "v": [1.0, 3.0, 2.0, 2.0]})
    by_game = ev.mean_bootstrap(df, "v")
    by_week = ev.mean_bootstrap(df, "v", cluster="week")
    assert by_game.value == by_week.value == 2.0
    assert by_game.clusters == 3 and by_week.clusters == 2 and by_game.p < 0.05
    assert ev.boot_p(np.array([-1.0, 1.0, 2.0, 3.0])) == 0.5


def test_ols_ci_ignores_row_order():
    f = planted(120)
    a = ev.ols_ci(f, "y", ["x"], resamples=300)[0]
    b = ev.ols_ci(f.sample(frac=1, random_state=3), "y", ["x"], resamples=300)[0]
    assert (a.low, a.high) == pytest.approx((b.low, b.high))


def test_holm_step_down():
    got = ev.holm({"a": 0.001, "b": 0.02, "c": 0.03, "d": 0.5})
    assert got == {"a": True, "b": False, "c": False, "d": False}  # 0.02 > 0.05 / 3 stops the procedure
    assert ev.holm({"a": 0.01, "b": 0.02}) == {"a": True, "b": True}


def test_frozen_first_keeps_decisions_after_the_freeze():
    df = pd.DataFrame({"decision_at": pd.to_datetime(["2026-10-21T20:00Z", "2026-10-22T01:00Z"], utc=True)})
    assert len(ev.frozen_first(df, "decision_at", "O")) == 1


def test_market_ratings_recover_planted_teams_point_in_time():
    rng = np.random.default_rng(1)
    teams = [f"T{i}" for i in range(8)]
    true = dict(zip(teams, rng.normal(0, 5, 8)))
    rows, k0 = [], pd.Timestamp("2026-09-10T17:00Z")
    for w in range(16):
        order = rng.permutation(teams)
        for h, a in zip(order[::2], order[1::2]):
            rows.append({"home": h, "away": a, "neutral": False, "kickoff": k0 + pd.Timedelta(days=7 * w),
                         "close": -(true[h] - true[a] + 1.6)})
    closes = pd.DataFrame(rows)
    ratings, hfa = mo.market_ratings(closes, k0 + pd.Timedelta(days=60))
    est = np.array([ratings[t] for t in teams])
    assert np.corrcoef(est, [true[t] for t in teams])[0, 1] > 0.95
    assert hfa == pytest.approx(1.6, abs=0.5)
    assert mo.market_ratings(closes, k0) is None  # nothing final before the first kickoff


def test_mean_sensitivity_shifts_the_null_and_keeps_the_frozen_subset_apart():
    rng = np.random.default_rng(1)
    n = 300
    df = pd.DataFrame({"event_id": [f"g{i // 3}" for i in range(n)], "week": (np.arange(n) // 30) + 7,
                       "first": (rng.random(n) < 0.7).astype(float),
                       "decided_at": pd.date_range("2026-10-19T00:00Z", periods=n, freq="h")})
    s = ev.mean_sensitivity(df, "first", addendum="C", decision_col="decided_at", null=0.5)
    assert s.game.value == pytest.approx(df["first"].mean())
    assert s.game.low > 0.5 and s.game.p < 0.01  # tested against 0.5, not 0
    assert s.week.clusters == df["week"].nunique() and s.game.clusters == df["event_id"].nunique()
    late = df[df["decided_at"] > ev.frozen_at("C")]
    assert s.frozen.n == len(late) and s.frozen.value == pytest.approx(late["first"].mean())


def test_slope_sensitivity_and_lines():
    f = planted()
    f["decided_at"] = pd.Timestamp("2026-11-01", tz="UTC")
    s = ev.slope_sensitivity(f, "y", "x", addendum="O", decision_col="decided_at")
    assert s.game.value == pytest.approx(ev.ols_ci(f, "y", ["x"])[0].value)
    assert s.frozen is not None and s.frozen.n == len(f)
    lines = ev.sensitivity_lines("MS-057 slope", s)
    assert any("Weeks resampled" in line for line in lines) and any("Addendum O" in line for line in lines)


def test_record_family_upserts(tmp_path):
    path = tmp_path / "family.json"
    for p in (0.2, 0.01):
        ev.record_family("S1", study="MS-043", primary="S1 lead share", addendum="C", p=p, value=0.7, low=0.6,
                         high=0.8, claimed=True, report="r.md", games=50, weeks=8, path=path)
    import json
    data = json.loads(path.read_text())
    assert list(data) == ["S1"] and data["S1"]["p"] == 0.01


def test_the_summary_counts_unrun_primaries_with_p_one():
    from marketscope_research import run_confirmation_summary as cs

    recorded = {"MS-043 S1": {"p": 0.0001, "value": 0.7, "low": 0.6, "high": 0.8, "claimed": True},
                "MS-050 J2": {"p": 0.02, "value": 0.01, "low": 0.001, "high": 0.02, "claimed": True}}
    rows, survives = cs.summarize(recorded)
    assert len(rows) == len(cs.FAMILY) == 18
    assert survives["MS-043 S1"]  # 0.0001 < 0.05 / 18
    assert not survives["MS-050 J2"]  # 0.02 > 0.05 / 17: unrun primaries still count
    assert sum("not run yet" in r[5] for r in rows) == 16


def test_a_two_interval_primary_shows_both_intervals(tmp_path):
    from marketscope_research import run_confirmation_summary as cs

    path = tmp_path / "family.json"
    ev.record_family("MS-055b alternates", study="MS-055b", primary="alternates", addendum="Q (R)", p=0.0,
                     value=0.036, low=0.026, high=0.046, claimed=False, report="r.md",
                     direct=ev.Boot(-0.062, -0.075, -0.048, 1786, 114, 0.0), path=path)
    import json
    recorded = json.loads(path.read_text())
    assert recorded["MS-055b alternates"]["direct"] == {"value": -0.062, "low": -0.075, "high": -0.048, "n": 1786}
    rows, _ = cs.summarize(recorded)
    row = next(r for r in rows if r[1].startswith("alternates"))
    assert row[3].startswith("engine +0.0360") and "direct −0.0620".replace("−", "-") in row[3]
    assert row[5] == "no claim" and row[6] == "–"


def test_only_confirmation_reports_say_what_was_seen_first():
    assert ev.seen_first("discovery", "props") == []
    assert "Addendum AR" in ev.seen_first("confirmation", "props")[0] and "week 15" in ev.seen_first("confirmation", "main")[0]
