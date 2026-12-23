"""MS-119 on synthetic prices (Addendum AM)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import early_lines as el
from marketscope_research import good_prices as gp
from marketscope_research import run_early_lines as run
from marketscope_research.lake import theoddsapi as api

T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731
MONDAY = T("2023-10-09 12:00")
KICK = T("2023-10-15 17:00")


def quote(game, book, point, d1=1.91, d2=1.91, at=MONDAY, market="spreads", stale=0):
    return {"game_id": game, "at": at, "book": book, "market": market, "point": float(point), "d1": d1, "d2": d2,
            "commence": KICK, "updated": at - pd.Timedelta(minutes=stale)}


def history(n=3000, seed=0):
    rng = np.random.default_rng(seed)
    line, total = rng.choice(np.arange(-10, 10.5, 0.5), n), rng.choice(np.arange(38, 52, 0.5), n)
    return pd.DataFrame({"home_line": line, "margin": np.round(-line + rng.normal(0, 13, n)), "total": total, "points": np.round(total + rng.normal(0, 13, n)).clip(0)})


def test_only_the_last_snapshot_before_the_moment_counts():
    q = pd.DataFrame([quote("g", "fanduel", -3, at=MONDAY - pd.Timedelta(minutes=m)) for m in (31, 16, 1)] + [quote("g", "fanduel", -9, at=MONDAY + pd.Timedelta(minutes=1)),
                      quote("g", "betmgm", -2, at=MONDAY - pd.Timedelta(minutes=1), stale=25)])
    now = el.at_moment(q, pd.Series({"g": MONDAY}))
    assert now["at"].tolist() == [MONDAY - pd.Timedelta(minutes=1)] and now["point"].tolist() == [-3.0]


def test_the_line_is_pinnacles_or_three_books_median():
    us = [quote("g", b, p) for b, p in (("fanduel", -3), ("draftkings", -3), ("betmgm", -2.5))]
    assert el.market_line(pd.DataFrame([*us, quote("g", "pinnacle", -4)]))[["point", "source"]].values.tolist() == [[-4.0, "pinnacle"]]
    assert el.market_line(pd.DataFrame(us))[["point", "source"]].values.tolist() == [[-3.0, "consensus"]]
    assert el.market_line(pd.DataFrame(us[:2])).empty


def test_a_predicted_move_helps_the_right_side():
    p = el.shifted(np.array([0.5, 0.5]), np.array(["spreads", "totals"]), np.array([-1.0, -1.0]), {"spreads": 13.0, "totals": 13.0})
    assert p[0] == pytest.approx(0.5 + 0.3989 / 13) and p[1] == pytest.approx(0.5 - 0.3989 / 13)


def test_the_close_is_pinnacles_last_line_before_kickoff():
    q = pd.DataFrame([quote("g", "pinnacle", p, at=KICK - pd.Timedelta(minutes=m)) for m, p in ((60, -3), (10, -4), (-5, -9))] + [quote("h", "pinnacle", 1, at=KICK - pd.Timedelta(hours=9))])
    c = el.closing(q, pd.Series({"g": KICK, "h": KICK}))
    assert c[["game_id", "close"]].values.tolist() == [["g", -4.0]]


def test_the_best_price_is_picked_for_the_better_side():
    conv = gp.Converter(history())
    now = pd.DataFrame([quote("g", "pinnacle", -3), quote("g", "fanduel", -3, 1.95, 1.87), quote("g", "draftkings", -2.5), quote("g", "betmgm", -2.5, 1.95, 1.8)])
    lines = el.market_line(now).assign(fair=0.55)
    b = el.best(el.offers(now, lines, conv), 0.01)
    assert (b["book"][0], bool(b["side1"][0])) == ("betmgm", True) and len(b) == 1
    assert el.best(el.offers(now, lines.assign(fair=0.5), conv), 0.05).empty


def synthetic(skill, seed=1, games=260):
    """Lines that later move by `news`; our estimate knows `skill` of it."""
    rng = np.random.default_rng(seed)
    got, ours, rows = {}, [], []
    for s in range(2020, 2025):
        ids = [f"{s}_{i // 15 + 1:02d}_G{i}" for i in range(games)]
        line, news = rng.choice(np.arange(-7, 7.5, 0.5), games), np.round(rng.normal(0, 2, games) * 2) / 2
        now, close = [], []
        for g, a, m in zip(ids, line, news):
            now += [quote(g, b, a) for b in ("pinnacle", "fanduel", "draftkings", "betmgm")]
            close.append({"game_id": g, "market": "spreads", "close": a + m, "p_close": 0.5})
            ours.append({"game_id": g, "market": "spreads", "ours": a + (skill * m + rng.normal(0, 1)) * 3})
            rows.append({"game_id": g, "season": s, "home_line": a + m, "margin": round(-(a + m) + rng.normal(0, 13)), "total": 44.0, "points": 44.0 + rng.integers(-9, 9)})
        now = pd.DataFrame(now)
        got[s] = {"season": s, "now": {"monday": (now, el.market_line(now))}, "close": pd.DataFrame(close)}
    old = history().assign(season=2010, game_id=lambda x: [f"old{i}" for i in range(len(x))])
    return got, pd.DataFrame(ours), pd.concat([old, pd.DataFrame(rows)], ignore_index=True)


@pytest.mark.parametrize("skill,good", [(1.0, True), (0.0, False)])
def test_the_study_finds_planted_foresight_and_only_that(monkeypatch, skill, good):
    monkeypatch.setattr(el, "MARKETS", ("spreads",))
    got, ours, games = synthetic(skill)
    slopes = {}
    b = run.bets(got, "monday", ours, games, slopes=slopes)
    assert (min(slopes.values()) > 0.15) is good
    if good:
        assert len(b) > 100 and b["value"].mean() > 0.02 and set(b["season"]) == {2021, 2022, 2023, 2024}
        dealt = run.shuffled(got, ours, games, 3)["spreads"]  # blank when the fitted slope is too small to bet on
        assert not (dealt >= b["value"].mean() - 0.01).any()
    else:
        assert len(b) < 100 or b["value"].mean() < 0.01


def test_later_seasons_never_change_an_earlier_one(monkeypatch):
    monkeypatch.setattr(el, "MARKETS", ("spreads",))
    got, ours, games = synthetic(1.0)
    a = run.bets(got, "monday", ours, games)
    got[2024]["close"] = got[2024]["close"].assign(close=30.0)
    b = run.bets(got, "monday", ours, games)
    keep = ["game_id", "book", "side1", "claimed", "value"]
    pd.testing.assert_frame_equal(a[a["season"] < 2024][keep], b[b["season"] < 2024][keep])
    pd.testing.assert_series_equal(a.loc[a["season"] == 2024, "claimed"], b.loc[b["season"] == 2024, "claimed"])


def test_2025_is_sealed():
    assert max(run.SEASONS) < api.SEALED_SEASON
