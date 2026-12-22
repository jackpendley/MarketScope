"""MS-113 charted-data pieces on synthetic Big Data Bowl-shaped frames (no Kaggle data is read)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import ms113_charted as ch

POS = {"ol1": "OL", "ol2": "OL", "te1": "TE", "wr1": "WR", "cb1": "DB"}


def test_blocking_labels_both_editions():
    b21 = pd.DataFrame({"player": ["ol1", "ol1", "te1", "wr1"], "game_id": ["g1", "g2", "g1", "g1"],
                        "pff_role": ["Pass Block", "Pass Block", "Pass Route", "Pass Block"],
                        "pff_hitAllowed": [1, 0, 0, 0], "pff_hurryAllowed": [1, 0, 0, 0], "pff_sackAllowed": [0, 0, 0, 0]})
    b22 = pd.DataFrame({"player": ["ol2", "ol2", "te1"], "game_id": ["h1", "h1", "h1"],
                        "pressureAllowedAsBlocker": [1, 0, np.nan]})
    x = ch.blocking_labels(b21, b22, POS)
    assert set(x["player"]) == {"ol1", "ol2"}  # route runner, receiver and unrecorded rows dropped
    r = x[x["player"] == "ol1"].set_index("game_id")
    assert r.loc["g1", "allowed"] == 1 and r.loc["g1", "snaps"] == 1  # hit + hurry on one snap is one pressure
    assert x.loc[x["player"] == "ol2", "allowed"].sum() == 1


def test_split_rates_and_shrink():
    lab = pd.DataFrame({"edition": 2021, "player": "ol1", "group": "OL", "game_id": ["g1", "g2", "g3", "g4"],
                        "snaps": [40, 40, 40, 40], "allowed": [4, 0, 2, 0]})
    r = ch.split_rates(lab).iloc[0]
    assert r["n"] == 160 and r["rate"] == pytest.approx(6 / 160)
    assert r["a"] == pytest.approx(6 / 80) and r["b"] == 0
    s = ch.shrink(pd.Series([0.1, 0.0]), pd.Series([100.0, 100.0]), reliability=0.5)
    assert s.tolist() == pytest.approx([0.075, 0.025])
    assert ch.shrink(pd.Series([0.1, 0.0]), pd.Series([100.0, 100.0]), reliability=0.0).tolist() == [0.05, 0.05]


def test_ridge_cross_fit_recovers_a_signal():
    rng = np.random.default_rng(0)
    n = 300
    X = pd.DataFrame({"holding_rate": rng.normal(size=n), "noise": rng.normal(size=n)})
    y = 0.05 + 0.01 * X["holding_rate"] + rng.normal(0, 0.002, n)
    rates = pd.DataFrame({"edition": np.where(np.arange(n) < 150, 2021, 2022), "shrunk": y, "n": 200.0})
    pred = ch.cross_fit(rates, X)
    assert np.corrcoef(pred, y)[0, 1] > 0.9
    assert ch.predict(ch.ridge(X, y, rates["n"]), X.assign(noise=np.nan)).notna().all()  # missing -> mean


def test_route_and_coverage_labels():
    db = pd.DataFrame({"game_id": ["g1", "g1"], "play_id": [10, 20], "target": ["wr1", "te1"], "epa": [1.5, -0.5]})
    b22 = pd.DataFrame({"game_id": ["g1", "g1", "g1", "g1"], "play_id": [10, 20, 30, 10],
                        "player": ["te1", "te1", "te1", "cb1"], "wasRunningRoute": [1, np.nan, 1, np.nan],
                        "matchup": [None, None, None, "wr1"]})
    r = ch.route_labels(b22, db, POS)
    assert r.loc["te1", "snaps"] == 2 and r.loc["te1", "routes"] == 1  # play 30 is not a dropback
    c = ch.coverage_labels(b22, db)
    assert c.loc[c["player"] == "cb1", "allowed"].iat[0] == 1.5
