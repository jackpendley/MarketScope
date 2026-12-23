"""MS-120 on synthetic prices (Addendum AL)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import player_features as pf
from marketscope_research import props_v2 as pv
from marketscope_research import run_props_v2 as run
from marketscope_research.lake import theoddsapi as api

KICK = pd.Timestamp("2023-10-15T17:00Z")
KICKOFF = pd.Series({"2023_06_A_B": KICK})


def quote(book, line, over, under, h=1.5, player="Bo Test Jr.", market="player_receptions", stale=0, game="2023_06_A_B", late=2):
    at = KICK - pd.Timedelta(hours=h) - pd.Timedelta(minutes=late)
    base = {"game_id": game, "event_id": "e", "at": at, "commence": KICK, "book": book, "market": market, "player": player, "point": line,
            "updated": at - pd.Timedelta(minutes=stale)}
    return [{**base, "side": "OVER", "price": over}, {**base, "side": "UNDER", "price": under}]


def frame(*rows):
    return pd.DataFrame([x for r in rows for x in r])


def test_quotes_need_both_sides_fresh_and_a_sane_margin():
    d = frame(quote("draftkings", 4.5, 1.9, 1.9), quote("fanduel", 4.5, 1.9, 1.9, stale=21), quote("betmgm", 4.5, 1.6, 1.8),
              quote("betrivers", 4.5, 2.2, 2.2), quote("espnbet", 4.5, 1.9, 1.9)[:1], quote("pinnacle", 4.5, 1.95, 1.87, h=24))
    q = pv.quotes(d, KICKOFF)
    assert set(zip(q["book"], q["h"])) == {("draftkings", 1.5), ("pinnacle", 24.0)}  # 60% + 56% is over the margin; 45% + 45% has none
    assert q["key"].unique().tolist() == ["bo test"] and q["stat"].unique().tolist() == ["receptions"]


def test_the_line_is_the_one_most_retail_books_share_and_pinnacle_sets_its_chance():
    q = pv.quotes(frame(quote("draftkings", 4.5, 1.9, 1.9), quote("fanduel", 4.5, 2.0, 1.8), quote("betmgm", 5.5, 1.9, 1.9),
                        quote("betonlineag", 5.5, 1.9, 1.9), quote("pinnacle", 4.5, 2.0, 1.85)), KICKOFF)
    d = pv.props(q, 1.5).iloc[0]
    assert d["line"] == 4.5 and d["market"] == pytest.approx(d["sharp"]) and d["market"] < 0.5
    assert (d["over"], d["over_book"], d["under"], d["under_book"]) == (2.0, "fanduel", 1.9, "draftkings")
    # Without Pinnacle at the line, three retail books are needed.
    assert pv.props(q[q["book"] != "pinnacle"], 1.5).empty


def test_errors_and_long_prices_are_left_out():
    q = pv.quotes(frame(quote("draftkings", 4.5, 2.4, 1.6), quote("fanduel", 4.5, 1.95, 1.85), quote("pinnacle", 4.5, 1.9, 1.95),
                        quote("betmgm", 4.5, 3.2, 1.4)), KICKOFF)
    d = pv.props(q, 1.5).iloc[0]
    assert d["over_book"] == "fanduel"  # 2.4 is worth over 10%, 3.2 is longer than +200
    assert d["under"] == 1.85


def test_al3_takes_the_first_time_and_the_best_price_then():
    q = pv.quotes(frame(quote("pinnacle", 4.5, 1.91, 1.91, h=24), quote("draftkings", 4.5, 1.95, 1.8, h=24),
                        quote("pinnacle", 4.5, 1.91, 1.91, h=6), quote("draftkings", 4.5, 2.06, 1.75, h=6), quote("fanduel", 4.5, 2.10, 1.72, h=6),
                        quote("pinnacle", 4.5, 1.91, 1.91), quote("draftkings", 4.5, 2.15, 1.7)), KICKOFF)
    b = pv.better_than_sharp(q, 0.02)
    assert len(b) == 1 and (b["h"][0], b["book"][0], b["side"][0]) == (6.0, "fanduel", "over")
    assert b["claimed"][0] == pytest.approx(0.05)
    assert pv.better_than_sharp(q, 0.06)["h"].tolist() == [1.5]


def test_pushes_return_the_stake_and_void_bets_are_blank():
    side, line = pd.Series(["over", "over", "under", "under"]), pd.Series([4.5, 5.0, 4.5, 4.5])
    got = pv.profit(side, line, pd.Series([1.9] * 4), pd.Series([5.0, 5.0, 5.0, np.nan]))
    assert got[:3].tolist() == pytest.approx([0.9, 0.0, -1.0]) and np.isnan(got[3])


def test_expected_snaps_use_earlier_games_of_the_same_season_only():
    f = pd.DataFrame({"game_id": ["22a", "23a", "23b", "23c"], "season": [2022, 2023, 2023, 2023], "week": [9, 1, 2, 3], "team": "BUF",
                      "key": "bo test", "player_id": "1"})
    snaps = pd.DataFrame({"game_id": f["game_id"], "team": "BUF", "player": "Bo Test", "offense_snaps": [70, 10, 40, 60]})
    got = pv.add_expected_snaps(f, snaps)["expected_snaps"]
    w = 0.5 ** 0.5
    assert got.isna().tolist() == [True, True, False, False]
    assert got.iloc[2:].tolist() == pytest.approx([10, (40 + 10 * w) / (1 + w)])


def test_names_the_books_spell_differently_reach_the_stats_spelling():
    assert pv.player_key("Kenneth Gainwell") == pv.player_key("Kenny Gainwell") == "kenny gainwell"
    assert pv.player_key("Brian Robinson Jr.") == "brian robinson"


def test_lines_come_from_a_day_before_kickoff():
    at = [KICK - pd.Timedelta(hours=h) for h in (30, 25, 23)]
    d = pd.DataFrame([{"game_id": "2023_06_A_B", "at": t, "book": "pinnacle", "market": m, "side": s, "point": p + i}
                      for i, t in enumerate(at) for m, s, p in (("spreads", "HOME", -3.0), ("totals", "OVER", 44.0))])
    assert run.lines_24h(d, KICKOFF).loc["2023_06_A_B"].tolist() == [-2.0, 45.0]


def test_three_outcomes():
    b = lambda low, high: run.evl.Boot((low + high) / 2, low, high, 100, 50, 0.5)  # noqa: E731
    assert run.verdict(b(0.01, 0.05), True) == "passes" and run.verdict(b(0.01, 0.05), False) == "fails"
    assert run.verdict(b(-0.02, 0.05), False) == "inconclusive" and run.verdict(b(-0.02, 0.02), False) == "fails"
    assert run.verdict(b(-0.09, -0.02), False) == "fails" and run.verdict(b(-0.1, 0.05), False, money=False) == "fails"


def test_2025_prices_are_refused():
    assert max(run.SEASONS) < api.SEALED_SEASON
    with pytest.raises(api.HistoryError):
        api.load("props", [2025])


def synthetic(skill: float, n=2600, seed=3):
    """`skill`: how much of what the market misses the model knows."""
    rng = np.random.default_rng(seed)
    games = [f"2023_{i // 14 + 1:02d}_G{i}" for i in range(n // 10)]
    market = rng.normal(0, 0.25, n)
    missed = rng.normal(0, 0.45, n)
    truth = 1 / (1 + np.exp(-(market + missed)))
    model = 1 / (1 + np.exp(-(market + skill * missed + rng.normal(0, 0.3, n))))
    actual = np.where(rng.random(n) < truth, 6.0, 3.0)
    rows, means = [], []
    for i in range(n):
        g, p = games[i % len(games)], 1 / (1 + np.exp(-market[i]))
        for book, m in (("pinnacle", 1.03), ("draftkings", 1.05), ("fanduel", 1.05), ("betmgm", 1.05)):
            rows += quote(book, 4.5, 1 / (p * m), 1 / ((1 - p) * m), player=f"p{chr(97 + i // 676)}{chr(97 + i // 26 % 26)}{chr(97 + i % 26)}", game=g)
        means.append((g, rows[-1]["player"]))
    kick = pd.Series(KICK, index=games)
    q = pv.quotes(pd.DataFrame(rows), kick)
    base = pd.DataFrame(means, columns=["game_id", "key"]).assign(stat="receptions", season=2023, actual=actual, model=model)
    return q, base


@pytest.mark.parametrize("skill,known", [(1.0, True), (0.0, False)])
def test_the_study_finds_a_planted_skill_and_only_that(monkeypatch, skill, known):
    q, base = synthetic(skill)
    monkeypatch.setattr(pv, "chances", lambda d, m: d.merge(base, on=["game_id", "key", "stat"]))
    monkeypatch.setattr(run.evl, "RESAMPLES", 200)
    s = run.study(q, {True: {}, False: {}}, base[["game_id", "key", "stat", "actual"]], 0.0, 0.7)
    assert (s["verdicts"]["AL-2"] == "passes") is known
    assert (s["tests"]["AL-1"].value > 0.03) is known
    assert len(s["three"]) == 0 and s["verdicts"]["AL-3"] == "inconclusive"
    rows = base.assign(mean=4.0)
    one = {"rows": rows[["season", "game_id", "key", "stat", "mean", "actual"]], "params": {"max_leaf_nodes": 7, "min_samples_leaf": 50, "max_iter": 75}, "width": 0.1}
    models = {k: {x: {**one} for x in pf.STATS} for k in (True, False)}
    text = run.report(s, models, "abcdef0123", "now")
    assert "AL-1: profit from betting the blend" in text and "nan" not in text


def test_projections_ignore_the_test_season_and_later(monkeypatch):
    rng = np.random.default_rng(0)
    n = 4200
    f = pd.DataFrame({"season": rng.integers(2016, 2025, n), "game_id": [f"g{i}" for i in range(n)], "key": "k", "team": "A", "home_team": "A"})
    for c in {*pf.features("receptions"), "expected_snaps", "recent_targets"}:
        f[c] = rng.gamma(4, 1, n)
    f["receptions"] = rng.poisson(f["receptions_3"])
    lines = pd.DataFrame({"spread": -3.0, "total": 45.0}, index=f["game_id"])
    monkeypatch.setattr(pv.pm, "GRID", ({"max_leaf_nodes": 7, "min_samples_leaf": 50, "max_iter": 20},))
    a = pv.project(f, "receptions", lines, (2023, 2024), pv.SNAPS)["rows"]
    changed = f.assign(receptions=np.where(f["season"] == 2024, 50, f["receptions"]))
    b = pv.project(changed, "receptions", lines, (2023, 2024), pv.SNAPS)["rows"]
    assert np.allclose(a["mean"], b["mean"])
