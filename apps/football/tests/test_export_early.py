"""MS-119 early estimates use only what had happened by then (Addendum AM)."""

import pandas as pd
import pytest

from marketscope_football.ratings import export_early as ee

T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


@pytest.mark.parametrize("kickoff", ["2023-10-13 00:15", "2023-10-15 17:00", "2023-10-17 00:15"])
def test_one_week_runs_from_tuesday_to_monday_night(kickoff):
    assert ee.moments(T(kickoff)) == {"monday": T("2023-10-09 12:00"), "tuesday": T("2023-10-10 15:00")}


def test_the_starter_is_the_last_one_seen_by_then():
    h = [(T("2023-10-01 17:00"), 2023, True, "a"), (T("2023-10-09 00:20"), 2023, True, "b"), (T("2023-10-10 00:15"), 2023, True, "c")]
    assert ee.assumed_starter(h, T("2023-10-09 12:00"), 2023, False) == "b"  # Monday night hasn't been played
    assert ee.assumed_starter(h, T("2023-10-10 15:00"), 2023, False) == "c"
    assert ee.assumed_starter(h, T("2024-09-02 12:00"), 2024, False) is None  # nothing yet in a new season


def test_a_rested_starter_is_back_for_the_playoffs():
    h = [(T(f"2023-12-{d} 18:00"), 2023, True, q) for d, q in ((10, "a"), (17, "a"), (24, "a"), (31, "b"))]
    assert ee.assumed_starter(h, T("2024-01-08 12:00"), 2023, True) == "a"
    assert ee.assumed_starter([*h, (T("2024-01-13 18:00"), 2023, False, "b")], T("2024-01-15 12:00"), 2023, True) == "b"


def test_weights_come_from_earlier_seasons_only():
    x = pd.DataFrame({"season": [2018, 2019, 2020, 2021] * 40, "when": "monday"})
    for i, c in enumerate(["pass", "rush", "succ", "ppd", "st", "home", "raw_total", "qb", "qb_sum"]):
        x[c] = [((k * (i + 3)) % 11) / 5 for k in range(len(x))]
    x["actual_margin"], x["actual_total"] = 3 * x["pass"], 40 + x["raw_total"]
    a = ee.weigh(x)
    changed = x.assign(actual_margin=x["actual_margin"].where(x["season"] < 2021, 99.0))
    assert a["margin"].tolist() == pytest.approx(ee.weigh(changed)["margin"].tolist())
    assert set(a["season"]) == {2020, 2021}
