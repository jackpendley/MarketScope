"""MS-180: fantasy lines against Pinnacle's. All numbers here are synthetic."""

import json
import sys

import numpy as np
import pandas as pd
import pytest

from marketscope_research import run_prizepicks as run

KICK = pd.Timestamp("2024-11-10T18:00Z")
KICKOFF = pd.Series({"2024_10_A_B": KICK})


def raw(h, side, point, book="prizepicks", player="Al Synthetic", late=5):
    at = KICK - pd.Timedelta(hours=h)
    return {"game_id": "2024_10_A_B", "at": at, "book": book, "market": "player_receptions", "side": side, "player": player, "point": point, "price": 1.73, "updated": at - pd.Timedelta(minutes=late)}


def pinnacle(*rows):
    return pd.DataFrame([{"game_id": g, "h": h, "key": k, "stat": "receptions", "book": "pinnacle", "line": line, "p": p} for g, h, k, line, p in rows])


def lines(*rows):
    return pd.DataFrame([{"game_id": g, "h": h, "key": k, "stat": "receptions", "line": line} for g, h, k, line in rows])


def test_one_fresh_line_per_look_and_its_price_is_ignored():
    d = pd.DataFrame([raw(6, "OVER", 4.5), raw(6, "UNDER", 4.5), raw(1.5, "OVER", 5.5), raw(1.5, "OVER", 6.5), raw(6, "OVER", 3.5, player="Old Quote", late=25), raw(6, "OVER", 3.5, book="underdog", player="Other App")])
    got = run.app_lines(d, KICKOFF)
    assert got[["h", "line"]].values.tolist() == [[6.0, 4.5]]  # two lines at once and an old quote are dropped


def test_a_side_counts_only_at_the_same_or_a_harder_pinnacle_line():
    q = pinnacle(("g", 6.0, "same", 4.5, 0.56), ("g", 6.0, "harder", 5.5, 0.56), ("g", 6.0, "easier", 3.5, 0.56), ("g", 6.0, "under", 3.5, 0.44), ("g", 6.0, "short", 4.5, 0.549))
    got = run.picks(lines(*(("g", 6.0, k, 4.5) for k in ("same", "harder", "easier", "under", "short"))), q)
    assert got.set_index("key")["side"].to_dict() == {"same": "over", "harder": "over", "under": "under"}
    assert got["chance"].tolist() == pytest.approx([0.56, 0.56, 0.56])


def test_the_first_look_counts_once():
    q = pinnacle(("g", 6.0, "a", 4.5, 0.53), ("g", 1.5, "a", 4.5, 0.58), ("g", 6.0, "b", 4.5, 0.56), ("g", 1.5, "b", 4.5, 0.40))
    got = run.picks(lines(*(("g", h, k, 4.5) for h in (6.0, 1.5) for k in "ab")), q).set_index("key")
    assert got["h"].to_dict() == {"b": 6.0, "a": 1.5} and got.loc["b", "side"] == "over"


def test_pushes_and_missing_players_are_left_out():
    q = pinnacle(*(("g", h, k, 5.0, 0.60) for h in (6.0, 0.25) for k in "abcd"))
    actual = pd.DataFrame({"game_id": "g", "key": list("abc"), "stat": "receptions", "actual": [6.0, 5.0, 2.0]})
    got = run.settle(run.picks(lines(*(("g", 6.0, k, 5.0) for k in "abcd")), q), actual, q).set_index("key")
    assert got["won"].tolist()[0] == 1 and np.isnan(got.loc["b", "won"]) and got.loc["c", "won"] == 0 and np.isnan(got.loc["d", "won"])
    assert got.loc["a", "above"] == pytest.approx(1 - run.BREAK_EVEN) and got.loc["a", "close"] == pytest.approx(0.60)


def test_five_flexible_picks_pay_the_table():
    week = pd.Series({f"g{i}": 1 for i in range(5)})
    p = pd.DataFrame({"game_id": list(week.index), "won": [1.0, 1, 1, 1, 0]})
    assert run.flex(p, week, draws=5) == (pytest.approx(1.0), 1)  # four of five pays 2 for 1
    assert run.flex(p.assign(won=1.0), week, draws=5)[0] == pytest.approx(9.0) and np.isnan(run.flex(p[:4], week)[0])


def test_the_break_even_is_the_tables_own():
    p = np.linspace(0.5, 0.6, 1001)
    pays = 10 * p**5 + 2 * 5 * p**4 * (1 - p) + 0.4 * 10 * p**3 * (1 - p) ** 2
    assert p[np.argmin(np.abs(pays - 1))] == pytest.approx(run.BREAK_EVEN, abs=0.0006)


def test_it_runs_once(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run, "connect", lambda *_: pytest.fail("opened the database"))
    monkeypatch.setattr(run, "RECORD", tmp_path / "record.json")
    run.RECORD.write_text(json.dumps({}))
    monkeypatch.setattr(sys, "argv", ["x", "--out", "r.md"])
    with pytest.raises(SystemExit):
        run.main()
    assert "already been run once" in capsys.readouterr().err
