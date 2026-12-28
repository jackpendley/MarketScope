"""MS-158's fair-margin conversion and its snapshot timing, on synthetic inputs (no prices from the history)."""

import numpy as np
import pandas as pd
import pytest

from marketscope_research.run_ms158 import FairMargin, at_time


def test_the_margin_reproduces_its_price_and_rises_with_it():
    fm = FairMargin()
    for line in (-3.0, -3.5, 6.5, 0.0):
        m = fm.margin(0.55, line)
        assert float(np.interp(m, fm.grid, fm.curve(line))) == pytest.approx(0.55, abs=1e-3)
    assert fm.margin(0.6, -3.0) > fm.margin(0.5, -3.0) > fm.margin(0.4, -3.0)
    # key numbers are weighted around 0, not around the expected margin: an even price at -3 means about 3
    assert fm.margin(0.5, -3.0) == pytest.approx(3.0, abs=0.1)


def test_a_new_line_at_its_fair_price_is_no_movement():
    fm = FairMargin()
    m = fm.margin(0.55, -3.0)
    # the same view of the game quoted one point further: its no-vig price is lower, and maps back to the same margin
    c = fm.curve(-4.0)
    p_at_4 = float(pd.Series(c, index=fm.grid).iloc[abs(fm.grid - m).argmin()])
    assert fm.margin(p_at_4, -4.0) == pytest.approx(m, abs=0.05)


def test_stale_snapshots_are_missing():
    t0 = pd.Timestamp("2022-10-02 17:00", tz="UTC")
    snaps = pd.DataFrame({"game_id": ["g", "g"], "at": [t0, t0 + pd.Timedelta(hours=3)], "line": [-3.0, -3.5],
                          "fair": [2.9, 3.4]}).astype({"at": "datetime64[ms, UTC]"})
    times = pd.Series({"g": t0 + pd.Timedelta(minutes=30)})
    assert at_time(snaps, times)["g"] == pytest.approx(2.9)
    assert pd.isna(at_time(snaps, pd.Series({"g": t0 + pd.Timedelta(minutes=90)}))["g"])
    assert pd.isna(at_time(snaps, pd.Series({"g": t0 + pd.Timedelta(hours=3, minutes=5)}), pd.Series({"g": -3.0}))["g"])
