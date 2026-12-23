"""MS-128: which prop gaps are real. All prices, players and results here are synthetic."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import prop_gaps as pg
from marketscope_research import props_v2 as pv
from marketscope_research import run_prop_gaps as run

G = "2023_06_AAA_BBB"
TEAM = pd.DataFrame([(G, "al", "AAA"), (G, "bo", "AAA"), (G, "cy", "BBB")], columns=["game_id", "key", "team"])


def quotes(rows):
    """rows: (h, key, stat, book, line, over, under)."""
    q = pd.DataFrame(rows, columns=["h", "key", "stat", "book", "line", "over", "under"]).assign(game_id=G)
    return q.assign(p=pv.fair(q["over"], q["under"]))


def test_every_hour_is_a_look_and_none_twice():
    assert set(range(1, 25)) | {48, 1.5, 0.25} == set(pg.LOOKS) and len(pg.LOOKS) == 27


def test_how_long_a_price_has_stood():
    q = quotes([(24, "al", "carries", "draftkings", 9.5, 1.9, 1.9), (12, "al", "carries", "draftkings", 9.5, 1.9, 1.9),
                (6, "al", "carries", "draftkings", 9.5, 2.0, 1.8), (1, "al", "carries", "draftkings", 9.5, 2.0, 1.8)])
    assert pg.stood(q).tolist() == [0, 12, 0, 5]


def base(h, p_over=1.9, p_under=1.9, dk=2.05, fd=1.95):
    return [(h, "al", "carries", "pinnacle", 9.5, p_over, p_under), (h, "al", "carries", "draftkings", 9.5, dk, 1.75), (h, "al", "carries", "fanduel", 9.5, fd, 1.85),
            (h, "bo", "carries", "pinnacle", 4.5, p_over, p_under), (h, "cy", "carries", "pinnacle", 4.5, 1.9, 1.9)]


def test_inputs_never_read_later_prices():
    early = quotes(base(24) + base(12, 1.8, 2.0))
    later = quotes(base(24) + base(12, 1.8, 2.0) + base(6, 1.5, 2.6, 2.4, 2.4))
    a, b = pg.prices(early, TEAM), pg.prices(later, TEAM)
    pd.testing.assert_frame_equal(a, b[b["h"] > 6].reset_index(drop=True))
    x = b[(b["h"] == 12) & (b["side"] == "over")].iloc[0]
    assert x["book"] == "draftkings" and x["pin_move"] > 0 and x["mates_move"] == pytest.approx(x["pin_move"])  # his teammate moved the same; the opponent didn't
    assert x["next_best"] == pytest.approx(2.05 / 1.95 - 1)


def test_the_first_look_that_passes_wins():
    d = pg.prices(quotes(base(24, dk=1.97) + base(12) + base(6, dk=2.09)), TEAM)
    b = pg.choose(d, d["claimed"].to_numpy(), pg.LEAST)
    assert b[["h", "side", "price"]].values.tolist() == [[12.0, "over", 2.05]]


def test_a_last_price_moves_to_another_line():
    r = np.sort(np.random.default_rng(1).lognormal(0, 0.5, 4000))
    assert pg.moved(0.55, 50.5, 50.5, r) == pytest.approx(0.55, abs=0.002)
    assert pg.moved(0.55, 50.5, 40.5, r) > 0.6 and pg.moved(0.55, 50.5, 60.5, r) < 0.5
    q = quotes([(24, "al", "carries", "pinnacle", 9.5, 1.9, 1.9), (0.25, "al", "carries", "pinnacle", 11.5, 1.9, 1.9)])
    b = pd.DataFrame([(G, "al", "carries", 9.5, s, h) for s, h in (("over", 24.0), ("under", 24.0), ("over", 0.25))], columns=[*pg.PROP, "line", "side", "h"])
    over, under, last = pg.closing(b, q, {"carries": r})
    assert over > 0.55 and over + under == pytest.approx(1) and np.isnan(last)


def season(lean=0.0, shown=0.0, seed=3, games=120, players=5):
    """Props at 1.9 / 1.9 at Pinnacle whose overs truly win 50% + lean. DraftKings pays 2.05 or 2.01 on one side at random; that
    side wins `shown` more often when Pinnacle has just moved toward it."""
    rng, rows, res = np.random.default_rng(seed), [], []
    for y in (2023, 2024):
        for i in range(games):
            g = f"{y}_{i % 18 + 1:02d}_{i:03d}_BBB"
            for k in range(players):
                over, toward, good = rng.random() < 0.5, rng.random() < 0.5, 2.05 if rng.random() < 0.5 else 2.01
                p_then = 1.96 if toward == over else 1.84
                for h, pin in ((24, (p_then, 3.8 - p_then)), (12, (1.9, 1.9)), (0.25, (1.9, 1.9))):
                    rows.append((g, h, f"p{k}", "carries", "pinnacle", 9.5, *pin))
                    rows.append((g, h, f"p{k}", "carries", "draftkings", 9.5, *((1.88, 1.88) if h != 12 else (good, 1.75) if over else (1.75, good))))
                p = 0.5 + lean + (shown if toward else 0) * (1 if over else -1)
                res.append((g, f"p{k}", "carries", 12.0 if rng.random() < p else 7.0))
    q = pd.DataFrame(rows, columns=["game_id", "h", "key", "stat", "book", "line", "over", "under"])
    actual = pd.DataFrame(res, columns=["game_id", "key", "stat", "actual"])
    q["p"] = pv.fair(q["over"], q["under"])
    d = pg.prices(q, actual[["game_id", "key"]].assign(team="AAA"))
    return d.assign(**{c: 0.0 for c in pg.NUMBERS if c not in d}), q, actual


def test_a_lean_is_measured_and_noise_is_left_alone():
    d, q, actual = season(lean=-0.08)
    s = pg.shifts(q, actual)["carries"]
    assert -0.4 < s < -0.15
    over = d[d["side"] == "over"].iloc[[0]]
    assert pg.corrected(over, {"carries": s})[0] < over["p_side"].iloc[0]
    assert abs(pg.shifts(*season(seed=8)[1:])["carries"]) < 0.12


def test_the_model_finds_which_gaps_are_real():
    d, q, actual = season(shown=0.2, games=200)
    s = run.study(d, q, actual)
    assert s["winner"] == "C2" and s["facts"]["C2"]["both"]
    ways = pd.concat([w["bets"]["C2"] for w in s["ways"].values()])
    assert ways["pin_move"].mean() > 0.005  # it takes the side Pinnacle moved toward


def test_with_nothing_to_find_the_plain_rule_goes_forward():
    s = run.study(*season(seed=5))
    assert s["winner"] == "plain" and s["short_cut"] > 0
    text = run.report(s, "abcdefg", "now")
    assert "the plain rule" in text and "nan" not in text


def test_at_most_two_per_game():
    b = pd.DataFrame({"game_id": ["g"] * 3 + ["f"], "h": [6.0, 24.0, 12.0, 1.0], "score": [0.09, 0.03, 0.04, 0.02], "key": list("abcd"), "stat": "carries"})
    assert sorted(pg.at_most(b, 2)["key"]) == ["b", "c", "d"]


def test_line_moves_use_only_the_past():
    k = pd.Series({G: pd.Timestamp("2023-10-15T17:00Z")})
    m = pd.DataFrame([(G, k[G] - pd.Timedelta(hours=h), "pinnacle", "spreads", "HOME", p) for h, p in ((12.1, -3.0), (6.1, -4.5), (1, -9.0))],
                     columns=["game_id", "at", "book", "market", "side", "point"]).assign(at=lambda x: x["at"].astype("datetime64[ms, UTC]"))
    out = run.main_moves(m, k, (6.0,))
    assert out["spread_move"].tolist() == [-1.5]
