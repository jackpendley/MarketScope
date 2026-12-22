"""MS-113 runner helpers on synthetic data: unit points, special-teams shrinkage, the R4 panel, play weights."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import ms113


def test_units_of_turns_unit_coefficients_into_season_points():
    fitv = pd.DataFrame({"model": ["PR", "RU", "RU", "PE"], "kind": ["uoff", "uoff", "udef", "uoff"],
                         "player": ["2024:DEN"] * 4, "value": [0.02, 0.05, -0.01, 0.0], "exposure": 1.0})
    d = pd.DataFrame({"season": 2024, "kind": ["db"] * 3 + ["run"] * 2, "off_team": ["DEN"] * 5,
                      "def_team": ["DEN", "DEN", "KC", "DEN", "KC"]})
    u = ms113.units_of(fitv, d).loc[(2024, "DEN")]
    assert u["pr_points"] == pytest.approx(0.02 * 3) and u["ru_points"] == pytest.approx(0.05 * 2)
    assert u["run_defense"] == pytest.approx(-0.01 * 1)  # one run against DEN


def test_st_values_shrinks_by_reliability():
    rng = np.random.default_rng(0)
    rows = []
    for s in (2016, 2017, 2018):
        for k in range(30):
            skill = rng.normal(0, 0.3)
            for g in range(16):
                rows += [{"game_id": f"{s}_{g:02d}_A_B", "player": f"k{k}", "season": s, "role": "K",
                          "points": skill + rng.normal(0, 1.0)} for _ in range(2)]
    v = ms113.st_values(pd.DataFrame(rows))
    assert 0 < v.attrs["k"]["K"] < np.inf
    assert (v["points"].abs() <= v["raw"].abs() + 1e-9).all()  # shrinkage only moves toward zero


def test_panel_merges_all_pro_and_pro_bowl_without_alternates():
    pos = {}
    p = ms113.panel(pos)
    assert {"player", "season", "all_pro"} <= set(p.columns)
    pb = pd.read_csv(ms113.PRO_BOWL, comment="#")
    alt_only = set(zip(pb.loc[pb["selection"] == "alternate", "gsis_id"], pb.loc[pb["selection"] == "alternate",
                                                                                   "season"]))
    voted = set(zip(pb.loc[pb["selection"] != "alternate", "gsis_id"], pb.loc[pb["selection"] != "alternate",
                                                                               "season"]))
    in_panel = set(zip(p["player"], p["season"]))
    assert not ((alt_only - voted) - set(zip(p.loc[p["all_pro"], "player"], p.loc[p["all_pro"], "season"]))) & in_panel


def test_garbage_weights():
    rows = pd.DataFrame({"wp": [0.01, 0.5, 0.97]})
    assert list(ms113.weights(rows, True)) == [0.25, 1.0, 0.25]
    assert ms113.weights(rows, False) is None
