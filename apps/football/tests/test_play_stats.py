"""MS-161: rates from play-by-play, lineups and charting. Synthetic plays."""

import json

import numpy as np
import pandas as pd
import pytest

from marketscope_football import play_stats as ps

BASE = {"game_id": "2025_01_A_B", "week": 1, "season_type": "REG", "play_type": "pass", "posteam": "A",
        "qb_dropback": 1, "qb_spike": 0, "two_point_attempt": 0, "epa": 0.0, "qb_epa": 0.0, "success": 0,
        "yards_gained": 0, "sack": 0, "pass_attempt": 1, "passer_id": "QB", "rusher_player_id": None,
        "receiver_player_id": None, "complete_pass": 0}
RUN = {"play_type": "run", "qb_dropback": 0, "pass_attempt": 0, "passer_id": None, "rusher_player_id": "RB"}


def pbp(*plays):
    return ps.usable(pd.DataFrame([{**BASE, "play_id": i + 1, **p} for i, p in enumerate(plays)]))


def test_spikes_tries_penalties_and_playoffs_are_left_out():
    d = pbp({}, {"qb_spike": 1}, {"two_point_attempt": 1}, {"play_type": "no_play"}, {"season_type": "POST"}, {"epa": None})
    assert d["play_id"].tolist() == [1.0]


def test_a_scramble_counts_for_the_passer_and_not_as_a_carry():
    d = pbp({"yards_gained": 25, "qb_epa": 1.0, "success": 1, "receiver_player_id": "WR"},
            {**RUN, "qb_dropback": 1, "passer_id": "QB", "rusher_player_id": "QB", "qb_epa": 2.0, "success": 1},
            {"sack": 1, "qb_epa": -3.0}, {**RUN, "yards_gained": 10, "epa": 0.5, "success": 1}, {**RUN, "epa": -0.5})
    q = ps.passing(d, pd.DataFrame()).loc["QB"]
    assert q["epaPerDropback"] == pytest.approx(0.0)
    assert q["successRate"] == pytest.approx(200 / 3)
    assert q["explosiveRate"] == q["sackRate"] == pytest.approx(100 / 3)
    r = ps.rushing(d)
    assert r.index.tolist() == ["RB"]
    assert r.loc["RB"].to_dict() == {"epaPerCarry": 0.0, "successRate": 50.0, "explosiveRate": 50.0}


def test_charting_rates_skip_throwaways_and_uncharted_plays():
    d = pbp({"receiver_player_id": "WR"}, {"receiver_player_id": "WR"}, {}, {"receiver_player_id": "WR"}, {"sack": 1})
    f = pd.DataFrame({"nflverse_game_id": BASE["game_id"], "nflverse_play_id": [1, 2, 3, 5],
                      "is_interception_worthy": [True, False, False, False], "is_throw_away": [False, False, True, False],
                      "is_catchable_ball": [True, False, False, False], "is_drop": [True, False, False, False]})
    ch = ps.charted(d, f)
    q = ps.passing(d, ch).loc["QB"]
    assert q["catchable"] == 50.0
    assert q["turnoverWorthy"] == pytest.approx(100 / 3)
    assert ps.charted(d, None).empty


def snaps(*rows):
    return pd.DataFrame(rows, columns=["game_id", "team", "player", "group", "offense_snaps"])


def test_routes_come_from_lineups_and_shares_from_games_played():
    d = pbp({"receiver_player_id": "TE", "epa": 1.0}, {"receiver_player_id": "WR"}, {}, {**RUN},
            {"game_id": "2025_02_A_C", "receiver_player_id": "WR"})
    lineups = pd.DataFrame({"game_id": d["game_id"], "play_id": d["play_id"],
                            "offense_players": ["QB;WR;TE", "QB;WR;TE", "QB;WR", "QB;WR;TE", None]})
    on = ps.on_field(d, lineups)
    assert (on["WR"], on["TE"]) == (3, 2)  # the run and the play without a lineup don't count
    bx = ps.box(d, snaps(("2025_01_A_B", "A", "TE", "TE", 3.0), ("2025_01_A_B", "A", "WR", "WR", 4.0),
                         ("2025_02_A_C", "A", "WR", "WR", 1.0), ("2025_02_A_C", "A", "TE", "TE", 0.0)))
    assert bx.loc["TE", ["targets", "team_targets", "team_db", "side_plays"]].tolist() == [1, 2, 3, 4]
    assert bx.loc["WR", "team_db"] == 4
    r = ps.receiving(d, pd.DataFrame(), bx, on, pd.Series({"TE": 26.0, "WR": 10.0}))
    routes = 2 * ps.ROUTE_FACTOR["TE"]
    assert r.loc["TE", "yardsPerRoute"] == pytest.approx(26 / routes)
    assert r.loc["TE", "routeShare"] == pytest.approx(100 * routes / 3)
    assert r.loc["TE", "targetShare"] == 50.0
    assert r.loc["TE", "epaPerTarget"] == 1.0


def test_no_lineups_and_no_estimate_leaves_routes_missing():
    d = pbp({"receiver_player_id": "WR"})
    bx = ps.box(d, snaps(("2025_01_A_B", "A", "WR", "WR", 1.0)))
    frozen = json.loads(ps.ROUTE_FILE.read_text())
    none = ps.estimate(bx, frozen["season"] + 1, frozen)
    assert none.empty
    r = ps.receiving(d, pd.DataFrame(), bx, none, pd.Series({"WR": 9.0}))
    assert np.isnan(r.loc["WR", "yardsPerRoute"]) and r.loc["WR", "targetShare"] == 100.0


def test_the_in_season_estimate_is_near_the_pass_snaps_of_a_full_time_receiver():
    frozen = json.loads(ps.ROUTE_FILE.read_text())
    bx = pd.DataFrame({"group": ["WR", "OL"], "snaps": [900.0, 1000.0], "pass_snaps": [560.0, 620.0],
                       "targets": [120.0, 0.0], "carries": [2.0, 0.0], "side_plays": [1000.0, 1000.0]},
                      index=["nobody", "tackle"])
    est = ps.estimate(bx, frozen["season"], frozen)
    assert est.index.tolist() == ["nobody"]
    assert 500 < est["nobody"] < 640
    assert "CC-BY-SA" in frozen["license"]


def test_every_rate_is_produced():
    d = pbp({"receiver_player_id": "WR"}, {**RUN})
    f = pd.DataFrame({"nflverse_game_id": [BASE["game_id"]], "nflverse_play_id": [1], "is_interception_worthy": [False],
                      "is_throw_away": [False], "is_catchable_ball": [True], "is_drop": [False]})
    ch = ps.charted(d, f)
    bx = ps.box(d, snaps(("2025_01_A_B", "A", "WR", "WR", 2.0)))
    made = {"passing": ps.passing(d, ch), "rushing": ps.rushing(d),
            "receiving": ps.receiving(d, ch, bx, pd.Series({"WR": 1}), pd.Series({"WR": 5.0}))}
    assert {r: set(t.columns) for r, t in made.items()} == {r: set(k) for r, k in ps.RATES.items()}
