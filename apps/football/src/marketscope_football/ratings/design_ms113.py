"""Pre-registered design for MS-113: player value 3.0 (linemen, blockers, special teams, and MS-106's other limits).
Fixed on 2026-12-22 BEFORE any MS-113 value, penalty, prior, fitted weight or validation score below was computed.
The plan in words is docs/PLAYER_VALUE.md ("MS-113"). It builds on MS-106 (design_ms106.py, ADR-127) and changes
only what is written here; everything else (plays, models PR/PE/RU, box-score model, shrinkage, three views,
replacement, R1/R3/R5) is MS-106's.

Why (Jack, 2026-12-22): "what is our exact limitation" on individual linemen and blocking tight ends, research ways
past it, find and fix the other limits, then use the values in the game model (MS-114, separate).

Known before this design (no MS-113 value computed):
- The limitation, measured on MS-106's cached 2020-25 lineups: a regular starter (>= 60% of his team's plays) is on
  the field for a median 91% (OL), leaving about 100 team plays a season without him (QB 90, WR 261, TE 305, RB 354;
  DB 188, LB 223, DL 330). EPA per play has SD 1.38, so his on/off difference has a standard error near 0.14 per
  play. MS-106's cross-validation chose the heaviest grid penalty for individual OL (PR 30,000, RU 10,000) with
  validation curves flat to the fourth decimal (penalties.pkl).
- Coverage of the new free inputs (counts only): depth charts list OL slots LT/LG/C/RG/RT for every team-week
  2016-24 and every timestamped chart 2025-26; edge sides are sparse before 2025. Full play-by-play has run_location
  on about 13-15k designed runs a season and run_gap on 9-11k, 2016-26.
- The Big Data Bowl files' documented columns (BDB_2021_COLUMNS, BDB_2022_COLUMNS in player_data.py); no row of
  either file has been read for a value.
- The Pro Bowl panel (pro_bowl_2016_2025.csv, 1,023 selections, parsed before any MS-113 value existed).

DATA: MS-106's, plus depth_slots, pbp_direction, special_teams (CC-BY), bdb_2021_blocking and bdb_2022_player_play
(noncommercial, ADR-129: every feature derived from them is listed in data_licenses.NONCOMMERCIAL_DERIVED).

E. DIRECTIONAL RUN BLOCKING (model RU).
- E1 slot per play. For each team-game, the depth chart in effect: the weekly chart of that season and week
  (2016-24) or the latest timestamped chart at least 6 hours before kickoff (2025+). For each play's on-field OL
  (participation; MS-106 group OL): (1) a player listed at rank 1 in a slot takes it; (2) remaining players take an
  empty slot they are listed in at any rank (best rank first, slots in SLOT_ORDER); (3) remaining players by roster
  position: T -> empty LT then RT, G -> LG then RG, C -> C; (4) any player still unplaced takes the first empty slot in
  FILL_ORDER; a sixth or later lineman gets no slot (no directional column on that play).
- E2 responsibility. Each designed run's direction maps to slot weights RESPONSIBILITY (left side; the right side
  mirrors it). "TE" weight is split equally among on-field TEs and dropped when none is on the field; weights are
  not renormalized. A run with run_location but no run_gap uses the location rows (LOC_ONLY); a run with neither
  gets no directional weight.
- E3 columns. RU gains a column of kind "dir" for each OL and TE: the player's responsibility weight on the play.
  Classes RU:dir:OL and RU:dir:TE. A dir coefficient is EPA per unit of responsibility; the player's directional
  points = coefficient x his summed weights.
- E4 penalties. MS-106's coordinate search (same grid, start, folds, passes, seed, CV_WINDOW 2016-18) is rerun over
  every class of every model including the new ones, because new columns change the others' best penalties. PR:off:OL
  and PR:off:TE are then replaced by F2 when F2 applies.
- E5 2026 (no participation): directional value from a game-level ridge, team-game EPA on designed runs aimed at
  each slot, with snap shares as fractional presence. Labeled a box-score-era estimate like every 2026 value.

F. CHARTED PASS PROTECTION (Big Data Bowl; model PR).
- F1 labels. A pass-block snap is a row with pff_role "Pass Block" (2021 edition) or a recorded
  pressureAllowedAsBlocker (2022 edition). Pressure allowed = hit, hurry or sack allowed (2021), or
  pressureAllowedAsBlocker = 1 (2022). Per player-edition: allowed / pass-block snaps, for OL, TE and RB.
- F2 prior spread (empirical Bayes). For OL with at least MIN_BLOCK_SNAPS snaps in an edition: split-half reliability
  of the allowed rate (odd vs even games, Spearman-Brown corrected) gives the true-talent variance
  tau^2 = reliability x observed variance (snap-weighted, pooled over editions). The PR:off:OL penalty becomes
  lambda = sigma^2 / tau^2, sigma^2 = the PR model's residual variance on CV_WINDOW plays (a pressure allowed by a
  blocker is a pressure on the dropback, so a one-point allowed-rate difference is a one-point coefficient). Same for
  TE (PR:off:TE) when at least MIN_EB_PLAYERS TEs qualify; otherwise E4's choice stands. If tau^2 <= 0, E4's stands.
- F3 charted prior. A ridge (alpha CHARTED_ALPHA, snap-weighted) of the allowed rate (shrunk by F2's reliability) on
  CHARTED_FEATURES for OL player-editions, with an edition indicator; one model for OL, one for TE/RB. The prediction
  minus the group's mean allowed rate is the prior mean of each player's PR coefficient in stage 3 (replacing the
  box-score prior for PR:off:OL and PR:off:TE/RB). Features use the whole season of the value being computed (season
  value) or the season to date (forecast). Applied 2016-26. unit_pressure_on / unit_pressure_off are his team's
  pressure rate on dropbacks with him on and off the field (participation); "tackle" = most of his snaps at LT or RT
  (E1). A feature that can't be computed (2026 has no participation) takes the training mean.
- F4 cross-fitting (for O2 only). The 2021 and 2022 season values are recomputed with F3 fitted on the other edition
  alone. Those values are what O2 scores.

G. LINE UNITS AND ALLOCATION.
- G1 the offense unit columns of PR and RU are kept (MS-106 dropped them). Per team-season: protection unit points =
  -cost x PR unit coefficient x dropbacks; run unit points = RU unit coefficient x designed runs. The PE unit (the
  passing scheme) is reported but not allocated. Defense units likewise (pass rush = +cost x PR defense unit x
  opponent dropbacks; run defense = -RU defense unit x opponent runs).
- G2 line share. Protection: the share of charted pressures allowed by OL among all charted pressures allowed
  (F1, both editions pooled; pressures with no blocker charged count as not-OL). Run: OL's share of responsibility
  weight over all designed runs 2016-25 (E2). These shares are computed once and fixed.
- G3 line value per team-season = line share x (protection + run unit points) + the sum of the team's OL individual
  points (every component). A lineman's published value = his individual points + line share x unit points x his
  share of the team's OL snaps that season. So the team's linemen sum to the line value. Defense units are published
  per team (front: pass rush; whole defense: run defense) and are not allocated.

H. TIGHT ENDS: ROUTE OR BLOCK.
- H1 label: the 2022 edition's wasRunningRoute on pass plays (dropbacks) per TE: route rate. TEs with at least
  MIN_TE_PASS_SNAPS such snaps.
- H2 a ridge (alpha CHARTED_ALPHA) of route rate on TE_ROUTE_FEATURES (season values), applied to every TE-season
  2016-26 as r_hat (clipped to 0.05-0.95). Leave-one-out correlation reported. heavy_personnel_share = his snaps
  in personnel with two or more TEs or a fullback (participation); missing in 2026, so the training mean.
- H3 a TE's value is split for display: receiving = PE presence and target points; blocking = PR and RU presence,
  directional and pass-protection points. The TE PR prior (F3) is multiplied by (1 - r_hat) (he only allows
  pressure when he blocks).

I. SPECIAL TEAMS (new component ST; groups K and P added).
- Kicker: field goals and extra points, the play's EPA minus the expected EPA of an attempt from that distance
  (MS-066's make-by-distance logistic, fitted on earlier seasons). Punter: punt EPA from the punting team's side.
  Returners: kickoff and punt return EPA from the receiving side, credited to the returner. Each rate shrunk by its
  split-half reliability (B2 rule) and added to the player's points; K and P are ranked in their own groups.
  Replacement for K and P: the pooled value of kickers or punters with fewer than ST_REGULAR_GAMES games in a season.

J. MS-106'S OTHER LIMITS.
- J1 kappa (C2) is chosen against the rest of the season, not the same season: target = a one-season stage-3 fit on
  the season's games after KAPPA_WEEK; q uses data before the first game after KAPPA_WEEK. This removes the
  circularity of MS-106's choice (its target leaned on the same box scores).
- J2 pressure flags (NGS 2016-22, FTN 2023+): checked, not changed. A pressure coefficient becomes points through
  the cost estimated on the same plays and flags, so points are comparable across the 2022/23 seam even though
  coefficients are not. The report shows flag rates and costs by season beside PFR's charted pressure rate.
- J3 calibration of forecast quality. For a test season s, offense and defense forecast values are multiplied by
  R1's fitted coefficients (b, -c) from seasons before s (2019 to s-1; 1 for 2019). Season values are not scaled.
- J4 uncertainty. Posterior SD of every coefficient, sigma^2 x diag((X'X + Lambda)^-1); a player's season value SD
  combines his columns' covariance within each model, models independent. Published as an interval of +- Z_INTERVAL
  SD and a rank range. 2026 box-score values use the box-score model's residual SD.
- J5 garbage time (variant, reported; adopted only if R1 improves): plays with wp below GARBAGE_WP or above
  1 - GARBAGE_WP weighted GARBAGE_WEIGHT in every fit, same penalties.
- J6 coverage prior (2022 edition): per defender, EPA allowed on dropbacks where he was the primary coverage matchup
  of the targeted receiver, per coverage snap; its split-half reliability decides use: if > 0, a shrunk version
  enters the box-score model for LB and DB as feature "charted_coverage" (2022 only, missing elsewhere: imputed at
  the mean, with an indicator).
- J7 defensive direction (exploratory only, reported): 2025-26 edge sides from depth charts against sack and QB-hit
  defenders.

VALIDATION (against MS-106, the site's values now).
- R1 (rule): MS-106's team reconstruction, rolling origin 2020-26, with MS-113 forecast quality (J3 calibrated).
  Delta pooled MSE <= 0 to pass.
- R4 (rule): the panel is AP All-Pro (first or second team) OR Pro Bowl (starter or reserve; alternates excluded)
  player-seasons 2016-25 with MIN_RANK_PLAYS plays; mean within-group percentile by season WAR. Delta >= 0 to pass.
  All-Pro only and OL only are reported.
- O1 (line rule): OL year-to-year correlation of season value per play (MS-106's R3 definition) >= MS-106's.
- O2 (line rule): Spearman correlation between OL season pass-protection points per dropback (F4 cross-fitted) and
  the charted allowed rate (negated) of the same edition, OL with MIN_BLOCK_SNAPS snaps, pooled over the two editions,
  must exceed MS-106's correlation on the same players.
- Reported: R3 for every group; unit values against ESPN team pass- and run-block win rates where a local table
  exists (research only); H2's leave-one-out correlation; F2's reliability and lambda beside E4's choice; G2 shares;
  J2's table; J5's R1; the named cases (NAMED).
- Decision: the site switches to MS-113 if R1 and R4 pass. The line changes (E, F, G's allocation) ship only if O1
  and O2 also pass; otherwise the published values are MS-113 without E and F (recomputed with MS-106's OL treatment)
  and line units are still published by team. If R1 or R4 fails, the site keeps MS-106 and MS-113 is a published
  result; team line units may still be shown, labeled descriptive.
- Not in this study: the game model (MS-114 / ratings-v4, separate pre-registrations).

Deviations are reported in the results ADR.
"""

