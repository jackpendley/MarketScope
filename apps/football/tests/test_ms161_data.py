"""MS-161 data steps on made-up players."""

import numpy as np
import pandas as pd
import pytest
from marketscope_football.ratings import ms161_data as x


def frame(first=2018, n=60, noise=0.0, seed=1):
    """n receivers a season for 2016-2020; the feature's data starts in `first` and before that is zero."""
    rng = np.random.default_rng(seed)
    skill = rng.normal(0.2, 0.05, n)
    rows = []
    for s in range(2016, 2021):
        for p in range(n):
            for w in range(1, 17):
                den = 10.0
                num = den * (skill[p] + rng.normal(0, noise)) if s >= first else 0.0
                rows.append((f"p{p}", s, w, "WR", num, den))
    return pd.DataFrame(rows, columns=["player", "season", "week", "group", "num", "den"])


FEATS = {"WR": [("rate", "num", "den")]}


def test_constants_ignore_the_seasons_before_a_feature_exists():
    m, k, first = x.constants(frame(noise=0.1), FEATS, 2021)[("WR", "rate")]
    assert first == 2018 and m == pytest.approx(0.2, abs=0.02)
    # noise 0.1 a week over 10 chances against a skill spread of 0.05: k = 10 * 0.1**2 / 0.05**2
    assert k == pytest.approx(40, rel=0.5)


def test_constants_never_read_the_season_being_valued():
    d = frame(noise=0.1)
    later = d.copy()
    later.loc[later["season"] == 2020, "num"] = 1e6
    assert x.constants(d, FEATS, 2020) == x.constants(later, FEATS, 2020)


def test_a_player_season_before_the_feature_is_missing_not_zero():
    d = frame()
    c = x.constants(d, FEATS, 2021)
    s = d.groupby(["player", "season"], as_index=False)[["num", "den"]].sum().assign(group="WR")
    out = x.shrunk(s, s["season"], FEATS, c)["rate"]
    assert out[s["season"] < 2018].isna().all() and out[s["season"] >= 2018].notna().all()


def test_a_feature_without_enough_data_is_dropped():
    assert x.constants(frame(first=2020), FEATS, 2020) == {}
    assert x.kept({}, FEATS) == {"WR": []}


def seasons(lean, n=40):
    rows = []
    for s in range(2016, 2026):
        for p in range(n):
            ps = 400.0
            rows.append({"player": f"p{p}", "season": s, "group": "RB", "snaps": 700.0, "pass_snaps": ps,
                         "targets": 40.0, "carries": 100.0, "side_plays": 1000.0, "routes": ps * lean[p]})
    return pd.DataFrame(rows)


def test_routes_follow_a_players_own_history_and_no_later_season():
    lean = np.linspace(0.6, 1.2, 40)
    d = seasons(lean)
    now = d[d["season"] == 2025].drop(columns="routes")
    est = x.estimated_routes(now, d)
    err = np.abs(est.to_numpy() / 400 - lean)
    assert err.mean() < 0.06 and np.corrcoef(est, lean)[0, 1] > 0.99
    d2 = d.copy()
    d2.loc[d2["season"] == 2025, "routes"] = 0.0
    assert np.allclose(est, x.estimated_routes(now, d2))


def test_on_field_dropbacks_counts_pass_plays_only():
    p = pd.DataFrame({"game_id": ["g"] * 3, "kind": ["db", "db", "run"], "off": [["a", "b"], ["a"], ["a", "b"]]})
    assert x.on_field_dropbacks(p).set_index("player")["routes"].to_dict() == {"a": 2, "b": 1}
