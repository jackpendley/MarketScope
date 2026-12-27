"""Pre-registered design for MS-158: the market's price of a player, timed (MS-114's C2 on the paid price history).
Fixed on 2026-12-27 BEFORE any MS-158 quantity below was computed.

Why (Jack, 2026-12-27): MS-114 (ADR-131) found the line moves about a third of a point per point of player value
after the open, a lower bound because its openers (AusSportsBetting) carry no posting time. The paid history
(ADR-133) has every snapshot's time.

Known before this design: ADR-131's results; ADR-157's rule for new studies (measure movement as the change in the
fair price at a fixed line, not as a change of main line). Coverage only, no price read into a statistic
(2026-12-27): Pinnacle's first 2020-24 home spread is a median 160 hours before kickoff (Sunday evening, after the
previous week's games), with a median 7 spread snapshots in the last 100 minutes; nflverse's injury rows are the
final weekly report, timestamped (date_modified) mostly Friday 2-4 pm ET, none missing. Snapshots are 10-20 minutes
apart (every 15 minutes from 2022). 2025 and 2026 stay sealed (the loader refuses them).

DATA: the paid main pull (lake.theoddsapi.load, 2020-24, read-only; no price is written to git, logs or reports),
book BOOK; MS-114's value history (published values, MS-106) and team-game news; nflverse injuries (final report
status and date_modified) and weekly rosters (inactive lists, as ratings-v1.2 reads them); kickoffs.

Fair margin at a fixed line. Per game, L = BOOK's home spread at its first snapshot. At any time t, the fair home
cover probability at L = the no-vig share of the two sides' prices at L in BOOK's latest snapshot at or before t
(within STALE_MINUTES; else missing). It is turned into a fair home margin with ratings-v1.1's margin distribution
(the margin whose P(home covers L), pushes excluded, equals it). A boundary where BOOK no longer posts L is missing,
and the game drops from that window: no interpolation, no main-line change counted.

Windows per game (times from the kickoff and the home and away teams' final report times, the earlier of the two):
  A open: BOOK's first snapshot -> report time - REPORT_LEAD
  B report: report time - REPORT_LEAD -> report time + REPORT_AFTER
  C weekend: report time + REPORT_AFTER -> kickoff - INACTIVES_LEAD
  D inactives: kickoff - INACTIVES_LEAD -> BOOK's last snapshot before kickoff (the close).
Move_W = fair home margin at the window's end - at its start.

News (home minus away; players with expected plays >= MIN_EXPECTED_PLAYS; v = the value history's value):
- N = MS-114's news: sum v x (missed this game - missed the team's previous game).
- N_inactive = sum v x (1[on the game's inactive list] - P_MISS(final report status)), ratings-v1.1's P_MISS
  table; players not on the report have P_MISS 0. The surprise that the inactive list resolves.

Rules (Holm over the two at FAMILY_ALPHA; discovery DISCOVERY, confirmation CONFIRMATION; game-bootstrap intervals;
a claim needs the discovery interval to exclude 0 after Holm and the confirmation slope to have the same sign with
its interval excluding 0):
- M1: Move_A+B+C+D (open to close) = a + b x N, OLS. The market-implied scale is -b; reported beside MS-114's 0.33
  and whether 1 is inside the confirmation interval.
- M2: Move_D = a + b x N_inactive. Does the line move on our scale when the inactive list resolves a questionable
  player (-b near 1), or less?
Reported: each window's slope on N (where the week's news is priced: shares of the open-to-close slope); the same
with BOOK_RETAIL in place of BOOK; games kept per window and why others dropped; without QBs; |N| capped at
NEWS_CAP; 2020-21 against 2022-24 (snapshot spacing changed).

Deviations are reported in the results ADR.
"""

from __future__ import annotations

SEASONS = (2020, 2021, 2022, 2023, 2024)
DISCOVERY = (2020, 2021, 2022)
CONFIRMATION = (2023, 2024)
BOOK = "pinnacle"
BOOK_RETAIL = "draftkings"
STALE_MINUTES = 60
REPORT_LEAD_MINUTES = 30
REPORT_AFTER_MINUTES = 180
INACTIVES_LEAD_MINUTES = 100
MIN_EXPECTED_PLAYS = 10.0
NEWS_CAP = 5.0
FAMILY_ALPHA = 0.05
BOOTSTRAP = 2000
SEED = 2026
