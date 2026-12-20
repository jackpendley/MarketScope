"""MS-063 and MS-064 study inputs on synthetic data: point in time, the established starter, pairing
counts, the learned share of an absence and the memory-matched features."""

import math

import pandas as pd
import pytest

from marketscope_football.ratings import study_matrix as sm
from marketscope_football.ratings.ms063 import established, holm, pair_starts
from marketscope_football.ratings.ms064 import learned, memory_features
from marketscope_football.ratings.rosters import RosterStatus

T0 = pd.Timestamp("2026-09-13 17:00", tz="UTC")


def games(n=5):
    g = pd.DataFrame({"game_id": [f"2026_0{w}_NE_KC" for w in range(1, n + 1)], "season": 2026, "game_type": "REG",
                      "week": range(1, n + 1), "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(n)],
                      "home": "KC", "away": "NE", "neutral": False})
    g["margin"] = [3.0] * (n - 1) + [None]
    return g


def test_player_games_is_point_in_time_and_counts_misses(monkeypatch):
    g = games()
    snaps = pd.DataFrame([(gid, "KC", "T1", "ol", sh) for gid, sh in zip(g["game_id"][:4], (1.0, 0.8, 0.0, 0.0))]
                         + [(gid, "KC", "W1", "skill", 0.6) for gid in g["game_id"][:4]],
                         columns=["game_id", "team", "player", "group", "share"])
    rosters = pd.DataFrame([(2026, w, "KC", p, "RES" if (p == "T1" and w >= 3) else "ACT")
                            for w in range(1, 6) for p in ("T1", "W1")],
                           columns=["season", "week", "team", "gsis_id", "status"])
    monkeypatch.setattr(sm, "load_snaps", lambda *a, **k: snaps)
    monkeypatch.setattr(sm, "load_injury_status", lambda *a, **k: pd.DataFrame(
        columns=["season", "week", "team", "gsis_id", "report_status"]))
    monkeypatch.setattr(sm, "load_reserve", lambda *a, **k: pd.DataFrame(columns=["season", "week", "team", "gsis_id"]))
    monkeypatch.setattr(sm, "load_roster_status", lambda *a, **k: rosters)
    pg = sm.player_games(g, 2026)
    t1 = pg[pg["player"] == "T1"].set_index("week")
    # Week 1: nobody has played yet, so no rows. Week 3: his role is his games played, not diluted.
    assert 1 not in t1.index
    assert t1.loc[3, "b"] == pytest.approx(0.9) and t1.loc[3, "p"] == 1.0 and t1.loc[3, "source"] == "reserve"
    assert t1.loc[3, "run"] == 0 and t1.loc[3, "missed_idx"] == ()
    # Week 5 (unplayed): he missed games 3 and 4 (indices 2, 3); the role still comes from games played.
    assert t1.loc[5, "run"] == 2 and t1.loc[5, "missed_idx"] == (2, 3) and t1.loc[5, "idx"] == 4
    assert t1.loc[5, "b"] == pytest.approx(0.9)
    assert pg[pg["player"] == "W1"]["p"].eq(0.0).all()


def test_learned_share_follows_the_half_life():
    r = 2 ** (-1 / 2)
    assert learned((3,), 4, 2.0) == pytest.approx(1 - r)  # missed the most recent game
    assert learned((0, 1, 2, 3), 4, 2.0) == pytest.approx(1 - r ** 4)  # missed the last four: 75%
    assert learned((0, 1, 2, 3), 4, math.inf) == 0.0
    assert learned((), 4, 2.0) == 0.0


def test_memory_features_credit_returns_and_floor_without_credit():
    pg = pd.DataFrame({"game_id": ["g", "g", "g"], "team": "KC", "group": ["ol", "skill", "rb"],
                       "b": [1.0, 0.8, 1.0], "p": [1.0, 0.0, 1.0], "idx": 4,
                       "missed_idx": [(0, 1, 2, 3), (2, 3), (3,)]})
    f = memory_features(pg, 2.0).loc[("g", "KC")]
    r = 2 ** (-1 / 2)
    assert f["avail_mem_ol"] == pytest.approx(1.0 * (1 - (1 - r ** 4)))  # out, 75% already learned
    assert f["avail_mem_skill"] == pytest.approx(0.8 * (0 - (1 - r ** 2)))  # back: a credit
    assert "avail_mem_rb" not in f.index  # RB stays out of the layer
    assert memory_features(pg, 2.0, credit=False).loc[("g", "KC"), "avail_mem_skill"] == 0.0


def starters_frame(qbs, team="KC", season=2026, game_type="REG"):
    return pd.DataFrame({"game_id": [f"{season}_{i:02d}" for i in range(len(qbs))], "season": season,
                         "week": range(1, len(qbs) + 1), "team": team, "game_type": game_type,
                         "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(len(qbs))],
                         "actual_qb": qbs, "exp_qb": qbs})


def test_established_starter_majority_ties_and_early_season():
    st = pd.concat([starters_frame(["A", "A", "A"], season=2025),
                    starters_frame(["B", "A", "B", "A", None], season=2026)], ignore_index=True)
    st["kickoff_utc"] = st["kickoff_utc"] + pd.to_timedelta((st["season"] - 2025) * 365, unit="D")
    roster = RosterStatus(pd.DataFrame(columns=["season", "week", "team", "gsis_id", "status"]))
    e = established(st, roster)
    assert e[("2026_00", "KC")] == "A"  # week 1: last season's main starter
    assert e[("2026_02", "KC")] == "A"  # two games this season: still last season's
    assert e[("2026_03", "KC")] == "B"  # B, A, B: B
    assert e[("2026_04", "KC")] == "A"  # B, A, B, A: tie, the more recent


def test_established_starter_ignores_a_departed_previous_starter():
    st = pd.concat([starters_frame(["A", "A"], season=2025), starters_frame(["C", None], season=2026)],
                   ignore_index=True)
    st["kickoff_utc"] = st["kickoff_utc"] + pd.to_timedelta((st["season"] - 2025) * 365, unit="D")
    roster = RosterStatus(pd.DataFrame([(2026, 1, "KC", "C", "ACT"), (2026, 2, "KC", "C", "ACT")],
                                       columns=["season", "week", "team", "gsis_id", "status"]))
    e = established(st, roster)
    assert pd.isna(e[("2026_00", "KC")])  # A left; nobody has started this season yet
    assert e[("2026_01", "KC")] == "C"


def test_pair_starts_count_earlier_regular_season_starts_with_this_coach():
    st = starters_frame(["A", "A", "A", "A"])
    st.loc[1, "game_type"] = "WC"
    coach = {(g, "KC"): ("X" if i < 3 else "Y") for i, g in enumerate(st["game_id"])}
    s = pair_starts(st, coach)
    assert [s[(g, "KC")] for g in st["game_id"]] == [0, 1, 1, 0]  # a playoff start doesn't count; Y is new


def test_holm_is_monotone_and_capped():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": pytest.approx(0.03), "c": pytest.approx(0.06), "b": pytest.approx(0.06)}
