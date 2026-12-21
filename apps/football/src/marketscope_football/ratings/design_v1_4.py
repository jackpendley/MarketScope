"""Pre-registered design for ratings-v1.4. Fixed on 2026-12-21 BEFORE any v1.4 parameter was fitted or any v1.4
estimate computed or scored.

Why: player value in the availability layer passed its rule twice under the rolling-origin protocol, with no
significant gain: MS-067 (ADR-091) Δ margin MAE -0.005, Δ log loss -0.0011; MS-067b's C3 (ADR-093) with forecast values
-0.001 and -0.0008. In both, the value term's fitted weight moved toward its expected -1 as seasons accumulated
(-0.87 to -0.89 by 2026). MS-067b's C3b (the QB term from player value) failed, so the QB term stays.

Known before this design: everything in ADR-091 and ADR-093. 2019-26 chose C3 (rolling origin), 2023-24 is inside
that, 2025 is seen and 2026 retrospective, so the honest test is forward only.

Model: ratings-v1.2 (design_v1_2.py, design_v1_2_timing.py: inputs, filters, QB layer and its EPA-based term, timing,
news, the QB-head coach pairing, all unchanged) with one change: the four memory-matched availability features
avail_mem_* are replaced by one feature, avail_value = home minus away of sum over the team's non-QB players of
(p - a) x v(t), exactly MS-067b's C3:
- p: v1.2's probability that the player is missing (inactives, report, reserve lists, as v1.2);
- a: MS-064's learned share of the absence already in the ratings (memory half-life 2, as v1.2);
- v(t): MS-067b's forecast value in points per game above replacement at the game's kickoff: the lineup plus-minus
  window (seasons s-3 to s-1, decay and lambda chosen per season from earlier seasons only, MS-067b's table: 2026
  decay 1, lambda 10,000), blended with the box-score model's rates over the 365 days before kickoff
  (w = n / (n + 400)), replacement from fill-ins, times the player's plays per game in that window.

Frozen inputs: the window values, replacements and box-score models for every season 2017-2026 are computed once by
MS-067b's code (ms067b.py at 77756b3) and committed as ratings/player_values_v1_4.json before the fit, with the FTN
CC-BY-SA notice. Only the 365-day box-score rates are computed at estimate time. When nflverse publishes 2026
participation, the 2027 entry is added by the same code (decay and lambda chosen from earlier seasons only), recorded
in the report; nothing else changes.

Fit: the game layer refitted by OLS on FIT_SEASONS (player values need a previous season's window, so 2017 is the
first season; v1.2 was fitted on 2016-22). Margin-distribution scale and the season simulation's game scale refitted
as in v1.2.

Gates and display (v1.2's procedure):
1. Gate 1: the full walk-forward harness reproduces the fitted layer, and on 2023-24, paired against ratings-v1.2,
   Δ margin MAE <= 0 AND Δ log loss <= 0. Optimistic: it can stop v1.4, not prove it. 2025 and 2026 reported,
   labeled. If it fails, v1.4 is a published null and its files are removed.
2. Live: v1.4 estimates are written beside v1, v1.1 and v1.2 in every run (including the kickoff-window runs); the
   site keeps its shown version.
3. Gate 2: once FORWARD_GAMES forward games have estimates from both v1.4 and the version then shown, made before
   kickoff, v1.4 becomes shown if Δ margin MAE <= MAX_D_MARGIN_MAE and Δ log loss <= MAX_D_LOG_LOSS against it.
   One more check at REVIEW_GAMES games if it fails; a second failure retires v1.4 (its rows stay).
"""

from __future__ import annotations

VERSION = "ratings-v1.4"
FIT_SEASONS = tuple(range(2017, 2023))
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
VALUE_SEASONS = tuple(range(2017, 2027))
FORWARD_GAMES = 40
REVIEW_GAMES = 100
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
