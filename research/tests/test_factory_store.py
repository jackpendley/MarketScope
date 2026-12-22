"""MS-109: which systems are stored, and as what."""

import pandas as pd

from marketscope_research.factory import store


def frame(n):
    return pd.DataFrame({
        "id": [f"s{i}" for i in range(n)], "family": "price", "market": "spreads", "source": "best", "hours": 24.0,
        "conditions": [["home"]] * n, "games_early": 30, "early": 0.01, "games_later": 20, "later": 0.0, "bets": 50,
        "mean": 0.0, "se": 0.01, "estimate": [-i / 100 for i in range(n)], "passed": False, "kept": False, "validated": False})


def test_best_keeps_the_top_and_everything_that_passed():
    s = frame(10)
    s.loc[9, ["passed", "kept"]] = True
    assert list(store.best(s, 3)["id"]) == ["s0", "s1", "s2", "s9"]


def test_rows_carry_the_stage_and_a_missing_time():
    s = frame(3)
    s.loc[1, ["passed", "kept"]] = True
    s.loc[2, ["passed", "kept", "validated"]] = True
    s.loc[0, "hours"] = float("nan")
    r = store.rows(s, 7)
    assert [x[-1] for x in r] == ["scored", "passed", "validated"]
    assert (r[0][5], r[1][5], r[0][1]) == (None, 24, 7)
    assert len(r[0]) == len(store.COLUMNS)
