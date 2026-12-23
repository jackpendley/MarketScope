"""ratings-v4's absence term on synthetic rows: (p - a) x value from the value history, home minus away."""

import pandas as pd
import pytest

from marketscope_football.ratings import v1_2
from marketscope_football.ratings.v1_2_inputs import AVAIL_V4, MEM_FEATURES
from marketscope_football.ratings.value_history import team_terms
from marketscope_football.ratings.version import V3, V4, live_specs


def test_team_terms_weights_value_by_miss_probability_minus_learned_share(tmp_path):
    hist = pd.DataFrame({"game_id": ["2024_05_X_A"] * 3, "team": ["AAA", "AAA", "AAA"],
                         "player": ["wr1", "te1", "rb1"], "value": [3.0, 1.0, None]})
    hist.to_parquet(tmp_path / "vh.parquet")
    pg = pd.DataFrame({"game_id": ["2024_05_X_A"] * 3 + ["2018_05_X_A"], "season": [2024, 2024, 2024, 2018],
                       "team": "AAA", "player": ["wr1", "te1", "rb1", "wr1"], "p": [1.0, 0.25, 1.0, 1.0],
                       "idx": [4, 4, 4, 4], "missed_idx": [(), (), (), ()]})
    t = team_terms(pg, tmp_path / "vh.parquet")
    # nothing learned yet (no earlier misses): wr1 out (3.0) + te1 a quarter (0.25); rb1 has no value; 2018 excluded
    assert t == {("2024_05_X_A", "AAA"): pytest.approx(3.25)}


def test_v4_adds_one_column_beside_v3s_and_is_not_live_yet():
    assert v1_2.cols_for(V4) == [*v1_2.cols_for(V3)[:-1], AVAIL_V4, v1_2.cols_for(V3)[-1]]
    assert set(MEM_FEATURES) <= set(v1_2.cols_for(V4))
    assert V4 not in live_specs()  # live only after gate 1 and the live-value agreement check (design_v4.py)
