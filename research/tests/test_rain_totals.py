"""MS-144: made-up games only."""

import numpy as np
import pandas as pd

from marketscope_research import mos_forecasts as mos
from marketscope_research import run_rain_prices as rp
from marketscope_research import run_rain_totals as rt

T = pd.Timestamp


def one(kickoff: str) -> pd.DataFrame:
    return pd.DataFrame({"game_id": ["a"], "season": [2015], "station": ["KBUF"], "kickoff": [T(kickoff)]})


def test_the_run_is_the_day_before_and_the_morning_run_is_hours_old():
    k = pd.Series([T("2015-12-20T18:00Z"), T("2015-12-21T01:30Z"), T("2015-10-04T13:30Z")])
    assert list(mos.run_time(k, "day")) == [T("2015-12-19T12:00Z"), T("2015-12-19T12:00Z"), T("2015-10-03T12:00Z")]
    morning = mos.run_time(k, "morning")
    assert list(morning) == [T("2015-12-20T12:00Z"), T("2015-12-20T12:00Z"), T("2015-10-04T06:00Z")]
    assert ((k - morning) >= pd.Timedelta(hours=4)).all()


def test_rain_uses_only_the_named_run_and_the_periods_over_the_game():
    g = one("2015-12-20T18:00Z")
    run = T("2015-12-19T12:00Z")
    rows = [(run, "2015-12-20T18:00Z", 40, 10, 90), (run, "2015-12-21T00:00Z", 44, 20, 55), (run, "2015-12-21T06:00Z", 30, 30, 99), (T("2015-12-20T12:00Z"), "2015-12-21T00:00Z", 44, 20, 100)]
    m = pd.DataFrame(rows, columns=["runtime", "ftime", "tmp", "wsp", "p06"]).assign(station="KBUF")
    m["ftime"] = pd.to_datetime(m["ftime"], utc=True)
    f = rt.flags(rt.forecast(g, m, "day")).iloc[0]
    assert f["rain"] == 55 and f["wet"] == True and round(f["wind_mph"], 1) == 11.5 and f["windy"] == True  # noqa: E712
    none = rt.flags(rt.forecast(g, m.iloc[:0], "day")).iloc[0]
    assert pd.isna(none["wet"]) and pd.isna(none["windy"])


def test_the_archives_999_is_missing_not_certain_rain():
    m = pd.DataFrame({"runtime": [T("2015-12-19T12:00Z")], "ftime": [T("2015-12-21T00:00Z")], "tmp": [40], "wsp": [999], "p06": [999], "station": ["KBUF"]})
    f = rt.flags(rt.forecast(one("2015-12-20T20:00Z"), m, "day")).iloc[0]
    assert pd.isna(f["wet"]) and pd.isna(f["windy"])


def test_under_pays_the_price_and_pushes():
    s = pd.Series
    assert np.allclose(rt.under(s([40, 41, 50, 40]), s([41, 41, 41, 41]), s([-120, -110, 100, np.nan])), [100 / 120, 0, -1, 100 / 110])


def made(shift: float, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = 5000
    wet = rng.random(n) < 0.1
    points = np.round(44 + rng.normal(0, 13, n) - shift * wet)
    d = pd.DataFrame({"season": rng.integers(2000, 2027, n), "home_score": points, "away_score": 0.0, "total_line": 44.5, "under_odds": -110.0})
    return rt.settled(d).assign(wet=pd.Series(wet, dtype=object))


def test_a_planted_gap_passes_and_none_does_not():
    assert rt.verdict(made(5.0), "wet")["passes"]
    assert not any(rt.verdict(made(0.0, s), "wet")["passes"] for s in range(5))


def test_every_open_air_stadium_in_the_country_has_an_airport():
    assert all(s.startswith("K") and len(s) == 4 for s in mos.STATIONS.values())


def test_best_under_is_the_highest_total_then_the_best_price():
    q = pd.DataFrame({"game_id": "a", "when": "x", "book": ["draftkings", "fanduel", "betmgm", "pinnacle"], "point": [40.5, 41.5, 41.5, 43.0], "price": [2.1, 1.87, 1.95, 1.9]})
    assert rp.best_under(q)["book"].tolist() == ["betmgm"]


def test_slim_reads_midnight_and_missing_columns():
    from marketscope_research.mos_forecasts import COLUMNS, slim

    body = b"station,model,runtime,ftime,tmp,wsp,p06\nKMIA,AVN,2003-12-07 12:00:00,2003-12-08,70,9,40\nKMIA,AVN,2003-12-08,2003-12-08 06:00:00,70,9,40\n"
    d = slim(body)
    assert list(d.columns) == COLUMNS and len(d) == 1  # the 00:00 run is dropped, the midnight forecast is kept
    assert d["ftime"].iloc[0] == pd.Timestamp("2003-12-08T00:00Z")
