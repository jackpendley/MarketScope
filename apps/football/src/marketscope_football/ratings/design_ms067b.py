"""Pre-registered design for MS-067b: two values for every player, a season value (what he did) and a forecast value
(what to expect), plus the QB model test MS-067 promised but never computed. Fixed on 2026-12-21 BEFORE any season
value, forecast value or model score below was computed. Scored under the evaluation protocol (evaluation_protocol.py,
a9d5b45).

Why (Jack, 2026-12-21): MS-067 put the best QB at about 1.3 WAR and Tagovailoa second in 2025. The QB diagnostics
(ADR-091 amendment, research_only/ms067_qb_diagnostics.py, exploratory) showed:
- MS-067's values are forecast-scale. Out of sample (previous-season values) a within-season QB change moved the offense
  by about the predicted amount (slope 0.93, 0.21 to 1.81); in-sample the move was 3.7x the window values' difference.
- Cross-validation prefers a lighter penalty for QBs (300) and the registered 3000 for every other group.
- Replacement level sits near average because backups are shrunk toward zero.
- The three-season window weights seasons equally, so a strong 2024 carried Tagovailoa's poor 2025.
- Variant C3b was promised as a reported result and never computed.
Seen so far: those diagnostics only (2023-25 for the penalty check, 2016-25 for the QB changes). No season value,
forecast value, replacement level or model score under this design.

Shared with MS-067 (unchanged, ms067.py at 94d7824): plays and lineups (2016-25 participation; 2023-25 FTN Data via
nflverse, CC-BY-SA 4.0), EPA target, situation controls, the box-score model C2 and its features, points per win
(fitted 2016-25), the point-in-time blend with C2's 365-day rates (w = n / (n + 400)), units (per-play value x plays
per game on the field = points per game; WAR = sum over games / points per win).

A. Season value (descriptive; seasons 2016-25):
- One-season ridge (window of one season) toward each player's C2 prior, with a penalty per position group chosen by
  5-fold cross-validation grouped by game within that season. Grid SEASON_LAMBDAS; coordinate search starting with
  every group at 3000, visiting GROUPS in order, setting each group's penalty to the grid value with the lowest
  out-of-fold squared error given the others, CV_PASSES passes. Offense and defense columns of a group share its penalty.
- Replacement level per group and season, from actual backups: a team's regulars at a group are its top
  REGULARS[group] players by plays on the field that season. Fill-in plays are plays at that group by non-regulars in
  games where at least one of the team's regulars did not play. Replacement = the fill-in-play-weighted mean season
  value of those non-regulars, league-wide (a group-season with fewer than MIN_FILL_IN_PLAYS fill-in plays uses the
  mean of the players ranked below REPLACEMENT_RANKS x 32, MS-067's rule).
- 2026 (no lineups until after the season): the box-score model's value, labeled as a box-score estimate.
- Validation (reported, applied as stated, no rescaling after the fact):
  V1, scale: the in-sample within-season QB-change slope (diagnostics check 4 with season values). The season value is
  called "on the points scale" if its 95% interval (team-season bootstrap) contains 1; otherwise it is published with
  the slope stated beside it.
  V2, year-to-year correlation by group; V3, Tagovailoa's and Mahomes's 2025 ranks (Jack's two examples).

B. Forecast value (what the model may use; point-in-time):
- Window: seasons s-3 to s-1 for a test season s, each play weighted DECAY ** (s - 1 - season) (the most recent season
  weight 1), ridge toward C2 priors fitted on earlier seasons as in MS-067, one penalty LAMBDA for all players.
- (DECAY, LAMBDA) from FORECAST_DECAYS x FORECAST_LAMBDAS, chosen separately for every test season s (nested, no
  test-season data): the pair with the lowest squared error predicting each play's EPA in seasons t = 2018 ... s-1 from
  the window ending t-1 (players without a value at replacement; controls refitted on the window). MS-067's choice is
  DECAY 1, LAMBDA 3000.
- Replacement: the fill-in rule of A applied to the window values.
- Point-in-time blend with C2's 365-day rates and the conversion to points per game: as MS-067.

C. Model test (the rule), rolling origin 2019-26 against ratings-v1.2 refitted the same way:
- C3: MS-067's availability term with forecast values: each non-QB player counts (p - a) x v_i(t), one feature, home
  minus away, replacing v1.2's four avail_mem_* features.
- C3b: v1.2's QB term ("qb") replaced by qb_value = the expected starter's forecast value minus the mean forecast value
  of the team's starting QBs (most dropbacks) in its previous RECENT_STARTS games, in points per game, home minus away.
  The expected starter is v1.2's (depth chart, inactives, lead 75 minutes). Expected weight about +1.
- Each variant is kept for a new pre-registered version (ratings-v1.4) if pooled delta margin MAE <= 0 AND delta log
  loss <= 0. Significance: the season-block interval of delta margin MAE below 0, Holm across {C3, C3b}.
- Reported (no rule): fitted weights by test season; C3 with MS-067's values beside it; both variants together.

D. Site (after the results, labeled): each player's season value and forecast value side by side, points per game
above replacement and WAR, with the CC-BY-SA notice for FTN-derived values; the injuries view keeps forecast value.

Deviations are reported in the results ADR. MS-067's registered result (ADR-091) stands unchanged.
"""

from __future__ import annotations

GROUPS = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")
SEASON_LAMBDAS = (100.0, 300.0, 1000.0, 3000.0, 10000.0)
CV_PASSES = 2
REGULARS = {"QB": 1, "RB": 2, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "DB": 4}
MIN_FILL_IN_PLAYS = 500
FORECAST_DECAYS = (1.0, 0.75, 0.5, 0.25)
FORECAST_LAMBDAS = (1000.0, 3000.0, 10000.0)
RECENT_STARTS = 4
TEST_SEASONS = tuple(range(2019, 2027))
