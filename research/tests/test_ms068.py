"""MS-068 arithmetic on synthetic data: grading, CLV, key-number crossings, Kelly caps, the season-block
interval and Sportsbook Reviews' row format (synthetic rows, no archive data)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research import market_history as mh
from marketscope_research import ms068 as M


def test_grading_and_clv_from_both_sides():
    actual, line = np.array([7.0, 3.0, -2.0]), np.array([3.0, 3.0, 3.0])
    assert M.result(actual, line, np.array([1.0, 1.0, 1.0])).tolist() == [pytest.approx(M.WIN), 0.0, -1.0]
    assert M.result(actual, line, np.array([-1.0, -1.0, -1.0])).tolist() == [-1.0, 0.0, pytest.approx(M.WIN)]
    # Home bet at an opener of +2.5 (home favoured by 2.5), close +4: the market moved toward it by 1.5.
    assert M.clv(np.array([2.5]), np.array([4.0]), np.array([1.0])).tolist() == [1.5]
    assert M.clv(np.array([2.5]), np.array([4.0]), np.array([-1.0])).tolist() == [-1.5]


def test_key_numbers_and_kelly():
    assert M.crosses_key(np.array([2.5, 3.0, -6.5, 1.0]), np.array([3.5, 3.5, -7.5, 2.0])).tolist() == [True, False, True, False]
    p = np.array([0.50, 0.55, 0.70])
    f = M.kelly_fraction(p)
    assert f[0] == 0.0  # below break-even: no bet
    assert f[1] == pytest.approx(0.25 * (0.55 * (1 + M.WIN) - 1) / M.WIN)
    assert f[2] == 0.02  # capped


def test_bankroll_tracks_drawdown_and_return():
    r = M.bankroll(np.array([M.WIN, -1.0, -1.0, M.WIN]), units=np.ones(4))
    assert r["return_per_unit"] == pytest.approx((2 * M.WIN - 2) / 4)
    assert r["max_drawdown"] == pytest.approx(2 / (100 + M.WIN))


def test_season_block_resamples_whole_seasons():
    df = pd.DataFrame({"season": np.repeat([2019, 2020, 2021, 2022], 50), "x": np.repeat([1.0, -1.0, 1.0, -1.0], 50)})
    r = M.season_block(df, lambda d: float(d["x"].mean()), resamples=400)
    assert r["value"] == pytest.approx(0.0) and r["lo"] < -0.3 and r["hi"] > 0.3 and r["seasons"] == 4


def test_sbr_rows_become_home_margins():
    cells = [
        ["Date", "Rot", "VH", "Team", "1st", "2nd", "3rd", "4th", "Final", "Open", "Close", "ML", "2H"],
        ["905", "451", "V", "GreenBay", "0", "7", "0", "3", "10", "46", "46.5", "140", "23"],  # total on the visitor's row
        ["905", "452", "H", "Chicago", "3", "0", "0", "0", "3", "3.5", "3", "-160", "3"],  # the home favourite
        ["908", "453", "V", "Atlanta", "0", "0", "0", "12", "12", "pk", "1", "160", "2.5"],  # visitor favoured at the close
        ["908", "454", "H", "Minnesota", "14", "7", "7", "0", "28", "47.5", "46.5", "-190", "22.5"]]
    rows = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells)
    g = mh.parse(f"<table>{rows}</table>", 2019)
    assert g.loc[0, "open_home_spread"] == 3.5 and g.loc[0, "close_home_spread"] == 3.0 and g.loc[0, "open_total"] == 46
    assert g.loc[1, "open_home_spread"] == 0.0 and g.loc[1, "close_home_spread"] == -1.0
    assert str(g.loc[0, "date"]) == "2019-09-05"
