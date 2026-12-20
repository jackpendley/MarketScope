"""Pre-registered design for MS-065: do usage shares find the skill players who matter better than snap
shares do? Fixed on 2026-12-20 BEFORE any feature below was computed, fitted or scored.

Why (Jack, 2026-12-20): "Puka Nacua and Penei Sewell ... are absolutely key players that make a
significant difference when they are active and inactive." ratings-v1.1 values a missing non-QB by
his snap share and position group only (ADR-037), so a 91%-snap WR1 counts the same as any 91%-snap
receiver. MS-064 (ADR-080) changed how long an absence counts, not how much a player is worth.

Already known before this design (so not evidence for it):
- v1.1's skill weight (WR/TE) is -0.88 points per missing full-time starter in snap-share units
  (ratings-v1 -0.90, ADR-037's first fit -0.84); MS-064's refit with its own features gave -0.56 to
  -0.68 (t -1.2 to -1.7).
- RB absence by snap share was dropped from ratings-v1 (MS-032: t -1.8, no 2023-24 gain).
- Free data has usage for skill players (nflverse weekly player stats: targets, carries) but nothing
  comparable for linemen or defenders, so this study is limited to WR, TE and RB.
- No target or carry share has been computed for any player or game in this project.

Definitions (point in time, ratings-v1.1's availability window, so usage replaces snaps and nothing
else changes):
- Target share of a WR/TE in a team-game = his targets / the team's targets (regular and postseason
  games, nflverse weekly player stats). Touch share of an RB = (carries + targets) / the team's
  (carries + targets) by RBs and everyone else.
- Recent usage = the mean over the team's previous RECENT_GAMES = 3 games this season, 0 for games he
  missed (exactly v1.1's recent snap share, with usage in place of snaps).
- P(miss): v1.1's (report status, reserve list, departure).

Part A, candidates (each tested on its own against ratings-v1.1; recorded walk-forward matrix, OLS on
2016-22, 2023-24 paired):
- Q (skill by targets): avail_skill = sum of P(miss) x recent target share, REPLACING v1.1's snap-based
  avail_skill. Kept if 2023-24 Δ margin MAE <= 0 AND Δ log loss <= 0 (a re-measurement of an existing
  feature: v1.1's correction rule without its tolerance, not the new-factor t rule).
- R (RBs by touches): avail_rb = sum of P(miss) x recent touch share, ADDED to v1.1. Kept under MS-032's
  rule for new factors: 2016-22 coefficient negative with |t| >= MIN_T (HC1), AND 2023-24 Δ margin MAE
  <= 0 AND Δ log loss <= 0.
Two candidates, two rules; Holm-adjusted p-values for the in-sample t-tests are reported.

Also reported, not part of the rules:
- the skill coefficient's t under snaps and under targets (which measure carries more signal in-sample);
- Q in the 2023-24 games where either team has a WR/TE with a recent target share >= HIGH_SHARE out;
- 2025 (seen) and 2026 to date (retrospective), labelled;
- for the 2026 week-16 games, what Q's fitted weight implies for the receivers out (e.g. Nacua), as an
  illustration of the scale, not a test.
"""

from __future__ import annotations

RECENT_GAMES = 3
HIGH_SHARE = 0.2
MIN_T = 2.0
