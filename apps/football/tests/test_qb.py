"""QB layer: expected-starter rule, point-in-time inputs, rating and baseline arithmetic."""

import pandas as pd
import pytest

from marketscope_football.ratings.qb import QBAdjuster, QBParams, QBTracker, expected_starters, starters_from_dropbacks, \
    team_games

P = QBParams(half_life_days=365.0, prior_dropbacks=250.0, baseline_half_life_days=56.0, replacement=-0.1)
T0 = pd.Timestamp("2020-09-13", tz="UTC")


def games(qbs, season=2020, team="KC"):
    return pd.DataFrame({"game_id": [f"g{i}" for i in range(len(qbs))], "season": season, "week": range(1, len(qbs) + 1),
                         "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(len(qbs))], "team": team,
                         "actual_qb": qbs})


def depth(rows):
    return pd.DataFrame([{"season": 2020, "week": w, "dt": pd.NaT, "team": "KC", "rank": r, "gsis_id": q}
                         for w, r, q in rows])


def injuries(rows):
    return pd.DataFrame([{"season": 2020, "week": w, "team": "KC", "gsis_id": q, "position": "QB", "report_status": s}
                         for w, q, s in rows], columns=["season", "week", "team", "gsis_id", "position", "report_status"])


def test_expected_starter_rule():
    tg = games(["A", "A", "B", "A", "A"])
    dep = depth([(1, 1, "A"), (1, 2, "B"), (2, 1, "A"), (2, 2, "B"), (3, 1, "A"), (3, 2, "B"), (4, 1, "A"),
                 (4, 2, "B"), (5, 1, "A"), (5, 2, "C")])
    inj = injuries([(3, "A", "Out"), (5, "A", "Questionable")])
    es = expected_starters(tg, dep, inj).set_index("week")
    assert es.loc[1, "exp_qb"] == "A" and es.loc[1, "first_game"]  # first game: depth-chart QB1
    assert es.loc[2, "exp_qb"] == "A" and es.loc[2, "p_exp"] == 1.0  # previous starter
    assert es.loc[3, "exp_qb"] == "B"  # starter Out, QB1 is the injured starter -> QB2
    assert es.loc[4, "exp_qb"] == "B"  # previous starter (B) - the rule does not guess A's return
    assert (es.loc[5, "exp_qb"], es.loc[5, "alt_qb"], es.loc[5, "p_exp"]) == ("A", "C", pytest.approx(0.637))


def test_expected_starter_never_uses_the_games_own_starter():
    a = expected_starters(games(["A", "A", "A"]), depth([(1, 1, "A")]), injuries([]))
    b = expected_starters(games(["A", "A", "Z"]), depth([(1, 1, "A")]), injuries([]))
    assert list(a["exp_qb"]) == list(b["exp_qb"])
    assert b["actual_qb"].iloc[2] == "Z"


def test_rating_shrinks_toward_replacement_and_decays():
    tr = QBTracker(P)
    assert tr.rating("new", T0) == pytest.approx(-0.1)
    tr.update(T0, "KC", [("A", 400, 400.0, 400 * 0.2)])  # first game: league mean still 0
    assert tr.rating("A", T0) == pytest.approx((250 * -0.1 + 400 * 0.2) / 650)
    later = T0 + pd.Timedelta(days=365)  # one half-life: the evidence counts half
    assert tr.rating("A", later) == pytest.approx((250 * -0.1 + 200 * 0.2) / 450)


def test_baseline_is_dropback_weighted_current_ratings():
    tr = QBTracker(P)
    tr.update(T0, "KC", [("A", 30, 30.0, 6.0), ("B", 10, 10.0, -3.0)])
    w = {"A": 30, "B": 10}
    expected = sum(w[q] * tr.rating(q, T0) for q in w) / 40
    assert tr.baseline("KC", T0) == pytest.approx(expected)
    assert tr.baseline("NE", T0) == pytest.approx(-0.1)


