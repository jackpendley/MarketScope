"""MS-183: fantasy lines moved from Pinnacle's. All numbers here are synthetic."""

import json
import sys

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_fantasy_lines as run

KICK = pd.Timestamp("2026-11-08T18:00Z")
RULE = {"receptions": {"shape": "count", "numbers": [6.0]}, "receiving_yards": {"shape": "normal", "numbers": [5.0, 0.5]}}


def quotes(*rows):
    return pd.DataFrame([{"game_id": g, "h": h, "key": k, "stat": s, "book": "pinnacle", "line": line, "p": p} for g, h, k, s, line, p in rows])


def lines(*rows):
    return pd.DataFrame([{"game_id": g, "h": h, "key": k, "stat": s, "line": line} for g, h, k, s, line in rows])


@pytest.mark.parametrize("shape,par", [("normal", (5.0, 0.5)), ("count", (6.0,))])
def test_a_moved_chance_keeps_its_own_line_and_falls_as_the_line_rises(shape, par):
    assert run.moved(shape, [0.57], [4.5], [4.5], par)[0] == 0.57
    at = run.moved(shape, [0.5] * 4, [20.5] * 4, [18.5, 20.5, 21.0, 24.5], par)
    assert (np.diff(at) < 0).all() and at[1] == 0.5
    back = run.over(shape, np.array([20.5]), run.centre(shape, [0.62], [20.5], par), np.array([20.5]), par)
    assert back[0] == pytest.approx(0.62, abs=1e-6)


def test_a_count_matches_a_simulation_with_pushes_left_out():
    par, mean = (6.0,), run.centre("count", [0.5], [4.5], (6.0,))[0]
    x = np.random.default_rng(1).negative_binomial(6, 6 / (6 + mean), 400_000)
    assert (x > 4.5).mean() == pytest.approx(0.5, abs=0.005)
    assert run.moved("count", [0.5], [4.5], [5.0], par)[0] == pytest.approx((x > 5).sum() / (x != 5).sum(), abs=0.005)


def test_the_fit_finds_the_spread_that_made_the_results():
    rng = np.random.default_rng(3)
    line = rng.choice([20.5, 40.5, 60.5, 80.5], 4000)
    d = pd.DataFrame({"line": line, "p": 0.5, "actual": np.round(rng.normal(line + 0.0, 4 * line**0.5))})
    a, b = run.fit_shape("normal", d)
    assert a * 50**b == pytest.approx(4 * 50**0.5, rel=0.05)


def test_the_shape_is_chosen_on_moved_lines_only_when_there_are_enough():
    rng, rows, actual = np.random.default_rng(5), [], []
    for i in range(300):
        rows += [(f"2023_01_{i}", 6.0, "a", "receptions", 3.5, 0.5), (f"2023_01_{i}", 0.25, "a", "receptions", 4.5, 0.5)]
        actual.append((f"2023_01_{i}", "a", "receptions", float(rng.negative_binomial(3, 0.4))))
    a = pd.DataFrame(actual, columns=["game_id", "key", "stat", "actual"])
    got = run.fit(quotes(*rows), a)["receptions"]
    assert got["moved"] >= 290 and got["shape"] == min(got["log_loss"], key=got["log_loss"].get)
    few = run.fit(quotes(*rows[:80]), a)["receptions"]
    assert few["moved"] < run.ENOUGH and few["shape"] == "normal"


def test_prizepicks_lines_offered_one_way_are_left_out_and_other_apps_kept():
    def raw(side, point, book):
        at = KICK - pd.Timedelta(hours=6)
        return {"game_id": "g", "at": at, "book": book, "market": "player_receptions", "side": side, "player": "Al Synthetic", "point": point, "price": 1.8, "updated": at}
    d = pd.DataFrame([raw("OVER", 4.5, "prizepicks"), raw("UNDER", 4.5, "prizepicks"), raw("OVER", 6.5, "prizepicks"), raw("OVER", 6.5, "underdog")])
    kept, alone = run.both_ways(d)
    assert alone == 1 and kept[["book", "point"]].values.tolist() == [["prizepicks", 4.5], ["prizepicks", 4.5], ["underdog", 6.5]]


def test_picks_take_the_first_look_and_leave_out_gaps_too_big_to_believe():
    q = quotes(("g", 6.0, "a", "receptions", 4.5, 0.52), ("g", 1.5, "a", "receptions", 4.5, 0.58), ("g", 6.0, "b", "receptions", 4.5, 0.43), ("g", 6.0, "c", "receptions", 4.5, 0.5))
    m, far = run.priced(lines(("g", 6.0, "a", "receptions", 4.5), ("g", 1.5, "a", "receptions", 4.5), ("g", 6.0, "b", "receptions", 4.5), ("g", 6.0, "c", "receptions", 8.5), ("g", 6.0, "a", "carries", 9.5)), q, RULE)
    got = run.picks(m).set_index("key")
    assert far == 1 and got["h"].to_dict() == {"a": 1.5, "b": 6.0} and got["side"].to_dict() == {"a": "over", "b": "under"}
    assert got.loc["b", "chance"] == pytest.approx(0.57)


