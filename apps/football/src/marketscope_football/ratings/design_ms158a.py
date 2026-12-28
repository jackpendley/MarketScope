"""MS-158 Amendment A: the fair margin comes from each snapshot's own line and price, not one fixed line.
Fixed on 2026-12-27 BEFORE any MS-158 move, slope or price statistic was computed. design_ms158.py stays frozen;
where they differ, this amendment wins.

Why. The paid history holds each book's main line only (no alternates). A coverage count (lines only, no price):
Pinnacle's home line at its last pregame snapshot equals its first in 14% (2020) to 25% (2024) of games. Under the
registered fixed-line rule about 80% of games would drop from the open-to-close window, and the ones kept would be
those whose line didn't move: mostly games without news, which would bias every slope toward 0.

Also exported (football side, ms158.py): 1,408 games 2020-24; 1,343 with a final-report time (a median 48.6 hours
before kickoff) and 1,328 with MS-114's news. No move has been computed.

A1. Fair margin at time t = the home margin m at which ratings-v1.1's margin distribution gives the no-vig home
  cover probability of BOOK's latest snapshot at or before t (within STALE_MINUTES), at that snapshot's own posted
  home line L_t: P(margin + L_t > 0) / (1 - P(margin + L_t = 0)) = the no-vig home share of the two prices at L_t
  (decimal odds). A snapshot without both sides at L_t and -L_t is skipped.
  This keeps ADR-157's rule: a change of main line is never counted as movement by itself, because a new line with
  its new price maps to the same fair margin when the market's view hasn't changed.
A2. Everything else is unchanged: windows, news, rules, family and reports. The fixed-line version is reported
  beside M1 on the games it keeps, labeled.
"""

from __future__ import annotations

PRICE_FORMAT = "decimal"
