"""MS-132: the final test's follow-ups (Addendum AX). All games, players and prices here are synthetic."""

import json

import pandas as pd
import pytest

from marketscope_research import run_final_test as ft
from marketscope_research import run_follow_ups as fu
from marketscope_research import run_good_prices as gd
from marketscope_research.lake import theoddsapi as api
from tests.test_final_test import quote


def gap(game, h, key, size):
    """FanDuel pays `size` more than Pinnacle's fair price on the over."""
    return [quote(game, h, "pinnacle", 0.5, key=key), {**quote(game, h, "fanduel", 0.5, key=key), "over": 2 * (1 + size)}]


def test_the_short_list_takes_two_a_game_earliest_first_then_the_biggest_gap():
    q = pd.DataFrame([*gap("g", 1.5, "late", 0.09), *gap("g", 6.0, "small", 0.06), *gap("g", 6.0, "big", 0.08), *gap("g", 12.0, "under the cutoff", 0.05),
                      *gap("g", 24.0, "too early", 0.09), *gap("h", 0.25, "last", 0.06), *gap("h", 6.0, "over the limit", 0.11)])
    b = fu.short_list(q)
    assert list(zip(b["game_id"], b["key"])) == [("g", "big"), ("g", "small"), ("h", "last")]


def anytime(game, h, book, yes, who="p", no=None):
    row = {"game_id": game, "group": "touchdown", "h": h, "market": fu.ANYTIME, "who": who, "line": 0.0, "book": book}
    return [{**row, "side1": True, "price": yes}, *([{**row, "side1": False, "price": no}] if no else [])]


def test_anytime_touchdowns_settle_on_the_result_and_pinnacles_last_price():
    a = pd.DataFrame([*anytime("g", 24.0, "pinnacle", 1.9, no=1.9), *anytime("g", 24.0, "fanduel", 2.1), *anytime("g", 0.25, "pinnacle", 1.9, no=1.9)])
    b = fu.anytime_bets(a)
    assert b[["book", "price", "h"]].values.tolist() == [["fanduel", 2.1, 24.0]]
    for scored, real in ((1, 1.1), (0, -1.0)):
        s = fu.settle_anytime(b, a, pd.DataFrame({"game_id": ["g"], "who": ["p"], "any": [scored]}))
        assert s["real"].tolist() == [pytest.approx(real)] and s["value"].tolist() == [pytest.approx(0.05)]
    assert fu.settle_anytime(b, a, pd.DataFrame({"game_id": ["g"], "who": ["someone else"], "any": [1]}))["real"].isna().all()  # no snap: void


def test_nothing_is_claimed_out_of_order():
    won = {k: {"passes": True} for k in fu.NAMES}
    assert fu.claimed(won, True) == {"totals": True, "short": True, "anytime": True}
    assert not any(fu.claimed(won, False).values())
    assert fu.claimed({**won, "short": {"passes": False}}, True) == {"totals": True, "short": False, "anytime": False}
    assert fu.claimed({**won, "totals": {"passes": False}}, True) == {"totals": False, "short": True, "anytime": True}


def test_a_test_needs_its_own_bar_and_a_profit():
    b = pd.DataFrame({"game_id": [f"g{i}" for i in range(50)], "value": 0.004, "real": 0.1})
    assert fu.test(b, 0.0)["passes"] and not fu.test(b, ft.WORTH)["passes"] and not fu.test(b.assign(real=-0.1), 0.0)["passes"]


def test_names_on_no_roster_are_counted():
    b = pd.DataFrame({"game_id": ["2025_01_A_B"] * 2, "key": ["player one", "playr one"]})
    assert fu.check_names({"short": (b, "key")}, {("2025", "player one")}) == {"short": [2, 1, {"playr one": 1}]}


def test_our_totals_must_cover_every_game(tmp_path, monkeypatch):
    f = tmp_path / "totals.parquet"
    pd.DataFrame({"game_id": ["a"], "season": [2025], "when": ["monday"], "t": [pd.Timestamp("2025-09-01T12:00Z")], "T3": [44.0]}).to_parquet(f)
    monkeypatch.setattr(fu.mt, "OURS", f)
    games = pd.DataFrame({"game_id": ["a", "b"], "season": [2025, 2025]})
    assert fu.our_totals((2025,), games[:1])[0].to_dict() == {"a": 44.0}
    with pytest.raises(SystemExit, match="lacks 1 games"):
        fu.our_totals((2025,), games)


def test_the_rules_match_what_is_registered():
    assert fu.SHORT == {"least": 0.0554, "per_game": 2} and fu.NEEDED == {"totals": 0.0, "short": 0.005, "anytime": 0.0}
    assert (fu.TOTALS_RULE["estimate"], fu.TOTALS_RULE["blend"], fu.TOTALS_RULE["least"]) == ("T3", [-0.3272, 0.2289], 0.01)
    assert max(fu.TOTALS_OPENED) < api.SEALED_SEASON


def test_only_the_final_test_opens_sealed_seasons():
    with pytest.raises(api.HistoryError):
        gd.load_games(None, 2003, 2026)


@pytest.mark.parametrize("ran_before", [True, False])
def test_the_final_run_waits_for_the_final_test_and_happens_once(tmp_path, monkeypatch, capsys, ran_before):
    monkeypatch.setattr(ft, "RECORD", tmp_path / "final-test.json")
    monkeypatch.setattr(fu, "RECORD", tmp_path / "follow-ups.json")
    if ran_before:
        (tmp_path / "follow-ups.json").write_text(json.dumps({}))
    monkeypatch.setattr("sys.argv", ["x", "--final", "--out", str(tmp_path / "r.md")])
    with pytest.raises(SystemExit):
        fu.main()
    assert ("already been run once" if ran_before else "the final test runs first") in capsys.readouterr().err
