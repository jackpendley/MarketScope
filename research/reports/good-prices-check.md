# Good prices, check: 2023–24 (MS-116)

_Generated 2026-12-23 03:14 UTC · commit `3128c46` · reproduce with `marketscope_research.run_good_prices --phase check`._

Registered in `research/PREREGISTRATION.md`, Addendum AK, before the prices were bought. A good price is at least 1% better than Pinnacle's fair price and still there at the next snapshot. Values are expected profit per unit at Pinnacle's close; intervals resample games. **Analysis, not betting advice.**

**AK-1, the rule:** fails. Exact value -0.43% (-0.82 to -0.05), converted -0.23% (-0.59 to +0.13).

**AK-2, the model:** fails. It keeps 24% of positions.

| Positions             | Count | With an exact price | Exact value             | Converted value         | Actual results, never a claim |
| --------------------- | ----- | ------------------- | ----------------------- | ----------------------- | ----------------------------- |
| Kept by the model     | 324   | 308                 | -0.01% (-0.96 to +0.90) | +0.37% (-0.55 to +1.30) | +1.38% (-8.66 to +11.33)      |
| Left out by the model | 1025  | 996                 | -0.56% (-0.98 to -0.12) | -0.42% (-0.85 to +0.01) | -2.54% (-7.52 to +2.66)       |

- **Holm across the two:** AK-1 does not survive, AK-2 does not survive.

## Where the value was

| Positions                          | Count | With an exact price | Exact value             | Converted value         | Actual results, never a claim |
| ---------------------------------- | ----- | ------------------- | ----------------------- | ----------------------- | ----------------------------- |
| **All (registered)**               | 1349  | 1304                | -0.43% (-0.82 to -0.05) | -0.23% (-0.59 to +0.13) | -1.60% (-5.74 to +2.50)       |
| 2023                               | 722   | 693                 | -0.26% (-0.78 to +0.26) | -0.18% (-0.66 to +0.29) | -1.17% (-6.53 to +4.17)       |
| 2024                               | 627   | 611                 | -0.63% (-1.21 to -0.04) | -0.30% (-0.83 to +0.27) | -2.10% (-8.76 to +4.48)       |
| h2h                                | 370   | 370                 | -0.41% (-1.08 to +0.27) | -0.30% (-0.97 to +0.39) | -1.45% (-8.73 to +5.85)       |
| spreads                            | 493   | 481                 | +0.10% (-0.48 to +0.68) | -0.07% (-0.64 to +0.50) | -6.13% (-13.22 to +0.70)      |
| totals                             | 486   | 453                 | -1.01% (-1.68 to -0.37) | -0.34% (-1.00 to +0.30) | +2.88% (-3.93 to +9.55)       |
| betmgm                             | 263   | 253                 | +0.35% (-0.60 to +1.34) | +0.42% (-0.51 to +1.34) | -2.22% (-13.51 to +9.55)      |
| betrivers                          | 263   | 253                 | -0.32% (-1.25 to +0.59) | +0.16% (-0.83 to +1.11) | -7.76% (-19.51 to +4.04)      |
| draftkings                         | 290   | 279                 | -0.67% (-1.67 to +0.26) | -0.29% (-1.24 to +0.65) | +7.08% (-3.21 to +17.35)      |
| espnbet                            | 70    | 69                  | -0.79% (-2.36 to +0.60) | -0.78% (-2.25 to +0.59) | -1.07% (-24.03 to +21.71)     |
| fanduel                            | 268   | 261                 | -1.08% (-2.18 to +0.01) | -1.27% (-2.29 to -0.29) | -1.97% (-13.41 to +9.52)      |
| hardrockbet                        | 55    | 54                  | +0.32% (-1.39 to +2.19) | +0.05% (-1.83 to +1.90) | +3.51% (-20.80 to +28.63)     |
| williamhill_us                     | 140   | 135                 | -0.46% (-1.85 to +0.87) | +0.06% (-1.33 to +1.52) | -8.42% (-24.44 to +7.10)      |
| Under a day before                 | 157   | 156                 | +0.66% (+0.02 to +1.32) | +0.38% (-0.34 to +1.11) | -10.08% (-26.92 to +6.55)     |
| 1 to 3 days before                 | 186   | 178                 | +0.92% (+0.05 to +1.81) | +1.12% (+0.15 to +2.09) | +1.25% (-13.23 to +15.73)     |
| 3 to 7 days before                 | 1006  | 970                 | -0.85% (-1.37 to -0.34) | -0.58% (-1.05 to -0.12) | -0.80% (-5.90 to +4.31)       |
| On Pinnacle's own number           | 675   | 668                 | -0.24% (-0.80 to +0.29) | -0.29% (-0.85 to +0.25) | -6.42% (-12.76 to -0.11)      |
| On a better number                 | 604   | 568                 | -0.57% (-1.16 to +0.03) | -0.08% (-0.61 to +0.46) | +3.19% (-3.43 to +9.71)       |
| On a worse number                  | 70    | 68                  | -1.13% (-2.96 to +0.64) | -0.97% (-2.70 to +0.80) | +3.51% (-18.99 to +24.99)     |
| Without the longest-standing tenth | 1214  | 1170                | -0.59% (-1.01 to -0.17) | -0.34% (-0.73 to +0.03) | -2.49% (-7.02 to +2.00)       |

## Other thresholds (never claimed)

| Positions  | Count | With an exact price | Exact value             | Converted value         | Actual results, never a claim |
| ---------- | ----- | ------------------- | ----------------------- | ----------------------- | ----------------------------- |
| 0% or more | 2164  | 2092                | -0.85% (-1.11 to -0.58) | -0.73% (-0.99 to -0.48) | -2.71% (-5.29 to -0.24)       |
| 1% or more | 1349  | 1304                | -0.43% (-0.82 to -0.05) | -0.23% (-0.59 to +0.13) | -1.60% (-5.74 to +2.50)       |
| 2% or more | 630   | 603                 | +0.07% (-0.54 to +0.69) | +0.28% (-0.31 to +0.86) | -1.99% (-8.61 to +5.10)       |
| 3% or more | 218   | 203                 | +1.23% (+0.04 to +2.41) | +1.42% (+0.32 to +2.49) | +9.65% (-3.34 to +22.28)      |

## Another book as the fair price (never claimed)

Values are still measured at Pinnacle's close.

| Fair price from | Count | With an exact price | Exact value             | Converted value         | Actual results, never a claim |
| --------------- | ----- | ------------------- | ----------------------- | ----------------------- | ----------------------------- |
| Circa           | 0     | 0                   | –                       | –                       | –                             |
| BetOnline       | 1148  | 1072                | -0.29% (-0.70 to +0.11) | +0.40% (-0.01 to +0.83) | +4.92% (+0.20 to +9.41)       |

## Positions a week, by book

| Book           | A week |
| -------------- | ------ |
| draftkings     | 6.6    |
| fanduel        | 6.1    |
| betrivers      | 6.0    |
| betmgm         | 6.0    |
| williamhill_us | 3.2    |
| espnbet        | 1.6    |
| hardrockbet    | 1.2    |

- **How often:** 31 positions a week.
- **Left out as errors:** 37 quotes worth more than 10%.

Prices that last under 15 minutes, stake limits and refused bets can't be seen here.
