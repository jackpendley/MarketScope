"""MS-068's forward test (ADR-089): selections at our first quote, on synthetic games and quotes."""

import pandas as pd
import pytest

from marketscope_research import paper

T = pd.Timestamp("2026-12-21 18:00", tz="UTC")


def test_opener_selections_take_the_edges_side_with_its_line_and_stake():
    games = pd.DataFrame({"game_id": ["a", "b", "c"], "home": ["DET", "KC", "NE"], "away": ["GB", "LV", "NYJ"],
                          # DET by 0.7 per the model; the market has GB -4.5 (home_line +4.5): edge +5.2 for DET.
                          "model_margin": [0.7, 6.0, 1.0], "home_line": [4.5, -3.5, -1.5],
                          "home_price": [-110, -105, -110], "away_price": [-110, -115, -110]})
    s = paper.opener_selections(games).set_index(["strategy", "game_id"])
    det = s.loc[("model-edge-open-5", "a")]
    assert det["side"] == "DET" and det["line"] == 4.5 and det["price"] == -110 and det["stake"] == 1.0
    assert ("model-edge-open-3", "a") in s.index and ("model-edge-open-5", "b") not in s.index  # KC edge +2.5
    assert s.loc[("model-edge-open-prop", "b"), "side"] == "KC" and s.loc[("model-edge-open-prop", "b"), "line"] == -3.5
    assert s.loc[("model-edge-open-prop", "a"), "stake"] == pytest.approx(5.2 / 3)
    assert s.loc[("model-edge-open-prop", "b"), "stake"] == pytest.approx(2.5 / 3)
    assert ("model-edge-open-prop", "c") not in s.index  # edge -0.5


def test_first_line_is_the_earliest_complete_snapshot():
    rows = []
    for t, line in ((T, -3.0), (T + pd.Timedelta(hours=6), -4.0)):
        for market, sel, point, price in (("spreads", "HOME", line, -110), ("spreads", "AWAY", -line, -110),
                                          ("totals", "OVER", 44.5, -110), ("totals", "UNDER", 44.5, -110)):
            rows.append(("e", "draftkings", market, sel, point, price, t))
    rows.append(("e", "draftkings", "spreads", "HOME", -2.5, -110, T - pd.Timedelta(hours=6)))  # incomplete: no total
    q = pd.DataFrame(rows, columns=["event_id", "bookmaker_key", "market_type", "selection", "point", "price", "observed_at"])
    b = paper.first_line(q, "e")
    assert b["home_line"] == -3.0 and b["observed_at"] == T and b["book"] == "draftkings"
    assert paper.first_line(q, "missing") is None
