"""Pre-registered design for ratings-v3 (the new EPA). Fixed on 2026-12-22 BEFORE any v3 parameter was fitted or any v3 estimate
computed or scored.

Why (ADR-122): nflfastR 7.0.0 (2026-12-13) rebuilt expected points, win probability and expected dropback, and nflverse
republished every season. ratings-v1, v1.1 and v1.2 were fitted on the pre-7.0 files (now pinned). Since about
2026-12-17 their 2026 ratings run on 7.0 EPA, whose team spread is 17% narrower (2026 weeks 1-6), so live estimates
mix data their parameters weren't fitted on. (ratings-v2 is MS-039's unadopted model, ADR-050; this is v3.) Jack (2026-12-22): new versions on the new EPA (option b), now, validated
on history with retrospective 2026 as the check.

Model: ratings-v1.2's design exactly (design_v1_2.py, design_v1_2_timing.py: unit channels, special teams, luck,
the R6 starter rule and QB layer, inactives, memory-matched availability with receiver target shares, the QB-head coach
pairing, news, timing). No feature, rule or setting changes. Only the data and the fitted values change.

Data: nflfastR 7.0 play-by-play for every season the pipeline reads (the current nflverse files, cached separately in
.cache/pbp7 with their own derived caches; the pinned pre-7.0 files are never read by v3). A process runs one
play-by-play build; a version runs only in the build it was fitted on.

Fit: every fitted value re-estimated by the procedure that fitted it, on the same seasons:
1. Unit filters and special teams: maximum likelihood (ratings.fit, the "model" variant), 2016-22.
2. Luck models (ratings.luck), as ratings-v1.
3. The QB layer and its game layer, as ratings-v1.1 (qb_fit with v1.1's starter rule), 2016-22.
4. v1.2's game layer by OLS over its features, 2016-22 (v1_2.fit_params), margin-distribution scale and the season
   simulation's game scale as v1.2.

Decision (one comparison family, paired by game, walk-forward, judged on actual results):
- Validation: 2023-25 against ratings-v1.2 and against ratings-v1.1 (the shown version), each in its own data world.
- Retrospective check: 2026 to date, rebuilt from the current files, against v1.2 and v1.1 rebuilt the same way (their
  2026 inputs are what production uses: 7.0 for 2026 on a pre-7.0 history).
- v3 becomes the shown version, and runs live from the next run, if in BOTH periods and against BOTH references
  Δ margin MAE <= MAX_D_MARGIN_MAE and Δ log loss <= MAX_D_LOG_LOSS (non-inferiority: the aim is to move to the new
  data without losing accuracy, the same bar as gate 2). The harness must reproduce the fitted layer.
- Otherwise v3 runs live as a candidate with v1.2's gate 2 (FORWARD_GAMES forward games), and the report says why.
- Reported: every season 2016-26 (2016-22 labeled in-sample), the 2026 retrospective by week, the fitted values beside
  v1.2's.
- Forward confirmation: v3's live estimates are scored after FORWARD_GAMES games against v1.2 and v1.1; if v3 is then
  worse than either beyond the same bounds, the shown version reverts to v1.1 and the report records it.

What is known: v1.2's 2023-24 gate 1, its 2025 and 2026 results, and the 2026 weeks 1-6 EPA comparison (ADR-122). No
v3 number. Since nothing in the design is chosen, the seen seasons cannot bias it; the non-inferiority bar is the guard.

Earlier versions keep running live through the 2026 season unchanged; their reports label estimates after 2026-12-17 as
built on mixed play-by-play. History is never rebuilt under an existing version name.
"""

from __future__ import annotations

VERSION = "ratings-v3"
PBP_BUILD = "7"
FIT_SEASONS = tuple(range(2016, 2023))
VALIDATION_SEASONS = (2023, 2024, 2025)
RETROSPECTIVE_SEASON = 2026
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
FORWARD_GAMES = 40
