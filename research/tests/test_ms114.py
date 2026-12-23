"""MS-114 market side on synthetic games: the news join, a planted market price of players, and the power formula."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_ms114 as r


def _games(n=600, scale=-0.8, seed=0):
    rng = np.random.default_rng(seed)
    gid = [f"{2019 + i % 7}_{i:03d}_A{i}_H{i}" for i in range(n)]
    margins = pd.DataFrame({"game_id": gid, "season": [2019 + i % 7 for i in range(n)], "home": [f"H{i}" for i in range(n)],
                            "away": [f"A{i}" for i in range(n)], "actual_margin": rng.normal(0, 13, n),
                            "close_margin": 0.0})
    news_h, news_a = rng.exponential(0.5, n), rng.exponential(0.5, n)
    tg = pd.concat([pd.DataFrame({"game_id": gid, "team": margins["home"], "news": news_h, "M": news_h,
                                  "news_WR/TE": news_h, "stars_first_missed": 0, "stars_later_missed": 0}),
                    pd.DataFrame({"game_id": gid, "team": margins["away"], "news": news_a, "M": news_a,
                                  "news_WR/TE": news_a, "stars_first_missed": 0, "stars_later_missed": 0})])
    open_ = rng.normal(0, 6, n)
    lines = pd.DataFrame({"game_id": gid, "open_home_spread": open_,
                          "close_home_spread": open_ + scale * (news_h - news_a) + rng.normal(0, 0.3, n)})
    return margins, tg, lines


def test_game_frame_recovers_the_market_price():
    g = r.game_frame(*_games())
    assert g["N"].notna().all()
    assert r.slope(g, "move", "N") == pytest.approx(-0.8, abs=0.05)
    b = r.multi(g, "move", [f"N_{s}" for s in r.SPLITS])
    assert b["N_WR/TE"] == pytest.approx(-0.8, abs=0.05)


def test_power_reports_a_detectable_slope():
    g = r.game_frame(*_games())
    p = r.power(g)
    assert p["mde"] == pytest.approx(2.8 * p["se"]) and p["n"] == len(g)
