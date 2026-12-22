"""MS-106 (design_ms106.py) on synthetic data: component plus-minus recovers planted effects, linemen have no
passing column, priors round-trip, shrinkage constants are recovered, and role uses earlier games only."""

from __future__ import annotations

import numpy as np
import pandas as pd

from marketscope_football.ratings import ms106_data as md
from marketscope_football.ratings import ms106_fit as mf
from marketscope_football.ratings.ms106 import ewma_plays, player_classes


def synthetic_plays(n_games: int = 160, seed: int = 0) -> tuple[pd.DataFrame, dict]:
    """Two offenses and two defenses rotating; one quarterback is better (+0.3 EPA a dropback), one left tackle
    allows more pressure (+0.25), and backups fill in at random so individual effects are identified."""
    rng = np.random.default_rng(seed)
    pos = {}
    off_pool, def_pool = [], []
    for t in range(4):
        roster = {"QB": [f"qb{t}a", f"qb{t}b"], "RB": [f"rb{t}"], "WR": [f"wr{t}{i}" for i in range(4)],
                  "TE": [f"te{t}"], "OL": [f"ol{t}{i}" for i in range(7)]}
        for g, ps in roster.items():
            for p in ps:
                pos[p] = g
        off_pool.append(roster)
        droster = {"DL": [f"dl{t}{i}" for i in range(6)], "LB": [f"lb{t}{i}" for i in range(4)],
                   "DB": [f"db{t}{i}" for i in range(6)]}
        for g, ps in droster.items():
            for p in ps:
                pos[p] = g
        def_pool.append(droster)
    rows = []
    for gi in range(n_games):
        o, dd = gi % 4, (gi + 1) % 4
        for k in range(60):
            r, dr = off_pool[o], def_pool[dd]
            qb = r["QB"][0] if rng.random() < 0.6 else r["QB"][1]
            ol = list(rng.choice(r["OL"], 5, replace=False))
            off = [qb, r["RB"][0], r["TE"][0], *rng.choice(r["WR"], 3, replace=False), *ol]
            de = [*rng.choice(dr["DL"], 4, replace=False), *rng.choice(dr["LB"], 3, replace=False),
                  *rng.choice(dr["DB"], 4, replace=False)]
            kind = "db" if rng.random() < 0.6 else "run"
            press = float(rng.random() < 0.25 + 0.25 * ("ol00" in ol)) if kind == "db" else np.nan
            epa = rng.normal(0, 1.0) + (0.3 if (kind == "db" and qb == "qb0a") else 0.0) - 0.6 * (press == 1.0)
            rows.append({"game_id": f"g{gi}", "season": 2020, "week": 1 + gi % 17, "off_team": f"T{o}",
                         "def_team": f"T{dd}", "home": float(gi % 2), "epa": epa, "down": 1 + k % 3, "ydstogo": 10,
                         "yardline_100": 50, "wp": 0.5, "shotgun": 1.0, "no_huddle": 0.0, "kind": kind,
                         "was_pressure": press, "target": off[3] if kind == "db" else None,
                         "carrier": off[1] if kind == "run" else None, "off": off, "def": de})
    return pd.DataFrame(rows), pos


def test_planted_effects_and_structural_zeros():
    d, pos = synthetic_plays()
    lams = {c: 30.0 for m in ("PR", "PE") for c in mf.class_order(m)}  # light penalties: recovery, not selection
    pe_rows = mf.model_rows(d, "PE").reset_index(drop=True)
    pe = mf.design(pe_rows, "PE", pos)
    beta = mf.fit(pe, pe_rows["epa"].to_numpy(), lams)
    v = mf.coefficient_values(pe, beta, cost=0.6).set_index(["kind", "player"])["value"]
    assert v[("off", "qb0a")] > v[("off", "qb0b")] + 0.1
    assert not any(pos.get(p) in ("OL", "DL") for _, p in pe.keys if _ in ("off", "def"))
    pr_rows = mf.model_rows(d, "PR").reset_index(drop=True)
    pr = mf.design(pr_rows, "PR", pos)
    cost = mf.pressure_cost(d)
    assert 0.4 < cost < 0.8
    vb = mf.coefficient_values(pr, mf.fit(pr, pr_rows["was_pressure"].to_numpy(), lams), cost)
    vb = vb.set_index(["kind", "player"])["value"]
    ol = vb[[k for k in vb.index if k[0] == "off" and pos[k[1]] == "OL" and k[1].startswith("ol0")]]
    assert ol.idxmin() == ("off", "ol00")  # the leaky tackle is the worst pass protector on his line
    assert not any(pos.get(p) == "WR" for k, p in pr.keys if k == "off")


