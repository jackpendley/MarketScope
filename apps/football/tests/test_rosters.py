"""Roster status lookups (ratings-v1.1): a game's own week, else the latest earlier roster that season."""

import pandas as pd

from marketscope_football.ratings.rosters import RosterStatus

R = RosterStatus(pd.DataFrame([
    (2026, 13, "ATL", "PENIX", "ACT"), (2026, 13, "ATL", "DALTON", "ACT"),
    (2026, 14, "ATL", "PENIX", "RES"), (2026, 14, "ATL", "DALTON", "ACT"),
    (2026, 14, "ATL", "JONES", "INA"), (2026, 14, "ATL", "TUA", "CUT"),
], columns=["season", "week", "team", "gsis_id", "status"]))


def test_reserve_and_departures_are_unavailable():
    assert not R.unavailable(2026, 13, "ATL", "PENIX")
    assert R.unavailable(2026, 14, "ATL", "PENIX")  # injured reserve
    assert R.unavailable(2026, 14, "ATL", "TUA") and R.departed(2026, 14, "ATL", "TUA")  # released
    assert R.lookup(2026, 14, "ATL", "COUSINS") == "ABSENT" and R.departed(2026, 14, "ATL", "COUSINS")


def test_inactive_list_is_not_an_absence():
    assert R.lookup(2026, 14, "ATL", "JONES") == "INA" and not R.unavailable(2026, 14, "ATL", "JONES")


def test_later_weeks_use_the_latest_roster_and_unknowns_are_available():
    assert R.roster_week(2026, 16, "ATL") == 14 and R.unavailable(2026, 16, "ATL", "PENIX")
    assert R.roster_week(2026, 12, "ATL") is None and R.lookup(2026, 12, "ATL", "PENIX") is None
    assert R.lookup(2026, 14, "NO", "SHOUGH") is None  # no roster for the team
    assert R.lookup(2026, 14, "ATL", "pfr:abc") is None and R.lookup(2026, 14, "ATL", None) is None
