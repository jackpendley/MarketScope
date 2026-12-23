"""MS-138 Monday totals: only what was known on Monday (Addendum AS)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import export_monday_totals as mt


def schedule(seasons=(2020, 2021), weeks=8, high="A"):
    """Four synthetic teams; games with `high` close 6 points above 44."""
    rows = []
    for s in seasons:
        for w in range(1, weeks + 1):
            for home, away in ((("A", "B"), ("C", "D")) if w % 2 else (("A", "C"), ("D", "B"))):
                rows.append({"game_id": f"{s}_{w:02d}_{away}_{home}", "season": s, "week": w, "home": home, "away": away,
                             "kickoff_utc": pd.Timestamp(f"{s}-09-06 17:00", tz="UTC") + pd.Timedelta(days=7 * w),
                             "close_total": 50.0 if high in (home, away) else 44.0})
    return pd.DataFrame(rows)


def ask(g):
    return g.assign(t=g["kickoff_utc"] - pd.Timedelta(days=6))


def test_a_retractable_roof_is_its_own_past_share():
    d = pd.DataFrame([("d", 2020, "S1", "dome"), ("o", 2020, "S2", "outdoors"), ("r1", 2020, "S3", "closed"), ("r2", 2020, "S3", "closed"),
                      ("r3", 2020, "S3", "open"), ("now", 2021, "S3", "open"), ("later", 2021, "S3", None), ("new", 2021, "S4", None)],
                     columns=["game_id", "season", "stadium_id", "roof"])
    r = mt.expected_roof(d)
    assert (r["d"], r["o"], r["r1"]) == (1.0, 0.0, 0.5)  # no earlier season to learn from
    assert r["now"] == r["later"] == r["new"] == pytest.approx(2 / 3)  # Monday doesn't know the day's roof


def test_past_closing_totals_learn_teams_and_never_look_ahead():
    g = schedule()
    v = {"noise": 1.0, "week": 0.1, "season": 1.0}
    p = mt.past_totals(g, ask(g), **v)
    late = g["season"].eq(2021) & g["week"].ge(5)
    a = g["home"].eq("A") | g["away"].eq("A")
    assert p[late & a].mean() > p[late & ~a].mean() + 3
    changed = g.assign(close_total=g["close_total"].where(g["season"].eq(2020) | g["week"].lt(5), 80.0))
    q = mt.past_totals(changed, ask(g), **v)
    before = ~(g["season"].eq(2021) & g["week"].gt(5)).to_numpy()
    assert np.allclose(p[before], q[before]) and not np.allclose(p, q)  # week 5's own close isn't in its estimate


def test_weights_come_from_earlier_seasons_only():
    rng = np.random.default_rng(1)
    x = pd.DataFrame({"season": np.repeat([2018, 2019, 2020, 2021], 40), "when": "monday", **{c: rng.normal(size=160) for c in ("raw_total", "roof", "qb_sum", "past")}})
    x["actual_total"] = 44 + x["raw_total"] + 2 * x["roof"]
    a = mt.weigh(x)
    b = mt.weigh(x.assign(actual_total=x["actual_total"].where(x["season"] < 2021, 99.0)))
    assert np.allclose(a["T3"], b["T3"]) and np.allclose(a["T1"], 44 + a["raw_total"] + 2 * a["roof"])
