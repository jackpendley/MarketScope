"""Pre-registered design for ratings-v1.1 (MS-060, ADR-077): ratings-v1 with corrected availability
inputs. Fixed on 2026-12-18 BEFORE any v1.1 parameter was fitted or any v1.1 estimate scored.

Why (the audit, reports/starter-audit.md):
- The Matchups page named the wrong starting QB for teams whose starter was on injured reserve
  (2026 week 14: Penix on IR, Dalton started), had been benched (week 7: Winston listed,
  McCarthy started), or had been ruled out after our last run (week 15: Lawrence).
- ratings-v1's rule R5 (ADR-036) looks only at the injury report. Players on a reserve list (IR,
  PUP, suspended) or released/traded aren't on the report, so R5 keeps naming them: 62 of R5's
  misses (2016-26) were starters already on a reserve list and 11 had left the team.
- R5's "previous starter" is nflverse's schedule QB field. That field holds a projected starter
  before the game and isn't always corrected afterwards: it names a QB who didn't take his team's
  first dropback in 0.2-0.6% of team-games 2016-21, 6.5% in 2024 and 2.9% in 2026. 50 R5 misses
  follow from it. For upcoming games ratings-v1 even treats the projection as a game played.
- The non-QB availability layer (ADR-037) has the same blind spot for players who left the team:
  about 6% of absence weight (309 starter-equivalents 2016-22, 184 in 2023-26) went uncounted.
  Validation: of 4,011 flagged player-games, 9 players played for the team anyway.
- The timestamped depth charts (2025+) knew about benchings and returns R5 missed (32 games in
  2025-26). The weekly charts before 2025 don't help: they make the rule worse.

Known before this design was fixed (the audit computed starter accuracy on every season, so the
2025-26 figures were seen while choosing the rule; only 2016-22 is clean selection). Actual
starter = the QB who took his team's first dropback (play-by-play):

    names the actual starter    2016-22   2023-24   2025    2026 (wk 1-15)
    R5 (ratings-v1)             92.5%     89.6%     92.6%   91.4%
    R6 availability only        93.5%     92.5%     93.5%   95.2%
    R6 (+ timestamped chart)    93.5%     92.5%     97.0%   98.3%

No v1.1 margin, probability or error has been computed. Those are what the adoption rule uses.

Inputs (the only differences from ratings-v1):
- Actual starters (the expected-starter rule's "previous starter", and the QB layer's oracle
  ablation): the QB who took his team's first dropback (qb.load_pbp_starters). The schedule field
  is used only for a final game whose play-by-play isn't in yet, never for an unplayed game.
- Expected starter: rule R6 (qb._r6). A QB is unavailable when the final injury report lists him
  Out or Doubtful, or his weekly roster status is a reserve list or a departure, or the team's
  roster that week doesn't include him (rosters.py). From 2025 a timestamped depth chart's QB1
  (latest chart at least 24 h before kickoff, as in R5) overrides the previous starter when that
  QB1 is available and, if the week's report has no game status for him yet, he practised. The
  game-day inactive list (INA) is never used: it is published 90 minutes before kickoff, after
  any estimate.
- Non-QB absences: a recent starter who has left the team misses with probability 1.

Procedure:
1. Unit filters, special teams, pace and the luck model: ratings-v1's, unchanged. None of them uses
   starters or availability.
2. QB settings and game layers: qb_fit.fit with the v1.1 inputs on 2016-22 (the same 27-point
   grid, the same replacement-level rule and the same ablation layers).
3. Final game layer: ratings-v1's final feature set (units, QB, OL/WR-TE/front-7/DB absences; MS-032
   dropped RB absence and kept no context factor), refit by OLS on 2016-22. The factor selection
   is not rerun: its candidates don't involve who plays.
4. Margin distribution: ratings-v1's key-number shape (fitted on 1999-2015 closes) is kept; its scale
   is refitted on v1.1's 2016-22 in-sample margins with the same code (margin_dist.fit_scale).
5. Season simulation: the game-noise scale is recomputed with run_sim_eval's formula (fitted scale,
   minus v1.1's average rating-error variance over 2016-22).
6. Adoption rule. v1.1 is adopted only if BOTH
   - R6 names the actual starter at least as often as R5 on 2016-22, AND
   - on 2023-24, walk-forward and paired by game against frozen ratings-v1, the point estimates
     of Δ margin MAE <= +0.02 and Δ log loss <= +0.001. CIs are reported.
   This is non-inferiority, not the ≤ 0 rule used for new factors (MS-032, ratings-v2): v1.1
   corrects an input that is wrong on the page, so it needs to do no harm, not to win. Only about
   2% of team-games change starter, so the expected accuracy gain is small next to the noise
   (v1's 2023-24 MAE CIs are about ±0.09). The margins are about a fifth of that.
   Otherwise the result is published as a null and ratings-v1 stays the shown version.
7. Reported, not part of the rule:
   - 2025: ratings-v1's one-time test season. It has been seen, so for v1.1 it is a labelled re-run,
     never a test.
   - 2026 weeks 1-15: v1.1 rebuilt from today's nflverse files (final injury reports and rosters),
     a retrospective, not a forward test.
   - QB-change games and starter accuracy by era.
8. If adopted: params_v1_1.json and simulation_v1_1.json are frozen (sha pinned in version.py).
   - ratings-v1 keeps running unchanged. Its 2026 forward test is pre-registered and its rows
     are immutable.
   - v1.1 estimates are appended alongside v1's from the first run after the merge.
   - The site shows v1.1 (ratings, matchups, projections), because its starters are right. A past
     game with no v1.1 estimate shows ratings-v1's, labelled with its version.
   - /model shows both forward tests.
"""

from __future__ import annotations

VERSION = "ratings-v1.1"
VALIDATION_SEASONS = (2023, 2024)
SEEN_SEASON = 2025
RETROSPECTIVE_SEASON = 2026
MAX_D_MARGIN_MAE = 0.02
MAX_D_LOG_LOSS = 0.001
