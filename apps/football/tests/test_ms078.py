"""MS-078 (design_ms078.py): exposure and the weighted observation, on toy inputs."""

from collections import defaultdict, deque
from types import SimpleNamespace

import pandas as pd

from marketscope_football.ratings import ms078


def test_established_starter_is_the_most_frequent_recent_ties_to_the_latest():
    assert ms078.established(deque()) is None
    assert ms078.established(deque(["A", "A", "B", "A"])) == "A"
    assert ms078.established(deque(["A", "A", "B", "B"])) == "B"


def test_exposure_flags_non_established_starts_and_the_last_two_weeks():
    weeks = [1, 2, 3, 4, 5, 6]
    games = pd.DataFrame({"game_id": [f"g{w}" for w in weeks], "season": 2020, "week": weeks, "game_type": "REG",
                          "kickoff_utc": pd.to_datetime([f"2020-09-{10 + w}" for w in weeks], utc=True),
                          "home": "KC", "away": [f"T{w}" for w in weeks], "margin": 3.0})
    qbs = ["A", "A", "A", "B", "A", "B"]
    starters = pd.DataFrame({"game_id": games["game_id"], "team": "KC", "starter_id": qbs})
    ex = ms078.exposure(games, starters).set_index("game_id")
    assert ex["k1"].tolist() == [False, False, False, True, False, True]
    assert ex["k2"].tolist() == [False, False, False, False, False, True]  # weeks 5-6 are the last two


def test_weighted_observe_divides_n_only_for_exposed_unit_observations(monkeypatch):
    seen = []
    filt = SimpleNamespace(observe=lambda *a: seen.append(a) or -1.0)
    eng = SimpleNamespace(filters={"pass": filt, "st": filt}, use_st=True, obs=None)
    game = SimpleNamespace(game_id="g1", season=2020)
    obs = [("pass", "KC", "LV", 1.0, 0.2, 40.0), ("pass", "LV", "KC", -1.0, 0.1, 30.0), ("st", "KC", "LV", False, 0.5)]
    monkeypatch.setattr(ms078, "game_observations", lambda g, lookup: obs)  # the toy observations
    ll = defaultdict(float)
    ms078.weight_engine(eng, {("g1", "KC")}, 2.0, ll)
    eng.observe(game)
    assert [a[-1] for a in seen] == [20.0, 30.0, 0.5]
    assert ll[2020] == -2.0  # unit channels only
