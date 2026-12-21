"""Pre-registered design for MS-066: player value for every position group, from free advanced data. Fixed
on 2026-12-21 BEFORE any candidate below was computed, fitted or scored.

Why (Jack, 2026-12-20): "all players/position groups should use relevant advanced stats so their value is
most accurate across the project ... Next Gen Stats specifically ... try to find stronger data for
offensive linemen and any other potential weaker points." Plan: workstream 3 of the approved plan.

Already known (so not evidence for this design):
- ratings-v1.2 (design_v1_2.py) values a missing non-QB by role b (his share over his last three games
  played: snap share; WR/TE target share, MS-065) times a fitted group weight, with memory-matched
  absences (MS-064). Within a group, nothing distinguishes a good player from a poor one at the same role.
- MS-065: WR/TE target share beat snap share, barely (-0.006); RB touch share failed (t -1.4).
- Free sources and licences (ADR-085, docs/DATA_SOURCES.md): nflverse player stats, ff_opportunity and
  contracts (OverTheCap) and snap counts; Next Gen Stats via nflverse (model input only); PFR advanced
  stats 2018+ (model input only). FTN charting and 2023+ participation are research only.
- Only schemas and coverage have been inspected (columns, first season), no values.

Common rules:
- Window: every candidate and its baseline are fitted on 2018-22 (PFR advanced stats start in 2018), with
  v1.2's layer refitted on the same window, and validated on 2023-24. 2025 (seen) and 2026
  (retrospective) are reported, labelled.
- Base: ratings-v1.2's recorded walk-forward feature matrix (v1_2.py), each candidate changing one thing.
  If v1.2 failed its gate 1, the base is ratings-v1.1 (its matrix, study_matrix.v11_matrix).
- Point in time: a player's metric uses only his games before the game being estimated, over the previous
  WINDOW_DAYS, shrunk toward the group mean: shrunk = (sum + K x mean) / (n + K) in the metric's own
  exposure units (snaps, targets, carries, dropbacks).
- Quality multiplier: m = clip(1 + z / 2, M_LO, M_HI), z = the player's shrunk metric standardized by the
  mean and sd of the previous season's qualified players in his group (QUALIFY_SNAPS snaps); signs set so
  higher z is better. A candidate's role is b x m (b = v1.2's role), inside v1.2's memory-matched features.
- Market prior: a player's contract APY as a share of the cap, from the contract in force for the season
  (signed before the season, or his rookie deal signed in his draft year), log-standardized within his
  group's starters of the previous season. No contract on file: the group's 10th percentile.
- Selection: per group, the candidate with the lowest in-sample (2018-22) margin MAE is chosen, before any
  validation is computed. The chosen candidate replaces v1.2's group role (or is added, for new features)
  only if on 2023-24, paired against the base: Δ margin MAE <= 0 AND Δ log loss <= 0; new features (QB,
  RB, team, kicker) also need their 2018-22 coefficient's expected sign with |t| >= MIN_T (HC1). One test
  per group; Holm-adjusted p-values of the in-sample t-statistics are reported across groups.

Candidates (each group's list is fixed here):
- OL (no free player-level blocking stats exist):
  OL-a market prior (b x m from contract APY); OL-b pass-protection plus-minus: a ridge regression
  (lambda RIDGE_LAMBDA) of team pressures allowed per dropback (PFR times_pressured summed over the team's
  passers / pbp dropbacks) on each lineman's snap share, with opponent-defense-season effects, refitted
  each week on the previous two seasons plus the current one before the game; m from the player's
  coefficient (lower pressure is better), OL with QUALIFY_SNAPS snaps in the window; OL-c the same on run
  blocking (rushing yards before contact per carry, PFR); OL-d market prior x pass-protection (both
  multipliers, product clipped to [M_LO, M_HI]).
- Front seven (DL, LB): F7-a market prior; F7-b pressures per defensive snap (PFR def_pressures, snaps);
  F7-c stops: tackles minus missed tackles per snap (PFR def_tackles_combined, def_missed_tackles).
- DB: DB-a market prior; DB-b coverage: yards allowed per defensive snap (PFR def_yards_allowed; lower is
  better); DB-c coverage plays: (interceptions + passes defensed) per snap (pbp pass_defense, PFR def_ints).
- WR/TE: WR-a air-yards share (role, instead of target share); WR-b WOPR (1.5 x target share + 0.7 x
  air-yards share); WR-c expected-fantasy-points share (ff_opportunity total_fantasy_points_exp over the
  team's); WR-d target share x efficiency m from receiving EPA per target (player stats); WR-e target
  share x market prior.
- RB (new group, v1.2 has none): RB-a expected-fantasy-points share; RB-b carry share x RYOE m (Next Gen
  Stats rush_yards_over_expected_per_att); RB-c touch share x market prior. Added as avail_mem_rb.
- QB (new features beside v1.2's EPA-based QB term, each the expected starter's shrunk value minus the
  team's recent baseline, like the QB term): QB-a CPOE (player stats passing_cpoe); QB-b
  pressure-to-sack rate (PFR times_sacked / times_pressured; lower is better).
- Kicker (new feature): K-a field-goal points over expected per attempt (pbp field goals against nflfastR's
  make probability), the expected kicker (the team's most recent kicker) minus the team's baseline.
- Team (new features, game level, home minus away): T-a pass-rush/pass-protection: exponentially weighted
  (half-life TEAM_HALF_LIFE games) pressures per dropback, (home allowed - away generated) - (away allowed
  - home generated); T-b explosive plays: the same construction with the share of plays gaining 20+ yards.

Also reported, not part of any rule:
- External checks of the OL and front-seven measures (research only, never in the product): correlation
  of each player's 2018-22 multiplier with a participation-based plus-minus (play-level on-field lineups,
  2018-22 NGS participation; 2023-25 FTN participation under CC-BY-SA, local only) and with ESPN's
  published pass- and run-block win rates (article tables copied by hand into an uncommitted local file).
  If the OL measures correlate weakly (|r| < PAID_GATE_R) with both, the report says so and the paid
  option (PFF Premium, about $100 a year) goes to Jack with that evidence.
- Each group's candidates on 2023-24 (all of them, after the choice is fixed).
- The implied value when playing of 2026's key absences under the chosen measures (an illustration).

Then ratings-v1.3: pre-registered from what passes, fitted on 2016-22 where every input exists (otherwise
2018-22, stated), gate 1, live beside v1.2, gate 2: v1.2's procedure.
"""

from __future__ import annotations

FIT_SEASONS = tuple(range(2018, 2023))
VALIDATION_SEASONS = (2023, 2024)
WINDOW_DAYS = 365
K = {"snaps": 300.0, "targets": 40.0, "carries": 60.0, "dropbacks": 150.0, "attempts": 20.0}
QUALIFY_SNAPS = 300
M_LO, M_HI = 0.25, 2.0
RIDGE_LAMBDA = 50.0
TEAM_HALF_LIFE = 4.0
MIN_T = 2.0
PAID_GATE_R = 0.3
