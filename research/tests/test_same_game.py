"""MS-177, Addendum BP-2: how bets in one game move together, on invented games."""

import json

import numpy as np
import pandas as pd
import pytest
from scipy.stats import multivariate_normal, norm

from marketscope_research import export_same_game as export
from marketscope_research import run_same_game as run
from marketscope_research import same_game as sg


def test_two_legs_match_the_exact_normal_answer():
    for p, q, r in ((0.5, 0.5, 0.5), (0.3, 0.7, -0.4), (0.12, 0.5, 0.85), (0.6, 0.6, 0.0)):
        exact = multivariate_normal.cdf([norm.ppf(p), norm.ppf(q)], cov=[[1, r], [r, 1]])
        assert float(sg.both(p, q, r)) == pytest.approx(exact, abs=2e-5)
    assert float(sg.both(0.5, 0.5, 0.5)) == pytest.approx(1 / 3, abs=1e-6)  # known: 1/4 + arcsin(r) / 2 pi


def test_three_and_four_legs_match_the_exact_normal_answer():
    corr = np.array([[1, 0.6, 0.3, -0.2], [0.6, 1, 0.2, 0.1], [0.3, 0.2, 1, 0.4], [-0.2, 0.1, 0.4, 1]])
    p = np.array([0.5, 0.45, 0.3, 0.6])
    for k in (2, 3, 4):
        exact = multivariate_normal(cov=corr[:k, :k], abseps=1e-7, releps=1e-7).cdf(norm.ppf(p[:k]))
        assert sg.together(p[None, :k], corr[None, :k, :k])[0] == pytest.approx(exact, abs=1.5e-3)
    assert sg.together(p[None], np.eye(4)[None])[0] == pytest.approx(p.prod(), abs=1e-9)


def test_links_that_contradict_each_other_are_softened_not_refused():
    bad = np.array([[[1, 0.9, 0.9], [0.9, 1, -0.9], [0.9, -0.9, 1]]])
    assert 0 < sg.together(np.full((1, 3), 0.5), bad)[0] < 0.5


def legs(games=700, link=0.5, seed=1):
    """A quarterback and his receiver whose yards share `link`, a runner who shares nothing, and the game's margin."""
    rng, rows = np.random.default_rng(seed), []
    for n in range(games):
        season = sg.FIT[n % 4] if n < games // 2 else sg.CHECK[n % 3]
        z = rng.normal(size=4)
        z[1] = link * z[0] + np.sqrt(1 - link**2) * z[1]
        home = bool(n % 2)
        for (kind, who), x in zip((("pass", "q"), ("rec1", "r"), ("rush", "b"), ("margin", "game")), z):
            p = rng.uniform(0.3, 0.7)
            side = 1 if kind != "margin" or home else -1  # margins are kept from the home side
            rows.append({"game_id": f"g{n:04d}", "season": season, "kind": kind, "leg": kind, "who": who, "team": "A", "home": home, "favorite": 1, "p": p, "z": x * side,
                         "y": float(x * side > norm.ppf(1 - p)), "first": True})
    return sg.ordered(pd.DataFrame(rows))


def test_finds_the_link_and_beats_multiplying_only_where_there_is_one():
    pr = sg.pairs(legs(4000, seed=3))
    fits = sg.fit(pr)
    assert fits["pass|rec1|team"]["r"] == pytest.approx(0.5, abs=0.04)
    assert fits["margin|pass|own"]["r"] == pytest.approx(0, abs=0.05)
    s = sg.sides(pr[pr["season"].isin(sg.CHECK)], fits)
    two = sg.judge(s[s["family"] == 2], draws=500)
    assert two["passes"] and two["helps"][0] == pytest.approx(1, abs=0.05) and two["helps_flat"] > 1.15 and two["hurts_flat"] < 0.85
    assert not sg.judge(s[s["family"] == 5], draws=500)["passes"]


def test_with_the_second_leg_from_another_game_the_link_loses():
    pr = sg.pairs(legs(4000))
    moved = sg.elsewhere(pr[pr["season"].isin(sg.CHECK)])
    assert len(moved) == int(pr["season"].isin(sg.CHECK).sum())
    s = sg.sides(moved, sg.fit(pr))
    assert sg.judge(s[s["family"] == 2], draws=500)["gain"][1] > 0


def test_a_margin_is_turned_to_the_players_team():
    d = pd.DataFrame([{"game_id": "g", "season": 2018, "kind": k, "leg": k, "who": w, "team": t, "home": h, "favorite": -1, "p": 0.5, "y": 1.0, "z": 0.0, "first": True}
                      for k, w, t, h in (("margin", "game", "H", True), ("total", "game", "H", True), ("rush", "x", "V", False), ("rush", "y", "H", True))])
    pr = sg.pairs(sg.ordered(d)).set_index("key")
    assert pr.loc["margin|total|favorite", "sign"] == -1  # the visitors are favored
    assert sorted(pr.loc["margin|rush|own", "sign"]) == [-1, 1]
    assert pr.loc["rush|rush|opponent", "family"] == 8


