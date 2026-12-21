"""MS-067b pieces on synthetic data: fill-in replacement, the per-group penalty search, play prediction with unknown
players, and the season-block p-value (no real lineups)."""

import numpy as np
import pandas as pd

from marketscope_football.ratings import ms067b as B
from marketscope_football.ratings.player_value import design


def test_fill_in_replacement_uses_backups_who_played_when_a_regular_was_out():
    # Team A's QB1 "q1" (most plays) misses game g2; "q2" fills in. Team B's QB1 plays every game, so its backup's garbage-time
    # snaps in g1 are not fill-in plays.
    pgp = pd.DataFrame({
        "season": 2025, "group": "QB",
        "game_id": ["g0", "g1", "g1", "g2", "g1", "g1", "g2"],
        "team": ["A", "A", "A", "A", "B", "B", "B"],
        "player": ["q1", "q1", "q2", "q2", "b1", "b2", "b1"],
        "plays": [61, 60, 2, 62, 60, 5, 61]})
    reps, n = B.fill_in_replacement(pgp, {"q1": 0.10, "q2": -0.08, "b1": 0.05, "b2": 0.30})
    assert n["QB"] == 62 and reps["QB"] == -0.08


def _synthetic_plays(n_games=120, seed=1):
    rng = np.random.default_rng(seed)
    offense = {"A": ["qa"] + [f"a{i}" for i in range(10)], "B": ["qb"] + [f"b{i}" for i in range(10)]}
    defense = {"A": [f"da{i}" for i in range(11)], "B": [f"db{i}" for i in range(11)]}
    truth = {"qa": 0.4, "qb": -0.4}
    rows = []
    for g in range(n_games):
        for k in range(60):
            o, de = ("A", "B") if k % 2 == 0 else ("B", "A")
            off = list(offense[o])
            if rng.random() < 0.3:  # the QB sits on some plays so his column is identified
                off[0] = f"backup_{o}"
            eff = sum(truth.get(p, 0.0) for p in off)
            rows.append({"game_id": f"g{g}", "season": 2025, "off": off, "def": defense[de], "epa": eff + rng.normal(0, 1.0),
                         "down": 1, "ydstogo": 10, "yardline_100": 70, "wp": 0.5, "home": float(o == "A"),
                         "off_team": o, "def_team": de})
    return pd.DataFrame(rows)


def test_group_penalty_search_lightens_the_group_with_large_effects():
    d = _synthetic_plays()
    dz = design(d)
    pos = {p: ("QB" if p.startswith(("q", "backup")) else "WR" if p[0] in "ab" else "DB") for p in
           list(dz.off_index) + list(dz.def_index)}
    lams, _ = B.cv_group_lambdas(dz, d["epa"].to_numpy(float), B.column_groups(dz, pos), np.zeros(dz.n_players))
    assert lams["QB"] < lams["WR"]


def test_predict_plays_gives_unknown_players_their_replacement_with_the_defense_sign():
    d = _synthetic_plays(n_games=4)
    dz = design(d)
    b = np.zeros(dz.n_players + B.controls(d).shape[1])
    new = pd.DataFrame([{**d.iloc[0].to_dict(), "off": ["newq"], "def": ["newd"]}])
    out = B.predict_plays(new, B.exploded(new), dz, b, {"QB": -0.1, "DB": 0.05}, {"newq": "QB", "newd": "DB"})
    # Offense at replacement -0.1; a replacement defender is worth +0.05, i.e. allows -0.05 EPA.
    assert np.isclose(out[0], -0.1 - 0.05)


def test_boot_p_is_small_for_a_consistent_effect_and_large_for_noise():
    s = pd.Series(np.repeat(np.arange(2019, 2027), 50))
    assert B.boot_p(pd.Series(np.full(400, -0.2)), s) == 0.0
    noise = pd.Series(np.tile([-1.0, 1.0], 200))
    assert B.boot_p(noise, s) > 0.5
