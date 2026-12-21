"""Pre-registered design for MS-067: player value (points and wins above replacement, win probability added) for
every position, 2016-2026. Fixed on 2026-12-21 BEFORE any player value below was computed, fitted or scored.
Scored under the evaluation protocol (evaluation_protocol.py, a9d5b45).

Why (Jack, 2026-12-21): "a strong understanding of each player's normalized value / win prob added / wins above
replacement value ... most accurate and comprehensive evaluation." MS-066 (ADR-086) found that position-specific
box-score multipliers mostly don't help, except the offensive line's pass-protection plus-minus. A full player-value
model asks a different question: what is each player worth in points, from who was on the field.

Already known: nflWAR (Yurko et al.) covers skill players only; PFF and SIS use proprietary charting; lineup plus-minus
(RAPM) on public participation data covers all 22 players but confounds linemen (starters rarely sit). Participation:
2016-22 NGS-sourced, 2023-25 FTN-sourced (CC-BY-SA, allowed since ADR-088), none for 2026 until after the season.
Points per win is roughly 30-35. Only coverage has been inspected, no values.

C1, lineup plus-minus (three stages, the NBA xRAPM recipe), per window of WINDOW seasons ending at season s:
- Plays: pass and run plays (qb_dropback or rush, no special teams), joined to participation's on-field players.
- Target: EPA per play (points); a second fit on WPA (wins). Controls: down, distance (capped at 20), field position
  (10-yard bins), score-time state (win probability bins), home.
- Stage 1: ridge with offense-player and defense-player columns (a defender's coefficient is EPA allowed, so negative
  is good), lambda chosen from LAMBDAS by 5-fold cross-validation grouped by game.
- Stage 2: the box-score model (C2) fitted to stage-1 values.
- Stage 3: ridge again, shrinking each player toward his C2 prior instead of zero (same lambda).
Units: a player's per-play value x his plays per game on the field = points per game above average. Replacement level
per position: the mean value of the players ranked below the top REPLACEMENT_RANKS[pos] x 32 by snaps that season
(nflWAR / SIS's idea). Points above replacement per game, and wins above replacement over a season = sum over games /
points per win, fitted as 1 / slope of team season wins on season point differential, 2016-25.

C2, box-score model (any season, 2026 included): per position group, weighted least squares of stage-1 per-play values
on per-play box-score rates, player-seasons with at least MIN_PLAYS plays on the field, fitted on 2016-22:
- QB: EPA and WPA per dropback, CPOE, sack rate, pressure-to-sack rate (PFR), QB-fault sacks (FTN, 2022+).
- RB: rushing EPA per carry, rush yards over expected (NGS), broken tackles, targets and receiving EPA per route.
- WR/TE: targets, air yards and receiving EPA per route proxy (per play on field), YAC over expected (NGS), drops,
  created receptions (FTN).
- OL: the pass-protection plus-minus multiplier (MS-066 OL-b), snap share, team pressure rate allowed.
- DL/LB: pressures, sacks, QB hits, tackles for loss, run stops, missed tackles (PFR, pbp).
- DB: targets, yards and EPA allowed per coverage play (PFR), interceptions and passes defensed.
- K/P: field-goal points over expected, punt EPA (no lineup value; C2 only, scaled directly in points).
Validation (reported): C2's correlation with C1 stage-1 values on the held-out FTN seasons 2023-25.

Point-in-time value for a game at time t (what the model may use):
v_i(t) = w x C2 rate over the previous 365 days before t + (1 - w) x the player's C1 stage-3 value from the window
ending the season before, w = n / (n + PRIOR_PLAYS), n = his plays on the field in that 365-day window; converted to
points per game above replacement with his recent plays per game. A player with no history: replacement level.

Reported (no rule):
- Year-to-year stability by position: correlation of consecutive seasons' values, players with MIN_PLAYS plays in both
  (PFF's overall 0.74 is the benchmark).
- Leaderboards by position, 2016-25: points per game above replacement, WAR, WPA per game.

C3, the model test (the rule): ratings-v1.2's availability term with value in points. Each non-QB player counts
(p - a) x v_i(t), v1.2's memory-matched absence (MS-064's learned share a, half-life 2) times his point value; one
feature, home minus away, replacing v1.2's four avail_mem_* features. Variant C3b also replaces v1.2's EPA-based QB term
with the expected starter's value minus the team's recent starters' value (reported). Rolling origin 2019-26 against
v1.2 refitted the same way. Kept for a new pre-registered version if pooled Δ margin MAE <= 0 AND Δ log loss <= 0;
called significant if the season-block interval of Δ margin MAE is below 0. The fitted weight is reported against its
expected value of -1 (a point of missing value should cost about a point).
"""

from __future__ import annotations

WINDOW = 3
LAMBDAS = (100.0, 300.0, 1000.0, 3000.0, 10000.0)
REPLACEMENT_RANKS = {"QB": 1, "RB": 2, "WR": 3, "TE": 1.5, "OL": 5, "DL": 4, "LB": 3, "DB": 4}
MIN_PLAYS = 200
PRIOR_PLAYS = 400
SEASONS = tuple(range(2016, 2026))
