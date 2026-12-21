"""Pre-registered evaluation protocol for the studies that follow it (MS-067 player value, MS-068 market),
fixed on 2026-12-21 BEFORE either study computed anything. A study's own design names its candidates and
rules; this module fixes how they are scored, so every later study is scored the same way.

Why (Jack, 2026-12-21): "testing with our 2016-2026 data should be enough to draw some significant
conclusions." Earlier studies chose on 2016-22 and judged on 2023-24 (570 games), which has little power for
effects of a few hundredths of a point. Rolling-origin evaluation uses every season as a test season once:
- For each test season s in TEST_SEASONS, everything a candidate fits (a game-layer weight, a calibration,
  a classifier) is fitted on seasons FIRST_FIT_SEASON .. s-1 only, and season s is scored walk-forward (the
  rating filters already are). Pooled over the eight test seasons: about 2,200 games.
- Uncertainty: the game bootstrap (score_table's, BOOTSTRAP_RESAMPLES) AND a season-block bootstrap (whole
  test seasons resampled, SEASON_RESAMPLES), which allows for season-level shifts. A claim needs the
  season-block interval to exclude zero; the game interval is reported beside it.
- Multiplicity: Holm within each pre-registered family, at FAMILY_ALPHA.
- Labels: 2025 (ratings-v1's one-time test season) and 2026 (retrospective, rebuilt from final files) are in
  the pool, labelled, and every result is also reported without them. Nothing found this way is shown on the
  site before its own live forward gate (the gate-2 pattern of ratings-v1.2).
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

FIRST_FIT_SEASON = 2016
TEST_SEASONS = tuple(range(2019, 2027))
SEASON_RESAMPLES = 2000
FAMILY_ALPHA = 0.05
SEED = 2026


def rolling_origin(frame: pd.DataFrame, fit: Callable[[pd.DataFrame], object],
                   predict: Callable[[object, pd.DataFrame], pd.Series]) -> pd.Series:
    """Out-of-sample predictions for every row of `frame` in TEST_SEASONS: for each test season s, `fit` sees
    only rows with FIRST_FIT_SEASON <= season < s, and `predict` scores season s's rows."""
    out = []
    for s in TEST_SEASONS:
        train = frame[(frame["season"] >= FIRST_FIT_SEASON) & (frame["season"] < s)]
        test = frame[frame["season"] == s]
        if test.empty or train.empty:
            continue
        p = predict(fit(train), test)
        out.append(pd.Series(np.asarray(p, float), index=test.index))
    return pd.concat(out) if out else pd.Series(dtype=float)


def season_block_ci(values: pd.Series, seasons: pd.Series, resamples: int = SEASON_RESAMPLES,
                    seed: int = SEED) -> tuple[float, float, float]:
    """Mean of a per-game quantity (e.g. a paired loss difference) with a 95% interval from resampling whole
    seasons with replacement."""
    v, s = np.asarray(values, float), np.asarray(seasons)
    groups = {k: v[s == k] for k in np.unique(s)}
    keys = list(groups)
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(resamples):
        pick = rng.choice(len(keys), len(keys), replace=True)
        draws.append(np.concatenate([groups[keys[i]] for i in pick]).mean())
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float(v.mean()), float(lo), float(hi)
