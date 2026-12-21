"""The rolling-origin protocol never fits on its test season or later, and the season-block interval
resamples whole seasons."""

import numpy as np
import pandas as pd
import pytest

from marketscope_football.ratings import evaluation_protocol as ep


def test_rolling_origin_fits_only_on_earlier_seasons():
    frame = pd.DataFrame({"season": np.repeat(np.arange(2016, 2027), 3), "y": np.arange(33.0)})
    seen = {}

    def fit(train):
        return train["season"].max()

    def predict(last_fit_season, test):
        seen[int(test["season"].iloc[0])] = last_fit_season
        return np.zeros(len(test))
    out = ep.rolling_origin(frame, fit, predict)
    assert seen == {s: s - 1 for s in ep.TEST_SEASONS}
    assert set(frame.loc[out.index, "season"]) == set(ep.TEST_SEASONS)


def test_season_block_interval_is_wider_than_its_mean_when_seasons_differ():
    seasons = np.repeat([2019, 2020, 2021, 2022], 100)
    values = np.repeat([-1.0, 1.0, -1.0, 1.0], 100)
    m, lo, hi = ep.season_block_ci(values, seasons, resamples=500)
    assert m == pytest.approx(0.0) and lo < -0.4 and hi > 0.4
