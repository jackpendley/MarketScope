"""Pre-registered addendum to ratings-v1.2 (design_v1_2.py, merged as 02a6963): when an estimate is made,
and what it may use. Fixed on 2026-12-20 BEFORE any v1.2 parameter was fitted or any v1.2 estimate
computed. Where this addendum and design_v1_2.py differ, this addendum holds; everything else stands.

Why (Jack, 2026-12-20): "injury news is released before kickoff ... we need to ensure this is accounted
for." design_v1_2.py fixed a 6-hour depth-chart lead, a historical convention, not how news arrives.
NFL game-day timing (research, 2026-12-20; sources in ADR-084):
- final injury report (game statuses): Friday for a Sunday game, Saturday for Monday, Wednesday for
  Thursday; later changes come as club updates;
- transactions (activations from injured reserve, practice-squad elevations): by 4 pm ET the day
  before the game;
- inactives: announced 90 minutes before kickoff. ESPN's injuries feed (polled since 2026-12-20,
  ADR-083) marks them with details.fantasyStatus = INACTIVE and a minute timestamp (2026-12-20: 172
  flags, 80 of them dated 16:xx UTC, T-90 for the 18:00 kickoffs). nflverse's weekly rosters record the
  same status (INA) for every game since 2016.
Already known: ADR-079 measured starter accuracy by chart lead on 2025-26 (12, 6, 3 and 1 hours: 15
misses against 24 hours' 17 in 2025, no change in 2026). No v1.2 margin or probability has been
computed, with or without inactives.

Changes to design_v1_2.py:
1. Estimate times. Every live version (v1, v1.1, v1.2) writes an estimate at each of:
   - the daily runs (unchanged: 07:37, 12:37, 17:37 UTC);
   - after each post-game ratings refresh (the next week's games);
   - the post-inactives estimate: for each kickoff window, once ESPN's feed shows inactive flags for both
     teams dated at or after kickoff - INACTIVES_FROM_MINUTES, or at kickoff - LATEST_MINUTES if they
     don't appear; never at or after kickoff (the database refuses it).
   All versions are written in the same run, so every comparison between versions is paired in time.
   The scorecard keeps scoring each version's last estimate before kickoff.
2. Depth chart (replaces design_v1_2.py's DEPTH_LEAD_HOURS = 6): v1.2 uses the latest timestamped chart
   published at or before the estimate time. In the fit and every historical replay the estimate is the
   post-inactives one, so the chart lead is REPLAY_LEAD_MINUTES.
3. Inactives (v1.2 only; v1 and v1.1 keep ignoring them, rosters.py): a player inactive for the game
   misses it with probability 1 (a QB is unavailable to rule R6).
   - Live: an ESPN entry with fantasy status INACTIVE, first seen at or before the estimate time and
     dated by ESPN at or after kickoff - INACTIVES_FROM_MINUTES. Before inactives are announced the
     estimate uses the report-based probabilities, as v1.1 does.
   - History (the 2016-22 fit, gate 1 and every replay): the nflverse weekly roster status INA for the
     game's week. It was public at kickoff - 90 minutes, so it is point in time for the post-inactives
     estimate that the replay represents.
4. Gate 1 is computed as designed, on the post-inactives form. Reported beside it, not part of a gate:
   v1.2 without inactives on 2023-24 (the form of its daily estimates), and v1.1 plus inactives alone
   (what the inactive list is worth by itself).
5. Gate 2 compares v1.1's and v1.2's last estimates before kickoff, which this addendum makes
   simultaneous. FORWARD_GAMES, REVIEW_GAMES and the margins are unchanged.
"""

from __future__ import annotations

INACTIVES_FROM_MINUTES = 100  # inactives are announced at kickoff - 90; a little slack for ESPN's clock
LATEST_MINUTES = 50  # the post-inactives estimate is made by kickoff - 50 at the latest
REPLAY_LEAD_MINUTES = 75  # the post-inactives estimate's chart lead in replays
INACTIVE_STATUS = "INACTIVE"  # ESPN details.fantasyStatus.abbreviation
ROSTER_INACTIVE = "INA"  # nflverse weekly roster status
