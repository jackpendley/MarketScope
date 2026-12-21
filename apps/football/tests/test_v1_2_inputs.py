"""ratings-v1.2's inputs (design_v1_2.py, design_v1_2_timing.py) on synthetic data: inactive lists, charts up
to the estimate, ESPN and Sleeper news, and receiver roles by target share."""

import pandas as pd
import pytest

from marketscope_football.ratings import study_matrix as sm
from marketscope_football.ratings.qb import DEPTH_LEAD, depth_at
from marketscope_football.ratings.rosters import RosterStatus
from marketscope_football.ratings.v1_2_inputs import apply_news

T0 = pd.Timestamp("2026-12-13 18:00", tz="UTC")


def rosters():
    return pd.DataFrame([(2026, 14, "MIA", "QB1", "ACT"), (2026, 14, "MIA", "WR1", "INA"),
                         (2026, 15, "MIA", "QB1", "ACT"), (2026, 15, "MIA", "WR1", "ACT")],
                        columns=["season", "week", "team", "gsis_id", "status"])


def test_inactive_lists_count_only_with_the_flag_and_only_in_their_own_week():
    off, on = RosterStatus(rosters()), RosterStatus(rosters(), use_inactives=True)
    assert not off.unavailable(2026, 14, "MIA", "WR1")  # v1 and v1.1 never use INA
    assert on.unavailable(2026, 14, "MIA", "WR1") and on.inactive(2026, 14, "MIA", "WR1")
    assert not on.unavailable(2026, 15, "MIA", "WR1")
    assert not on.inactive(2026, 16, "MIA", "WR1")  # week 16 falls back to week 15's roster, never to INA


def test_charts_up_to_the_estimate_for_upcoming_games_and_a_lead_in_replays():
    depth = pd.DataFrame({"season": 2026, "week": -1, "team": "MIA", "rank": 1,
                          "dt": [T0 - pd.Timedelta(hours=30), T0 - pd.Timedelta(hours=2)],
                          "gsis_id": ["MCCORD", "WILLIS"]})
    tg = pd.DataFrame({"season": [2026], "week": [15], "team": ["MIA"], "kickoff_utc": [T0]})
    assert depth_at(depth, tg)["dc1"].iloc[0] == "MCCORD"  # v1.1: at least 24 h before kickoff
    assert depth_at(depth, tg, pd.Timedelta(minutes=75))["dc1"].iloc[0] == "WILLIS"  # v1.2 replay
    live = depth_at(depth, tg, DEPTH_LEAD, now=T0 - pd.Timedelta(minutes=90))
    assert live["dc1"].iloc[0] == "WILLIS"  # a live estimate sees every chart published so far


def games():
    return pd.DataFrame({"game_id": ["g14", "g15"], "season": 2026, "week": [14, 15],
                         "kickoff_utc": [T0 - pd.Timedelta(days=7), T0], "home": "MIA", "away": "GB",
                         "margin": [3.0, None]})


def news(**over):
    row = {"source": "espn", "gsis_id": "P", "team": "MIA", "position": "WR", "status": "Out", "fantasy_status": None,
           "depth_order": None, "source_updated_at": T0 - pd.Timedelta(days=1), "first_seen_at": T0 - pd.Timedelta(days=1)}
    row.update(over)
    return row


INJ = pd.DataFrame([(2026, 15, "MIA", "Q", "WR", "Questionable", None), (2026, 15, "MIA", "D", "WR", None, "Limited")],
                   columns=["season", "week", "team", "gsis_id", "position", "report_status", "practice_status"])
DEPTH = pd.DataFrame({"season": [2026], "week": [-1], "dt": [T0 - pd.Timedelta(days=2)], "team": ["MIA"], "rank": [1],
                      "gsis_id": ["MCCORD"]})


def status(inj, pid):
    return inj.set_index("gsis_id").loc[pid, "report_status"]