from __future__ import annotations

from .design_ms106 import GROUPS as MS106_GROUPS

GROUPS = MS106_GROUPS + ("K", "P")
SLOT_ORDER = ("LT", "LG", "C", "RG", "RT")
FILL_ORDER = ("C", "LG", "RG", "LT", "RT")
ROSTER_SLOTS = {"T": ("LT", "RT"), "OT": ("LT", "RT"), "G": ("LG", "RG"), "OG": ("LG", "RG"), "C": ("C",)}
DEPTH_LEAD_HOURS = 6
# Left-side rows; right side mirrors (LT<->RT, LG<->RG). Keys: (run_location, run_gap).
RESPONSIBILITY = {
    ("left", "end"): {"LT": 0.5, "TE": 0.5},
    ("left", "tackle"): {"LT": 0.4, "LG": 0.4, "TE": 0.2},
    ("left", "guard"): {"LG": 0.4, "C": 0.3, "LT": 0.3},
    ("middle", None): {"C": 0.4, "LG": 0.3, "RG": 0.3},
}
LOC_ONLY = {"left": {"LT": 0.5, "LG": 0.5}, "middle": {"C": 0.4, "LG": 0.3, "RG": 0.3}}
MIRROR = {"LT": "RT", "LG": "RG", "C": "C", "RG": "LG", "RT": "LT", "TE": "TE"}
DIR_GROUPS = ("OL", "TE")

