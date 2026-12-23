"""MS-131: how long gaps last. Synthetic prices."""

import pandas as pd
import pytest

from marketscope_research import gap_life as gl
from marketscope_research import props_v2 as pv


def looks(rows):
    """rows: (minutes before, Pinnacle's over price, DraftKings' over price or None)."""
    out = []
    for m, pin, dk in rows:
        out.append(("g", m / 60, "al", "carries", "pinnacle", 9.5, pin, 3.8 - pin))
        if dk:
            out.append(("g", m / 60, "al", "carries", "draftkings", 9.5, dk, 1.7))
    q = pd.DataFrame(out, columns=["game_id", "h", "key", "stat", "book", "line", "over", "under"])
    q["p"] = pv.fair(q["over"], q["under"])
    return gl.spells(gl.gaps(q), {"g": [m for m, *_ in rows]})


def test_a_gap_lasts_until_the_book_moves():
    x = looks([(30, 1.9, 1.9), (25, 1.9, 2.1), (20, 1.9, 2.1), (15, 1.9, 1.95), (10, 1.9, 1.95)])
    assert x[["began", "gone_by", "ended", "why"]].values.tolist() == [[25, 10, True, "the book moved"]]


def test_why_it_ended():
    assert looks([(30, 1.9, 1.9), (25, 1.9, 2.1), (20, 2.1, 2.1)])["why"].tolist() == ["Pinnacle moved"]
    assert looks([(30, 1.9, 1.9), (25, 1.9, 2.1), (20, 1.9, None)])["why"].tolist() == ["quote or line gone"]
    last = looks([(30, 1.9, 1.9), (25, 1.9, 2.1), (20, 1.9, 2.1)])
    assert last[["gone_by", "ended"]].values.tolist() == [[5, False]]


def test_a_gap_open_at_the_first_look_is_left_out():
    assert looks([(30, 1.9, 2.1), (25, 1.9, 2.1), (20, 1.9, 1.9)]).empty
    assert len(looks([(30, 1.9, 2.1), (25, 1.9, 1.9), (20, 1.9, 2.1), (15, 1.9, 1.9)])) == 1


def test_share_still_there():
    x = pd.DataFrame({"gone_by": [5, 5, 15, 10], "ended": [True, True, True, False]})
    assert gl.alive(x, 5) == pytest.approx(0.5)
    assert gl.alive(x, 10) == pytest.approx(0.5) and gl.alive(x, 15) == 0
