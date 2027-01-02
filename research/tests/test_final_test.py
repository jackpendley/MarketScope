"""MS-135: the final test's rules and measures. All games, players and prices here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import prop_gaps as pg
from marketscope_research import run_final_test as ft


def quote(game, h, book, p, margin=0.04, line=4.5, key="player one"):
    over, under = 1 / (p + margin / 2), 1 / (1 - p + margin / 2)
    return {"game_id": game, "h": h, "key": key, "stat": "receptions", "book": book, "line": line, "over": over, "under": under, "p": p}


def test_team_tags_are_removed_but_names_are_not():
    d = ft.untagged(pd.DataFrame({"player": ["Synthetic Player (BAL)", "Sam (Aces) Player", "Synthetic Player", None]}))
    assert d["player"].tolist()[:3] == ["Synthetic Player", "Sam Player", "Synthetic Player"] and pd.isna(d["player"].iloc[3])


def test_a_price_over_the_limit_gives_way_to_the_next_best():
    q = pd.DataFrame([quote("g", 12.0, "pinnacle", 0.5), {**quote("g", 12.0, "betmgm", 0.5), "over": 2.40}, {**quote("g", 12.0, "fanduel", 0.5), "over": 2.10}])
    assert ft.prop_bets(q)[["book", "price"]].values.tolist() == [["fanduel", 2.10]]


def test_only_the_registered_looks_and_books_are_bet():
    early = pd.DataFrame([quote("g", 24.0, "pinnacle", 0.5), {**quote("g", 24.0, "fanduel", 0.5), "over": 2.10}])
    other = pd.DataFrame([quote("g", 12.0, "pinnacle", 0.5), {**quote("g", 12.0, "betrivers", 0.5), "over": 2.10}])
    assert ft.prop_bets(early).empty and ft.prop_bets(other).empty


def test_a_name_on_no_roster_is_not_a_void():
    b = pd.DataFrame({"game_id": ["2025_01_A_B"] * 2, "key": ["player one", "playr one"]})
    assert ft.unmatched(b, "key", {("2025", "player one")}).tolist() == [False, True]


def world(gift: float, games: int = 400, seed: int = 4):
    """Pinnacle is right; FanDuel pays `gift` more than fair on every over at 6 hours."""
    rng, q, actual = np.random.default_rng(seed), [], []
    for i in range(games):
        g = f"{2023 + i % 2}_{1 + i % 18:02d}_{i}"
        for k in range(6):
            p, key = rng.uniform(0.42, 0.58), f"player {k}"
            q += [quote(g, h, "pinnacle", p, key=key) for h in (6.0, 0.25)] + [{**quote(g, 6.0, "fanduel", p, key=key), "over": (1 + gift) / p}]
            actual.append({"game_id": g, "key": key, "stat": "receptions", "actual": 5.0 if rng.random() < p else 4.0})
    return pd.DataFrame(q), pd.DataFrame(actual)


def test_props_pass_with_a_real_edge_and_not_without():
    q, actual = world(0.04)
    b = ft.settle_props(ft.prop_bets(q), q, actual, {})
    value, real = ft.mean(b, "value", ft.LEVEL), ft.mean(b, "real", ft.LEVEL)
    assert value.value == pytest.approx(0.04, abs=0.002) and value.low > ft.WORTH
    assert ft.passes(value, real, ft.WORTH) == (real.value > 0)
    assert ft.prop_bets(world(0.0)[0]).empty


def touchdowns(right: float, games: int = 500, seed: int = 5):
    """Pinnacle says 10% for eight players a game; the truth is `right` times that. The bets pay 10% more than Pinnacle's fair price."""
    rng = np.random.default_rng(seed)
    rows = [(f"g{i:03d}", f"p{k}", 0.10) for i in range(games) for k in range(8)]
    pin = pd.DataFrame(rows, columns=["game_id", "who", "pin"])
    first = np.zeros((games, 8))
    hit = rng.random(games) < 0.8 * right
    first[np.arange(games)[hit], rng.integers(0, 8, hit.sum())] = 1
    actual = pin[["game_id", "who"]].assign(first=first.ravel())
    b = pin[pin["who"].isin(["p0", "p1"])].drop(columns="pin").merge(actual, on=["game_id", "who"]).assign(price=11.0)
    return b.assign(real=np.where(b["first"] == 1, 10.0, -1.0)), pin, actual


