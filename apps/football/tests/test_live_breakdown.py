"""The breakdown behind a live estimate (ADR-146)."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings.engine import GameLayer
from marketscope_football.ratings.live import estimates

LAYER = GameLayer(38.0, 25.0, 11.0, {"pass": 1.0, "rush": 0.5, "st": 1.0}, 0.2)


class Model:
    """Each unit has a level and a home edge; the margin adds them up as the real model does."""
    layer = LAYER

    def features(self, home, away, neutral, layer=None):
        s = 0.0 if neutral else 1.0
        return {"pass": 3.0 + 1.0 * s, "rush": -2.0 + 0.4 * s, "st": 0.5 + 0.2 * s}

    engine = property(lambda self: self)

    def _features(self, g):
        return self.features(g.home, g.away, bool(g.neutral))

    def predict(self, slot):
        m = [LAYER.margin(self._features(g), bool(g.neutral)) for g in slot.itertuples(index=False)]
        return pd.DataFrame({"margin": m, "p_home": 0.5, "total": np.nan}, index=slot.index)


@pytest.mark.parametrize(("neutral", "home"), [(False, 0.2 + 1.0 + 0.5 * 0.4 + 0.2), (True, 0.0)])
def test_home_field_includes_the_edge_inside_each_unit(neutral, home):
    game = pd.DataFrame([{"game_id": "g", "season": 2026, "week": 1, "kickoff_utc": pd.Timestamp("2026-09-10", tz="UTC"),
                          "home": "A", "away": "B", "neutral": neutral}])
    qbs = pd.DataFrame([{"game_id": "g", "team": t, "exp_qb": t, "p_exp": 1.0} for t in ("A", "B")])
    c = estimates(Model(), game, qbs)["contributions"].iloc[0]
    assert c["home"] == pytest.approx(home)
    assert c["ratings"] == pytest.approx(3.0 - 1.0 + 0.5)  # the same teams, wherever they play
