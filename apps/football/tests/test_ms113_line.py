"""MS-113 section E on synthetic plays: slot assignment with fill-ins, and run responsibility."""

import pytest

from marketscope_football.ratings.ms113_line import assign_slots, responsibility

STARTERS = {"lt": [("LT", 1)], "lg": [("LG", 1)], "c": [("C", 1)], "rg": [("RG", 1)], "rt": [("RT", 1)]}


def test_starters_take_their_slots():
    assert assign_slots(["rt", "c", "lt", "rg", "lg"], STARTERS, {}) == \
        {"lt": "LT", "lg": "LG", "c": "C", "rg": "RG", "rt": "RT"}


def test_fill_in_takes_the_absent_starters_slot():
    chart = {**STARTERS, "b1": [("LT", 2), ("RT", 2)]}
    s = assign_slots(["b1", "lg", "c", "rg", "rt"], chart, {})
    assert s["b1"] == "LT"


def test_unlisted_fill_in_by_roster_position_then_first_empty():
    s = assign_slots(["x", "lt", "lg", "c", "rt"], STARTERS, {"x": "G"})
    assert s["x"] == "RG"
    s = assign_slots(["y", "lt", "lg", "rg", "rt"], STARTERS, {"y": "WR"})
    assert s["y"] == "C"


def test_sixth_lineman_gets_no_slot():
    s = assign_slots(["lt", "lg", "c", "rg", "rt", "six"], STARTERS, {"six": "T"})
    assert "six" not in s and len(s) == 5


def test_responsibility_left_tackle_and_right_end():
    slots = {"lt": "LT", "lg": "LG", "c": "C", "rg": "RG", "rt": "RT"}
    w = responsibility("left", "tackle", slots, ["te1", "te2"])
    assert w == pytest.approx({"lt": 0.4, "lg": 0.4, "te1": 0.1, "te2": 0.1})
    w = responsibility("right", "end", slots, [])
    assert w == {"rt": 0.5}  # no TE on the field: his weight is dropped, not renormalized
    assert responsibility("middle", None, slots, []) == pytest.approx({"c": 0.4, "lg": 0.3, "rg": 0.3})
    assert responsibility("right", None, slots, []) == {"rt": 0.5, "rg": 0.5}
    assert responsibility(None, None, slots, []) == {}


def test_game_level_runs_weights_by_snap_share():
    import pandas as pd

    from marketscope_football.ratings.ms113_line import game_level_runs

    runs = pd.DataFrame({"game_id": ["g"], "play_id": [1], "off_team": ["A"], "run_location": ["left"],
                         "run_gap": ["tackle"]})
    snaps = pd.DataFrame({"game_id": "g", "team": "A", "player": ["lt", "lg", "c", "rg", "rt", "b1", "te"],
                          "share": [0.5, 1, 1, 1, 1, 0.5, 0.6]})
    chart = {**STARTERS, "b1": [("LT", 2)]}
    pos = {p: "OL" for p in ["lt", "lg", "c", "rg", "rt", "b1"]} | {"te": "TE"}
    w = game_level_runs(runs, {("g", "A"): chart}, snaps, pos, {})["dir"].iat[0]
    # five most-snapped linemen: lg, c, rg, rt plus lt or b1 (tie at 0.5; sorted order keeps the first listed)
    assert w["lg"] == pytest.approx(0.4) and w["te"] == pytest.approx(0.2 * 0.6)