def test_first_touchdown_value_corrects_pinnacles_own_error():
    b, pin, actual = touchdowns(1.0)
    v, c = ft.checked_value(b, pin, actual)
    assert c == pytest.approx(1.0, abs=0.06) and v.value == pytest.approx(1.1 * c - 1) and v.low < v.value < v.high
    b, pin, actual = touchdowns(0.85)  # Pinnacle's "fair" price is too high, so the 10% isn't there
    v, c = ft.checked_value(b, pin, actual)
    assert c < 0.95 and v.low < 0 and not ft.passes(v, ft.mean(b.assign(real=1.0), "real"), 0.0)


def test_passing_needs_both_value_and_profit():
    good, bad = ft.mean(world_profit(0.05), "real"), ft.mean(world_profit(-0.05), "real")
    assert ft.passes(good, good, 0.0) and not ft.passes(good, bad, 0.0) and not ft.passes(None, good, 0.0)


def world_profit(x):
    return pd.DataFrame({"game_id": [f"g{i}" for i in range(50)], "real": x})


def test_old_player_files_stop_the_run():
    files = {"player stats": pd.DataFrame({"game_id": ["a"]})}
    ft.complete({"a"}, files)
    with pytest.raises(SystemExit, match="lack 1 final games"):
        ft.complete({"a", "b"}, files)


def test_the_rule_matches_what_is_registered():
    assert ft.LOOKS == (12.0, 6.0, 1.5, 0.25) and set(ft.LOOKS) <= set(pg.SIX)
    assert (ft.LEAST, ft.WORTH, ft.LEVEL, ft.FIRST_SHARE) == (0.02, 0.005, 0.975, 0.39) and ft.NEXT == {12.0: 6.0, 6.0: 1.5, 1.5: 0.25}


def test_second_best_price_is_another_books_for_the_same_bet():
    q = pd.DataFrame([quote("g", 6.0, "pinnacle", 0.5), {**quote("g", 6.0, "fanduel", 0.5), "over": 2.10}, {**quote("g", 6.0, "betmgm", 0.5), "over": 2.04},
                      {**quote("g", 6.0, "caesars", 0.5), "over": 2.00}, {**quote("g", 6.0, "betrivers", 0.5), "over": 2.08},
                      {**quote("g", 6.0, "draftkings", 0.5, line=5.5), "over": 2.09}, quote("g", 0.25, "pinnacle", 0.5)])
    for actual, real in ((6.0, 1.04), (4.0, -1.0), (None, None)):
        b = ft.settle_props(ft.prop_bets(q), q, pd.DataFrame({"game_id": ["g"], "key": ["player one"], "stat": ["receptions"], "actual": [actual]}).astype({"actual": float}), {})
        s = ft.second_props(b, q)
        assert s["price"].tolist() == [2.04] and s["value"].iloc[0] == pytest.approx(0.02)
        assert pd.isna(s["real"].iloc[0]) if real is None else s["real"].iloc[0] == pytest.approx(real)
    assert ft.second_props(b, q[~q["book"].isin(["betmgm", "caesars"])]).empty


def test_second_best_first_touchdown_price():
    row = {"game_id": "g", "h": 6.0, "who": "p", "market": "first", "yes": True}
    t = pd.DataFrame([{**row, "book": "fanduel", "price": 13.0}, {**row, "book": "betmgm", "price": 11.0}, {**row, "book": "betmgm", "price": 12.0, "market": "any"}])
    b = pd.DataFrame([{**row, "book": "fanduel", "price": 13.0, "value": 0.3, "real": 12.0}])
    s = ft.second_first(b, t)
    assert s["price"].tolist() == [11.0] and s["real"].tolist() == [10.0] and s["value"].iloc[0] == pytest.approx(0.1)


def test_a_worse_price_costs_winners_only():
    b = pd.DataFrame({"game_id": list("abcd"), "price": [2.0] * 4, "value": [0.03, 0.03, 0.03, np.nan], "real": [1.0, -1.0, 0.0, np.nan]})
    w = ft.at_worse(b, 0.02)
    assert w["price"].tolist() == [1.98] * 4 and w["value"].iloc[0] == pytest.approx(1.03 * 1.98 / 2 - 1) and pd.isna(w["value"].iloc[3])
    assert w["real"].iloc[:3].tolist() == pytest.approx([0.98, -1.0, 0.0]) and pd.isna(w["real"].iloc[3])
    pd.testing.assert_frame_equal(ft.at_worse(b, 0.0), b)


