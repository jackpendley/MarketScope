# Crossed prices and Pinnacle leans at Arizona books: discovery (MS-094)

_Generated 2026-12-22 00:43 UTC · commit `e341ce0` · reproduce with `marketscope_research.run_arizona_value --phase discovery`._

Pre-registered in `research/PREREGISTRATION.md`, Addendum AC, merged before this code. Values are per unit decided, against the mean Shin no-vig price of Pinnacle, Circa and Bookmaker at the same exact line just before kickoff. Intervals: 5,000 game bootstrap resamples, seed 2026. **Analysis, not betting advice.**

**Sample:** 136 games, 2026-09-10 to 2026-11-10.

## How to read this

AC-1 met its registered rule, and that is not yet evidence of a usable edge. A price missing from our own snapshots, taken while the lake says it stood, points to an error in the history feed. Such an error looks like value at the decision and again at the close. That is what undid MS-054 B. The next step is the same rule on prices we collect ourselves, before kickoff.

Betfred supplies the largest share of AC-1 positions, and sources disagree on whether it still operates in Arizona.

## AC-1: crossed prices

**Result:** **passes discovery**. Mean value at the close +3.28% (+2.39 to +4.22) over 86 positions in 62 games.

| Positions                                | Count | Games | Value at the decision | Value at the close (95%) |
| ---------------------------------------- | ----- | ----- | --------------------- | ------------------------ |
| **All (registered)**                     | 86    | 62    | +3.36%                | +3.28% (+2.39 to +4.22)  |
| moneyline                                | 19    | 19    | +2.59%                | +4.32% (+2.82 to +5.86)  |
| spreads                                  | 47    | 44    | +4.19%                | +3.95% (+2.70 to +5.20)  |
| totals                                   | 20    | 17    | +2.13%                | +0.74% (-0.60 to +1.85)  |
| bet365                                   | 3     | 2     | +1.25%                | +1.64% (+1.41 to +1.75)  |
| Betfred                                  | 24    | 23    | +6.09%                | +5.59% (+4.06 to +7.35)  |
| BetMGM                                   | 12    | 11    | +2.07%                | +1.51% (-0.03 to +2.96)  |
| BetRivers                                | 9     | 8     | +2.40%                | +1.72% (+0.38 to +2.94)  |
| Caesars                                  | 4     | 4     | +2.32%                | +0.61% (-3.30 to +3.00)  |
| Desert Diamond                           | 4     | 4     | +1.76%                | +3.72% (+2.24 to +5.42)  |
| DraftKings                               | 7     | 6     | +1.94%                | +4.01% (+0.36 to +6.84)  |
| Fanatics                                 | 3     | 3     | +5.00%                | +3.08% (+1.33 to +5.74)  |
| FanDuel                                  | 7     | 7     | +2.92%                | +4.97% (+1.93 to +8.18)  |
| Hard Rock                                | 8     | 6     | +2.61%                | +4.69% (+2.27 to +6.67)  |
| theScore                                 | 5     | 5     | +1.30%                | -3.43% (-6.75 to +0.78)  |
| 48 h before                              | 39    | 32    | +3.97%                | +3.84% (+2.22 to +5.52)  |
| 24 h before                              | 8     | 8     | +3.08%                | +4.14% (+0.31 to +8.15)  |
| 6 h before                               | 16    | 14    | +3.37%                | +3.07% (+1.79 to +4.14)  |
| 1 h before                               | 23    | 21    | +2.42%                | +2.20% (+1.00 to +3.20)  |
| Minimum value 0%                         | 172   | 98    | +1.80%                | +1.79% (+1.08 to +2.48)  |
| Minimum value 2%                         | 51    | 43    | +4.84%                | +4.78% (+3.74 to +5.92)  |
| Minimum value 3%                         | 38    | 35    | +5.73%                | +5.03% (+3.66 to +6.45)  |
| The added books alone                    | 65    | 50    | +3.64%                | +3.01% (+2.03 to +4.13)  |
| The four old books alone                 | 32    | 27    | +2.40%                | +3.24% (+1.56 to +4.79)  |
| Without Betfred (post hoc)               | 62    | 50    | +2.31%                | +2.39% (+1.38 to +3.41)  |
| With Kalshi and ProphetX (no size check) | 106   | 71    | +2.94%                | +2.28% (+1.39 to +3.21)  |
| Our collector saw the same price         | 2     | 2     | +2.69%                | +2.32% (-2.12 to +6.76)  |

