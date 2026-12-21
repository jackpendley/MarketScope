"""Pre-registered design for ratings-v1.3. Fixed on 2026-12-21 BEFORE any v1.3 parameter was fitted or any
v1.3 estimate computed or scored.

Why: MS-066 (design_ms066.py 4181a49; ADR-086) tested free advanced data for every position group. One
candidate passed its rule: OL-b, offensive linemen valued by a pass-protection plus-minus (2023-24 Δ margin
MAE -0.028, Δ log loss -0.0021 with an interval excluding zero; 2025 and 2026 -0.005 each; r = +0.41 with
a play-level on-field plus-minus). Nothing else passed.

Known before this design: everything in ADR-085 and ADR-086. 2023-24 has chosen v1.2's pieces and OL-b,
2025 is seen and 2026 was in every retrospective, so the honest test is forward only.

Model: ratings-v1.2 (design_v1_2.py, design_v1_2_timing.py; inputs, filters, QB settings, timing and news
unchanged) with one change: the offensive line's role in the memory-matched availability is b x m, m the
pass-protection multiplier exactly as MS-066's OL-b computes it (ms066.ridge_multiplier: ridge lambda 50,
opponent-defense-season effects, the previous two seasons plus the current one before the slot, m = clip(1
+ z/2, 0.25, 2) standardized within the window; linemen outside the window keep m = 1).

Fit: the game layer refitted by OLS on FIT_SEASONS (OL-b needs PFR's pressures, 2018 on; v1.2 was fitted on
2016-22, so v1.3's layer is fitted on fewer seasons, and the report says so). Margin-distribution scale and
the season simulation's game scale refitted as in v1.2.

Gates and display (v1.2's procedure):
1. Gate 1: the full walk-forward harness reproduces the fitted layer, and on 2023-24, paired against
   ratings-v1.2, Δ margin MAE <= 0 AND Δ log loss <= 0. Optimistic (OL-b was chosen there): it can stop
   v1.3, not prove it. 2025 and 2026 reported, labelled. If it fails, v1.3 is a published null.
2. Live: v1.3 estimates are written beside v1, v1.1 and v1.2 in every run; the site keeps its shown version.
3. Gate 2: once FORWARD_GAMES forward games have estimates from both v1.3 and the version then shown, made
   before kickoff, v1.3 becomes shown if Δ margin MAE <= MAX_D_MARGIN_MAE and Δ log loss <= MAX_D_LOG_LOSS
   against it. If v1.2's gate 2 and v1.3's both pass, the newer one is shown. One more check at
   REVIEW_GAMES games if it fails; a second failure retires v1.3 (its rows stay).
"""

from __future__ import annotations

VERSION = "ratings-v1.3"
FIT_SEASONS = tuple(range(2018, 2023))
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
FORWARD_GAMES = 40
REVIEW_GAMES = 100
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
