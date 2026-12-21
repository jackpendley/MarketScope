"""MS-067's lineup plus-minus on synthetic plays: ridge recovers planted player effects, a prior pulls toward its
value, cross-validation picks a lambda, and replacement level and points per win are computed as designed."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import player_value as pv


def synthetic(n=6000, seed=1):
    rng = np.random.default_rng(seed)
    off = [f"o{i}" for i in range(30)]
    dfn = [f"d{i}" for i in range(30)]
    eff_o = {p: e for p, e in zip(off, np.linspace(-0.2, 0.2, 30))}
    eff_d = {p: e for p, e in zip(dfn, np.linspace(-0.2, 0.2, 30))}  # EPA allowed
    rows = []
    for i in range(n):
        o = list(rng.choice(off, 11, replace=False))
        d = list(rng.choice(dfn, 11, replace=False))
        epa = sum(eff_o[p] for p in o) + sum(eff_d[p] for p in d) + rng.normal(0, 1.0)
        rows.append({"game_id": f"g{i // 60}", "off": o, "def": d, "epa": epa, "down": 1 + i % 4, "ydstogo": 10,
                     "yardline_100": 50, "wp": 0.5, "home": float(i % 2)})
    return pd.DataFrame(rows), eff_o, eff_d


def test_ridge_recovers_the_order_of_planted_effects():
    d, eff_o, eff_d = synthetic()
    dz = pv.design(d)
    b = pv.ridge(dz.X, d["epa"].to_numpy(), dz.n_players, lam=50.0)
    v = pv.values(dz, b).set_index(["player", "side"])["value"]
    off = np.array([v[(p, "offense")] for p in eff_o])
    dfn = np.array([v[(p, "defense")] for p in eff_d])
    assert np.corrcoef(off, list(eff_o.values()))[0, 1] > 0.9
    assert np.corrcoef(dfn, [-e for e in eff_d.values()])[0, 1] > 0.9  # defense value is EPA prevented


def test_a_prior_pulls_toward_its_value_and_cv_picks_a_lambda():
    d, _, _ = synthetic(n=600)
    dz = pv.design(d)
    y = d["epa"].to_numpy()
    prior = np.full(dz.n_players, 0.5)
    b0 = pv.ridge(dz.X, y, dz.n_players, lam=1e6)
    b1 = pv.ridge(dz.X, y, dz.n_players, lam=1e6, prior=prior)
    assert np.abs(b0[:dz.n_players]).max() < 0.01 and np.allclose(b1[:dz.n_players], 0.5, atol=0.01)
    lam, err = pv.cv_lambda(dz, y, (10.0, 1e5))
    assert lam in (10.0, 1e5) and set(err) == {10.0, 1e5}


def test_replacement_level_and_points_per_win():
    vals = pd.DataFrame({"season": 2024, "group": "QB", "plays": [1000] * 32 + [100, 100], "value": [0.1] * 32 + [-0.2, -0.4]})
    assert pv.replacement(vals, {"QB": 1})[(2024, "QB")] == pytest.approx(-0.3)
    games = pd.DataFrame({"season": 2024, "game_type": "REG", "home": ["A", "B"], "away": ["B", "A"],
                          "margin": [30.0, -30.0]})
    # A: +60 point differential, 2 wins; B: -60, 0 wins. Slope 2 / 120 per point: 60 points per win.
    assert pv.points_per_win(games, [2024]) == pytest.approx(60.0)
