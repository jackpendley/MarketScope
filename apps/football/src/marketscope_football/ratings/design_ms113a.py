"""MS-113 Amendment A: the 2022 Big Data Bowl edition was withdrawn, so the 2027 edition replaces it.
Fixed on 2026-12-22 BEFORE any Big Data Bowl row was read and before any MS-113 stage that uses charted data ran.
design_ms113.py stays frozen; where the two differ, this amendment wins. Everything it doesn't mention is unchanged.

Why. Checked on 2026-12-22 through the Kaggle API: the 2024 and 2025 editions (nfl-big-data-bowl-2024, -2025) now
hold only a 78-byte README dated 2025-08-14. Their data is gone, including the 2025 edition's player_play.csv
(2022 weeks 1-9) that F1, F2, F4, H1, J6, G2 and O2 used. The 2023 edition (2021 weeks 1-8, PFF scouting) is still
listed. The current 2027 edition (nfl-big-data-bowl-2027) publishes player_play.csv with Next Gen Stats per
player-play for the 2023-25 rookie cohort (510 players drafted or signed 2023-25), on every snap of the 2023, 2024
and 2025 seasons, including pressure_allowed and sack_allowed for blockers and route_ran for receivers. Its rules
are the same as the class ADR-129 created: CC BY-NC 4.0, non-commercial use only, no redistribution.

Known before this amendment:
- MS-113's penalty stage ran (penalties.pkl; it reads no Big Data Bowl data). Its result was seen: cross-validation
  chose light penalties for the directional columns (RU:dir:OL 100, RU:dir:TE 30) and kept RU:off:OL at 30,000.
- The 2027 edition's file list and data dictionary (column names and definitions only; the columns used are
  BDB_2027_COLUMNS below). No row of any Big Data Bowl file has been read for a value.

A1. DATA. The 2022 edition (bdb_2022_player_play) is replaced by bdb_2027_player_play: the 2027 edition's
  player_play.csv, regular-season games only (games.csv season_type REG), seasons ROOKIE_SEASONS. It covers only the
  rookie cohort, so its players are young by construction; F3's edition indicator absorbs the level difference.
  Each season is its own "edition" for F1-F4 (rates, split halves and O2 rows are per player-season); the two
  SOURCES are the 2021 PFF charting and the 2023-25 NGS charting.

A2. F1 LABELS (NGS source). A pass-block snap is a row on a dropback (an MS-106 play of kind "db") of a player in
  group OL, TE or RB, with pressure_allowed recorded (not missing) and no route_ran. Pressure allowed =
  pressure_allowed true. The 2021 definition is unchanged.

A3. F2 and F3. Unchanged rules, pooled over all player-seasons of both sources (2021, 2023, 2024, 2025). F3's
  edition indicator becomes a source indicator (NGS = 1), applied at 0.5 to every season as before.

A4. F4 and O2. Cross-fitting is by source: the 2021 season values use F3 fitted on the NGS seasons alone, and the
  2023-25 season values use F3 fitted on 2021 alone. O2 pools OL player-seasons with MIN_BLOCK_SNAPS pass-block
  snaps over O2_SEASONS (2021, 2023, 2024, 2025), each scored against the charted rate of the same season. The rule
  (MS-113 > MS-106 on the same players) is unchanged.

A5. H1 TE LABELS. Route rate per TE-season from the NGS source: dropbacks on which the TE has a row, routes = rows
  with route_ran recorded. TE-seasons with MIN_TE_PASS_SNAPS such rows. H2 is unchanged (fitted on those
  TE-seasons, leave-one-out correlation reported).

A6. J6 DROPPED. Neither remaining source names a coverage matchup (the 2027 edition has coverage_assignment
  without the defender's matchup; the 2021 file has none). LB and DB keep MS-106's box-score model.

A7. G2 PROTECTION SHARE. From the 2021 source alone: the NGS source charts only the cohort, so it can't give the
  share of all charted pressures. The run share is unchanged.

A8. LICENSE. bdb_2027_player_play is registered NONCOMMERCIAL (ADR-129, amended); NONCOMMERCIAL_DERIVED lists every
  derived feature as before, without charted_coverage.

Deviations are reported in the results ADR (ADR-130).
"""

from __future__ import annotations

ROOKIE_SEASONS = (2023, 2024, 2025)
SOURCES = {"pff": (2021,), "ngs": ROOKIE_SEASONS}
O2_SEASONS = (2021,) + ROOKIE_SEASONS
# player_play.csv columns read (data dictionary, 2026-12-22); games.csv: game_id, season, season_type, week,
# home_team_abbr, visitor_team_abbr.
BDB_2027_COLUMNS = ("game_id", "play_id", "nfl_id", "team_abbr", "lined_up_position", "route_ran",
                    "pressure_allowed", "sack_allowed", "pass_rushers_encountered")
