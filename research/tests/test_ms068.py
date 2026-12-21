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
    # Home bet at an opener of +2.5 (home favored by 2.5), close +4: the market moved toward it by 1.5.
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
        ["905", "452", "H", "Chicago", "3", "0", "0", "0", "3", "3.5", "3", "-160", "3"],  # the home favorite
        ["908", "453", "V", "Atlanta", "0", "0", "0", "12", "12", "pk", "1", "160", "2.5"],  # visitor favored at the close
        ["908", "454", "H", "Minnesota", "14", "7", "7", "0", "28", "47.5", "46.5", "-190", "22.5"]]
    rows = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells)
    g = mh.parse(f"<table>{rows}</table>", 2019)
    assert g.loc[0, "open_home_spread"] == 3.5 and g.loc[0, "close_home_spread"] == 3.0 and g.loc[0, "open_total"] == 46
    assert g.loc[1, "open_home_spread"] == 0.0 and g.loc[1, "close_home_spread"] == -1.0
    assert str(g.loc[0, "date"]) == "2019-09-05"


def test_aussportsbetting_rows_become_home_margins_and_match_flipped_games():
    # Synthetic rows in AusSportsBetting's layout (no real data).
    sheet = pd.DataFrame({"Date": ["2023-10-08", "2023-10-09"], "Home Team": ["Buffalo Bills", "Las Vegas Raiders"],
                          "Away Team": ["Jacksonville Jaguars", "Green Bay Packers"], "Home Line Open": [-5.5, 1.0],
                          "Home Line Close": [-4.5, 2.5], "Total Score Open": [48.5, 45.0], "Total Score Close": [48.0, 45.5],
                          "Neutral Venue?": ["Y", None]})
    a = mh.aus_parse(sheet)
    assert a.loc[0, "open_home_spread"] == 5.5 and a.loc[1, "close_home_spread"] == -2.5
    assert a.loc[0, "home_code"] == "BUF" and a.loc[0, "neutral"] and a.loc[0, "season"] == 2023
    games = pd.DataFrame({"game_id": ["g1", "g2"], "kickoff_utc": ["2023-10-08T13:30:00Z", "2023-10-10T00:15:00Z"],
                          # London game listed the other way round by nflverse; Monday night ET date is the 9th.
                          "home_team": ["JAX", "LV"], "away_team": ["BUF", "GB"]})
    m = mh.aus_match(a, games)
    assert m["game_id"].tolist() == ["g1", "g2"] and m["flipped"].tolist() == [True, False]
    assert m.loc[0, "open_home_spread"] == -5.5  # now the nflverse home team's (JAX) margin


def test_espn_odds_skip_live_books_and_orient_to_home_margin():
    from marketscope_research import espn_odds as eo
    doc = {"items": [
        {"provider": {"name": "ESPN BET"}, "homeTeamOdds": {"open": {"pointSpread": {"american": "-7.5"}},
                                                             "close": {"pointSpread": {"american": "PK"}}},
         "open": {"total": {"american": "o43.5"}}, "close": {"total": {"american": "44"}}},
        {"provider": {"name": "ESPN Bet - Live Odds"}, "homeTeamOdds": {"open": {"pointSpread": {"american": "-7.5"}}}},
        {"provider": {"name": "Caesars Sportsbook"}, "homeTeamOdds": {"current": {"pointSpread": {"american": "-3"}}}}]}
    rows = eo.parse_odds(doc)
    assert [r["book"] for r in rows] == ["ESPN BET", "Caesars Sportsbook"]
    assert rows[0]["open_home_margin"] == 7.5 and rows[0]["close_home_margin"] == 0.0
    assert rows[0]["open_total"] == 43.5 and rows[0]["close_total"] == 44.0
    assert rows[1]["open_home_margin"] is None


def test_confirmation_eligibility_holm_and_week_bootstrap():
    from marketscope_research import run_ms068_confirm as C
    games = pd.DataFrame({"game_id": [f"g{i}" for i in range(20)], "season": [2024] * 10 + [2025] * 10,
                          "nflverse_close_home_spread": [-3.0] * 20})
    # 2024: closes agree (margin +3) and every game has an opener; 2025: closes 2 points off.
    src = pd.DataFrame({"game_id": games["game_id"], "open_home_spread": [2.5] * 20,
                        "close_home_spread": [3.0] * 10 + [5.0] * 10})
    el = C.eligibility(src, games, (2024, 2025))
    assert el[2024] == (1.0, 1.0, True) and el[2025][2] is False
    assert C.holm({"a": 0.01, "b": 0.04}) == {"a": 0.02, "b": 0.04}
    df = pd.DataFrame({"season": 2024, "week": np.repeat(np.arange(1, 11), 5), "x": 1.0})
    r = C.week_bootstrap(df, lambda d: float(d["x"].mean()))
    assert r["value"] == 1.0 and r["lo"] == 1.0 and r["p"] == 0.0
