"""Synthetic players, lines and prices."""

import pandas as pd
import pytest

from marketscope_research import fantasy_live as f

NOW = pd.Timestamp("2027-01-03T12:00Z")


def event(books):
    market = lambda key, sides: {"key": key, "last_update": "2027-01-03T11:55:00Z", "outcomes": [{"name": n, "description": "Al Synthetic", "point": p, "price": x, **m} for n, p, x, m in sides]}  # noqa: E731
    return {"away_team": "New Owls", "home_team": "Old Hawks", "commence_time": "2027-01-03T18:00:00Z", "bookmakers": [{"key": b, "markets": [market(k, s) for k, s in ms]} for b, ms in books]}


def two(line, more, less, **m):
    return [("Over", line, more, m), ("Under", line, less, m)]


def found(books):
    return f.picks(pd.DataFrame(f.read(event(books)), columns=f.COLUMNS), NOW)


YARDS = "player_reception_yds"


def test_a_pick_needs_two_sharp_books_and_is_valued_at_what_it_needs():
    app = ("prizepicks", [(YARDS, two(50.5, 1.73, 1.73))])
    one, other = ("pinnacle", [(YARDS, two(50.5, 2.5, 1.6))]), ("novig", [(YARDS, two(50.5, 2.5, 1.6))])
    assert found([app, one]).empty
    p = found([app, one, other, ("draftkings", [(YARDS, two(50.5, 2.4, 1.6))])])
    best = p.iloc[0]
    assert (best["side"], best["sharps"], best["same_line"], best["agree"], best["others"]) == ("less", 2, 2, 1, 1)
    assert best["chance"] > 0.6 and best["value"] == pytest.approx(best["chance"] / 0.55 - 1)


def test_a_multiplier_changes_what_a_pick_needs():
    sharp = [(b, [(YARDS, two(50.5, 2.5, 1.6))]) for b in ("pinnacle", "novig")]
    p = found([*sharp, ("pick6", [(YARDS, two(50.5, 1.73, 1.73, multiplier=0.8))])]).set_index("side")
    assert p.loc["less", "needs"] == pytest.approx(0.55 / 0.8) and p.loc["less", "value"] < 0


def test_prizepicks_lines_offered_one_way_are_left_out():
    sharp = [(b, [(YARDS, two(50.5, 2.5, 1.6))]) for b in ("pinnacle", "novig")]
    assert found([*sharp, ("prizepicks", [(YARDS + "_alternate", [("Over", 50.5, 1.73, {})])])]).empty


def test_longshots_and_old_prices_are_left_out():
    far = [(b, [(f.TOUCHDOWN, [("Yes", None, 8.0, {}), ("No", None, 1.1, {})])]) for b in ("pinnacle", "novig")]
    p = found([*far, ("pick6", [(f.APP_TOUCHDOWN, [("Over", 0.5, 1.73, {"multiplier": 12.0})])])])
    assert p.empty
    d = pd.DataFrame(f.read(event([("pinnacle", [(YARDS, two(50.5, 2.5, 1.6))])])), columns=f.COLUMNS)
    assert f.picks(d, NOW + pd.Timedelta(hours=1)).empty


def test_the_margin_comes_out_of_the_long_side_more():
    assert f.no_margin(1.9, 1.9) == pytest.approx(0.5)
    p = f.no_margin(8.0, 1.1)
    assert p < (1 / 8) / (1 / 8 + 1 / 1.1)
    assert p + f.no_margin(1.1, 8.0) == pytest.approx(1)


def test_lines_move_only_as_far_as_can_be_trusted():
    assert f.moved(0.5, 50.5, 50.5, "player_sacks") == 0.5
    assert f.moved(0.5, 50.5, 48.5, YARDS) > 0.5 > f.moved(0.5, 50.5, 52.5, YARDS)
    assert f.moved(0.5, 50.5, 90.5, YARDS) is None and f.moved(0.5, 1.5, 0.5, "player_rush_yds") is None and f.moved(0.5, 1.5, 0.5, "player_sacks") is None


def pool(*rows):
    return pd.DataFrame([{"game": g, "player": n, "chance": c, "multiplier": m} for g, n, c, m in rows], columns=["game", "player", "chance", "multiplier"])


def test_two_good_picks_are_not_always_a_good_entry():
    assert f.entry(pool(("a", "x", 0.56, None), ("b", "y", 0.56, None))) is None  # 3 x 0.56 x 0.56 = 0.94
    e = f.entry(pool(("a", "x", 0.60, None), ("b", "y", 0.58, None)))
    assert (e["kind"], len(e["picks"])) == ("all must win", 2) and e["value"] == pytest.approx(3 * 0.6 * 0.58 - 1)


def test_an_entry_takes_one_pick_a_game_and_the_size_that_returns_the_most():
    same_game = pool(*[("a", str(i), 0.62, None) for i in range(6)])
    assert f.entry(same_game) is None
    e = f.entry(pool(*[(str(i), str(i), 0.55, None) for i in range(6)]))
    assert e["value"] == max(37.5 * 0.55**6 - 1, f.returns([0.55] * 6, f.FLEXIBLE[6]), 20 * 0.55**5 - 1, f.returns([0.55] * 5, f.FLEXIBLE[5])) and len(e["picks"]) == 6


def test_the_table_breaks_even_where_the_report_says():
    for n, need in {2: 0.577, 3: 0.550, 4: 0.562, 5: 0.549, 6: 0.547}.items():
        assert f.ALL_WIN[n] * need**n == pytest.approx(1, abs=0.01)
    for n, need in {3: 0.577, 4: 0.550, 5: 0.543, 6: 0.542}.items():
        assert f.returns([need] * n, f.FLEXIBLE[n]) == pytest.approx(0, abs=0.01)


def test_a_multiplier_counts_in_an_entry_and_keeps_a_pick_out_of_flexible_ones():
    e = f.entry(pool(("a", "x", 0.70, 0.8), ("b", "y", 0.62, None)))
    assert e is not None and e["value"] == pytest.approx(3 * 0.7 * 0.8 * 0.62 - 1)
    assert f.entry(pool(("a", "x", 0.70, 0.7), ("b", "y", 0.62, None))) is None


def test_pick6_is_valued_only_at_the_sizes_it_guarantees():
    six = pool(*[(str(i), str(i), 0.55, None) for i in range(6)])
    assert f.entry(six) is not None and f.entry(six, "pick6") is None
    good = f.entry(pool(*[(str(i), str(i), 0.58, None) for i in range(6)]), "pick6")
    assert good["kind"] == "all must win" and len(good["picks"]) <= 4
    assert "underdog" not in f.SIZES