def test_adjuster_oracle_uses_the_actual_starter():
    starters = pd.DataFrame([{"game_id": "g", "team": "KC", "exp_qb": "A", "alt_qb": None, "p_exp": 1.0, "actual_qb": "B"},
                             {"game_id": "g", "team": "NE", "exp_qb": "C", "alt_qb": None, "p_exp": 1.0, "actual_qb": "C"}])
    qbg = pd.DataFrame(columns=["game_id", "team", "passer_id", "dropbacks", "sw", "swx"])
    exp, ora = QBAdjuster(P, starters, qbg, 38.0), QBAdjuster(P, starters, qbg, 38.0, "oracle")
    for a in (exp, ora):
        a.tracker.update(T0, "KC", [("A", 400, 400.0, 80.0), ("B", 400, 400.0, -40.0)])
    assert exp.side("g", "KC", T0) > ora.side("g", "KC", T0)


# ---- ratings-v1.1: rule R6 and play-by-play starters ----------------------------------------

T25 = pd.Timestamp("2025-09-07 17:00", tz="UTC")


def games25(qbs, team="KC"):
    return pd.DataFrame({"game_id": [f"h{i}" for i in range(len(qbs))], "season": 2025, "week": range(1, len(qbs) + 1),
                         "kickoff_utc": [T25 + pd.Timedelta(days=7 * i) for i in range(len(qbs))], "team": team,
                         "actual_qb": qbs})


def charts(rows):
    """Timestamped charts: (days after the first kickoff, rank, QB)."""
    return pd.DataFrame([{"season": 2025, "week": -1, "dt": T25 + pd.Timedelta(days=d), "team": "KC", "rank": r,
                          "gsis_id": q} for d, r, q in rows])


def report25(rows):
    return pd.DataFrame([{"season": 2025, "week": w, "team": "KC", "gsis_id": q, "position": "QB", "report_status": s,
                          "practice_status": p} for w, q, s, p in rows],
                        columns=["season", "week", "team", "gsis_id", "position", "report_status", "practice_status"])


def rosters(rows, season=2020):
    return pd.DataFrame([{"season": season, "week": w, "team": "KC", "gsis_id": q, "status": s} for w, q, s in rows],
                        columns=["season", "week", "team", "gsis_id", "status"])


def test_r6_reads_reserve_lists_and_departures_that_r5_ignores():
    tg = games(["A", "A", None, None])
    dep = depth([(w, r, q) for w in range(1, 5) for r, q in ((1, "A"), (2, "B"))])
    ros = rosters([(2, "A", "ACT"), (2, "B", "ACT"), (3, "A", "RES"), (3, "B", "ACT"), (4, "B", "ACT")])
    r5 = expected_starters(tg, dep, injuries([])).set_index("week")
    r6 = expected_starters(tg, dep, injuries([]), rule="R6", rosters=ros).set_index("week")
    assert r5.loc[3, "exp_qb"] == "A"  # on injured reserve, but not on the injury report
    assert (r6.loc[3, "exp_qb"], r6.loc[3, "p_exp"]) == ("B", 1.0)
    assert r6.loc[4, "exp_qb"] == "B"  # no longer on the roster at all
    assert r6.loc[2, "exp_qb"] == "A"  # nothing changed: the previous starter


def test_r6_skips_an_unavailable_backup_and_unknown_rosters_mean_available():
    tg = games(["A", None])
    dep = depth([(2, 1, "A"), (2, 2, "B"), (1, 1, "A")])
    ros = rosters([(2, "A", "ACT"), (2, "B", "CUT"), (2, "C", "ACT")])
    dep = pd.concat([dep, depth([(2, 3, "C")])])  # depth_at reads ranks 1-2 only: B is the listed backup
    r6 = expected_starters(tg, dep, injuries([(2, "A", "Out")]), rule="R6", rosters=ros).set_index("week")
    assert r6.loc[2, "exp_qb"] == "B"  # no healthy QB1/QB2 besides the injured starter: R5's choice
    none = expected_starters(tg, dep, injuries([]), rule="R6", rosters=rosters([])).set_index("week")
    assert none.loc[2, "exp_qb"] == "A"


