"""MS-159: a team's first touchdown, and first touchdowns at short prices. All prices here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_short_firsts as sf
from marketscope_research import team_first as tf

NOW = pd.Timestamp("2027-01-03T12:00:00Z")
RULE = {"how": "scale", "fit": 1.0, "touchdowns_per_point": 0.11}


def event(spread=-3.0):
    def market(key, *sides):
        return {"key": key, "last_update": "2027-01-03T11:59:00Z", "outcomes": [dict(zip(("name", "description", "point", "price"), s)) for s in sides]}
    return {"id": "e1", "commence_time": "2027-01-03T18:00:00Z", "home_team": "Buffalo Bills", "away_team": "Miami Dolphins", "bookmakers": [{"key": "pinnacle", "markets": [
        market("player_anytime_td", ("Yes", "Home Runner", None, 2.0), ("No", "Home Runner", None, 1.8), ("Yes", "Away Catcher", None, 2.0), ("No", "Away Catcher", None, 1.8)),
        market("totals", ("Over", None, 45.0, 1.95), ("Under", None, 45.0, 1.95)),
        market("spreads", ("Buffalo Bills", None, spread, 1.95), ("Miami Dolphins", None, -spread, 1.95))]}]}


def test_the_favorite_is_expected_to_score_more():
    home, away = tf.implied(45.0, -3.0)
    assert (home, away) == (24.0, 21.0)


def test_a_teams_first_touchdown_is_likelier_than_the_games_first_and_the_chances_add_up():
    p, points, per = 0.45, 22.5, 0.11
    assert float(tf.shape(p, points, per)) > float(tf.td.first_shape(p, 45.0 * per))
    # Players who make up the whole team's touchdown rate share the chance that it scores at all.
    rate = points * per / 4
    each = tf.shape(np.full(4, 1 - np.exp(-rate)), points, per)
    assert each.sum() == pytest.approx(1 - np.exp(-points * per))


def test_fair_uses_the_players_own_team_and_skips_unknown_names():
    d = tf.fair(event(), NOW, {"home runner": "BUF", "away catcher": "MIA"}, RULE).set_index("key")
    assert d.loc["home runner", "p"] < d.loc["away catcher", "p"]  # same anytime chance, fewer team touchdowns to share
    assert tf.fair(event(), NOW, {"home runner": "BUF", "away catcher": "DAL"}, RULE)["key"].tolist() == ["home runner"]


def test_the_first_touchdown_of_each_team_counts_defense_too():
    pbp = pd.DataFrame({"game_id": ["g"] * 4, "touchdown": [0, 1, 1, 1], "td_team": [None, "BUF", "BUF", "MIA"], "td_player_id": [None, "corner", "runner", "catcher"]})
    assert tf.firsts(pbp).set_index("team")["scorer"].to_dict() == {"BUF": "corner", "MIA": "catcher"}


def test_the_study_scores_each_season_with_the_others_fit():
    rng = np.random.default_rng(0)
    d = pd.DataFrame({"game_id": [f"{y}_{i // 20}" for y in (2023, 2024) for i in range(6000)], "season": np.repeat([2023, 2024], 6000), "shape": rng.uniform(0.01, 0.35, 12000)})
    d["hit"] = (rng.random(12000) < 0.8 * d["shape"]).astype(float)
    s = tf.study(d)
    assert s["usable"] and s["how"] in tf.FIT and s["held"]["p"].mean() == pytest.approx(d["hit"].mean(), abs=0.01)
    off = d.assign(hit=(rng.random(12000) < np.where(d["season"] == 2023, 0.5, 1.2) * d["shape"]).astype(float))
    assert abs(tf.study(off)["loss"]["scale"] - s["loss"]["scale"]) > 0


def test_a_price_from_an_app_is_kept_only_beside_a_fresh_fair_price(tmp_path):
    d = tf.fair(event(), NOW, {"home runner": "BUF"}, RULE)
    d.to_csv(tmp_path / "team-first-fair.csv", index=False)
    out = tf.keep(tmp_path, ["Home Runner", "+1200", "BetMGM", "25"], NOW + pd.Timedelta(hours=1))
    assert "1 price saved" in out
    saved = pd.read_csv(tmp_path / "team-first-prices.csv").iloc[0]
    assert saved["price"] == 13.0 and saved["most"] == 25 and saved["p"] == pytest.approx(d["p"].iloc[0])
    for late in (pd.Timedelta(hours=5.9), pd.Timedelta(hours=6.5)):
        when = NOW + late
        if late > pd.Timedelta(hours=6):
            with pytest.raises(ValueError):
                tf.keep(tmp_path, ["Home Runner", "+1200", "BetMGM"], when)
    with pytest.raises(ValueError):
        tf.keep(tmp_path, ["Somebody Else", "+1200", "BetMGM"], NOW)


def bets(profit):
    return pd.DataFrame({"game_id": [f"2025_{i:02d}" for i in range(40)] * 2, "price": [9.0] * 40 + [15.0] * 40, "value": 0.1, "real": [profit] * 40 + [-1.0] * 40})


def test_only_short_prices_decide():
    assert sf.study(bets(0.2))["passes"] and not sf.study(bets(-0.2))["passes"]
    s = sf.study(bets(0.2))
    assert len(s["short"]) == len(s["long"]) == 40
    text = sf.report(s, "Title", "abcdefgh", "now")
    assert "It passes" in text and "Longer than +1000" in text


def test_the_cutoff_itself_is_included():
    assert len(sf.study(bets(0.2).assign(price=11.0))["long"]) == 0
