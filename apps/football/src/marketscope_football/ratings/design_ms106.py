"""Pre-registered design for MS-106: player value 2.0. Components, sample-size shrinkage and current role, for every
offensive and defensive position. Fixed on 2026-12-22 BEFORE any MS-106 value, penalty, shrinkage constant, fitted
weight or validation score below was computed. The plan in words is docs/PLAYER_VALUE.md.

Why (Jack, 2026-12-22, reviewing /players): Jaxson Dart ranks 6th among QBs after 2 games; Malik Willis 7th;
Kyren Williams 3rd among RBs after Blake Corum took his snaps; backups (Estime, Gainwell, Ty Johnson, Perine,
Ray Davis, Emmett Johnson) rank high; Alec Pierce shows 5 games when he played 2 this season; Darnell Washington
(a blocking TE) ranks low; offensive-line ranks look like team ranks rather than player ranks (Trent Williams,
Quenton Nelson and Penei Sewell are well down). He asked for the same review of the defense.

Seen so far (research_only/ms106_diagnostics.py, reports/ms106-diagnostics.md, exploratory): the named players'
MS-067b forecast values broken into their parts, their unshrunk box-score rates, and 2026 weekly snap shares. Also
known: MS-066/067/067b results (ADR-086, 091, 093), ratings-v1.4's failure (ADR-105), MS-066's research-only
pressure plus-minus check (reports/ms066-external-checks.md), and the AP All-Pro teams 2016-25
(all_pro_2016_2025.csv, transcribed before any MS-106 value existed). No value of this design has been computed.

The diagnosed defects, and what this design changes for each:
- D1 raw small-sample rates feed the box-score model -> every rate is shrunk toward its position mean by its own
  measured reliability (B2).
- D2 the forecast blend ignores how much evidence the prior holds, and its 365-day window mixes seasons -> a
  precision-weighted update of a window value by the current season (C2), and the current season only for stats.
- D3 role is a 365-day average of snaps -> expected snaps from recent games (C3).
- D4 one EPA plus-minus spreads a QB's value across the linemen who always play with him (and compresses QBs) ->
  three component models with structural zeros (linemen act on pass plays only through pressure), position-specific
  penalties chosen once on pooled seasons, and team-unit columns whose penalty cross-validation chooses (A).
- D5 blocking, coverage and penalties are missing -> pressure and run components, coverage stats, and penalties
  charged to the player (A, B).
- D6 replacement sits near average -> replacement from the backups who actually filled in, pooled over seasons (C4).
- D7 the board ranks per game when playing over 365 days -> season totals for this season, and a separate current
  view (D).

DATA (all free; licenses in data_licenses.py): play-by-play EPA from the pinned build the ratings read
(MARKETSCOPE_PBP_BUILD, ADR-122); play detail from the full nflverse play-by-play (no EPA: passer, rusher and target
ids, scrambles, penalties with the charged player, tackles); participation 2016-25 with was_pressure (2016-22
NGS-sourced; 2023-25 FTN Data via nflverse, CC-BY-SA 4.0, ADR-088); PFR advanced stats by week (2018+); Next Gen Stats
passing, receiving and rushing by week; FTN charting (2022+); PFR snap counts; OverTheCap contracts and nflverse draft
picks. 2026 has no participation until after the season.

A. COMPONENT PLUS-MINUS (lineup seasons 2016-25). Plays as MS-067 (dropbacks and designed runs with all 22 players).
Each model is a ridge regression with one coefficient per column, a per-class penalty, and MS-067's situation
controls (unpenalized), plus shotgun and no-huddle:
- PR, pressure: dropbacks with was_pressure recorded; y = 1 if pressured. Offense presence columns for QB, RB, TE
  and OL (receivers excluded); defense presence columns for every defender.
- PE, passing beyond pressure: every dropback; y = EPA; controls add was_pressure. Offense presence columns for QB,
  RB, WR and TE; a target column for the targeted RB, WR or TE; defense presence columns for LB and DB. Linemen on
  both sides are excluded: on pass plays they act through pressure (PR) or not at all.
- RU, designed runs (rush, not a scramble): y = EPA. Presence columns for all 22; a carrier column for the rusher.
- Every model also has an offense team-season column and a defense team-season column ("unit" columns).
- PEN, penalties (counted, not fitted): accepted penalties on plays that did not count (play_type no_play), charged
  to penalty_player_id. Their points are the play's EPA, from the player's side (an offensive player's penalty
  costs his offense the EPA; a defender's costs his defense). Rate per snap on his side, shrunk as B2.
- Penalty classes: (model, column kind, position group) for kinds presence, target and carrier, plus (model, unit).
  Grid LAMBDAS (units add UNIT_OFF, a penalty large enough to remove them). Chosen once by 5-fold cross-validation
  grouped by game on CV_WINDOW (2016-18, before every test season): every class starts at START_LAMBDA, classes
  visited in a fixed order, each set to the grid value with the lowest out-of-fold squared error given the others,
  CV_PASSES passes. The same penalties serve every season and window.
- Pressure to points: COST = the EPA difference between pressured and clean dropbacks, from a regression of dropback
  EPA on was_pressure and the situation controls, refitted on each fit's plays. A pressure coefficient b becomes
  -b x COST points per dropback (a defender's +b x COST).
- Stage 1: every model with zero priors (the box-score targets). Stage 3: priors from the box-score model (B).

B. BOX-SCORE MODEL (any season, 2026 included).
- B1 features per position group (FEATURES below), per player-season from weekly data: rates (numerator over
  denominator), plus role and market features: log draft pick (undrafted = pick 260), the cap share of the contract
  in force at the season's start (OverTheCap; none = 0), age at season start, log career snaps before the season,
  and last season's snap share.
- B2 shrinkage: each rate becomes (numerator + k x m) / (denominator + k), m = the group's pooled rate, k = the
  denominator at which the rate's split-half reliability (odd vs even weeks, Spearman-Brown corrected) is one half,
  estimated once on 2016-18 player-seasons. A rate with reliability <= 0 there is dropped.
- B3 targets: the stage-1 coefficient of each (model, kind, group) class from three-season windows ending in the
  season, for player-seasons with at least MIN_EXPOSURE plays of that kind. Weighted ridge (alpha 1, weights =
  exposure) of the target on standardized features, per class, fitted on 2018 to the season before the one predicted
  (so a test season never sees itself). Shrunk features feed stage 3 and every value below.

C. VALUES. Every value is in EPA points. A player's per-play value = (sum over components of coefficient x his
exposure to it, plus his penalty points) / his plays on the field, against average; "above replacement" subtracts C4.
- C1 season value, what he did: seasons 2016-25, one-season stage-3 fits toward the box-score priors of that season
  (the penalties of A, no new selection). 2026: the box-score model alone (B) with exposure from snap counts and the
  team's play mix, labeled as a box-score estimate. Season points above replacement = per-play value above
  replacement x plays; WAR = that / points per win (35.3, MS-067). Missed games add nothing.
- C2 forecast quality, point in time for a game at kickoff t in season s: per player,
  q = (kappa_g x n_w x prior + n_c x current) / (kappa_g x n_w + n_c), where prior = his stage-3 value from the
  window s-3 to s-1 (equal season weights, toward priors from season s-1's features), n_w = his plays in that window;
  current = the box-score model on his season-s stats before t, n_c = his season-s plays before t. A player with no
  window value takes the box-score model's role-and-market prediction (performance features at their means) as prior
  with n_w = ROOKIE_PLAYS. kappa_g from KAPPAS per group, chosen for each test season from earlier seasons only:
  the lowest play-weighted squared error of q at week 9 against the player's C1 season value, seasons 2019 to s-1
  (kappa 1 when there are none).
- C3 current value per game = (q - replacement) x expected plays; expected plays = an exponentially weighted mean of
  his plays in the games he played, half-life HALF_LIVES chosen once by next-game plays error on 2016-18.
- C4 replacement per group: MS-067b's fill-in rule (REGULARS, plays by non-regulars in games a regular missed),
  pooled over 2016-25 to one number per group: from C1 values for season value, from C2 values at the fill-in games'
  kickoffs for forecast and current value.

D. SITE (after the results): season view (2016-2026, this season to date) ranked by WAR among players with
MIN_RANK_PLAYS plays; current view ranked by current value among players who played in one of their team's last
RECENT_TEAM_GAMES games, showing role share and quality per 100 plays; components on each player page; games and
snaps always from the season shown, never a 365-day window.

VALIDATION. Compared with MS-067b (the site's values now): forecast values for R1 (MS-067b's blend per play,
player_values_v1_4.json); season values for R3 and R4 (season_values_ms067b.json).
- R1 (rule), team reconstruction out of sample: for each team-game of test seasons TEST_SEASONS, x_off = sum over the
  team's players of forecast quality (per play, against average) x his share of the team's offensive snaps in that
  game (snap counts), x_def the same for the opponent's defense; y = the offense's EPA per play in the game.
  y = a + b x_off + c x_def fitted on team-games of 2019 to s-1, scored on season s (rolling origin). Measure: pooled
  mean squared error. Delta = MS-106 minus MS-067b, paired by team-game, with a season-block bootstrap interval.
- R2 (reported): b and c (1 and -1 would mean values on the points scale), and the same score with a = league mean
  EPA per play, b = 1, c = -1 (no fitting).
- R3 (reported): year-to-year correlation of season value per play by group, players with MIN_RANK_PLAYS plays in
  both seasons, MS-106 beside MS-067b.
- R4 (rule), All-Pro panel: for each AP All-Pro (first or second team) player-season 2016-25 with MIN_RANK_PLAYS
  plays, his percentile by season WAR within his group and season (players with MIN_RANK_PLAYS plays). Measure: the
  mean percentile; Delta = MS-106 minus MS-067b, paired, bootstrap by player-season. Never a model input.
- R5 (reported): expected-plays error for each half-life, and against the 365-day average the site uses now.
- R6 (reported): the named players (NAMED) before and after, with their components.
- Decision: the site's values switch to MS-106 if R1's pooled Delta <= 0 AND R4's Delta >= 0. Otherwise MS-106 is
  published as a result, the site keeps MS-067b's values, and only the display changes in D that don't depend on the
  model (season games and snaps, cumulative ranking, recent-role expected plays) ship.
- Not in this study: the ratings model. Any use of MS-106 values in a ratings version is a separate pre-registration
  (ratings-v1.4's player term made estimates worse, ADR-105).

Deviations are reported in the results ADR.
"""