MIN_BLOCK_SNAPS = 100
MIN_EB_PLAYERS = 30
CHARTED_ALPHA = 1.0
CHARTED_FEATURES = ("holding_rate", "false_start_rate", "unit_pressure_on", "unit_pressure_off", "log_draft_pick",
                    "contract_cap_pct", "age", "log_career_snaps", "tackle")
MIN_TE_PASS_SNAPS = 50
TE_ROUTE_FEATURES = ("targets_per_pass_snap", "air_yards_per_pass_snap", "run_snap_share", "snap_rate",
                     "heavy_personnel_share", "weight", "log_draft_pick", "rec_epa_per_pass_snap")
ROUTE_CLIP = (0.05, 0.95)

ST_REGULAR_GAMES = 8
Z_INTERVAL = 1.645
GARBAGE_WP = 0.05
GARBAGE_WEIGHT = 0.25

NAMED = ("Trent Williams", "Quenton Nelson", "Penei Sewell", "O'Cyrus Torrence", "Garett Bolles", "Quinn Meinerz",
         "Dion Dawkins", "Joe Thuney", "Darnell Washington", "Dalton Kincaid", "Trey McBride", "Brock Bowers",
         "Isaiah Likely", "Tucker Kraft", "George Kittle", "Kyren Williams", "Blake Corum", "Puka Nacua")
NAMED_LINES = ("DEN", "BUF", "CHI", "PHI", "DET", "SF")
