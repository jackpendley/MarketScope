# MS-114: absences, the market's price of a player, and mispricing

_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms114.py` before any quantity was computed. Code 29b4181. Lines: AusSportsBetting (and Sportsbook Reviews for robustness), local and research only; only aggregates are shown. Values: the published player model._

## C1: how often absences are large

D = home minus away missing value (points per game above replacement, players with 10+ expected plays); the columns are the share of games with D at least 1, 2 or 3 points either way.

| season | games | D at least 1 | at least 2 | at least 3 | mean M per team |
| ------ | ----- | ------------ | ---------- | ---------- | --------------- |
| 2019   | 267   | 62%          | 42%        | 25%        | 0.52            |
| 2020   | 269   | 56%          | 35%        | 21%        | 0.79            |
| 2021   | 285   | 45%          | 22%        | 13%        | 0.79            |
| 2022   | 284   | 51%          | 30%        | 18%        | 0.76            |
| 2023   | 285   | 49%          | 25%        | 15%        | 0.68            |
| 2024   | 285   | 48%          | 25%        | 15%        | 0.81            |
| 2025   | 285   | 53%          | 36%        | 26%        | 1.45            |
| 2026   | 222   | 57%          | 37%        | 27%        | 1.22            |

Power (2019–25, 1960 games): slope of v1.2's residual on D -0.381 (SE 0.116); the smallest slope this sample detects at 80% power is ±0.32 points per point of D.

Stars (top 10% of non-QBs by season-start value): the team missing one, from its own side (negative = it did worse than v1.2 expected).

| games                        | n   | v1.2 residual for the team missing the star |
| ---------------------------- | --- | ------------------------------------------- |
| first game missed, home team | 525 | -0.75 (-1.86 to +0.35)                      |
| first game missed, away team | 507 | -1.26 (-2.40 to -0.14)                      |
| later games, home team       | 841 | +0.19 (-0.74 to +1.13)                      |
| later games, away team       | 848 | -0.63 (-1.56 to +0.26)                      |

## C2: the market's price of a player (rule)

Move = closing − opening home margin; N = home minus away value lost since each team's previous game. A market that prices players as our values do has b = −1. Intervals: season blocks (the rule; with three or four seasons they are coarse, so the game bootstrap is shown too). The opener is the first posted line, often after the previous game, so news already known then (an injury in that game) is in the opener, not the move: b is the price of news after the open, a lower bound on the market's full price of a player.

| news   | discovery b                          | Holm p | confirmation b                        | confirmation, game bootstrap | market scale −b (confirmation) | scale 1 inside? | 2026 (forward)    | claim |
| ------ | ------------------------------------ | ------ | ------------------------------------- | ---------------------------- | ------------------------------ | --------------- | ----------------- | ----- |
| pooled | -0.205 (-0.364 to -0.126), 773 games | 0.000  | -0.329 (-0.544 to -0.226), 1013 games | -0.440 to -0.225             | 0.33                           | no              | -0.087, 192 games | yes   |
| DB     | -0.439 (-0.995 to -0.112), 773 games | 0.000  | -0.440 (-0.773 to -0.134), 1013 games | -0.851 to -0.086             | 0.44                           | no              | -1.372, 192 games | yes   |
| DL/LB  | -0.591 (-0.946 to -0.476), 773 games | 0.000  | -1.320 (-2.183 to -0.692), 1013 games | -2.043 to -0.653             | 1.32                           | yes             | -0.834, 192 games | yes   |
| OL     | -0.541 (-2.462 to +0.493), 773 games | 0.303  | -1.335 (-2.022 to -0.134), 1013 games | -4.797 to +2.155             | 1.34                           | yes             | -0.012, 192 games | no    |
| QB     | -0.163 (-0.384 to -0.031), 773 games | 0.000  | -0.309 (-0.513 to -0.150), 1013 games | -0.469 to -0.151             | 0.31                           | no              | -0.284, 192 games | yes   |
| RB     | -0.236 (-0.360 to -0.024), 773 games | 0.000  | -0.236 (-0.823 to +0.314), 1013 games | -0.912 to +0.437             | 0.24                           | no              | -0.059, 192 games | no    |
| WR/TE  | -0.198 (-0.321 to -0.140), 773 games | 0.000  | -0.260 (-0.410 to -0.168), 1013 games | -0.474 to -0.059             | 0.26                           | no              | +0.459, 192 games | yes   |

Robustness (b):

| variant                           | b      |
| --------------------------------- | ------ |
| 2019–25 pooled                    | -0.267 |
| without QB news                   | -0.366 |
| N capped at ±5                    | -0.359 |
| Sportsbook Reviews lines, 2019–21 | -0.372 |

## C5: mispricing (reported)

- **C5a, the close:** slope of (actual − close) on D -0.168 (season blocks -0.438 to +0.065; games -0.400 to +0.053), 1882 games 2019–25. Zero means the close prices absences in full on our scale.
- **C5b, the model (v1.2):** slope of (actual − model) on D -0.381 (season blocks -0.657 to -0.124). Negative would mean v1.2 under-prices absences.
- **C5c (descriptive):** in 741 games with |N| ≥ 1, the line moved +0.72 points on average in the direction of the news. That is what news after the opener was worth to the line, not a betting result.
