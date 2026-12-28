"""Pre-registered design for MS-157: are starting quarterbacks valued properly in the game model? Fixed on 2026-12-27
BEFORE any MS-157 quantity below was computed.

Why (Jack, 2026-12-27): "who the starting quarterback is strongly affects the results of the game ... Will Howard
started his first game today and threw 4 picks! Let's look into this to ensure we are properly valuing the starting
quarterbacks in matchups."

How the model values a starter now (qb.py, ADR-036): the QB term = league dropbacks per game x (the expected
starter's rating - the team's QB baseline), home minus away, times the fitted weight (ratings-v1.1 0.54; ratings-v3
0.87, ADR-126). A rating is a shrunk, time-decayed adjusted EPA per dropback; a first-time starter starts at the
fitted replacement level (v1.1 -0.106, v3 -0.090 per dropback, fitted on 2013-22 debuts).

Known before this design: ADR-036, ADR-080 (MS-063: the QB-head coach pairing), ADR-091/093 (MS-067b's C3b: player
value as the QB term fails), ADR-103 (MS-078), ADR-126 (v3's weight 0.87). One game seen: 2026 week 16, Carolina at
Pittsburgh, Howard's first start (v1.1's QB term about -1.1 points; Pittsburgh lost 6-16 against a +3 close). No
MS-157 number.

DATA: each version's walk-forward recorded feature matrix (v1.1: study_matrix.v11_matrix in the default build; v3:
v1_2.recorded_matrix with params_v3.json in the nflfastR 7.0 build), its margin, and its expected-starter table
(rule R6: exp_qb, alt_qb, p_exp, prev_qb, actual_qb per team-game); nflverse results and closing lines (home margin).
SEASONS 2016-2026 (2026 to date). The QB contribution = the version's qb weight x its qb feature (home minus away).

Definitions (per team-game; a game qualifies if either team qualifies):
- Change: the actual starter differs from the team's previous starter (prev_qb).
- Anticipated change: a change where the version's expected starter (exp_qb) is the actual starter and p_exp >=
  P_EXPECTED: the model knew who would start, so the residual measures how it valued him, not who it expected.
- First start: the actual starter (the team's passer with the most dropbacks, as the starter tables define it) has
  no earlier start in those tables, which begin in FIRST_START_FROM (the filter's burn-in). A veteran whose last
  start was before 2012 would count as a first start; their number is reported.
- Residual = actual home margin - the version's expected home margin. Team-perspective quantities multiply by +1
  for the home team and -1 for the away team.

Q1 (rule, one per version). Games with an anticipated change, seasons RULE_SEASONS (after the 2016-22 fit): OLS slope
b of the residual on the QB contribution. b = 0: the QB term is the right size; b > 0: changes matter more than the
model says (it under-values the starter gap); b < 0: less. Claim of under-valuation: b > 0 with the game-bootstrap
interval excluding 0, after Holm over the family {Q1 v1.1, Q1 v3, Q2 v1.1, Q2 v3} at FAMILY_ALPHA. The
season-block interval is reported beside it (coarse with four seasons).

Q2 (rule, one per version). Team-games that are a first start, seasons 2016-2026: the mean team-perspective
residual of the debuting team. Claim of over-rating debuts: mean < 0 with the game-bootstrap interval excluding 0,
Holm as above. 2016-22 is labeled in-sample (the weights were fitted there, but on all games, not on debuts; the
replacement level was fitted on debut EPA, not on margins).

Reported (no rule):
- Q3, the market: in Q1's games, the slope of (close - model) on the QB contribution (does the close move more
  than the model for the same change: > 0 yes) and of (actual - close) on it (is the close's own price right: 0).
  In Q2's games, the debuting team's mean (actual - close).
- Q4, who starts vs how much he's worth: in games with any change, the residual when the expected starter was
  wrong against right, and the share of games where the expected starter didn't start.
- Q5, the size of a starter's term: for each season, the QB contribution's distribution in games where a team's
  rating gap was in the top tenth; the biggest swings named (starter, team, points), beside the close-to-open move
  where an opener exists (AusSportsBetting, local).
- Power: the minimum detectable slope (80%, two-sided 5%) for Q1's sample, and the detectable mean for Q2's.

What follows from a claim: a ratings version with a larger QB weight or a lower debut level is a new
pre-registration (gate 1 against the shown version), not a change to any frozen version.

Deviations are reported in the results ADR.
"""

from __future__ import annotations

SEASONS = tuple(range(2016, 2027))
RULE_SEASONS = (2023, 2024, 2025, 2026)
FIT_SEASONS = tuple(range(2016, 2023))
P_EXPECTED = 0.5
FIRST_START_FROM = 2012
FAMILY_ALPHA = 0.05
BOOTSTRAP = 2000
SEED = 2026
TOP_SHARE = 0.10
VERSIONS = ("ratings-v1.1", "ratings-v3")
