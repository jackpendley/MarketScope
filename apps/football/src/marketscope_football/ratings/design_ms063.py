"""Pre-registered design for MS-063: do quarterbacks and missing starters deserve more weight? Fixed on
2026-12-20 BEFORE any candidate below was computed, fitted or scored, and before any result in this
design was looked at.

Why (Jack, 2026-12-20): a college-football statistic says teams missing their starting QB were 5-23
outright this season, and teams missing six or more starters 4-18. Outright records mostly reflect
that such teams are underdogs. The questions that matter for the model are whether ratings-v1.1
already adjusts enough, and whether the market does.

Already known before this design (so not evidence for it):
- ratings-v1.1's QB term: the QB layer weight is 0.54 x (expected starter's rating minus the team's
  recent QB rating, x dropbacks), fitted on 2016-22 (ADR-077). In 2023-24, in the 44 games where v1
  and v1.1 expected a different QB, v1.1 was 0.50 points more accurate (ADR-077).
- Non-QB availability counts only absences inside the last three team games (ADR-037); longer
  absences are left to the team ratings. MS-032 kept no context factor (ADR-038), including new head
  coach and new offensive play-caller.
- R7 (2016-24): offensive carryover between seasons is larger when the main QB stays (+0.34), not
  when the play-caller stays (+0.02). ratings-v2 (QB-keyed reversion) was not adopted (ADR-050).
- 2025 is ratings-v1's one-time test season and has been seen; it cannot be an untouched test here.
  The honest test of anything adopted is the live forward test.

Definitions (point in time: only data available before kickoff, the inputs of ratings-v1.1):
- Established starter: the QB who took the first dropback in most of the team's previous
  ESTABLISHED_GAMES games this season (ties: the more recent). With fewer than MIN_GAMES games this
  season, the previous season's main starter (most starts), if he is still on the team's roster.
- Starting QB missing: ratings-v1.1's expected starter (rule R6) is not the established starter.
- Regular starter: a non-QB with at least STARTER_SHARE of snaps over his last three games played
  this season (any time this season, so long absences count).
- Starter out: a regular starter who is Out or Doubtful on the final report, on a reserve list, or
  gone from the roster (ratings-v1.1's availability inputs). Questionable doesn't count.
- New pairing: the expected starter has started fewer than NEW_PAIR_GAMES regular-season games with
  the team's current head coach (respectively, offensive play-caller), from the play-by-play starters
  and nfl_coaching_staff (2016 on; earlier starts are counted from 2012 play-by-play).

Part A, model factors. Each candidate is added on its own to ratings-v1.1's game layer (OLS on
2016-22, filters, QB layer and availability unchanged); features are home minus away:
"""

from __future__ import annotations

ESTABLISHED_GAMES = 6
MIN_GAMES = 3
STARTER_SHARE = 0.5
MANY_OUT = 6
NEW_PAIR_GAMES = 8
INEXPERIENCED_DROPBACKS = 150
MIN_T = 2.0

CANDIDATES = {
    # name: (feature, expected sign, rationale)
    "starting QB missing": ("qb_missing_diff", -1,
                            "an extra penalty beyond the rating gap: the backup's shrunk rating may understate the drop"),
    "inexperienced starter": ("qb_inexperienced_diff", -1,
                              f"expected starter with fewer than {INEXPERIENCED_DROPBACKS} career dropbacks"),
    "starters out (count)": ("starters_out_diff", -1,
                             "regular non-QB starters out, including absences longer than the three-game window"),
    f"{MANY_OUT}+ starters out": ("many_out_diff", -1,
                                  f"indicator of {MANY_OUT} or more starters out, counting a missing starting QB as one"),
    "new QB-head coach pairing": ("qb_hc_new_diff", -1,
                                  f"expected starter with fewer than {NEW_PAIR_GAMES} starts under this head coach"),
    "new QB-play-caller pairing": ("qb_caller_new_diff", -1,
                                   f"expected starter with fewer than {NEW_PAIR_GAMES} starts with this play-caller"),
}

PART_A_RULE = """
A candidate is kept only if BOTH
  (1) in-sample (2016-22) its coefficient has the expected sign with |t| >= MIN_T, AND
  (2) on 2023-24, walk-forward and paired by game against ratings-v1.1, Δ margin MAE <= 0 AND
      Δ log loss <= 0 (point estimates), with 95% game-bootstrap intervals reported.
This is the MS-032 rule for new factors (ADR-038), not v1.1's non-inferiority rule: these add
structure, they don't correct an input. Six candidates are tested, so about half a pass is expected by
chance. Kept candidates are refitted jointly, and the result is a new pre-registered version (its
design fixed before it is fitted) whose test is the live forward test. Nothing changes ratings-v1.1.
Also reported, not part of the rule: each candidate's 2023-24 effect within the games it touches
(e.g. games with a starting QB missing), and the coefficient's 2016-22 interval.
"""

PART_B = """
Part B, the market (2016-24 closing lines from nflverse; 2025 reported, labelled as seen):
- B1 (primary): in games where exactly one team's starting QB is missing, the mean of (actual margin
  minus closing margin) from that team's side. Claim if the 95% game-bootstrap interval excludes 0
  (below 0: the close under-adjusts; above: it over-adjusts). Gate: at least 150 games.
- B2 (secondary): the same for the team with MANY_OUT or more starters out more than its opponent.
- Descriptive, to answer the college statistic directly: straight-up and against-the-spread records of
  teams with a starting QB missing and of teams with MANY_OUT+ starters out, with the share of those
  games in which they were the underdog. Not a claim.
- The same residual for ratings-v1.1 (actual minus model margin) in those games, so the market and the
  model can be compared on the same games.
Analysis of closing lines, not betting advice; a bias in the close would be a historical description.
"""

PART_C = """
Part C, reported with Part A: the new-pairing candidates use offensive play-callers, which are sourced
for 69% of team-weeks and default to the coordinator elsewhere (ADR-031). They are reported on the
sourced team-weeks as well, as a sensitivity.
"""
