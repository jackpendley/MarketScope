"""MS-113 fitting pieces on synthetic data: directional columns separate a left tackle from a right tackle when
presence alone can't; the empirical-Bayes penalty; posterior SDs; line allocation sums to the line."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import ms106_fit as f6
from marketscope_football.ratings import ms113_fit as f13
from marketscope_football.ratings.ms113_line import responsibility

LINE = ["lt", "lg", "c", "rg", "rt"]


def _runs(n=6000, seed=0):
    """Every run has the same five linemen and one TE (presence can't separate them), aimed by the design's own
    responsibility matrix; the LT adds +0.6 EPA per unit of responsibility, the RT -0.6."""
    rng = np.random.default_rng(seed)
    dirs = [("left", "end"), ("left", "tackle"), ("left", "guard"), ("middle", None), ("right", "guard"),
            ("right", "tackle"), ("right", "end")]
    pick = rng.integers(0, len(dirs), n)
    slots = dict(zip(LINE, ["LT", "LG", "C", "RG", "RT"]))
    w = [responsibility(*dirs[k], slots, ["te"]) for k in pick]
    eff = np.array([0.6 * x.get("lt", 0) - 0.6 * x.get("rt", 0) for x in w])
    d = pd.DataFrame({"game_id": [f"g{i // 60}" for i in range(n)], "season": 2020, "kind": "run",
                      "off": [LINE + ["rb", "te"]] * n, "def": [["d1"]] * n, "target": None, "carrier": "rb",
                      "off_team": "AAA", "def_team": "BBB", "down": 1.0, "ydstogo": 10.0, "yardline_100": 50.0,
                      "wp": 0.5, "home": 1.0, "shotgun": 0.0, "no_huddle": 0.0, "was_pressure": np.nan, "dir": w})
    y = eff + rng.normal(0, 1.0, n)
    return d, y


def test_directional_columns_recover_left_and_right_tackles():
    d, y = _runs()
    pos = {p: "OL" for p in LINE} | {"rb": "RB", "te": "TE", "d1": "DL"}
    dz = f13.design(d, "RU", pos)
    assert "RU:dir:OL" in set(dz.classes)
    beta = f6.fit(dz, y, dict.fromkeys(set(dz.classes), 30.0))
    v = f6.coefficient_values(dz, beta, cost=1.0)
    dirv = v[v["kind"] == "dir"].set_index("player")["coef"]
    assert dirv["lt"] > 0.4 and dirv["rt"] < -0.4
    assert abs(dirv["lg"]) < 0.15 and abs(dirv["c"]) < 0.15 and abs(dirv["te"]) < 0.15
    pres = v[v["kind"] == "off"].set_index("player")["coef"]
    assert abs(pres["lt"] - pres["rt"]) < 0.1  # presence alone sees the same five every play


def test_class_order_puts_dir_after_offense_presence():
    order = f13.class_order("RU")
    assert order.index("RU:dir:OL") == order.index("RU:off:OL") + 1
    assert f13.class_order("PR") == f6.class_order("PR")


def test_eb_penalty():
    rng = np.random.default_rng(1)
    true = rng.normal(0.05, 0.02, 400)
    n = np.full(400, 400.0)
    a = rng.binomial(200, np.clip(true, 0, 1)) / 200
    b = rng.binomial(200, np.clip(true, 0, 1)) / 200
    rel, tau2, lam = f13.eb_penalty(pd.DataFrame({"a": a, "b": b, "n": n}), sigma2=0.16)
    assert 0.3 < rel < 0.9 and tau2 == pytest.approx(0.02 ** 2, rel=0.5)
    assert lam == pytest.approx(0.16 / tau2)
    noise = pd.DataFrame({"a": rng.random(50), "b": rng.random(50), "n": 100.0})
    assert f13.eb_penalty(noise, 0.16)[2] in (float("inf"),) or f13.eb_penalty(noise, 0.16)[1] > 0


def test_posterior_sd_shrinks_with_more_plays():
    d, y = _runs(2000)
    pos = {p: "OL" for p in LINE} | {"rb": "RB", "te": "TE", "d1": "DL"}
    dz = f13.design(d, "RU", pos)
    lams = dict.fromkeys(set(dz.classes), 30.0)
    cols = np.array([dz.keys.index(("dir", "lt"))])
    sd_small = f13.posterior_sd(dz, y, f6.fit(dz, y, lams), lams, cols)[0]
    d2, y2 = _runs(8000)
    dz2 = f13.design(d2, "RU", pos)
    sd_big = f13.posterior_sd(dz2, y2, f6.fit(dz2, y2, lams), lams, np.array([dz2.keys.index(("dir", "lt"))]))[0]
    assert sd_big < sd_small


def test_line_allocation_sums_to_the_line():
    units = pd.DataFrame({"pr_points": [10.0], "ru_points": [20.0]},
                         index=pd.MultiIndex.from_tuples([(2024, "DEN")], names=["season", "team"]))
    ol = pd.DataFrame({"season": 2024, "team": "DEN", "player": LINE, "points": [1, 2, 3, 4, 5.0],
                       "snaps": [1000, 1000, 1000, 500, 500.0]})
    o = f13.line_values(units, ol, share_pr=0.8, share_ru=0.5)
    assert o["allocated"].sum() == pytest.approx(0.8 * 10 + 0.5 * 20)
    lines = o.attrs["lines"]
    assert lines.loc[(2024, "DEN"), "line_value"] == pytest.approx(o["published"].sum())