def test_pushes_missing_players_and_the_last_chance():
    q = quotes(*(("g", h, k, "receptions", 5.0, 0.60) for h in (6.0, 0.25) for k in "abcd"))
    m, _ = run.priced(lines(*(("g", 6.0, k, "receptions", 5.0) for k in "abcd")), q, RULE)
    actual = pd.DataFrame({"game_id": "g", "key": list("abc"), "stat": "receptions", "actual": [6.0, 5.0, 2.0]})
    got = run.settle(run.picks(m), actual, q, RULE).set_index("key")
    assert got.loc["a", "won"] == 1 and np.isnan(got.loc["b", "won"]) and got.loc["c", "won"] == 0 and np.isnan(got.loc["d", "won"])
    assert got.loc["a", "close"] == pytest.approx(0.60) and got.loc["a", "above"] == pytest.approx(1 - run.BREAK_EVEN)


def test_rush_attempts_count_only_on_pinnacles_own_line():
    q = quotes(*((g, h, "a", "carries", line, 0.6) for g, h, line in (("g", 6.0, 14.5), ("g", 0.25, 15.5), ("j", 6.0, 14.5))))
    m, far = run.priced(lines(("g", 6.0, "a", "carries", 14.5), ("j", 6.0, "a", "carries", 15.5)), q, RULE)
    assert far == 0 and m[["game_id", "chance"]].values.tolist() == [["g", 0.6]]
    got = run.settle(run.picks(m), pd.DataFrame({"game_id": ["g"], "key": ["a"], "stat": ["carries"], "actual": [20.0]}), q, RULE)
    assert got["won"].tolist() == [1.0] and np.isnan(got["close"][0])


def test_entries_pay_the_table_and_need_five_weeks():
    p = pd.DataFrame([{"game_id": f"2026_{w:02d}_{g}", "won": 1.0} for w in range(1, 6) for g in "ABC"])
    b, weeks = run.entries(p, 3, run.ALL3, draws=3)
    assert weeks == 5 and b.value == pytest.approx(5.0)
    assert run.entries(p[:9], 3, run.ALL3)[0] is None


def test_a_stat_is_dropped_only_when_both_signs_are_bad():
    check = pd.DataFrame({"moved": 200, "chance": [0.60, 0.60, 0.55]}, index=["a", "b", "c"]).assign(won=[0.50, 0.50, 0.55])
    p = pd.DataFrame({"stat": list("aabbcc"), "won": [0.0, 0.0, 1.0, 1.0, 0.0, 0.0]})
    assert run.choose(check, p) == ["a"]


def test_the_test_passes_only_when_its_whole_range_clears_the_break_even():
    q, app, res = [], [], []
    for i in range(60):
        g = f"2026_{1 + i % 15:02d}_{i}"
        q += [(g, h, "a", "receptions", 4.5, 0.6) for h in (6.0, 0.25)]
        app.append((g, 6.0, "a", "receptions", 4.5))
        res.append((g, "a", "receptions", 9.0 if i % 10 else 1.0))
    q, actual = quotes(*q), pd.DataFrame(res, columns=["game_id", "key", "stat", "actual"])
    m, _ = run.priced(lines(*app), q, RULE)
    out, record = run.final_report({"prizepicks": m}, {"one_way": 2, "too_far": {"prizepicks": 0}}, 0, actual, q, RULE, "Synthetic", "abcdef0", "now")
    assert record["BS-1"]["passes"] and "It passes" in out and record["BS-1"]["decided"] == 60
    worse = actual.assign(actual=[9.0 if i % 2 else 1.0 for i in range(60)])
    assert not run.final_report({"prizepicks": m}, {"one_way": 0, "too_far": {}}, 0, worse, q, RULE, "Synthetic", "abcdef0", "now")[1]["BS-1"]["passes"]


def test_it_waits_for_the_other_sealed_tests_and_runs_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(run.rc, "STUDIES", tmp_path)
    monkeypatch.setattr(run, "RECORD", tmp_path / "fantasy-lines.json")
    monkeypatch.setattr(run, "RULE", tmp_path / "rule.json")
    monkeypatch.setattr(sys, "argv", ["x", "--final", "--out", "r.md"])
    with pytest.raises(SystemExit):
        run.main()
    assert "must run first" in capsys.readouterr().err
    for name in run.BEFORE.values():
        (tmp_path / name).write_text("{}")
    run.RECORD.write_text(json.dumps({}))
    with pytest.raises(SystemExit):
        run.main()
    assert "already been run once" in capsys.readouterr().err
