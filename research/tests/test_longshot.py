"""MS-073 (Addendum Y): the runner's statistics on synthetic games with a known answer. Not real data."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import quant
from marketscope_research import run_longshot as rl


def synthetic(n_seasons: int, slope: float, seed: int = 1, first: int = 2016, per_week: int = 16) -> pd.DataFrame:
    """SYNTHETIC games priced with a 4.5% margin; the home side wins with probability σ(slope · logit(Shin p)),
    so slope 1 means Shin's probabilities are exactly right."""
    rng = np.random.default_rng(seed)
    rows = []
    for season in range(first, first + n_seasons):
        for week in range(1, 18):
            for _ in range(per_week):
                p = 1 / (1 + np.exp(-rng.normal(0, 0.87)))
                d_home, d_away = 1 / (p * 1.045), 1 / ((1 - p) * 1.045)
                if d_home <= 1.01 or d_away <= 1.01:
                    continue
                rows.append({"season": season, "week": week, "d_home": d_home, "d_away": d_away})
    g = pd.DataFrame(rows)
    g = pd.concat([g, pd.DataFrame([rl.quant_probs(h, a) for h, a in zip(g["d_home"], g["d_away"])])], axis=1)
    true = 1 / (1 + np.exp(-slope * rl.logit(g["p_shin"].to_numpy())))
    g["home_win"] = (rng.random(len(g)) < true).astype(int)
    g["season_week"] = g["season"].astype(str) + "-" + g["week"].astype(str)
    return g


def test_logistic_fit_recovers_known_coefficients():
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1, 20_000)
    y = (rng.random(x.size) < 1 / (1 + np.exp(-(0.2 + 1.3 * x)))).astype(float)
    a, b = rl.fit_logistic(x, y)
    assert a == pytest.approx(0.2, abs=0.05)
    assert b == pytest.approx(1.3, abs=0.05)


def test_calibrated_prices_give_slope_near_one_and_no_claim():
    g = synthetic(7, 1.0)
    r = rl.y1(g)
    assert r["claim_by"] == "season"
    assert r["slope"] == pytest.approx(1.0, abs=0.12)
    assert not r["excludes_1"]


def test_a_strong_bias_is_found_in_the_right_direction():
    r = rl.y1(synthetic(7, 1.6, seed=3))
    assert r["excludes_1"] and r["direction"] == "favourite–longshot"
    assert rl.y1(synthetic(7, 0.5, seed=4))["direction"] == "reverse"


def test_few_seasons_use_week_blocks():
    assert rl.claim_cluster(synthetic(4, 1.0)) == "season_week"


def test_bootstrap_is_reproducible():
    g = synthetic(4, 1.0, per_week=6)
    stat = lambda f: float(f["home_win"].mean())  # noqa: E731
    assert rl.cluster_bootstrap(g, "season_week", stat, 200) == rl.cluster_bootstrap(g, "season_week", stat, 200)


def test_prepare_applies_addendum_y_rules():
    games = pd.DataFrame([
        {"season": 2016, "week": 1, "home_ml": -150, "away_ml": 130, "home_score": 24, "away_score": 17},
        {"season": 2016, "week": 1, "home_ml": 105, "away_ml": 105, "home_score": 20, "away_score": 10},  # no margin
        {"season": 2016, "week": 2, "home_ml": -110, "away_ml": -110, "home_score": 20, "away_score": 20},  # tie
        {"season": 2016, "week": 2, "home_ml": None, "away_ml": -110, "home_score": 3, "away_score": 0},
    ])
    g = rl.prepare(games)
    assert len(g) == 1 and g.attrs["excluded_no_margin"] == 1
    assert g.loc[0, "home_win"] == 1
    assert g.loc[0, "p_shin"] + 0 == pytest.approx(quant.devig([1 / quant.american_to_decimal(-150),
                                                                 1 / quant.american_to_decimal(130)], "shin")[0])


def test_discovery_cannot_read_held_out_seasons():
    with pytest.raises(SystemExit):
        rl.check_phase(pd.DataFrame({"season": [2022, 2023]}), "discovery")
    rl.check_phase(pd.DataFrame({"season": [2016, 2022]}), "discovery")


def test_descriptive_tables_are_consistent():
    g = synthetic(7, 1.0, per_week=8)
    bands = rl.y3(g)
    assert sum(b["n"] for b in bands) == len(g)
    fav, dog = rl.y4(g)
    assert fav["fair_return"] < 0 and dog["fair_return"] < fav["fair_return"]  # Shin puts margin on longshots
    y2 = rl.y2(g)
    assert set(y2["methods"]) == set(rl.METHODS)


def test_exchange_prices_without_margin_are_normalised():
    p = rl.fair_probabilities(2.04, 2.04)
    assert p["shin"] == pytest.approx(0.5)
