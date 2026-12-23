"""MS-113 Amendment B: the tight-end route label's denominator (Amendment A5) comes from the lineups.
Fixed on 2026-12-22, after the first run stopped at H2 and before any value, fit or validation score used routes.
design_ms113.py and design_ms113a.py stay frozen; where they differ from this amendment, it wins.

Why. Under A5 the route rate is routes over the dropbacks on which the TE has a row in the 2027 edition. The first
run gave every one of the 44 qualifying TE-seasons a rate of exactly 1.0, so H2's leave-one-out correlation was
undefined (NaN) and the run was stopped before stage 1. Counts by group then showed why: every TE row on a dropback
has route_ran recorded (8,242 rows, 0 missing). The edition has a TE row only when he ran a route; his blocking
snaps have no row at all.

Seen before this amendment (engineering checks, no model output): those counts; that no TE row on a dropback falls
outside the MS-106 lineups (0 rows); and the ratio of route rows to on-field dropbacks for the 45 cohort TE-seasons
with at least 50 on-field dropbacks: minimum 0.55, median 0.78, maximum 0.97. Also: linemen have pressure_allowed
recorded on almost every dropback row, while TE and RB rows almost never do and always carry a route, so the NGS
source labels linemen only (A2 as written already excludes rows with a route).

B1. H1 TE LABELS. Route rate per (TE, season) 2023-25 = his dropbacks with a 2027-edition row with route_ran
  recorded / his dropbacks on the field (MS-106 lineups, plays of kind "db"). TE-seasons with MIN_TE_PASS_SNAPS
  on-field dropbacks. Only players in the 2027 edition's cohort (players.csv) are labeled, since others have no rows.

Deviations are reported in the results ADR (ADR-130).
"""

from __future__ import annotations

ROUTE_DENOMINATOR = "on_field_dropbacks"