def test_the_yardstick_finds_a_last_price_that_is_wrong():
    rng, n = np.random.default_rng(6), 6000
    b = pd.DataFrame({"game_id": [f"g{i // 10}" for i in range(n)], "price": 2.0, "value": 0.02})  # the last price says 51%
    for truth, right in ((0.51, True), (0.56, False)):
        y = ft.yardstick(b.assign(real=np.where(rng.random(n) < truth, 1.0, -1.0)))
        assert y["said"] == pytest.approx(0.51) and (y["gap"].low <= 0 <= y["gap"].high) == right
    assert ft.yardstick(b.assign(real=0.0)) is None  # pushes say nothing


def settled(value: float, real: float = 0.03) -> pd.DataFrame:
    """Even-money bets, each worth `value` at the last price and returning `real` on average."""
    win = np.arange(4000) % 1000 < 500 * (1 + real)
    return pd.DataFrame({"game_id": [f"2025_01_{i // 10}" for i in range(4000)], "h": 6.0, "price": 2.0, "value": value, "real": np.where(win, 1.0, -1.0)})


ALL = np.ones(4000, bool)


def test_a_price_is_still_there_only_at_the_same_book_line_and_price():
    bet = {**quote("g", 12.0, "fanduel", 0.5), "over": 2.10}
    b = ft.prop_bets(pd.DataFrame([quote("g", 12.0, "pinnacle", 0.5), bet]))
    later = {**bet, "h": 6.0}
    for change, up in (({}, True), ({"over": 2.15}, True), ({"over": 2.09}, False), ({"line": 5.5}, False), ({"book": "betmgm"}, False), ({"h": 1.5}, False)):
        assert ft.still_there(b, pd.DataFrame([bet, {**later, **change}])).tolist() == [up]
    last = ft.prop_bets(pd.DataFrame([quote("g", 0.25, "pinnacle", 0.5), {**bet, "h": 0.25}]))
    assert ft.still_there(last, pd.DataFrame([{**bet, "h": 0.25}])).tolist() == [False]  # there is no next look


def test_the_patient_test_needs_ar1_value_and_profit():
    assert ft.still_test(settled(0.01), ALL, True)["passes"] and not ft.still_test(settled(0.01), ALL, False)["passes"]
    assert not ft.still_test(settled(-0.01), ALL, True)["passes"] and not ft.still_test(settled(0.01, real=-0.01), ALL, True)["passes"]


def test_the_patient_test_counts_only_prices_that_lasted():
    b, up = settled(0.05), np.arange(4000) % 2 == 0
    b.loc[up, "value"] = -0.01  # the good prices are the ones that vanish
    assert ft.still_test(b, up, True)["value"].value == pytest.approx(-0.01) and not ft.still_test(b, up, True)["passes"]


def say(b: pd.DataFrame, ar1: bool) -> str:
    return "\n".join(ft.realistic({"props": b, "still": ALL, "patient": ft.still_test(b, ALL, ar1), "yardstick": ft.yardstick(b), "tests": {"AR-1": {"passes": ar1}}}))


def test_the_report_says_when_the_patient_test_is_undecided():
    b = settled(0.03)
    assert "**holds**" in say(b, True) and "not decided" in say(b, False) and "**holds**" not in say(b, False)


def test_the_report_calls_the_last_price_wrong_only_outside_chance():
    for real, words in ((0.03, "within chance"), (0.20, "too low"), (-0.20, "too high")):  # the last price says +3%
        b = settled(0.03, real).sample(frac=1, random_state=1).assign(game_id=lambda d: [f"2025_01_{i // 10}" for i in range(len(d))])
        assert words in say(b, False)


def test_the_sealed_tests_stop_at_week_17():
    """Addendum BU: one place sets the last week, and the gate and the games both use it."""
    class Conn:
        def __init__(self, left):
            self.left, self.asked = left, None

        def execute(self, sql, args):
            self.asked = (sql, args)
            return self

        def fetchone(self):
            return (self.left,)

    c = Conn(0)
    assert ft.season_over(c) and c.asked[1] == (2026, 17) and "week <= %s" in c.asked[0]
    assert not ft.season_over(Conn(1))