- **Weeks resampled instead of games:** +3.28% (+2.63 to +3.97).
- **Left out:** 3 positions whose line no sharp book quoted at the close; 7 prices worth more than 10%, treated as errors.
- **Our own collector:** it could check 10 positions and saw the same line and price in 2.
- **Were the prices real? (post hoc)** 6 positions have one of our snapshots taken while the lake says the price stood. 1 show the same line and price, 3 a different line, 2 the same line at another price. At our recorded prices, 1 of the 6 would have qualified.
- **How long prices stood:** median 1.7 hours after the decision (middle half 0.9 to 6.4); median age at the decision 11.6 hours.
- **Actual results, never a claim:** +9.07% (-10.58 to +28.15) per unit.
- **Noise found:** 3.9% per position from decision to close.

## AC-2: Pinnacle leans

**Result:** **fails discovery**. Mean value at the close -0.30% (-0.89 to +0.31) over 267 positions in 127 games.

| Positions                                | Count | Games | Value at the decision | Value at the close (95%) |
| ---------------------------------------- | ----- | ----- | --------------------- | ------------------------ |
| **All (registered)**                     | 267   | 127   | -0.98%                | -0.30% (-0.89 to +0.31)  |
| moneyline                                | 55    | 55    | -1.29%                | -0.05% (-1.52 to +1.42)  |
| spreads                                  | 109   | 109   | -0.60%                | -0.22% (-1.06 to +0.64)  |
| totals                                   | 103   | 103   | -1.22%                | -0.50% (-1.22 to +0.19)  |
| Bally Bet                                | 2     | 2     | +1.41%                | +2.18% (+2.17 to +2.18)  |
| bet365                                   | 9     | 9     | -1.12%                | -1.60% (-4.56 to +1.37)  |
| Betfred                                  | 25    | 24    | +0.76%                | +1.60% (-0.29 to +3.50)  |
| BetMGM                                   | 18    | 17    | -1.04%                | -1.71% (-3.54 to -0.00)  |
| BetRivers                                | 61    | 50    | -0.91%                | -0.15% (-1.31 to +1.02)  |
| Caesars                                  | 16    | 16    | -1.80%                | -0.37% (-1.60 to +0.88)  |
| Desert Diamond                           | 7     | 7     | -0.51%                | +4.00% (-0.14 to +10.21) |
| DraftKings                               | 29    | 28    | -1.44%                | -0.49% (-1.89 to +1.09)  |
| Fanatics                                 | 13    | 13    | -1.25%                | -1.01% (-2.36 to +0.21)  |
| FanDuel                                  | 34    | 29    | -1.64%                | -1.02% (-2.40 to +0.46)  |
| Hard Rock                                | 30    | 25    | -0.09%                | +0.75% (-1.41 to +2.69)  |
| theScore                                 | 23    | 21    | -2.16%                | -2.25% (-4.65 to -0.37)  |
| Value above 0 at the decision            | 71    | 56    | +2.04%                | +2.63% (+1.74 to +3.55)  |
| Value 0 or below                         | 196   | 114   | -2.07%                | -1.36% (-1.97 to -0.71)  |
| With Kalshi and ProphetX (no size check) | 268   | 127   | -0.60%                | +0.11% (-0.46 to +0.70)  |
| Our collector saw the same price         | 16    | 15    | -1.98%                | -2.17% (-4.46 to +0.17)  |

- **Weeks resampled instead of games:** -0.30% (-1.01 to +0.39).
- **Left out:** 1 positions whose line no sharp book quoted at the close.
- **Our own collector:** it could check 31 positions and saw the same line and price in 16.
- **Were the prices real? (post hoc)** 16 positions have one of our snapshots taken while the lake says the price stood. 12 show the same line and price, 1 a different line, 3 the same line at another price.
- **How long prices stood:** median 1.1 hours after the decision (middle half 0.4 to 5.5); median age at the decision 3.5 hours.
- **Actual results, never a claim:** +0.86% (-12.05 to +13.27) per unit.
- **Noise found:** 3.6% per position from decision to close.

## Descriptive (no claim possible)

**AC-D1, the published soccer rule:** 0 bets from 329 moneyline sides checked.

**AC-D2, Wong teasers:** the leg win rate a two-leg, 6-point teaser needs at each price. The backtest's legs won 75.7% (72.5% to 78.9%).

| Teaser price | Leg win rate to break even |
| ------------ | -------------------------- |
| −110         | 72.4%                      |
| −120         | 73.9%                      |
| −125         | 74.5%                      |
| −130         | 75.2%                      |
| −135         | 75.8%                      |

**AC-D3, margin left** after the best price on each side of the same line:

| Market    | Line-times | All twelve books | Four old books | Below 0 |
| --------- | ---------- | ---------------- | -------------- | ------- |
| moneyline | 307        | 2.38%            | 3.10%          | 2.28%   |
| spreads   | 858        | 3.73%            | 3.98%          | 2.68%   |
| totals    | 929        | 3.86%            | 4.06%          | 0.00%   |

## What this can't see

Stake limits, refused bets and limited accounts; whether a book's feed was slower than its app.
