"""MS-127: smaller markets against Pinnacle. All prices, players and results here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_small_markets as run
from marketscope_research import small_markets as sm

KICK = pd.Timestamp("2023-10-15T17:00Z")


def raw(rows, game="2023_06_AAA_BBB"):
    """rows: (hours before, book, market, side, player, point, price)."""
    d = pd.DataFrame(rows, columns=["h", "book", "market", "side", "player", "point", "price"])
    at = KICK - pd.to_timedelta(d.pop("h"), unit="h")
    return d.assign(game_id=game, at=at, updated=at - pd.Timedelta(minutes=2))


def pair(h, book, market, one, two, player=None, point=None):
    a, b = {"h2h_h1": ("HOME", "AWAY"), "spreads_h1": ("HOME", "AWAY"), "alternate_spreads": ("HOME", "AWAY"), "player_anytime_td": ("YES", "NO")}.get(market, ("OVER", "UNDER"))
    other = -point if point is not None and "spread" in market else point
    return [(h, book, market, a, player, point, one), (h, book, market, b, player, other, two)]


def quoted(rows):
    d = raw(rows)
    return sm.quotes(d, pd.Series({"2023_06_AAA_BBB": KICK}))


def test_spreads_share_one_home_line_and_never_cross_lines():
    q = quoted(pair(24, "pinnacle", "alternate_spreads", 1.95, 1.95, point=-3.5) + pair(24, "draftkings", "alternate_spreads", 1.80, 2.10, point=-3.5)
               + pair(24, "fanduel", "alternate_spreads", 1.80, 2.60, point=3.5))
    assert set(q["line"]) == {-3.5, 3.5}
    b = sm.better(q, 0.02)
    assert b[["book", "side1", "line"]].values.tolist() == [["draftkings", False, -3.5]]
    assert b["claimed"].iloc[0] == pytest.approx(0.05)


def test_the_first_look_wins_and_later_prices_are_never_read():
    base = pair(24, "pinnacle", "totals_h1", 1.95, 1.95, point=21.5) + pair(24, "draftkings", "totals_h1", 2.05, 1.8, point=21.5)
    late = pair(6, "pinnacle", "totals_h1", 1.95, 1.95, point=21.5) + pair(6, "fanduel", "totals_h1", 2.12, 1.8, point=21.5)
    a, b = sm.better(quoted(base), 0.02), sm.better(quoted(base + late), 0.02)
    pd.testing.assert_frame_equal(a, b)
    assert b["h"].tolist() == [24.0]


def test_only_registered_books_ranges_and_fresh_quotes_count():
    p = pair(24, "pinnacle", "player_anytime_td", 3.2, 1.40, "Synthetic Player")
    assert len(sm.better(quoted(p + [(24, "draftkings", "player_anytime_td", "YES", "Synthetic Player", None, 3.5)]), 0.02)) == 1
    assert sm.better(quoted(p + [(24, "betrivers", "player_anytime_td", "YES", "Synthetic Player", None, 3.5)]), 0.02).empty
    assert sm.better(quoted(p + [(24, "draftkings", "player_anytime_td", "YES", "Synthetic Player", None, 5.2)]), 0.02).empty
    d = raw(p + [(24, "draftkings", "player_anytime_td", "YES", "Synthetic Player", None, 3.5)])
    d.loc[d["book"] == "pinnacle", "updated"] -= pd.Timedelta(hours=1)
    assert sm.better(sm.quotes(d, pd.Series({"2023_06_AAA_BBB": KICK})), 0.02).empty


def test_pinnacle_needs_both_sides():
    q = quoted([(24, "pinnacle", "player_anytime_td", "YES", "Synthetic Player", None, 3.2), (24, "draftkings", "player_anytime_td", "YES", "Synthetic Player", None, 3.5)])
    assert sm.better(q, 0.02).empty


def bet(market, side1, line, price=2.0, who=""):
    return {"game_id": "g", "group": sm.GROUPS[market], "h": 24.0, "market": market, "who": who, "line": line, "side1": side1, "book": "draftkings", "price": price, "claimed": 0.03}


@pytest.mark.parametrize("market,side1,line,result,real", [
    ("alternate_spreads", True, -3.5, 4, 1.0), ("alternate_spreads", False, -3.5, 4, -1.0), ("alternate_spreads", True, -3.0, 3, 0.0),
    ("h2h_h1", True, 0.0, 0, 0.0), ("h2h_h1", False, 0.0, -3, 1.0), ("totals_h1", True, 21.5, 24, 1.0), ("team_totals", False, 20.0, 20, 0.0),
    ("player_reception_longest", True, 18.5, 0, -1.0), ("player_anytime_td", True, 0.0, 2, 1.0), ("player_anytime_td", False, 0.0, 0, 1.0),
    ("player_anytime_td", True, 0.0, 0, -1.0)])
def test_settling(market, side1, line, result, real):
    q = quoted(pair(24, "pinnacle", "totals_h1", 1.95, 1.95, point=21.5))
    actual = pd.DataFrame([("g", market, "", float(result))], columns=["game_id", "market", "who", "result"])
    assert sm.settle(pd.DataFrame([bet(market, side1, line)]), q, actual)["real"].tolist() == [real]
    assert np.isnan(sm.settle(pd.DataFrame([bet(market, side1, line)]), q, actual.iloc[:0])["real"].iloc[0])


def test_results_come_from_the_plays():
    plays = pd.DataFrame([
        # game, qtr, home, away, complete, receiver, yards, touchdown, scorer
        ("g", 1, 7, 0, 1, "a", 30.0, 1, "a"), ("g", 2, 7, 3, 1, "b", 12.0, 0, None), ("g", 3, 7, 10, 1, "b", 40.0, 1, "b"), ("g", 4, 14, 10, 0, "a", None, 1, "d")],
        columns=["game_id", "qtr", "total_home_score", "total_away_score", "complete_pass", "receiver_player_id", "receiving_yards", "touchdown", "td_player_id"])
    games = pd.DataFrame([("g", "HHH", "AAA", 14.0, 10.0)], columns=["game_id", "home_team", "away_team", "home_score", "away_score"])
    played = pd.DataFrame([("g", "a", "al"), ("g", "b", "bo"), ("g", "c", "cy")], columns=["game_id", "player_id", "key"])
    r = sm.results(plays, games, played, {"HHH": "Home Team", "AAA": "Away Team"}).set_index(["market", "who"])["result"]
    assert r["spreads_h1", ""] == 4 and r["totals_h1", ""] == 10 and r["alternate_totals", ""] == 24 and r["team_totals", "Away Team"] == 10
    assert [r["player_reception_longest", w] for w in ("al", "bo", "cy")] == [30, 40, 0]
    assert [r["player_anytime_td", w] for w in ("al", "bo", "cy")] == [1, 1, 0]


def season(edge: float, n=400, seed=1):
    """Totals priced 1.95/1.95 at Pinnacle; DraftKings posts 2.06 on the over. Overs win with the true chance 0.5 + edge."""
    rng, frames, res = np.random.default_rng(seed), [], []
    for i in range(n):
        g = f"{2023 + i % 2}_{i:03d}_AAA_BBB"
        rows = [x for h in (24, 0.25) for x in pair(h, "pinnacle", "totals_h1", 1.95, 1.95, point=21.5)] + pair(24, "draftkings", "totals_h1", 2.06, 1.78, point=21.5)
        frames.append(raw(rows, g))
        res.append((g, "totals_h1", "", 30.0 if rng.random() < 0.5 + edge else 10.0))
    d = pd.concat(frames, ignore_index=True)
    q = sm.quotes(d, pd.Series({g: KICK for g, *_ in res}))
    return q, pd.DataFrame(res, columns=["game_id", "market", "who", "result"])


def test_a_planted_edge_is_found_and_none_is_not():
    found = run.study(*season(0.12))
    assert found["verdict"] == "passes" and found["on"] == ["half"] and len(found["bets"]) == 400
    assert found["bets"]["value"].mean() == pytest.approx(0.03)
    nothing = run.study(*season(-0.03))
    assert nothing["verdict"] != "passes"
    assert "**passes**" in run.report(found, "abcdefg", "now") and "None" not in run.report(nothing, "abcdefg", "now")
