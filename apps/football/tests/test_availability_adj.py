"""Non-QB availability: recent snap shares, P(miss) from the report and reserve status,
point-in-time (never the game's own snaps), season boundary."""

import pandas as pd
import pytest

from marketscope_football.ratings.availability_adj import AvailabilityAdjuster, absences

T0 = pd.Timestamp("2020-09-13", tz="UTC")


def games(n, season=2020):
    return pd.DataFrame({"game_id": [f"{season}_{i}" for i in range(n)], "season": season, "week": range(1, n + 1),
                         "kickoff_utc": [T0 + pd.Timedelta(days=7 * i + 365 * (season - 2020)) for i in range(n)],
                         "home": "KC", "away": "NE"})


def snaps(rows):
    return pd.DataFrame(rows, columns=["game_id", "team", "player", "group", "share"])


def report(rows):
    return pd.DataFrame(rows, columns=["season", "week", "team", "gsis_id", "report_status"])


def reserve(rows):
    return pd.DataFrame(rows, columns=["season", "week", "team", "gsis_id"])


def kc(table, week):
    return table[(table["team"] == "KC")].iloc[week - 1]


def test_recent_share_times_probability_of_missing():
    g = games(5)
    s = snaps([(f"2020_{i}", "KC", "T1", "ol", 1.0) for i in range(4)] + [("2020_0", "KC", "W1", "skill", 0.9)])
    rep = report([(2020, 4, "KC", "T1", "Questionable"), (2020, 2, "KC", "W1", "Out")])
    t = absences(g, s, rep, reserve([]))
    assert kc(t, 1)["avail_ol"] == 0 and not kc(t, 1)["has_history"]  # no earlier games
    assert kc(t, 2)["avail_skill"] == pytest.approx(0.9)  # W1 out, played 90% of the one earlier game
    assert kc(t, 4)["avail_ol"] == pytest.approx(0.323)  # questionable full-timer
    assert kc(t, 5)["avail_skill"] == 0  # W1 absent from the last 3 games: no longer counted


def test_reserve_status_counts_and_window_is_three_games():
    g = games(6)
    s = snaps([(f"2020_{i}", "KC", "C1", "db", 0.6) for i in range(2)])
    t = absences(g, s, report([]), reserve([(2020, 3, "KC", "C1"), (2020, 6, "KC", "C1")]))
    assert kc(t, 3)["avail_db"] == pytest.approx(0.6)  # placed on IR after two 60% games
    assert kc(t, 6)["avail_db"] == 0  # last 3 games without him


def test_never_uses_the_games_own_snaps_or_last_season():
    g = pd.concat([games(2, 2019), games(2, 2020)], ignore_index=True)
    s = snaps([("2019_1", "KC", "D1", "front7", 1.0), ("2020_0", "KC", "D1", "front7", 0.0)])
    rep = report([(2020, 1, "KC", "D1", "Out"), (2019, 2, "KC", "D1", "Out")])
    t = absences(g, s, rep, reserve([]))
    assert t[(t["game_id"] == "2019_1") & (t["team"] == "KC")]["avail_front7"].iloc[0] == 0  # own game's snaps unseen
    assert t[(t["game_id"] == "2020_0") & (t["team"] == "KC")]["avail_front7"].iloc[0] == 0  # new season: no history


def test_adjuster_is_home_minus_away():
    t = pd.DataFrame([{"game_id": "g", "team": "KC", "avail_ol": 1.0, "avail_skill": 0.0, "avail_rb": 0.0,
                       "avail_front7": 0.0, "avail_db": 0.5},
                      {"game_id": "g", "team": "NE", "avail_ol": 0.25, "avail_skill": 0.0, "avail_rb": 0.0,
                       "avail_front7": 0.0, "avail_db": 0.0}])
    f = AvailabilityAdjuster(t).features(pd.Series({"game_id": "g", "home": "KC", "away": "NE"}))
    assert f["avail_ol"] == pytest.approx(0.75) and f["avail_db"] == pytest.approx(0.5)


def rosters(rows):
    return pd.DataFrame(rows, columns=["season", "week", "team", "gsis_id", "status"])


def test_departed_starters_count_as_absent_only_with_rosters():
    """ratings-v1.1: a recent starter who was released, traded or is off the team's roster misses; INA
    (the game-day inactive list) is never read as an absence, and players without a gsis_id are unknown."""
    g = games(3)
    s = snaps([(f"2020_{i}", "KC", p, "ol", 1.0) for i in range(2) for p in ("CUT1", "GONE", "INA1", "pfr:X", "STAY")])
    ros = rosters([(2020, 3, "KC", "CUT1", "CUT"), (2020, 3, "KC", "INA1", "INA"), (2020, 3, "KC", "STAY", "ACT")])
    v1 = absences(g, s, report([]), reserve([]))
    v11 = absences(g, s, report([]), reserve([]), rosters=ros)
    assert kc(v1, 3)["avail_ol"] == 0
    assert kc(v11, 3)["avail_ol"] == pytest.approx(2.0)  # CUT1 and GONE (absent from the roster)


def test_a_game_ahead_uses_the_latest_roster():
    g = games(3)
    s = snaps([(f"2020_{i}", "KC", "R1", "db", 1.0) for i in range(2)])
    ros = rosters([(2020, 1, "KC", "R1", "ACT"), (2020, 2, "KC", "R1", "RES")])  # no week-3 roster yet
    assert kc(absences(g, s, report([]), reserve([]), rosters=ros), 3)["avail_db"] == pytest.approx(1.0)
    assert kc(absences(g, s, report([]), reserve([])), 3)["avail_db"] == 0  # v1: exact week only


def test_detail_rows_are_the_terms_of_each_sum():
    """MS-061: the per-player detail adds up to the features exactly, and says why each player counted."""
    g = games(4)
    s = snaps([(f"2020_{i}", "KC", p, grp, sh) for i in range(3)
               for p, grp, sh in (("T1", "ol", 1.0), ("W1", "skill", 0.8), ("C1", "db", 0.5), ("CUT1", "ol", 0.9))])
    rep = report([(2020, 4, "KC", "T1", "Questionable"), (2020, 4, "KC", "W1", "Out")])
    ros = rosters([(2020, 4, "KC", "CUT1", "CUT"), (2020, 4, "KC", "T1", "ACT"), (2020, 4, "KC", "W1", "ACT"),
                   (2020, 4, "KC", "C1", "RES")])
    det: list[dict] = []
    t = absences(g, s, rep, reserve([]), rosters=ros, detail=det)
    week4 = [d for d in det if d["game_id"] == "2020_3" and d["team"] == "KC"]
    for f in ("ol", "skill", "db"):
        assert kc(t, 4)[f"avail_{f}"] == pytest.approx(sum(d["p_miss"] * d["share"] for d in week4 if d["group"] == f))
    assert {d["player"]: d["source"] for d in week4} == {"T1": "report", "W1": "report", "C1": "reserve",
                                                         "CUT1": "departed"}
    assert absences(g, s, rep, reserve([]), rosters=ros).equals(t)  # collecting detail changes nothing
