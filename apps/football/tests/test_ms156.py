"""MS-156's team component on synthetic regulars: a planted team effect is recovered, pure noise gives none."""

import numpy as np
import pandas as pd

from marketscope_football.ratings.ms156 import components


def _league(team_sd: float, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    teams = [f"T{i:02d}" for i in range(32)]
    effect = dict(zip(teams, rng.normal(0, team_sd, 32)))
    rows = [{"team": t, "per_play": effect[t] + rng.normal(0, 0.01), "plays": 900.0} for t in teams for _ in range(5)]
    return pd.DataFrame(rows), effect


def test_planted_team_effect_is_recovered_and_noise_is_left_alone():
    reg, effect = _league(0.02, 1)
    c = components(reg, np.random.default_rng(0)).set_index("team")
    assert c["lam"].iloc[0] > 0.8  # the team effect is large against the noise
    assert np.corrcoef(c["c"], pd.Series(effect)[c.index])[0, 1] > 0.95
    reg0, _ = _league(0.0, 2)
    c0 = components(reg0, np.random.default_rng(0))
    assert (c0["lam"] < 0.3).all() and c0["c"].abs().max() < 0.005
