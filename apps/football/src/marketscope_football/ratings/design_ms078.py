"""Pre-registered design for MS-078: should the rating filters learn less from games a team's established QB
didn't start? Fixed on 2026-12-21 BEFORE any quantity under this design (a weighted filter, a chosen weight, a
feature or a score) was computed. Scored under the evaluation protocol (evaluation_protocol.py, a9d5b45).

Why (Jack, 2026-12-21, after MS-077): MS-077's diagnostics (ADR-099, exploratory) listed seven champions whose last
regular-season game was started by someone other than their main QB, all seven ranked outside our top 3 at the end
of the regular season. The unit filters learn from every team-game in full, so a backup's game (rest or injury)
moves the team's offense rating and its opponent's defense rating like any other game. The QB layer already
corrects the game estimate when the starter returns (its baseline tracks the QBs behind the recent passes), but the
displayed rating (AdjEM, units only) does not. Jack decided the champion lens is evaluation only (ADR-099): this
candidate earns a place only by improving estimates on all games.

Known before this design (exposure only, no outcome; computed 2026-12-21 from nflverse's schedule QB fields, which
are sometimes projections): the last regular-season game was started by someone other than the season's most
frequent starter for 30% of all team-seasons 2003-25 (223 of 736), 27% of playoff teams (78 of 288) and 30% of
champions (7 of 23). Champions are not unusual on this exposure, which weakens the lead.

Exposure (from play-by-play, after the game; using a completed game's own participation to weight its observation
is not a feature of that game, rule 2): an offense's team-game is exposed when its starter (load_pbp_starters: the
first QB to drop back) is not the team's established starter: the QB who started the most of the team's previous
RECENT_STARTS games (across seasons; ties go to the most recent starter). A team's first game in the data is not
exposed. Variants (one family, Holm):
- K1: every exposed team-game.
- K2: exposed team-games in the last REST_WEEKS weeks of the regular season only (rest and late injuries, the
  champion-lens scenario).

Treatment: an exposed team-game's unit observations (pass, rush, success, points per drive) enter the filters with
their effective count n divided by KAPPA (observation variance times KAPPA), for both units the observation updates
(the offense and the opposing defense). Special teams, pace, the QB layer and every frozen ratings-v1.1 parameter are
unchanged. KAPPA = 1 is ratings-v1.1.

Choice of KAPPA, nested (no test-season data): for each test season s, the value in KAPPAS with the highest summed
log predictive density of the unit filters' observations (Engine.observe) in seasons FIRST_FIT_SEASON .. s-1, the
filters replayed from BURN_IN_FROM as always. Ties go to the smaller KAPPA.

Rule (rolling origin 2019-26, every game, against ratings-v1.1 refitted the same way): for each test season s, the
game layer is refitted by OLS on FIRST_FIT_SEASON .. s-1 for both the reference and the candidate, with the
reference's and the candidate's own features, and season s is scored walk-forward. A variant is kept for a new
pre-registered ratings version if pooled delta margin MAE <= 0 AND delta log loss <= 0. Significance: the
season-block interval of delta margin MAE below 0, Holm across {K1, K2}. 2025 and 2026 labeled; every result also
without them.

Power (the standing rule): MS-064's paired interval (570 games, half-width 0.057) implies a per-game SD of about
0.70 points for a filter-level change; on about 2,150 test games the standard error is about 0.015 and the smallest
delta margin MAE the season-block rule can detect at z 2.33 is about 0.035 points. An effect smaller than that is
likely to be reported as a null. It is registered anyway because the answer decides how the displayed rating treats
backup-QB games.

Reported (no rule): the chosen KAPPA by test season; the share of exposed team-games by variant and season;
MS-077's D1 (the champion's rank at the end of the regular season and after the Super Bowl, 2016-25) under each
variant with its 2026 KAPPA, beside ratings-v1.1's.

Not in this design: other rested starters (no point-in-time rest flag exists before kickoff for non-QBs), the QB
layer's baseline (left as ratings-v1.1's even though it counts exposed dropbacks), and any change to the site.
Deviations are reported in the results ADR.
"""

from __future__ import annotations

RECENT_STARTS = 4
REST_WEEKS = 2
KAPPAS = (1.0, 1.5, 2.0, 3.0, 5.0, 10.0)
VARIANTS = ("K1", "K2")
