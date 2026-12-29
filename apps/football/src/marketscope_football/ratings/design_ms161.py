"""Pre-registered design for MS-161: player value with corrected shrinkage, every public Next Gen Stats field that
describes a player, and routes. Fixed on 2026-12-28 BEFORE any corrected or extended value, weight or validation score
below was computed.

Why (Jack, 2026-12-28): "ensure we are utilizing/leveraging/integrating Next Gen Stats optimally and to the fullest" in
the positional and player value models, and rebuild route-based stats from free data where we can.

Seen so far (audit of MS-106's saved run and scratch checks of route counts; no value or score of this design):
- E1. Shrinkage constants (MS-106 B2) were estimated on 2016-18 for every feature, but PFR's advanced stats and Next
  Gen's rush yards over expected start in 2018. Seasons without data entered as zeros over real denominators. The
  pooled rates are about a third of the truth (QB pressure rate 0.084, really 0.231) and the made-up season gaps look
  like player differences, so k is far too small (QB pressure rate 17 dropbacks, really about 235; WR drops 49
  targets, really 500 or more). Small samples are therefore barely shrunk, and toward a wrong mean.
- E2. QB time to throw and aggressiveness were never used. Their denominator is named `ngs_att`, which in the frame
  holds rushing attempts; the report's deviation note says it was replaced by `ngs_pass_att`, but it was not.
- E3. FTN features (created receptions, QB-fault sacks; 2022+) were dropped for having no 2016-18 data.
- Unused public Next Gen fields: cushion, expected YAC, share of intended air yards; completion over expected, intended
  air yards, air yards to the sticks; stacked boxes, time behind the line, share of runs over expected.
- Routes: PFF's charted roles (Big Data Bowl 2023 edition, 2021 weeks 1-8) say a player on the field for a dropback
  ran a route on 99.8% (WR), 87% (TE) and 82% (RB) of plays. Participation gives on-field dropbacks 2016-25. From snap
  counts alone (all we have in season), a ridge on earlier seasons lands within a median 4% (WR), 7% (TE), 8% (RB).

VARIANTS. All use MS-106's plays, penalties, stage-1 targets, window, kappa, replacement and role rules unchanged.
- A, published: MS-106 exactly (must reproduce its saved values).
- B, corrected: E1 to E3 repaired. For a value of season s, each feature's (m, k) comes from the seasons with data
  from max(2016, first season with data) to max(s - 1, 2019); a feature with no data there, fewer than 20 player-seasons
  or reliability <= 0 is dropped for that s. A player-season before a feature exists is missing (the training mean),
  never zero. time_to_throw and aggressiveness use `ngs_pass_att`.
- C, extended: B plus NEW_FEATURES. Rates are shrunk by the same rule. Routes are on-field dropbacks for finished
  seasons (2016-25); for season-to-date features at a kickoff (every season) and for 2026 they are the in-season
  estimate, because participation is published only after a season. The estimate: a ridge per position, fitted on
  completed seasons 2017 to s-1, of on-field dropbacks over (snaps x team dropback share) on last season's same ratio
  (shrunk by 150 snaps), targets per such snap and its square root, carries per snap, and snap share.

VALIDATION, as MS-106 (R1, R3) and MS-113 (R4's wider panel).
- R1: team reconstruction, test seasons 2020-26, pooled mean squared error of offensive EPA per play from the
  snap-weighted sum of players' forecast quality; paired differences with season-block intervals.
- R1b: the same with the box-score model alone on season-to-date stats, team-games of weeks 10 on (what the site shows
  for the current season, when no lineups exist).
- R4: mean percentile by season WAR of All-Pro and Pro Bowl player-seasons 2016-25 (200+ plays); paired bootstrap.
- Reported: R3 year-to-year correlation by group; per group and class, the exposure-weighted correlation of the box-score
  prediction for season s (fitted before s) with the stage-1 target of s, 2020-25; the kept features and constants;
  ranks that move most in 2026.

DECISION.
- B corrects errors, so it replaces A unless it is shown to be worse: R1's 95% interval wholly above 0, or R4's wholly
  below 0.
- C must earn its place against the better of the two standing (B if it replaced A): R1 difference <= 0, R1b difference
  <= 0 and R4 difference >= 0.
- Whichever stands feeds the site's values, after Jack's yes. Nothing in the ratings model, props or paper rules
  changes: any use there is a separate registration. MS-113, MS-114, MS-156 and MS-158 used MS-106's values and keep
  their published results; the report says so.

Deviations are reported in the results ADR (ADR-169).
"""

from __future__ import annotations

from .design_ms106 import FEATURES as FEATURES_A

VARIANTS = ("A", "B", "C")
MIN_LAST_CONSTANT_SEASON = 2019
FIRST_CONSTANT_SEASON = 2016
MIN_PLAYER_SEASONS = 20
WEEK_LATE = 10
LEAN_SNAPS = 150.0
ROUTE_FIT_FROM = 2017
ROUTE_MIN_DROPBACKS = 20
ROUTE_GROUPS = ("WR", "TE", "RB")

# E2: the passing denominators.
_FIX = {"time_to_throw": ("ttt_x_att", "ngs_pass_att"), "aggressiveness": ("aggr_x_att", "ngs_pass_att")}
FEATURES_B = {g: [(n, *_FIX.get(n, (num, den))) for n, num, den in feats] for g, feats in FEATURES_A.items()}

_ROUTES = [("yards_per_route", "receiving_yards", "routes"), ("targets_per_route", "targets", "routes"),
           ("routes_per_team_dropback", "routes", "team_db")]
_REC = [("cushion", "cushion_x_tgt", "ngs_tgt"), ("expected_yac", "xyac_x_rec", "ngs_rec"),
        ("air_yards_share", "airshare_x_tgt", "ngs_tgt")]
NEW_FEATURES = {
    "QB": [("ngs_cpoe", "ngscpoe_x_att", "ngs_pass_att"), ("intended_air_yards", "iay_x_att", "ngs_pass_att"),
           ("air_yards_to_sticks", "sticks_x_att", "ngs_pass_att")],
    "RB": [("stacked_boxes", "box8_x_att", "ngs_att"), ("time_behind_line", "tlos_x_att", "ngs_att"),
           ("runs_over_expected", "roe_x_att", "ngs_att"), *_ROUTES],
    "WR": [*_REC, *_ROUTES],
    "TE": [*_REC, *_ROUTES],
}
FEATURES_C = {g: [*feats, *NEW_FEATURES.get(g, [])] for g, feats in FEATURES_B.items()}
