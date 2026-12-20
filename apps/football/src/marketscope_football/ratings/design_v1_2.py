"""Pre-registered design for ratings-v1.2. Fixed on 2026-12-20 BEFORE any v1.2 parameter was fitted or
any v1.2 estimate computed or scored.

Why: the studies of 2026-12-20 (ADR-080, ADR-082) found pieces that passed their pre-registered rules,
and the free news feeds (ADR-081, ADR-083) now record rulings between the official reports:
- MS-064: memory-matched availability (an absence counts against how much of it the team's rating
  has learned, with a return credit; half-life 2 games) passed on 2023-24 (-0.056 MAE).
- MS-065 Q: receivers valued by target share instead of snap share passed, barely (-0.006).
- MS-063: the new QB-head coach pairing passed (t -2.7, Holm p 0.043; -0.021 on 2023-24). The
  QB-play-caller pairing also passed but is left out: it failed its pre-registered sensitivity
  (Part C: +0.51, t +0.5 on sourced team-weeks) and is 0.74 correlated with the head-coach pairing.
- ADR-079: a 6-hour depth-chart lead would have caught Willis (Miami, 2026 week 15) and has 2 fewer
  starter misses than 24 hours in 2025, none more in 2026.
- ESPN's injuries feed and Sleeper's depth charts reach a ruling hours to days before nflverse.

Known before this design, so the honest test is forward only: 2023-24 chose the pieces, 2025 is
ratings-v1's seen test season and 2026 was in every study's retrospective rows. The combination
below has not been fitted or scored. The news feeds have no history before 2026-12-20, so their
rule changes nothing before then and can't be backtested.

Inputs (what differs from ratings-v1.1; everything else is v1.1's):
1. Depth-chart lead: R6's timestamped chart (2025 on) is the latest at least DEPTH_LEAD_HOURS = 6
   hours before kickoff (v1.1: 24).
2. Sleeper's QB1: for a game estimated at time t, Sleeper's QB at depth order 1 for the team in the
   latest Sleeper poll at or before t (ignored if that poll is more than SLEEPER_MAX_AGE_HOURS old)
   replaces the nflverse chart's QB1 in R6 when that Sleeper state was first seen after the nflverse
   chart's timestamp. R6's conditions for an override then apply unchanged (available, and practised
   if the report has no game status yet).
3. ESPN statuses (availability, QBs and non-QBs): for a game estimated at t, each player's ESPN entry
   in the latest ESPN poll at or before t (ignored if more than ESPN_MAX_AGE_HOURS old), counted only
   if ESPN dated it after the team's previous game kicked off, or its status is Injured Reserve or
   Suspension:
   - Out, Injured Reserve, Suspension: unavailable (P(miss) = 1; a QB is "out" for R6);
   - Doubtful: P(miss) = 0.991, only when the official report gives him no game status;
   - Questionable: P(miss) = 0.323 (a QB: P(plays) = 0.637), only when the official report gives him
     no game status;
   - anything else (Active, Day-To-Day...): no change. ESPN never makes a player available whom the
     official sources rule out. Point in time: only rows first seen at or before t.

Model (fitted on 2016-22 only; the feeds and the 6-hour lead change nothing in those seasons):
4. Unit filters, special teams, pace, luck, QB settings (half-lives, prior, replacement) and the
   margin distribution's shape: ratings-v1.1's, unchanged.
5. Availability: MS-064's memory-matched features (avail_mem_ol, avail_mem_skill, avail_mem_front7,
   avail_mem_db; half-life MEMORY_HALF_LIFE games, with the return credit, exactly as registered)
   replace v1.1's four avail_* features. For WR/TE the role b is the target share over his last three
   games played (MS-065's measure) instead of the snap share; for every other group it stays the snap
   share. This combination of the two passed pieces is new and is fitted, not tested, here.
6. QB-head coach pairing: qb_hc_new_diff (MS-063's definition: the expected starter has fewer than
   NEW_PAIR_GAMES regular-season starts under the team's head coach for the game), added.
7. Game layer: OLS on the recorded walk-forward matrix of 2016-22 (units, st, QB, the four memory
   features, the pairing, home). Margin-distribution scale and the season simulation's game scale
   refitted as in v1.1's steps 4-5.

Gates and display:
8. Gate 1, before going live (run once, after the fit): the full walk-forward harness reproduces the
   fitted layer, and on 2023-24, paired against ratings-v1.1, Δ margin MAE <= 0 AND Δ log loss <= 0.
   Optimistic by construction (the pieces were chosen there), so it can only stop v1.2, never prove
   it. Reported beside it, labelled: 2025 (seen) and 2026 to date (retrospective).
   If gate 1 fails, v1.2 is published as a null and not run live.
9. Live: from the first run after the fit, v1.2 estimates are appended beside v1's and v1.1's, with
   the injuries breakdown. The site keeps showing ratings-v1.1; v1.2 is labelled a candidate on /model.
10. Gate 2, the switch: once at least FORWARD_GAMES forward-test games have estimates from both v1.1
    and v1.2 made before kickoff, and are final, v1.2 becomes the shown version if Δ margin MAE <=
    MAX_D_MARGIN_MAE and Δ log loss <= MAX_D_LOG_LOSS against v1.1 on those games (non-inferiority:
    at this sample a <= 0 rule would be a coin flip, and gate 1 already required the historical
    gain). Checked once, at the first weekly run after the threshold. If it fails, v1.1 stays shown
    and gate 2 is checked once more at REVIEW_GAMES games with the same margins; a second failure
    retires v1.2 from the live run (its rows stay).
11. Reported every week, not part of a gate: how often each version names the actual starting QB,
    and the games where the feeds changed v1.2's starter or absences.
"""

from __future__ import annotations

VERSION = "ratings-v1.2"
DEPTH_LEAD_HOURS = 6
SLEEPER_MAX_AGE_HOURS = 36
ESPN_MAX_AGE_HOURS = 6
ESPN_OUT = frozenset({"Out", "Injured Reserve", "Suspension"})
MEMORY_HALF_LIFE = 2.0
NEW_PAIR_GAMES = 8
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
FORWARD_GAMES = 40
REVIEW_GAMES = 100
MAX_D_MARGIN_MAE = 0.10
MAX_D_LOG_LOSS = 0.005