def test_a_scorer_is_only_ever_a_yes_and_finds_its_link():
    rng, rows = np.random.default_rng(3), []
    for n in range(4000):
        z = rng.normal(size=2)
        x = 0.4 * z[0] + np.sqrt(1 - 0.16) * z[1]
        for kind, who, score, p in (("points", "A", z[0], 0.5), ("td_run", "b", x, 0.3)):
            rows.append({"game_id": f"g{n:04d}", "season": sg.FIT[n % 4], "kind": kind, "leg": kind, "who": who, "team": "A", "home": True, "favorite": 1, "p": p,
                         "z": score if kind == "points" else np.nan, "y": float(score > norm.ppf(1 - p)), "first": True})
    pr = sg.pairs(sg.ordered(pd.DataFrame(rows)))
    fits = sg.fit(pr)
    assert fits["points|td_run|team"]["r"] == pytest.approx(0.4, abs=0.06)
    s = sg.sides(pr, fits)
    assert len(s) == 2 * len(pr)


def test_slips_use_only_pairs_that_passed_and_one_line_per_result():
    d = legs(200)
    pr = sg.pairs(d)
    s = sg.slips(d, pr, {k: {"r": 0.2} for k in pr["key"].unique()}, {2}, 3, per_game=5)
    assert s.empty  # quarterback and receiver alone can't make three
    s = sg.slips(d, pr, {k: {"r": 0.2} for k in pr["key"].unique()}, {2, 4, 5, 8}, 3, per_game=4)
    assert len(s) == 800 and s["est"].between(0, 1).all()


def test_shift_uses_only_earlier_weeks():
    d = pd.DataFrame({"leg": "x", "t": np.repeat(np.arange(30), 20), "raw": 0.5, "y": np.tile([1, 0, 0, 0], 150).astype(float)})
    p = sg.shifted(d)
    assert (p[d["t"] == 0] == 0.5).all() and p[d["t"] == 20].iloc[0] == pytest.approx(0.27, abs=0.03)
    later = d.copy()
    later.loc[later["t"] >= 20, "y"] = 1.0
    changed = sg.shifted(later)
    assert (changed[d["t"] <= 20] == p[d["t"] <= 20]).all() and (changed[d["t"] == 21] != p[d["t"] == 21]).all()


def test_no_chance_reads_a_later_season(monkeypatch):
    """Yards: a season's chances are the same whatever happens from that season on."""
    rng, rows = np.random.default_rng(5), []
    for season in range(2016, 2025):
        for week in range(1, 9):
            for who in range(12):
                rows.append({"season": season, "week": week, "game_id": f"{season}_{week:02d}_{who // 4}", "player_id": str(who), "position": "RB", "team": "A",
                             "recent_carries": 10.0, "rushing_yards": float(rng.poisson(20 + 5 * who)), "x": who})
    d = pd.DataFrame(rows)
    monkeypatch.setattr(run.pm, "features", lambda stat: ["x"])
    monkeypatch.setitem(run.TREES, "rushing_yards", (3, 20, 20, 0.2))
    before = run.yard_legs(("rushing_yards", d)).set_index(["season", "week", "who"])["raw"]
    later = d.copy()
    later.loc[later["season"] >= 2022, "rushing_yards"] = 400.0
    after = run.yard_legs(("rushing_yards", later)).set_index(["season", "week", "who"])["raw"]
    pd.testing.assert_series_equal(before.loc[2019:2022], after.loc[2019:2022])
    assert before.loc[2018].isna().all()


def test_game_legs_use_the_lines_and_void_a_push():
    g = pd.DataFrame([{"game_id": f"{y}_{i}", "season": y, "week": 1, "home_team": "H", "away_team": "V", "home_score": 24 + i, "away_score": 21, "spread_line": 3.0, "total_line": 44.5,
                       "home_moneyline": -160, "away_moneyline": 140, "home_spread_odds": -110, "away_spread_odds": -110, "over_odds": -110, "under_odds": -110} for y in range(2010, 2020) for i in range(3)])
    d = run.game_legs(g)
    assert set(d["season"]) == {2018, 2019}
    cover = d[(d["leg"] == "cover") & (d["season"] == 2018)]
    assert cover["y"].isna().sum() == 1 and cover["y"].sum() == 2  # 24-21 lands on the 3
    assert d[d["leg"] == "win"]["raw"].between(0.55, 0.65).all()
    home = d[(d["leg"] == "points") & d["home"]].iloc[0]
    assert home["raw"] == pytest.approx(1.0)  # implied 23.75, line 23.5: every earlier home team here beat it
    away = d[(d["leg"] == "points") & ~d["home"]]
    assert (away["y"] == 1).all() and (away["team"] == "V").all()


def test_the_sites_cases_are_current():
    rule, saved = json.loads(export.RULE.read_text()), json.loads(export.CASES.read_text())
    assert saved["cases"] == json.loads(json.dumps(export.cases(rule)))
    assert json.loads((export.CASES.parents[1] / "src/generated/same-game-rule.json").read_text()) == rule