from __future__ import annotations

GROUPS = ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB")
MODELS = ("PR", "PE", "RU")
# Which position groups get columns of each kind in each model (offense groups first, then defense).
PRESENCE = {
    "PR": {"offense": ("QB", "RB", "TE", "OL"), "defense": ("DL", "LB", "DB")},
    "PE": {"offense": ("QB", "RB", "WR", "TE"), "defense": ("LB", "DB")},
    "RU": {"offense": ("QB", "RB", "WR", "TE", "OL"), "defense": ("DL", "LB", "DB")},
}
TARGET = {"PE": ("RB", "WR", "TE")}
CARRIER = {"RU": ("QB", "RB", "WR", "TE")}
LAMBDAS = (30.0, 100.0, 300.0, 1000.0, 3000.0, 10000.0, 30000.0)
UNIT_OFF = 1e9
START_LAMBDA = 3000.0
CV_WINDOW = (2016, 2017, 2018)
CV_FOLDS = 5
CV_PASSES = 2
SEED = 2026
WINDOW = 3
SPM_FIT_FROM = 2018
SPM_ALPHA = 1.0
MIN_EXPOSURE = 100
RELIABILITY_SEASONS = (2016, 2017, 2018)
UNDRAFTED_PICK = 260
ROOKIE_PLAYS = 300
KAPPAS = (0.25, 0.5, 1.0, 2.0)
KAPPA_WEEK = 9
HALF_LIVES = (1.0, 2.0, 3.0, 5.0, 100.0)
HALF_LIFE_SEASONS = (2016, 2017, 2018)
REGULARS = {"QB": 1, "RB": 2, "WR": 3, "TE": 2, "OL": 5, "DL": 4, "LB": 3, "DB": 4}
POINTS_PER_WIN = 35.3
VALUE_SEASONS = tuple(range(2016, 2027))
TEST_SEASONS = tuple(range(2020, 2027))
MIN_RANK_PLAYS = 200
RECENT_TEAM_GAMES = 3
BOOTSTRAP = 2000