def test_espn_adds_absences_but_never_overrides_an_official_ruling_toward_playing():
    now = T0 - pd.Timedelta(minutes=80)
    feed = pd.DataFrame([
        news(gsis_id="P"),  # Out, after the last game: becomes Out
        news(gsis_id="Q"),  # official Questionable, ESPN Out: Out wins
        news(gsis_id="D", status="Questionable"),  # no official game status: Questionable
        news(gsis_id="OLD", source_updated_at=T0 - pd.Timedelta(days=9)),  # before the last game: ignored
        news(gsis_id="IR", status="Injured Reserve", source_updated_at=T0 - pd.Timedelta(days=30)),  # multi-week
        news(gsis_id="INA", status="Active", fantasy_status="INACTIVE", source_updated_at=T0 - pd.Timedelta(minutes=88)),
        news(gsis_id="ACT", status="Active"),  # no change
    ])
    inj, _ = apply_news(INJ, DEPTH, feed, games(), now)
    assert status(inj, "P") == "Out" and status(inj, "Q") == "Out" and status(inj, "D") == "Questionable"
    assert status(inj, "IR") == "Out" and status(inj, "INA") == "Out"
    assert "OLD" not in set(inj["gsis_id"]) and "ACT" not in set(inj["gsis_id"])
    # Official Questionable, ESPN Questionable: unchanged; ESPN never turns Out into playing.
    inj2, _ = apply_news(INJ.assign(report_status=["Out", None]), DEPTH,
                         pd.DataFrame([news(gsis_id="Q", status="Questionable")]), games(), now)
    assert status(inj2, "Q") == "Out"


def test_sleepers_qb1_joins_the_charts_only_when_seen_after_the_latest_chart():
    now = T0 - pd.Timedelta(minutes=80)
    sl = lambda pid, order, seen: news(source="sleeper", gsis_id=pid, position="QB", status="Active",  # noqa: E731
                                       depth_order=order, first_seen_at=seen, source_updated_at=None)
    newer = pd.DataFrame([sl("WILLIS", 1, T0 - pd.Timedelta(days=1)), sl("MCCORD", 2, T0 - pd.Timedelta(days=1))])
    _, dep = apply_news(INJ, DEPTH, newer, games(), now)
    tg = pd.DataFrame({"season": [2026], "week": [15], "team": ["MIA"], "kickoff_utc": [T0]})
    assert depth_at(dep, tg, pd.Timedelta(minutes=75), now=now)["dc1"].iloc[0] == "WILLIS"
    older = pd.DataFrame([sl("WILLIS", 1, T0 - pd.Timedelta(days=3))])
    _, dep2 = apply_news(INJ, DEPTH, older, games(), now)
    assert len(dep2) == len(DEPTH)


def test_receiver_roles_by_target_share_count_a_game_without_targets_as_zero(monkeypatch):
    g = pd.DataFrame({"game_id": ["a", "b", "c"], "season": 2026, "week": [1, 2, 3], "home": "KC", "away": "NE",
                      "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(3)], "margin": [3.0, 3.0, None]})
    snaps = pd.DataFrame([("a", "KC", "W", "skill", 0.9), ("b", "KC", "W", "skill", 0.9)],
                         columns=["game_id", "team", "player", "group", "share"])
    targets = pd.DataFrame([("a", "W", "skill", 0.3)], columns=["game_id", "player", "group", "share"])  # none in b
    monkeypatch.setattr(sm, "load_snaps", lambda *a, **k: snaps)
    monkeypatch.setattr(sm, "load_injury_status", lambda *a, **k: pd.DataFrame(
        columns=["season", "week", "team", "gsis_id", "report_status"]))
    monkeypatch.setattr(sm, "load_reserve", lambda *a, **k: pd.DataFrame(columns=["season", "week", "team", "gsis_id"]))
    monkeypatch.setattr(sm, "load_roster_status", lambda *a, **k: pd.DataFrame(
        columns=["season", "week", "team", "gsis_id", "status"]))
    pg = sm.player_games(g, 2026, role_shares=targets).set_index("week")
    assert pg.loc[3, "b"] == pytest.approx(0.15) and pg.loc[3, "run"] == 0  # played both: (0.3 + 0) / 2
