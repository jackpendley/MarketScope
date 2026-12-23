"""MS-113 charted-data pieces on synthetic Big Data Bowl-shaped frames (no Kaggle data is read)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import ms113_charted as ch

POS = {"ol1": "OL", "ol2": "OL", "te1": "TE", "wr1": "WR", "cb1": "DB"}


DB = pd.DataFrame({"game_id": ["h1", "h1", "h1"], "play_id": [10, 20, 40], "target": ["wr1", "te1", None],
                   "epa": [1.5, -0.5, 0.2]})


def test_blocking_labels_both_sources():
    b21 = pd.DataFrame({"player": ["ol1", "ol1", "te1", "wr1"], "game_id": ["g1", "g2", "g1", "g1"],
                        "pff_role": ["Pass Block", "Pass Block", "Pass Route", "Pass Block"],
                        "pff_hitAllowed": [1, 0, 0, 0], "pff_hurryAllowed": [1, 0, 0, 0], "pff_sackAllowed": [0, 0, 0, 0]})
    b27 = pd.DataFrame({"player": ["ol2", "ol2", "te1", "ol2", "te1"], "season": 2024,
                        "game_id": ["h1", "h1", "h1", "h1", "h1"], "play_id": [10, 20, 10, 30, 20],
                        "pressure_allowed": ["True", False, np.nan, True, False],
                        "route_ran": [np.nan, np.nan, "FLAT", np.nan, "GO"]})
    x = ch.blocking_labels(b21, b27, DB, POS)
    assert set(x["player"]) == {"ol1", "ol2"}  # route runners, receivers and unrecorded rows dropped
    r = x[x["player"] == "ol1"].set_index("game_id")
    assert r.loc["g1", "allowed"] == 1 and r.loc["g1", "snaps"] == 1  # hit + hurry on one snap is one pressure
    ol2 = x[x["player"] == "ol2"].iloc[0]
    assert ol2["edition"] == 2024 and ol2["snaps"] == 2 and ol2["allowed"] == 1  # play 30 is not a dropback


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
    rates = pd.DataFrame({"edition": np.where(np.arange(n) < 150, 2021, 2024), "shrunk": y, "n": 200.0})
    pred = ch.cross_fit(rates, X)
    assert np.corrcoef(pred, y)[0, 1] > 0.9
    assert ch.predict(ch.ridge(X, y, rates["n"]), X.assign(noise=np.nan)).notna().all()  # missing -> mean


def test_route_labels_and_protection_share():
    b27 = pd.DataFrame({"game_id": ["h1", "h1"], "play_id": [10, 30], "season": 2023,
                        "player": ["te1", "te1"], "route_ran": ["FLAT", "GO"]})
    db = DB.assign(season=2023, off=[["te1", "ol1"], ["te1"], ["ol1"]])
    r = ch.route_labels(b27, db, POS, cohort={"te1"})
    # on the field for dropbacks 10 and 20 (a blocking snap has no row); play 30 is not a dropback
    assert r.loc[("te1", 2023), "snaps"] == 2 and r.loc[("te1", 2023), "routes"] == 1
    assert ch.route_labels(b27, db, POS, cohort=set()).empty
    b21 = pd.DataFrame({"game_id": ["g1"] * 4, "play_id": [1, 1, 2, 3], "player": ["ol1", "cb1", "cb1", "cb1"],
                        "pff_role": ["Pass Block", "Pass Rush", "Pass Rush", "Pass Rush"],
                        "pff_hit": [0, 1, 0, 1], "pff_hurry": [0, 0, 1, 0], "pff_sack": [0, 0, 0, 0],
                        "pff_hitAllowed": [1, 0, 0, 0], "pff_hurryAllowed": [0, 0, 0, 0], "pff_sackAllowed": [0, 0, 0, 0]})
    assert ch.ol_pressure_share(b21, POS) == pytest.approx(1 / 3)
