"""MS-157's definitions on a synthetic starter table (no real games)."""

import pandas as pd

from marketscope_research.run_ms157 import flags


def test_change_anticipation_and_first_start():
    # g2: a surprise change (expected rud, howard started); g4: an anticipated change to a new starter (new)
    st = pd.DataFrame({
        "game_id": ["g1", "g2", "g3", "g4"], "team": "PIT",
        "exp_qb": ["rud", "rud", "how", "new"], "p_exp": [1.0, 1.0, 1.0, 0.9],
        "prev_qb": [None, "rud", "how", "how"], "actual_qb": ["rud", "how", "how", "new"]})
    f = flags(st, pd.Series({"g1": 1, "g2": 2, "g3": 3, "g4": 4})).set_index("game_id")
    assert list(f["change"]) == [False, True, False, True]
    assert list(f["anticipated"]) == [False, False, False, True]
    assert list(f["first_start"]) == [True, True, False, True]
    assert list(f["expected_wrong"]) == [False, True, False, False]
