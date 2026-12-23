"""MS-139 on synthetic players and plays (Addendum AT)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import scoring_model as sc


def play(**kw):
    base = dict.fromkeys(sc.PLAY_COLS, 0) | {"game_id": "g", "season": 2019, "posteam": "KC", "td_team": None, "td_player_id": None, "rusher_player_id": None,
                                             "receiver_player_id": None, "yardline_100": 30, "air_yards": np.nan}
    return base | kw


def test_chances_keep_real_carries_and_targets():
    p = pd.DataFrame([play(rush_attempt=1, rusher_player_id="a", yardline_100=1, touchdown=1, td_player_id="a"),
                      play(rush_attempt=1, rusher_player_id="q", qb_kneel=1), play(rush_attempt=1, rusher_player_id="a", two_point_attempt=1, yardline_100=2),
                      play(pass_attempt=1, receiver_player_id="b", yardline_100=20, air_yards=25), play(pass_attempt=1, sack=1)])
    c = sc.chances(p).set_index("player_id")
    assert c.index.tolist() == ["a", "b"]
    assert c.loc["a", ["inside5", "td"]].tolist() == [1, 1] and c.loc["b", ["endzone", "td"]].tolist() == [1, 0]


def test_averages_never_see_the_game_itself():
    d = pd.DataFrame({"player_id": "a", "position": "RB", **{c: [1.0, 3.0, 100.0] for c in sc.PAST}})
    p = sc.past(d)
    assert np.isnan(p["tds_3"][0]) and p["tds_3"][1] == 1.0 and 1.0 < p["tds_3"][2] < 3.0 and p["n"].tolist() == [0, 1, 2]


def test_implied_points_and_defensive_touchdowns():
    g = pd.DataFrame({"game_id": ["g"], "season": [2020], "home_team": ["KC"], "away_team": ["OAK"], "spread": [-7.0], "total": [47.0]})
    p = pd.DataFrame([play(touchdown=1, td_team="KC", pass_touchdown=1), play(touchdown=1, td_team="LV", posteam="KC", pass_touchdown=0)])
    t = sc.team_games(g, p).set_index("team")
    assert t["implied"].to_dict() == {"KC": 27.0, "LV": 20.0}
    assert t.loc["KC", ["every", "offense"]].tolist() == [1, 1] and t.loc["LV", ["every", "offense"]].tolist() == [1, 0]


def test_team_fits_use_earlier_seasons_only():
    rng = np.random.default_rng(0)
    t = pd.DataFrame({"season": np.repeat(range(2016, 2021), 300), "implied": rng.uniform(14, 31, 1500)})
    t["offense"] = rng.poisson(t["implied"] / 10)
    t["every"] = t["offense"]
    a = sc.expected_team(t)
    b = sc.expected_team(t.assign(offense=t["offense"].where(t["season"] < 2020, 9)))
    assert np.allclose(a["mu"], b["mu"], equal_nan=True)
    assert np.allclose(a["mu"].dropna(), (t["implied"] / 10)[a["mu"].notna()], rtol=0.12)


def test_scoring_chances():
    fixed = sc.none_scored([0.3], [2.5], 1e7)[0]
    assert fixed == pytest.approx((1 - 0.25 * 0.3) ** 10, rel=1e-4)  # ten tries, each his with chance 0.075
    assert sc.none_scored([0.3], [2.5], 5.0)[0] > fixed  # a share that varies leaves more games without one
    assert sc.first_chance([0.3], [2.4], [2.6], [2.4])[0] == pytest.approx(0.3 * 2.4 / 5 * (1 - np.exp(-5)))
    d = pd.DataFrame({"game_id": "g", "team": "KC", "share": [0.6, 0.385]})
    s = sc.sharpen(d, 1.2)
    assert s.sum() == pytest.approx(sc.LISTED) and s[0] > 0.6


@pytest.mark.parametrize("useful", [True, False])
def test_the_blend_finds_help_only_where_there_is_some(useful):
    rng = np.random.default_rng(5)
    z, extra, noise = rng.normal(-1, 0.7, 20000), rng.normal(0, 0.5, 20000), rng.normal(0, 0.5, 20000)
    s = lambda x: 1 / (1 + np.exp(-x))  # noqa: E731
    d = pd.DataFrame({"pin": s(z), "model": s(z + (extra if useful else noise)), "hit": rng.random(20000) < s(z + extra)})
    alone, both, c = sc.blend(d[:10000], d[10000:], "hit")
    gain = sc.loss(alone, d["hit"][10000:]).mean() - sc.loss(both, d["hit"][10000:]).mean()
    assert (gain > 0.005 and c > 0.7) if useful else (abs(gain) < 0.002 and abs(c) < 0.15)
