"""Pre-registered design for MS-156: player values relative to the team. Fixed on 2026-12-27 BEFORE any MS-156
quantity below was computed.

Why (Jack, 2026-12-27): "want to ensure team performance isn't inflating individual linemen's value."

Known before this design (exploratory, research_only/ol_team_check.py, reports/ol-team-check.md; MS-106 season
values, regulars with 500+ plays, 2016-25): the share of a group's value spread explained by team-season, against
the share when players are shuffled between teams within the season:
  OL 0.61 vs 0.21; DB 0.62 vs 0.20; LB 0.62 vs 0.36; DL 0.53 vs 0.36; QB, RB, WR, TE within 0.03 of chance.
Correlation with team EPA per play: OL +0.46, DB +0.66, LB +0.48, DL +0.32. Year to year, stayers against movers:
OL +0.36 / +0.24, DB +0.28 / +0.08, LB +0.26 / +0.22, DL +0.30 / +0.07. The OL box-score prior includes on-field
team measures (team yards before contact, team pressure rate, MS-066's on-field pass-protection plus-minus).
Nothing else about MS-156 has been computed.

DATA: MS-106's run (fixtures/model/local/ms106/: season values, player games, plays), its forecast quality, the
Big Data Bowl charted pass-protection rates of MS-113 (2021 PFF; 2023-25 NGS rookies, Amendments A and B).

Groups: APPLY_GROUPS (the groups whose team share exceeded chance by more than EXCESS_LIMIT above). Regulars: at
least MIN_PLAYS plays in the season. A player's team-season is the team he played most snaps for.

T1 (decisive diagnostic, reported). Is the shared part the team's or the players'? For regulars who changed teams
between seasons s and s+1, regress their value per play at the new team on (their s value minus their s
team-season mean of the group's regulars) and (that s team-season mean minus the league group mean), per group and
pooled over APPLY_GROUPS, with player-bootstrap intervals. If the team-mean coefficient is near 0 while the
individual one isn't, the shared part belongs to the team.

F (the fix). For each APPLY_GROUPS group and season, the team component of team-season t is
  c_t = lambda_t x (m_t - m), lambda_t = tau^2 / (tau^2 + sigma^2 / n_t),
where m_t is the play-weighted mean value per play of t's regulars in the group, m the league's, n_t their count,
sigma^2 the within-team-season variance, and tau^2 = the between-team-season variance of m_t in excess of its
shuffled expectation (as in the exploratory check, SHUFFLES permutations within season; tau^2 floored at 0).
A player's published value per play = his value - c_t (regulars and non-regulars of t alike); the team's group
value = c_t x the group's plays, published per team as "unit" value (for OL: the line). Season values 2016-25 use
the season's c_t. Current values (forecast quality, MS-106 C2) subtract the c_t of the team's current season to
date, computed the same way from the season-to-date box-score values; before a team has MIN_GAMES_CURRENT games,
the previous season's c_t.

Rules (the site switches to F for APPLY_GROUPS only if all three pass):
- U1 (individual signal travels): the movers' year-to-year correlation of F values >= MS-106's, pooled over
  APPLY_GROUPS (player-seasons weighted equally); per group reported.
- U2 (external check, OL): Spearman correlation of OL season value per play with the charted pressure-allowed rate
  (negated), lineman-seasons with MIN_BLOCK_SNAPS pass-block snaps in 2021 and 2023-25: F >= MS-106.
- U3 (team share): after F, each APPLY_GROUPS group's team share exceeds its shuffled expectation by at most
  EXCESS_LIMIT.
Reported: R4 (the All-Pro + Pro Bowl panel) for F against MS-106 (Pro Bowl voting itself leans toward good teams, so
it isn't a rule); stayers' year-to-year; team unit values for 2025 against ESPN's team pass- and run-block win rates
where a local table exists; the named cases (Trent Williams, Penei Sewell, Quenton Nelson, the Broncos, Bills and
Eagles lines; Derek Stingley Jr., Sauce Gardner, Patrick Surtain II).

The game model doesn't read these values directly; MS-114's value history (and so ratings-v4's term) used MS-106's.
If F ships, value_history.py reads F's values from then on.

Deviations are reported in the results ADR.
"""

from __future__ import annotations

APPLY_GROUPS = ("OL", "DL", "LB", "DB")
EXCESS_LIMIT = 0.10
MIN_PLAYS = 500
SHUFFLES = 500
MIN_GAMES_CURRENT = 4
MIN_BLOCK_SNAPS = 100
BOOTSTRAP = 2000
SEED = 2026
NAMED = ("Trent Williams", "Penei Sewell", "Quenton Nelson", "Derek Stingley Jr.", "Sauce Gardner",
         "Patrick Surtain II")
NAMED_LINES = ("DEN", "BUF", "PHI")
