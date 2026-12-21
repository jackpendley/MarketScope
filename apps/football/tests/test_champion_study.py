"""MS-077 champion lens (Addendum AB): the pure pieces of the runner."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import champion_study as cs


def _games():
    rows = []
    def g(gid, season, gtype, week, home, away, margin, neutral=False):
        rows.append({"game_id": gid, "season": season, "game_type": gtype, "week": week, "home": home, "away": away,
                     "margin": margin, "home_win": 1.0 if margin > 0 else 0.0 if margin < 0 else 0.5,
                     "neutral": neutral, "kickoff_utc": pd.Timestamp("2021-01-01", tz="UTC") + pd.Timedelta(days=week)})
    g("r1", 2020, "REG", 17, "KC", "LV", 7)
    g("r2", 2020, "REG", 17, "TB", "ATL", 3)
    g("w1", 2020, "WC", 18, "TB", "WAS", 8)
    g("d1", 2020, "DIV", 19, "KC", "CLE", 5)
    g("c1", 2020, "CON", 20, "KC", "BUF", 14)
    g("s1", 2020, "SB", 21, "TB", "KC", 22, neutral=True)
    return pd.DataFrame(rows)


def test_season_result_and_checkpoints():
    games = _games()
    r = cs.season_result(games, 2020)
    assert (r["champion"], r["runner_up"], r["sb_week"]) == ("TB", "KC", 21)
    assert r["field"] == ["BUF", "CLE", "KC", "TB", "WAS"]
    cp = cs.checkpoint_weeks(games, 2020)
    assert cp == {"preseason": 0, "week 9": 9, "end of regular season": 17, "before the Super Bowl": 20,
                  "final (hindsight)": 21}


def test_ranks_and_records():
    assert cs.ranks({"A": 1.0, "B": 3.0, "C": 2.0}) == {"B": 1, "C": 2, "A": 3}
    assert cs.ranks({"A": 1.0, "B": 3.0}, higher_is_better=False) == {"A": 1, "B": 2}
    win, pdiff = cs.record_tables(_games(), 2020, 17)
    assert pdiff == {"KC": 7.0, "LV": -7.0, "TB": 3.0, "ATL": -3.0}
    assert cs.ranks(win)["KC"] == 1  # 1-0 like TB; point differential breaks the tie


def test_losses_and_season_block_interval():
    p = pd.DataFrame({"model": "m", "game_id": ["a", "b"], "season": [2020, 2021], "margin": [3.0, -2.0],
                      "p_home": [0.6, 0.4], "actual_margin": [7.0, 3.0], "home_win": [1.0, 1.0]})
    out = cs.per_game_losses(p)
    assert out["picked"].tolist() == [1.0, 0.0]
    assert out["abs_err"].tolist() == [4.0, 5.0]
    assert out["log_loss"].tolist() == pytest.approx([-np.log(0.6), -np.log(0.4)])
    mean, lo, hi = cs.season_block_ci(out, "abs_err", np.random.default_rng(0))
    assert mean == 4.5 and 4.0 <= lo <= mean <= hi <= 5.0


def test_wilson_interval():
    lo, hi = cs.wilson(8, 23)
    assert lo == pytest.approx(0.188, abs=0.002) and hi == pytest.approx(0.551, abs=0.002)
