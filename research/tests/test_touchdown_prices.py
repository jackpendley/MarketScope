"""MS-134: touchdown prices. All prices, players and results here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_touchdown_prices as run
from marketscope_research import touchdown_prices as td

KICK = pd.Timestamp("2023-10-15T17:00Z")


def raw(rows, game="2023_06_AAA_BBB"):
    """rows: (hours before, book, market, side, player, point, price)."""
    d = pd.DataFrame(rows, columns=["h", "book", "market", "side", "player", "point", "price"])
    at = KICK - pd.to_timedelta(d.pop("h"), unit="h")
    return d.assign(game_id=game, at=at, updated=at - pd.Timedelta(minutes=2))


def quoted(rows):
    return td.quotes(raw(rows), pd.Series({"2023_06_AAA_BBB": KICK}))


def test_sharp_needs_both_sides_and_keeps_the_margin():
    q = quoted([(24, "pinnacle", "player_1st_td", "YES", "Player One", None, 9.0), (24, "pinnacle", "player_1st_td", "NO", "Player One", None, 1.06),
                (24, "pinnacle", "player_1st_td", "YES", "Player Two", None, 9.0)])
    s = td.sharp(q, "first")
    assert s["who"].nunique() == 1
    assert s["margin"].iloc[0] == pytest.approx(1 / 9 + 1 / 1.06 - 1)


def test_only_the_1_5_line_counts_as_two_or_more():
    q = quoted([(24, "fanduel", "player_tds_over", "OVER", "Player One", p, 9.0) for p in (0.5, 2.5)] + [(24, "fanduel", "player_tds_over", "OVER", "Player One", 1.5, 7.0)])
    assert q["price"].tolist() == [7.0]


def test_two_players_who_share_a_name_are_dropped():
    q = quoted([(24, "fanduel", "player_1st_td", "YES", "Player One", None, 9.0), (24, "fanduel", "player_1st_td", "YES", "Player One Jr.", None, 15.0)])
    assert q.empty


def test_the_share_of_the_margin_is_recovered():
    rng = np.random.default_rng(1)
    true = rng.uniform(0.03, 0.2, 200_000)
    margin = np.full(true.size, 0.06)
    assert td.fit_share(true + 0.7 * margin, margin, rng.random(true.size) < true) == pytest.approx(0.7, abs=0.05)


def test_shapes_match_a_simulated_game():
    rng = np.random.default_rng(2)
    rates = np.array([0.6, 0.3, 0.2, 3.9])  # the last one is everyone else
    n = rng.poisson(rates, (200_000, 4))
    times = np.where(n > 0, rng.random((200_000, 4)) ** (1 / np.maximum(n, 1)), -1)  # latest of n uniforms: by symmetry the same as the first
    first = np.where(n.sum(axis=1) > 0, times.argmax(axis=1), -1)
    p_any = 1 - np.exp(-rates[:3])
    assert td.first_shape(p_any, rates.sum()) == pytest.approx([(first == i).mean() for i in range(3)], abs=0.004)
    assert td.two_shape(p_any) == pytest.approx((n[:, :3] >= 2).mean(axis=0), abs=0.004)


def test_first_look_wins_and_later_prices_change_nothing():
    fair = pd.DataFrame({"game_id": "2023_06_AAA_BBB", "h": [24.0, 6.0], "who": quoted([(24, "fanduel", "player_1st_td", "YES", "Player One", None, 9.0)])["who"].iloc[0], "p": 0.12})
    early = [(24, "fanduel", "player_1st_td", "YES", "Player One", None, 9.0), (24, "betrivers", "player_1st_td", "YES", "Player One", None, 9.5)]
    a = td.bets(quoted(early), "first", fair)
    b = td.bets(quoted([*early, (6, "draftkings", "player_1st_td", "YES", "Player One", None, 10.0)]), "first", fair)
    assert a[["book", "price", "h"]].values.tolist() == b[["book", "price", "h"]].values.tolist() == [["fanduel", 9.0, 24.0]]  # BetRivers isn't one of the five


def test_outcomes_first_scorer_and_void_players():
    pbp = pd.DataFrame({"game_id": "g", "touchdown": [0, 1, 1, 1], "td_player_id": [None, "d", "a", "a"]})
    o = td.outcomes(pbp, pd.DataFrame({"game_id": "g", "player_id": ["a", "b"], "key": ["a", "b"]})).set_index("who")
    assert o.loc["a", ["any", "two", "first"]].tolist() == [1, 1, 0]  # a defender scored first
    assert o.loc["b", ["any", "two", "first"]].tolist() == [0, 0, 0]
    b = td.settle(pd.DataFrame({"game_id": "g", "who": ["a", "z"], "price": [3.0, 3.0]}), o.reset_index(), "any")
    assert b["real"].iloc[0] == 2.0 and np.isnan(b["real"].iloc[1])


def world(generous: float, seed: int = 3, games: int = 260):
    """Two seasons. Pinnacle is right after half its margin comes off; FanDuel pays `generous` times the fair price."""
    rng = np.random.default_rng(seed)
    q, actual, total = [], [], []
    for y in run.SEASONS:
        for g in range(games):
            gid, rates = f"{y}_{g:03d}", rng.uniform(0.15, 0.8, 8)
            lam = rates.sum() + 0.5
            n = rng.poisson(rates)
            first = rng.choice(9, p=np.append(rates, 0.5) / lam) if rng.random() < 1 - np.exp(-lam) else -1
            for i in range(8):
                if first == i:
                    n[i] = max(n[i], 1)
                chance = {"any": 1 - np.exp(-rates[i]), "first": rates[i] / lam * (1 - np.exp(-lam)), "two": 1 - np.exp(-rates[i]) * (1 + rates[i])}
                actual.append((gid, f"p{i}", float(n[i] >= 1), float(n[i] >= 2), float(first == i)))
                for h in (6.0, 0.25):
                    for m in ("any", "first"):
                        q += [(gid, h, f"p{i}", m, True, "pinnacle", 1 / (chance[m] + 0.03)), (gid, h, f"p{i}", m, False, "pinnacle", 1 / (1 - chance[m] + 0.03))]
                    q += [(gid, h, f"p{i}", m, True, "fanduel", generous / chance[m]) for m in ("first", "two")]
            total += [(gid, h, lam * 9) for h in (6.0, 0.25)]
    return (pd.DataFrame(q, columns=[*td.KEY, "market", "yes", "book", "price"]), pd.DataFrame(total, columns=["game_id", "h", "total"]),
            pd.DataFrame(actual, columns=["game_id", "who", "any", "two", "first"]), pd.Series({y: 1 / 9 for y in run.SEASONS}))


def test_a_planted_edge_is_found_and_a_fair_world_offers_nothing():
    s = run.study(*world(1.15))
    assert s["check"]["share"].low < 1 < s["check"]["share"].high
    assert len(s["main"]["share"]) > 1500 and s["main"]["share"]["value"].mean() == pytest.approx(0.15, abs=0.06)
    assert "Goes on" in run.report(s, "abcdef0", "now")
    tight = run.study(*world(0.80))
    assert len(tight["main"]["share"]) < 100 and tight["on"] == []
