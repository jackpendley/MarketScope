"""MS-149: situations on player props. All prices, players and results here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import prop_situations as ps
from marketscope_research import props_v2 as pv


def history(values, stat="receptions"):
    g = [f"2023_{w:02d}_BBB_AAA" for w in range(1, len(values) + 1)]
    f = pd.DataFrame({"game_id": g, "key": "al", "player_id": "1", "season": 2023, "week": range(1, len(g) + 1), "team": "AAA", "opponent_team": "BBB", "position": "WR"})
    return pd.DataFrame({"game_id": g, "key": "al", "stat": stat, "actual": np.array(values, float)}), f


def test_form_uses_earlier_games_only():
    a, f = history([2, 4, 6, 8, 10, 12])
    d = ps.form(a, f)
    assert d["games"].tolist() == [0, 1, 2, 3, 4, 5] and d["average"].tolist()[1:] == [2, 3, 4, 5, 6]
    assert d.loc[5, ["last1", "last5"]].tolist() == [10, 2] and d.loc[4, ["last5"]].isna().all()
    b = a.copy()
    b.loc[5, "actual"] = 99.0
    pd.testing.assert_frame_equal(d, ps.form(b, f))


def test_opponent_is_compared_with_the_league_before_that_week():
    a, f = history([2, 4, 6, 8])
    d = ps.form(a, f)
    assert d["faced"].tolist() == [0, 1, 2, 3] and d["allowed"].tolist()[1:] == [2, 3, 4] and d["league"].tolist()[1:] == [2, 3, 4]


def test_best_price_is_on_the_owners_books_at_the_shared_line():
    rows = [("draftkings", 4.5, 1.9, 1.9), ("fanduel", 4.5, 1.95, 1.85), ("betrivers", 4.5, 2.05, 1.8), ("betmgm", 5.5, 2.4, 1.6), ("pinnacle", 4.5, 1.93, 1.93)]
    q = pd.DataFrame(rows, columns=["book", "line", "over", "under"]).assign(game_id="2023_01_A_B", h=1.5, key="al", stat="receptions")
    d = ps.candidates(q.assign(p=pv.fair(q["over"], q["under"])), (1.5,)).set_index("side")
    assert d["line"].tolist() == [4.5, 4.5] and d.loc["over", "book"] == "fanduel" and d.loc["under", "book"] == "draftkings"
    assert d["books"].tolist() == [3, 3] and d.loc["over", "claimed"] == pytest.approx(1.95 / 2 - 1)


def world(edge, games=240, players=8):
    """Props at 1.90 that go over half the time; unders in night games win more often by `edge`."""
    rng = np.random.default_rng(1)
    d = pd.DataFrame([(f"{y}_{g:03d}", f"p{p}", h, side) for y in (2023, 2024) for g in range(games) for p in range(players) for h in ps.LOOKS for side in ("over", "under")], columns=["game_id", "key", "h", "side"])
    each = d.drop_duplicates(["game_id", "key"])[["game_id", "key"]].reset_index(drop=True)
    each["hour"] = each["game_id"].map({g: rng.choice([13, 20]) for g in each["game_id"].unique()})
    each["home"], each["spread"] = rng.choice([1, -1], len(each)), rng.choice([-8.0, -3.0, 3.0, 8.0], len(each))
    each["under"] = rng.random(len(each)) < 0.5 + edge * (each["hour"] == 20)
    d = d.merge(each, on=["game_id", "key"])
    d["real"] = np.where((d["side"] == "under") == d["under"], 0.9, -1.0)
    return d.assign(stat="receptions", line=4.5, price=1.9, claimed=-0.05, total=45.0, rest=7, week=8, games=5, average=4.5, faced=5, allowed=1.0, league=1.0, books=5, absent_targets=0.0,
                    **{f"last{i}": 4.0 + i % 2 for i in range(1, 6)})


def test_a_planted_situation_is_found_and_holds():
    d, info = ps.search(*ps.slate(world(0.15)))
    held = d[d["validated"]]
    assert len(held) and "under" in held.iloc[0]["name"] and "night game" in held.iloc[0]["name"] and info["passed"]


def test_nothing_is_found_where_there_is_nothing():
    d, _ = ps.search(*ps.slate(world(0.0)))
    assert not d["validated"].any()


def test_one_bet_at_two_times_counts_as_the_same_bet():
    s, bets = ps.slate(world(0.15))
    assert set(bets[0]) == set(bets[1])
    d, _ = ps.search(s, bets)
    assert d.loc[d["kept"], "name"].str.split(": ").str[1].is_unique


def test_blanks_never_meet_a_condition():
    d = world(0.0, 2).assign(spread=np.nan, last5=np.nan, faced=np.nan, average=np.nan)
    c = ps.conditions(d)
    assert not any(m.fillna(False).any() for g in ("role", "last five", "opponent", "line against average") for m in c[g].values())


def test_sealed_seasons_are_not_read():
    assert not {2025, 2026} & set(ps.SEASONS)
