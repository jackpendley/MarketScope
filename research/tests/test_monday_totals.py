"""MS-138 on synthetic prices (Addendum AS)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import early_lines as el
from marketscope_research import run_monday_totals as run
from tests.test_early_lines import history, quote


def season(year, moved, n=60):
    """n synthetic games at 44 on Monday whose close moves by `moved` points; FanDuel offers a good over and under."""
    rows, close = [], []
    for i in range(n):
        g = f"{year}_01_A{i}_B{i}"
        rows += [quote(g, "pinnacle", 44, market="totals"), quote(g, "fanduel", 44, 1.97, 1.97, market="totals"), quote(g, "betrivers", 44, 2.05, 2.05, market="totals")]
        close.append({"game_id": g, "market": "totals", "close": 44 + moved[i], "p_close": 0.5})
    now = pd.DataFrame(rows)
    return {"season": year, "now": {"monday": (now, el.market_line(now))}, "close": pd.DataFrame(close)}


@pytest.fixture
def world():
    rng = np.random.default_rng(3)
    moved = {y: rng.choice([-1.0, 1.0], 60) for y in range(2020, 2025)}
    got = {y: season(y, m) for y, m in moved.items()}
    games = pd.concat([history(1500).assign(season=2010 + i, game_id=[f"h{i}_{k}" for k in range(1500)]) for i in range(5)]
                      + [pd.DataFrame({"game_id": got[y]["close"]["game_id"], "season": y, "margin": 3.0, "points": 44 + moved[y] * 3, "total": 44.0, "home_line": -3.0}) for y in moved], ignore_index=True)
    ours = pd.concat([pd.Series(44 + 2 * m, index=got[y]["close"]["game_id"]) for y, m in moved.items()])
    return got, games, ours


def test_a_planted_signal_is_found_and_a_shuffled_one_is_not(world, monkeypatch):
    got, games, ours = world
    monkeypatch.setattr(run, "history_before", lambda g, s: g[g["season"] < 2016])
    b = run.run(got, "monday", ours, games)
    assert len(b) == 240 and set(b["book"]) == {"fanduel"}  # BetRivers pays more, but Jack doesn't use it
    assert b["value"].mean() > 0.03 and (b["side1"] == (b["game_id"].map(ours) > 44)).all()
    wrong = ours.groupby(ours.index.str[:4]).transform(lambda v: np.random.default_rng(1).permutation(v.to_numpy()))
    d = run.run(got, "monday", wrong, games)
    assert d.empty or d["value"].mean() < 0.02


def test_the_blend_uses_earlier_seasons_only(world):
    got, _, ours = world
    before = run.blend_before(got, "monday", ours, 2022)
    got[2022]["close"]["close"] = 60.0
    assert run.blend_before(got, "monday", ours, 2022) == before == pytest.approx((0.0, 0.5))


def test_sealed_seasons_stay_out():
    assert max(run.SEASONS) == 2024
