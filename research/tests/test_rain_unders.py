"""MS-153: passing and rushing unders in rain. All numbers here are synthetic."""

import numpy as np
import pandas as pd

from marketscope_research import run_rain_prices as rp
from marketscope_research import run_rain_unders as ru


def quotes(games, stats=("passing_yards", "rushing_yards", "receptions")):
    rows = [(g, "a", s, 6.0, b, line, 1.9, under) for g in games for s in stats for b, line, under in (("draftkings", 50.5, 1.9), ("fanduel", 52.5, 1.8), ("betmgm", 52.5, 1.95), ("pinnacle", 60.5, 1.9))]
    return pd.DataFrame(rows, columns=["game_id", "key", "stat", "h", "book", "line", "over", "under"])


def world(n=60, wins=0.5):
    rng = np.random.default_rng(5)
    games = [f"{2023 + i % 2}_{i}" for i in range(n)]
    q = quotes(games)
    actual = q[["game_id", "key", "stat"]].drop_duplicates().assign(actual=lambda d: np.where(rng.random(len(d)) < wins, 40.0, 70.0))
    g = pd.DataFrame({"game_id": games, "wet": [i % 3 == 0 for i in range(n)], "windy": False})
    return g, q, actual


def test_the_bets_are_the_ones_the_idea_came_from():
    g, q, actual = world()
    u = ru.unders(g, q, actual)
    assert set(u["line"]) == {52.5} and set(u["book"]) == {"betmgm"}  # the highest line, then the best price, never Pinnacle
    before = {r[0]: r[1] for r in rp.player_unders(g, q, actual)}
    wet = u[u["wet"]]
    assert before["Passing unders, rain 50%+"] == f"{len(ru.group(wet, ('pass',))):,}"
    assert before["Rushing unders, rain 50%+"] == f"{len(ru.group(wet, ('rush',))):,}"


def test_only_rain_games_and_the_two_groups_are_tested():
    g, q, actual = world()
    b = ru.study(ru.unders(g, q, actual))["bets"]
    assert b["wet"].all() and set(b["stat"]) == {"passing_yards", "rushing_yards"}


def test_it_passes_on_a_planted_gain_and_not_on_none():
    assert ru.study(ru.unders(*world(300, 0.75)))["passes"]
    assert not ru.study(ru.unders(*world(300, 0.51)))["passes"]


def test_the_report_carries_no_price():
    s = ru.study(ru.unders(*world(300, 0.6)))
    s["all"]["value"] = s["bets"]["value"] = 0.01
    text = ru.report(s, "t", "abcdefgh", "now")
    assert "1.95" not in text and "52.5" not in text and "Passing and rushing, rain (the test)" in text