def test_prior_round_trip():
    d, pos = synthetic_plays(40)
    for model in ("PR", "PE", "RU"):
        rows = mf.model_rows(d, model).reset_index(drop=True)
        dz = mf.design(rows, model, pos)
        beta = np.zeros(dz.X.shape[1])
        beta[: dz.n_cols] = np.linspace(-0.2, 0.2, dz.n_cols)
        vals = mf.coefficient_values(dz, beta, cost=0.7)
        prior = {(model, k, p): v for k, p, v in zip(vals["kind"], vals["player"], vals["value"])}
        mu = mf.prior_vector(dz, prior, 0.7)
        keep = [i for i, (k, _) in enumerate(dz.keys) if k not in ("uoff", "udef")]
        assert np.allclose(mu[keep], beta[keep])


def test_cv_picks_grid_values():
    d, pos = synthetic_plays(40)
    rows = mf.model_rows(d, "RU").reset_index(drop=True)
    dz = mf.design(rows, "RU", pos)
    lams, trace = mf.cv_penalties(dz, rows["epa"].to_numpy(), folds=3, passes=1, grid=(100.0, 1000.0))
    assert set(lams) == set(trace)
    assert all(v in (100.0, 1000.0, mf.UNIT_OFF) for v in lams.values())


def test_reliability_recovers_k():
    rng = np.random.default_rng(1)
    rows = []
    m, sd = 0.3, 0.06  # true rates ~ N(0.3, 0.06): k = m(1-m)/sd^2 = 58
    for p in range(400):
        rate = rng.normal(m, sd)
        for w in range(1, 17):
            n = 20
            rows.append({"player": f"p{p}", "season": 2016, "week": w, "group": "QB",
                         "sacks_suffered": rng.binomial(n, rate), "dropbacks": n})
    pg = pd.DataFrame(rows)
    rel = md.reliability(pg, (2016,))
    mm, k = rel[("QB", "sack_rate")]
    assert abs(mm - 0.3) < 0.01
    assert 35 < k < 95
    sums = pd.DataFrame({"group": ["QB", "QB"], "sacks_suffered": [0.0, 300.0], "dropbacks": [0.0, 1000.0]})
    f = md.shrunk_features(sums, rel)
    assert abs(f["sack_rate"].iloc[0] - mm) < 1e-12  # no data: the position mean
    assert abs(f["sack_rate"].iloc[1] - 0.3) < 0.02  # a full season mostly stands


def test_ewma_uses_earlier_games_only():
    pg = pd.DataFrame({"player": ["a"] * 4, "season": [2020] * 4, "snaps": [60.0, 60.0, 10.0, 10.0],
                       "kickoff": pd.date_range("2020-09-10", periods=4, freq="7D")})
    e = ewma_plays(pg, 1.0)
    assert np.isnan(e[0])  # no earlier game, no previous season
    assert e[1] == 60.0 and e[2] == 60.0
    assert 10.0 < e[3] < 60.0 and e[3] < 35.0  # half-life one game: the drop shows at once


def test_player_classes_follow_the_design():
    assert ("PE", "off") not in player_classes("OL") and ("PR", "off") in player_classes("OL")
    assert ("PE", "def") not in player_classes("DL") and ("PR", "def") in player_classes("DL")
    assert ("PE", "tgt") in player_classes("TE") and ("RU", "car") in player_classes("RB")