def test_r6_follows_a_timestamped_chart_but_not_a_weekly_one():
    # Weekly chart (before 2025): QB1 changed to B, but R6 keeps the previous starter.
    weekly = expected_starters(games(["A", None]), depth([(1, 1, "A"), (2, 1, "B"), (2, 2, "A")]), injuries([]),
                               rule="R6", rosters=rosters([])).set_index("week")
    assert weekly.loc[2, "exp_qb"] == "A"
    # Timestamped chart: a benching three days before week 2 -> B; a chart under 24 h before kickoff is not used.
    ch = charts([(-3, 1, "A"), (-3, 2, "B"), (4, 1, "B"), (4, 2, "A"), (6.5, 1, "C")])
    r6 = expected_starters(games25(["A", None]), ch, report25([]), rule="R6",
                           rosters=rosters([], 2025)).set_index("week")
    assert (r6.loc[2, "exp_qb"], r6.loc[2, "p_exp"]) == ("B", 1.0)
    r5 = expected_starters(games25(["A", None]), ch, report25([])).set_index("week")
    assert r5.loc[2, "exp_qb"] == "A"


def test_r6_chart_override_needs_a_practising_qb1_before_the_final_report():
    ch = charts([(-3, 1, "A"), (4, 1, "B"), (4, 2, "A")])
    mid_week = report25([(2, "B", None, "Did Not Participate In Practice")])
    final = report25([(2, "B", "Questionable", "Did Not Participate In Practice")])
    ros = rosters([], 2025)
    assert expected_starters(games25(["A", None]), ch, mid_week, rule="R6", rosters=ros)["exp_qb"].iloc[1] == "A"
    assert expected_starters(games25(["A", None]), ch, final, rule="R6", rosters=ros)["exp_qb"].iloc[1] == "B"


def test_unknown_rule_is_refused():
    with pytest.raises(ValueError):
        expected_starters(games(["A"]), depth([]), injuries([]), rule="R7")


def test_play_by_play_starters_never_treat_a_projection_as_played():
    sched = pd.DataFrame({"game_id": ["g1", "g2", "g3"], "season": 2026, "week": [1, 2, 3],
                          "kickoff_utc": [T0 + pd.Timedelta(days=7 * i) for i in range(3)], "home": "KC", "away": "NE",
                          "home_qb_id": ["PROJ1", "PROJ2", "PROJ3"], "away_qb_id": ["N1", "N2", "N3"],
                          "home_score": [20.0, 24.0, None]})
    pbp = pd.DataFrame({"game_id": ["g1", "g1"], "team": ["KC", "NE"], "starter_id": ["REAL1", "N1"]})
    kc = team_games(sched, pbp).query("team == 'KC'").set_index("week")["actual_qb"]
    assert kc[1] == "REAL1"  # play-by-play wins over the schedule's projection
    assert kc[2] == "PROJ2"  # final, no play-by-play yet: the schedule field
    assert kc[3] is None or pd.isna(kc[3])  # not played: nobody, whatever the schedule projects
    assert team_games(sched).query("team == 'KC'").set_index("week")["actual_qb"][3] == "PROJ3"  # ratings-v1


def test_first_dropback_by_a_qb_is_the_starter():
    p = pd.DataFrame({"game_id": "g", "play_id": [5, 9, 12, 3], "posteam": ["BAL", "BAL", "BAL", "PIT"],
                      "passer_id": ["HENRY", "QB1", "QB2", "QBP"]})
    st = starters_from_dropbacks(p, {"QB1", "QB2"}).set_index("team")["starter_id"]
    assert st["BAL"] == "QB1"  # the running back's trick-play pass came first
    assert st["PIT"] == "QBP"  # no known QB passed: the first passer
