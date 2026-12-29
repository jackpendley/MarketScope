"""Pre-registered design for ratings-v5 (MS-162): ratings-v3 with its own weight for an expected change of starting
quarterback and a first-start term. Fixed on 2026-12-28 BEFORE any v5 parameter was fitted or any v5 estimate computed
or scored.

Why (Jack, 2026-12-27/28): "who the starting quarterback is strongly affects the results of the game ... let's look
into this to ensure we are properly valuing the starting quarterbacks in matchups"; on MS-157's result, a new version
with a heavier QB weight and a lower rating for first starts, "yes if you recommend".

Known before this design: MS-157 (ADR-164), on ratings-v1.1 and v3, 2023-26 (2026 through week 16):
- Q1: in anticipated QB changes the residual rises +1.36 / +1.42 points per point of the model's QB contribution
  (intervals -0.13 to +2.60 and -0.32 to +3.16, no claim).
- Q2: a debuting team's mean residual -2.00 / -1.63 points, 2016-26 (intervals include 0, no claim).
- Q3: per point of the model's QB contribution the close moves +0.54 / +0.71 points further than the model.
- Q4: in team-games with a change of starter, the model expected someone else 48% / 39% of the time.
So 2023-26 is seen for the QB question; the idea comes from it. No v5 number.

Why not simply a heavier weight. The QB weight is one OLS weight over every game. Where the model's expected starter
is wrong (an in-game injury, a benching, a late scratch), the feature is noise, and noise pulls an OLS weight toward 0.
MS-157's Q1 kept only games where the expected starter was right, picked with hindsight, so its slope above 0 is what
that pull predicts even if the pooled weight is right for the games as a whole. A heavier weight everywhere would be
wrong exactly where the model doesn't know who starts. What the model knows before kickoff is whether it expects a
change: its expected starter differs from the team's previous starter (an Out, a reserve list, a new QB1 on the
chart). Those changes come from news and are the ones a weight of their own can value; the same QB starting again
leaves the feature small (rating drift against the team baseline) and noisier.

Model: ratings-v3 exactly (design_v3.py; v3's fitted filters, special teams, luck and QB layer from params_v3.json,
unchanged: the QB ratings, their memories and replacement level, the R6 starter rule, inactives, memory-matched
availability, the QB-head coach pairing, news, timing), with its game layer's qb feature split in two and one feature
added. Per team side (home minus away, as v3):
- qb_change = v3's QB side term (league dropbacks x (E[starter rating] - team baseline)) when the expected starter
  (exp_qb) is not the team's previous starter (prev_qb, which carries across seasons: a team's first game counts
  as a change only if exp_qb differs from the previous season's last starter), else 0. No previous starter = same.
- qb_same = v3's QB side term otherwise. qb_change + qb_same = v3's qb feature exactly.
- qb_debut = p_exp x 1[exp_qb has no earlier start] + (1 - p_exp) x 1[alt_qb has no earlier start]. An earlier
  start = he was the actual starter (the QB who took the team's first dropback, as the starter tables define it) of
  any game that kicked off before this one, DEBUT_HISTORY_FROM onward (1999-2011: a committed list of the QBs who
  started then, derived once from nflverse play-by-play the same way; then the starter table). Only completed games
  count, so it is known before kickoff. An unknown expected starter counts 0. Its weight is in points per first
  start: the drop beyond the replacement-level rating the QB layer already gives.

Fit: v3's game layer refitted jointly by OLS on actual margins on FIT_SEASONS (2016-22, recorded walk-forward
features) over v3's features with qb replaced by qb_change and qb_same, plus qb_debut; the margin distribution's
scale and the season simulation's game scale refitted as in v1.2/v3. No prior or constraint on any weight. Reported
beside it: HC1 standard errors and v3's layer.

Research comparison (reported only, never a candidate; CLAUDE.md football rule 7 keeps market inputs out of the
model): ratings-v5m, v5 with the weights of qb_change, qb_same and qb_debut taken from an OLS of the close (nflverse
closing home margin) on v5's features on 2016-22, the rest refitted on actual margins less those terms. The close
estimates the same weights with much less noise if it is unbiased given the model's features. Scored on the same
periods as v5, against v3 and v5.

Decision (paired by game, walk-forward, actual results, against ratings-v3 in the same build):
1. Gate 1: the harness reproduces the fitted layer, AND on VALIDATION_SEASONS (2023-24) Δ margin MAE <= 0 and
   Δ log loss <= 0, AND on RETROSPECTIVE_SEASON (2026 to date, rebuilt from final files) the same. Both periods are
   optimistic (MS-157 saw them); the weights come from 2016-22 only. 2025 is reported, labeled seen. The reference
   is v3, the same build and the same model less the change; the shown version (ratings-v1.1, another build) enters
   at gate 2, as with ratings-v4. Reported also, per period: games with an expected change (either team) and games
   with a first start as subsets; v5's residual slope on its QB contribution in MS-157's anticipated changes
   (P_EXPECTED), 2023-26, beside v3's; every season 2016-26 (2016-22 in-sample).
2. If gate 1 passes: v5 runs live as a candidate beside v1.1, v1.2 and v3 (the site keeps its shown version); gate 2
   at FORWARD_GAMES forward games against the shown version with v3's bounds (MAX_D_MARGIN_MAE, MAX_D_LOG_LOSS); one
   review at REVIEW_GAMES if it fails, then retirement. Each gate-2 report adds the forward expected-change games.
3. If gate 1 fails: v5 is a published null; its params and simulation files are removed, as with v1.3, v1.4, v4.

Deviations are reported in the results ADR (ADR-170).
"""

from __future__ import annotations

VERSION = "ratings-v5"
RESEARCH_VARIANT = "ratings-v5m"
PBP_BUILD = "7"
FIT_SEASONS = tuple(range(2016, 2023))
DEBUT_HISTORY_FROM = 1999
QB_FEATURES = ("qb_change", "qb_same", "qb_debut")
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
P_EXPECTED = 0.5  # MS-157's anticipated change (reported subset)
FORWARD_GAMES = 40
REVIEW_GAMES = 100
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