# Box-score features per group: (name, numerator, denominator). Rates are shrunk (B2); denominators are per-player
# weekly sums. Exposure denominators: snaps = plays on his side; pass_snaps / run_snaps = his snaps x his team's
# dropback / designed-run share in that game; db = dropbacks; tgt = targets; car = carries.
FEATURES = {
    "QB": [("epa_per_db", "passing_epa", "dropbacks"), ("cpoe", "cpoe_x_att", "attempts"),
           ("sack_rate", "sacks_suffered", "dropbacks"), ("pressure_rate", "pressured", "dropbacks"),
           ("pressure_to_sack", "sacked_pfr", "pressured"), ("bad_throw_rate", "bad_throws", "attempts"),
           ("time_to_throw", "ttt_x_att", "ngs_att"), ("aggressiveness", "aggr_x_att", "ngs_att"),
           ("qb_fault_sacks", "qb_fault", "dropbacks"), ("rush_epa_per_snap", "rushing_epa", "snaps"),
           ("penalty_epa", "pen_epa", "snaps")],
    "RB": [("rush_epa_per_carry", "rushing_epa", "carries"), ("ryoe_per_att", "ryoe", "ngs_att"),
           ("yac_per_carry", "rush_yac", "pfr_carries"), ("broken_tackles", "broken_tackles", "touches"),
           ("carries_per_snap", "carries", "snaps"), ("targets_per_pass_snap", "targets", "pass_snaps"),
           ("rec_epa_per_target", "receiving_epa", "targets"), ("yac_oe", "yacoe_x_rec", "ngs_rec"),
           ("drops_per_target", "drops", "targets"), ("penalty_epa", "pen_epa", "snaps")],
    "WR": [("targets_per_pass_snap", "targets", "pass_snaps"), ("air_yards_per_pass_snap", "receiving_air_yards",
                                                                 "pass_snaps"),
           ("rec_epa_per_target", "receiving_epa", "targets"), ("rec_epa_per_pass_snap", "receiving_epa", "pass_snaps"),
           ("separation", "sep_x_tgt", "ngs_tgt"), ("yac_oe", "yacoe_x_rec", "ngs_rec"),
           ("drops_per_target", "drops", "targets"), ("broken_tackles", "rec_broken_tackles", "receptions"),
           ("created_per_target", "created", "targets"), ("rush_epa_per_snap", "rushing_epa", "snaps"),
           ("penalty_epa", "pen_epa", "snaps")],
    "OL": [("pass_pro", "olb_sum", "olb_games"), ("team_ybc", "team_ybc_x_snaps", "team_car_x_snaps"),
           ("team_pressure_rate", "team_press_x_snaps", "team_db_x_snaps"), ("snap_rate", "snaps", "team_plays"),
           ("penalty_epa", "pen_epa", "snaps")],
    "DL": [("pressures", "pressures", "pass_snaps"), ("hurries", "hurries", "pass_snaps"),
           ("qb_hits", "def_qb_hits", "pass_snaps"), ("sacks", "def_sacks", "pass_snaps"),
           ("tfl", "def_tackles_for_loss", "run_snaps"), ("tackles", "tackles_all", "snaps"),
           ("missed_tackle_rate", "missed", "tackle_att"), ("penalty_epa", "pen_epa", "snaps")],
    "DB": [("targets_allowed", "def_targets", "pass_snaps"), ("yards_allowed", "yards_allowed", "pass_snaps"),
           ("air_yards_allowed", "air_completed", "pass_snaps"), ("yac_allowed", "yac_allowed", "pass_snaps"),
           ("rating_allowed", "rating_x_tgt", "def_targets"), ("ints", "def_interceptions", "pass_snaps"),
           ("passes_defended", "def_pass_defended", "pass_snaps"), ("tackles", "tackles_all", "snaps"),
           ("missed_tackle_rate", "missed", "tackle_att"), ("blitz_rate", "blitzes", "pass_snaps"),
           ("penalty_epa", "pen_epa", "snaps")],
}
FEATURES["TE"] = FEATURES["WR"] + [("run_snap_share", "run_snaps", "snaps")]
FEATURES["LB"] = FEATURES["DL"] + [c for c in FEATURES["DB"] if c[0] in ("targets_allowed", "yards_allowed",
                                                                            "rating_allowed", "blitz_rate")]
ROLE_FEATURES = ("log_draft_pick", "contract_cap_pct", "age", "log_career_snaps", "prev_snap_share")

NAMED = ("Jaxson Dart", "Malik Willis", "Kyren Williams", "Blake Corum", "Emmett Johnson", "Kenneth Walker III",
         "Audric Estime", "Kenny Gainwell", "Ty Johnson", "Samaje Perine", "Ray Davis", "Alec Pierce",
         "Darnell Washington", "Dalton Kincaid", "Trey McBride", "Brock Bowers", "Isaiah Likely", "Tucker Kraft",
         "Trent Williams", "Quenton Nelson", "Penei Sewell", "O'Cyrus Torrence", "Patrick Mahomes", "Josh Allen")
