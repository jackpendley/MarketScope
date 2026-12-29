"""Pre-registered design for ratings-v1.5 (MS-166, ADR-174): ratings-v1.1's parameters with a better rule for who
starts at quarterback (rule R7). Fixed on 2026-12-29 BEFORE R7 was written or run: no starter accuracy, no chance and
no margin under it has been computed.

Why. On 2026-12-29 the shown version (ratings-v1.1, rule R6) had Drake Maye and Tyler Shough starting in week 17 after
ESPN had ruled both out. Neither started week 16, the week's first report was a day away, and the depth chart still
had them first. The site now restates such an estimate (MS-165); this version fixes the estimate.

Seen before this design, so it is not evidence:
- Week 17, 2026, the cases the rules come from: NE (Maye inactive and hurt in week 16; DeVito started), NO (Shough the
  same; Rattler), MIA (McCord for Willis, already right), NYJ (Geno Smith left week 16 hurt; Klubnik finished), NYG
  (McCarthy questionable; Winston started earlier). Those games aren't played and aren't in the test.
- R6 was itself chosen with 2025-26 starters seen (MS-060), and its misses for 2016-26 are listed by cause in
  reports/starter-audit.md. MS-061 (ADR-079) tested "a starter back from a reserve list starts again": no help. So no
  season is untouched for starter rules. What is new here is naming starters DAYS ahead, which no study has measured.
- Data formats only, looked at on 2026-12-29: when reports are dated, and how many games a season have an injury note
  for a starter who didn't return (8 to 23 in 2012-26). Not who started the next game.

Model: ratings-v1.1 exactly. The same params_v1_1.json, filters, QB ratings, weights, margin distribution, season
simulation and non-QB absences; the same 24-hour depth-chart lead. Only the expected starters differ.

Rule R7 = R6 (qb._r6) with four changes, for a team with an earlier game this season. A season's first game is R6's.
T is the time of the estimate; "last game" is the team's last finished game this season.
1. Not back yet. A QB who was inactive AND hurt in the last game is not healthy: he neither takes over from the depth
   chart nor counts as a replacement, until there is evidence of a return.
   - Inactive and hurt: that game's report had him Out or Doubtful; or he was on its inactive list (INA, from 2019)
     and that report gave him a game status or a last practice below full.
   - Evidence of a return: this week's report shows a limited or full practice without Out or Doubtful; or statuses are
     final (below) and he is neither Out nor Doubtful.
2. ESPN (live estimates only). ESPN's Out or Injured Reserve makes a QB Out on his team's report for its next game:
   Injured Reserve always; Out when ESPN dated it after the team's last game, or when its expected return date is after
   the game. The return date is read for no other status. Doubtful, Questionable, Active, inactive lists, notes and
   Sleeper are not read. ESPN never makes a QB available. Its latest poll must be at most ESPN_MAX_AGE_HOURS old, as in
   ratings-v1.2. Non-QBs are unchanged.
3. Left hurt. A starter who left the last game hurt starts with probability P_LEFT_HURT, not 1, while his status is
   open: no game status for him, no full practice on this week's report, and statuses not final.
   - Left hurt: play-by-play has "<number>-<name> was injured" for the starter, he took no dropback after the last such
     note, and another QB of his team did. A starter hurt without a note, or whose team had no later dropback, is missed.
   - If P_LEFT_HURT < 0.5 the replacement is the expected starter and he is the alternate.
   - A different healthy QB1 on the timestamped chart (2025 on) still wins, as in R6.
4. Replacement. For a starter who is Out, Questionable or left hurt: the healthy QB (not unavailable, not rule 1) who
   most recently started a game for this team this season; else the first healthy one on the depth chart; else R6's.
Statuses are final when T is within STATUS_FINAL_HOURS of kickoff and any player on the team's report has a game status.
A Questionable starter keeps v1.1's 0.637.

P_LEFT_HURT: the share of starters who left hurt and started their team's next game that season. The live version uses
CHANCE_SEASONS. In the test, season s uses 2012 to s-1 only, so no game helps set its own chance.

Test: estimates LEADS days before kickoff, T = kickoff - lead, 2016-26 (2026 through week 16), every team-game with an
earlier game that season. A lead is scored only for games where both teams' previous games were over (kickoff +
GAME_HOURS) at T; the others are counted. ratings-v1.1 and v1.5 read identical inputs, each hidden until it was public:
- Injury reports, 2016-24: nflverse's last-modified time. Its 2016-20 times are Pacific time labeled UTC (statuses at
  9-13h where 2021-24 has 17-21h) and are read as Pacific, which is later. Only the last version of a row survives, so
  midweek practice is mostly invisible: harder than live, for both versions.
- 2026 from week 6: our own snapshots, the latest first seen by T. Rows without a time (2025, early 2026) count as
  public UNTIMED_REPORT_HOURS before kickoff: at one day, not at two.
- Depth charts: timestamped from 2025. Weekly ones have no time, so a game sees earlier weeks' charts only.
- Weekly rosters have no time either: a game sees earlier weeks' rosters only. So a move to injured reserve this week
  is hidden, which could flatter rule 3, because live it is often visible. Therefore the test is repeated at ROSTER_LEADS with this
  week's roster visible (inactive list masked).
- Play-by-play, snaps and QB ratings: games over at T.
A test plants changes in every input dated after T and checks that no starter, probability or margin moves.
ESPN isn't tested: our history starts on 2026-12-20. It can only be judged forward, and the results say so.

2025. It was ratings-v1's one-time test season (ADR-039) and is spent. Later versions re-ran it "seen", never in a gate
(design_v1_1.py, design_v1_2.py, design_v5.py). Here:
- Margin error in 2025 is reported, labeled seen, and is NOT in the decision.
- Who started in 2025 is in the starter count. That compares a rule with who played, not a model with results; MS-060 and
  ADR-079 used it the same way; no weight is fitted. The count without 2025 is reported beside it.
- P_LEFT_HURT for live use includes 2025, but it is set from the same count whatever the test says.

Decision. ratings-v1.5 becomes the shown version only if BOTH hold:
  S. At every lead in LEADS it names at least as many actual starters as v1.1 (all of 2016-26 pooled), and also at
     ROSTER_LEADS with this week's roster visible.
  M. Its margin error isn't worse: the mean paired difference in absolute error (v1.5 - v1.1), pooled over the four leads
     and MARGIN_SEASONS, is <= 0.
Point estimates decide; intervals (95%, bootstrap by season-week) are reported. Few games change, so M has little power:
passing it means no sign of harm, not a proven gain. Reported, not in the rule: every lead, era and season alone, games
where the versions differ, log loss, each change alone, the chance and its count, and the probability score of p_exp.
If either fails: a published null. The rule isn't adjusted and tried again on these seasons, and v1.5 doesn't run live.

If it passes: v1.5 is shown and stored from the first run after the merge. v1.1 keeps running unchanged, because gate 2
of v1.2 and v3 is judged against it; stored estimates never change. After the season's last game, one review: if
v1.5's last estimates before kickoff named fewer actual starters than v1.1's for the same games, v1.1 is shown again.

Deviations are reported in ADR-174.
"""

from __future__ import annotations

VERSION = "ratings-v1.5"
LEADS = (6, 4, 2, 1)  # days before kickoff
ROSTER_LEADS = (2, 1)  # also scored with this week's roster visible
SEASONS = tuple(range(2016, 2027))
SEEN_SEASON = 2025
MARGIN_SEASONS = tuple(s for s in SEASONS if s != SEEN_SEASON)
CHANCE_SEASONS = tuple(range(2016, 2026))
CHANCE_FROM = 2012  # the test's expanding window
STATUS_FINAL_HOURS = 60
UNTIMED_REPORT_HOURS = 25
GAME_HOURS = 5
ESPN_MAX_AGE_HOURS = 6
