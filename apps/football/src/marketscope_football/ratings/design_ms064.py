"""Pre-registered design for MS-064: long absences and returns. Does the availability layer forget a
missing starter before the ratings have learned he's gone? Fixed on 2026-12-20 BEFORE any feature
below was computed, fitted or scored, and before any historical residual by absence length was looked at.

Why (Jack, 2026-12-20): the matchup injuries view (MS-061) shows Puka Nacua (WR, 91% of snaps, on
injured reserve for four games) at 0.0 points and Penei Sewell (T, on IR) at -0.26. "These are
absolutely key players that make a significant difference when they are active and inactive."

Already known before this design (so not evidence for it):
- ratings-v1.1's availability layer (ADR-037, unchanged in v1.1) counts a player through his mean snap
  share over the team's last RECENT_GAMES = 3 games, with 0 for games he missed. A player out for
  three games counts 0, and one out for one or two games counts at a third or two thirds of his role
  (Sewell: 0.39 of a starter). Returning players are not credited (a documented asymmetry). ADR-037's
  reason: "by then the filter's ratings reflect the team without the player".
- Whether they do is the question. The rating filters move slowly within a season: weekly process
  variance is small next to one game's observation noise (params_v1_1.json; e.g. pass offense
  q_week 1.5e-4 against sigma2 / dropbacks of about 0.07), so one game moves a unit by a few percent
  of the surprise, plus the larger early-season uncertainty. That is a property of the fitted
  parameters, not of any outcome. No residual has been computed by absence length.
- MS-063 (pre-registered, d1bfbde) adds a count of regular starters out, including long absences, on
  top of v1.1. MS-064 instead changes how each absence is counted; both are reported, and a later
  version would be pre-registered from whatever passes.

Part A, memory-matched availability (the candidate). For a team-game and each non-QB player who has
played for the team this season:
- role b = his mean snap share over his last BASE_GAMES games played for the team this season (his
  role when active, so a missed game no longer dilutes it);
- p = his probability of missing this game, exactly as ratings-v1.1 computes it (report status,
  reserve list, departure);
- learned a = sum over the team's earlier games this season after his first appearance, of
  w_k x (1 if he missed game k), with w_k = (1 - r) r^(k-1), k = 1 the most recent game, r = 2^(-1/h):
  the share of the team's rating already learned from games without him (h = half-life in games);
- his term = b x (p - a): positive while the ratings haven't caught up with an absence, negative when
  he returns from one they have partly learned (a return credit), about 0 once learned and still out.
Features avail_mem_<group> = sum of terms for ol, skill, front7, db (RB stays out, as MS-032 decided),
home minus away. They REPLACE v1.1's four avail_* features in the game layer (OLS, 2016-22, the
recorded walk-forward feature matrix as in MS-032; filters, QB layer and everything else unchanged).
h is chosen from HALF_LIFE_GRID by in-sample (2016-22) margin MAE, the QB layer's method. h = inf means
nothing is ever learned within a season (a = 0): every absence counts in full until he returns.
"""

from __future__ import annotations

import math

BASE_GAMES = 3
HALF_LIFE_GRID = (2.0, 4.0, 6.0, 8.0, 12.0, 16.0, math.inf)
STARTER_SHARE = 0.5
LONG_ABSENCE = 4  # consecutive team games missed, for the reported subsets

PART_A_RULE = """
Adopted for a future pre-registered version only if, on 2023-24 (walk-forward, paired by game against
ratings-v1.1), Δ margin MAE <= 0 AND Δ log loss <= 0 (point estimates; 95% game-bootstrap intervals
reported). One candidate, its half-life chosen in-sample, so no multiplicity correction.
Also reported, not part of the rule:
- each group weight with its HC1 t on 2016-22, and the in-sample MAE for every h in the grid;
- the same comparison restricted to games where either team has a regular starter (b >= STARTER_SHARE)
  who has missed LONG_ABSENCE+ consecutive team games or returns this game after missing 3+;
- the variant without the return credit (term floored at 0), to separate the two halves;
- 2025 (seen: ratings-v1's one-time test season) and 2026 to date (retrospective), labelled as such.
"""

PART_B = """
Part B, the diagnostic (reported whatever Part A finds): ratings-v1.1's walk-forward residual, actual
margin minus model margin from the team's side, 2016-24, for team-games with a regular starter (non-QB,
b >= STARTER_SHARE) out, by how many consecutive team games he had missed before this one (0, 1-2,
3-5, 6+), weighted by his role b, and for the first two games after a return from 3+ missed. If the
layer forgets too soon, residuals turn negative past the window (the model too kind to the team without
him) and positive after a return. Team-game bootstrap 95% intervals (2,000 resamples, seed 2026).
Descriptive: Part A is the test.
"""

PART_C = """
Part C, returns from injured reserve (descriptive, for the injuries view; not a model input):
for each player-week on injured reserve (R01, or R48 designated to return) whose team plays that week,
did he play the team's next game (any snap)? Rates by games missed relative to the minimum (not yet
eligible / first eligible game / 1-2 games past / 3+ past), designated or not, regular starter or not,
under the 4-game minimum (2022 on; 2016-19 eight-week designations and 2020-21 three-game minimums
reported separately). Wilson 95% intervals. The view may show these as "of players in his situation,
x% played the next game", never as a forecast for the player.
"""
