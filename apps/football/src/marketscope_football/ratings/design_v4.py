"""Pre-registered design for ratings-v4: ratings-v3 plus a player-value absence term. Fixed on 2026-12-22 BEFORE any
v4 parameter was fitted or any v4 estimate computed or scored.

Why (Jack, 2026-12-22): "a key player like Puka not playing affects the Rams' probability of winning / covering the
spread ... I believe we can explore this further." ADR-105 (ratings-v1.4 failed gate 1) said no further player-value
version would be registered. MS-114 (ADR-131) is new evidence that changes that:
- C5b: against v1.2's close-time margin, the game residual falls 0.38 points per point of home-minus-away missing
  value (season blocks -0.66 to -0.12, 2019-25). v1.2's memory-matched availability terms leave absence value
  unpriced; MS-114's C1 power check shows the sample can detect it (minimum detectable slope 0.32).
- C5a: the close prices absences about fully (slope -0.17, interval includes 0). So this is a model-accuracy
  question, not a betting one.
- C2: the market moves about a third of a point per point of player value after the open (a lower bound).
v1.4 replaced v1.2's memory terms with a value term and froze its layer on 2017-22; it failed. v4 keeps v3's memory
terms and adds the value term beside them, which is what C5b measured, and keeps 2016 in the fit.

Known before this design: everything in ADR-105, ADR-126 (v3) and ADR-131 (MS-114). C5b used v1.2 residuals on
2019-25, so 2023-24 and 2025 are seen for the absence evidence; 2026 is not (MS-114's residual regressions stop at
2025). No v4 number.

Model: ratings-v3 exactly (design_v3.py: nflfastR 7.0 play-by-play, unit filters, special teams, luck, the R6
starter rule and QB layer, inactives, memory-matched availability with receiver target shares, the QB-head coach
pairing, news, timing; v3's fitted filters, special teams, luck and QB layer from params_v3.json, unchanged) with one
added game-layer feature:
- AVAIL_V4 = home minus away of the sum over the team's non-QB players of (p - a) x v, where
  - p: v3's (= v1.2's) probability that the player is missing at the estimate (inactives, report, reserve lists);
  - a: MS-064's learned share of the absence already in the ratings (memory half-life 2, as v1.2);
  - v: the published player value at the game's kickoff, points per game above replacement: MS-106's forecast
    quality minus forecast replacement, times expected plays (MS-114's C3 value history, value_history.py). A
    player with no game this season before the estimate has v = 0. Values exist from 2019 (MS-106's forecast
    quality needs earlier windows); AVAIL_V4 = 0 for 2016-18.
- Historical estimates (fit, gate) read the value history built from the MS-106 run. Live estimates read the same
  quantity from player_values_ms106's daily current values (forecast quality x expected plays); before v4 runs
  live, a check shows the two agree for 2026 players to 0.01 points per game, or v4 isn't run live.
- The player values are computed on the pre-7.0 play-by-play MS-106 used; they enter v4 as a frozen external input,
  as v1.4's values did. v4's own ratings use only nflfastR 7.0, like v3.

Fit: v3's game layer refitted by OLS on FIT_SEASONS (2016-22, v3's seasons) over v3's features plus AVAIL_V4,
jointly, so every weight is re-estimated together (v1.4 lesson). The margin distribution's scale and the season
simulation's game scale are refitted as in v1.2/v3. The fitted AVAIL_V4 weight and its HC1 standard error are
reported beside C5b's -0.38; there is no prior or constraint on it.

Decision (paired by game, walk-forward, actual results, against ratings-v3 in the same build):
1. Gate 1: the harness reproduces the fitted layer, AND on VALIDATION_SEASONS (2023-24) Δ margin MAE <= 0 and
   Δ log loss <= 0, AND on RETROSPECTIVE_SEASON (2026 to date, rebuilt from final files) Δ margin MAE <= 0 and
   Δ log loss <= 0. 2023-24 is optimistic (seen by C5b); 2026 is the part of the gate MS-114 never saw. 2025 is
   reported, labeled seen. Reported also: games with |AVAIL_V4| >= BIG_ABSENCE (the big-absence subset), every
   season 2016-26 (2016-22 in-sample), and the fitted layer beside v3's.
2. If gate 1 passes: v4 runs live as a candidate beside v1.1, v1.2 and v3 (the site keeps its shown version), and
   gate 2 applies at FORWARD_GAMES forward games against the shown version with v3's bounds (MAX_D_MARGIN_MAE,
   MAX_D_LOG_LOSS); one review at REVIEW_GAMES if it fails, then retirement.
3. If gate 1 fails: v4 is a published null; its params and simulation files are removed, as with v1.3 and v1.4.

Deviations are reported in the results ADR.
"""

from __future__ import annotations

VERSION = "ratings-v4"
PBP_BUILD = "7"
FIT_SEASONS = tuple(range(2016, 2023))
VALUE_FROM = 2019
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
BIG_ABSENCE = 2.0
LIVE_AGREEMENT = 0.01
FORWARD_GAMES = 40
REVIEW_GAMES = 100
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
