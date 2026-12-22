# Player projections for props: the frozen fit (MS-105)

_Generated 2026-12-22 12:16 UTC · commit `0facfd0`._

Pre-registered in `research/PREREGISTRATION.md`, Addendum AG. This step reads football data only: no prop price had been compared with a projection when it was written.

**Data:** 68,380 player-games, 2016–2025. Players who took offensive snaps and recorded nothing are included as zeros. **Frozen models:** SHA-256 `421965da2569d9f3`.

## Settings (2022–24, rolling) and the 2025 check

| Model           | Training games | Leaves / smallest leaf / trees | Kernel width | 2025 games | Mean error vs weighted average | Poisson deviance vs weighted average | Bias  | Over/under log loss vs a constant |
| --------------- | -------------- | ------------------------------ | ------------ | ---------- | ------------------------------ | ------------------------------------ | ----- | --------------------------------- |
| Receptions      | 32613          | 7 / 200 / 150                  | 0.1          | 3192       | 1.54 vs 1.59                   | 1.441 vs 1.514                       | +0.13 | 0.6858 vs 0.6921                  |
| Receiving yards | 32613          | 7 / 200 / 150                  | 0.1          | 3192       | 21.03 vs 21.52                 | 22.333 vs 23.433                     | +1.50 | 0.6829 vs 0.6832                  |
| Rushing yards   | 11839          | 7 / 200 / 150                  | 0.05         | 1281       | 22.61 vs 23.48                 | 20.913 vs 22.254                     | +0.30 | 0.6953 vs 0.6922                  |
| Passing yards   | 5616           | 7 / 50 / 75                    | 0.05         | 587        | 65.09 vs 69.09                 | 44.673 vs 50.260                     | +6.94 | 0.6680 vs 0.6783                  |

The plain weighted average is each player's own average at a 10-game half-life.

## Calibration in 2025

Projected chance of going over a line near the projection → how often it happened, in fifths.

| Model           | Lowest    | Second    | Middle    | Fourth    | Highest   |
| --------------- | --------- | --------- | --------- | --------- | --------- |
| Receptions      | 40% → 40% | 47% → 43% | 50% → 48% | 54% → 53% | 58% → 55% |
| Receiving yards | 40% → 38% | 42% → 41% | 45% → 44% | 49% → 46% | 51% → 46% |
| Rushing yards   | 39% → 48% | 43% → 46% | 47% → 45% | 51% → 49% | 54% → 51% |
| Passing yards   | 53% → 48% | 62% → 63% | 63% → 58% | 63% → 57% | 64% → 66% |

## Which features matter

Rise in 2025 deviance when one feature is shuffled. Features that move together share credit.

| Model           | Largest six                                                                                                                          |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Receptions      | `receptions_3` 19.6%; `share_targets_3` 3.3%; `receptions_10` 2.5%; `absent_targets` 1.0%; `targets_3` 0.5%; `total` 0.5%            |
| Receiving yards | `share_targets_3` 6.9%; `receiving_yards_3` 6.4%; `receiving_yards_10` 6.3%; `targets_3` 1.0%; `absent_targets` 0.8%; `total` 0.4%   |
| Rushing yards   | `rushing_yards_3` 27.6%; `share_carries_3` 9.7%; `carries_3` 2.3%; `team_carries_3` 1.7%; `absent_carries` 1.0%; `week` 0.6%         |
| Passing yards   | `passing_yards_3` 12.6%; `share_attempts_3` 12.3%; `team_spread` 3.8%; `total` 1.2%; `attempts_3` 0.9%; `rate_passing_yards_10` 0.8% |

_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
