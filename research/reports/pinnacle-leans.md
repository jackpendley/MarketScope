# The side Pinnacle has moved toward by noon, 2020–24 (MS-175)

_Generated 2026-12-31 18:10 UTC · commit `9d28233` · reproduce with `marketscope_research.run_pinnacle_leans`._

Rules: `research/PREREGISTRATION.md`, Addendum BN, committed before the code. At noon Eastern on game day, take the side Pinnacle has moved toward since its first price in our files, if that side never flipped, at the best price among DraftKings, FanDuel, BetMGM, Caesars and Hard Rock. Values are expected profit per unit at Pinnacle's no-vig last pregame price; 95% intervals, resampling games. The first stored price is not the opening line, and the last pregame price is not the closing line. **Analysis, not betting advice.**

**BN-1, steady leans in all three markets: -3.19% (-3.40 to -2.99) per unit on 1,328 prices in 810 games. Not proven.** Actual profit: -2.48% (-8.42 to +3.30).

| Steady leans                                   | Count | Value at noon | Value at the last pregame price | At the exact line, 15 minutes before | Actual profit             |
| ---------------------------------------------- | ----- | ------------- | ------------------------------- | ------------------------------------ | ------------------------- |
| **All steady leans (BN-1)**                    | 1,328 | -3.05%        | -3.19% (-3.40 to -2.99)         | -3.25% (-3.47 to -3.03)              | -2.48% (-8.42 to +3.30)   |
| 4 or more books followed                       | 1,174 | -3.03%        | -3.14% (-3.35 to -2.93)         | -3.20% (-3.42 to -2.97)              | -2.19% (-8.41 to +4.32)   |
| Fewer than 4 followed                          | 154   | -3.28%        | -3.62% (-4.28 to -3.00)         | -3.58% (-4.40 to -2.88)              | -4.73% (-21.86 to +13.01) |
| Best price beats Pinnacle's fair price at noon | 79    | +1.16%        | -0.10% (-0.94 to +0.67)         | +0.41% (-0.54 to +1.29)              | +0.39% (-20.53 to +22.06) |
| Best price doesn't                             | 1,249 | -3.32%        | -3.39% (-3.59 to -3.19)         | -3.44% (-3.66 to -3.21)              | -2.67% (-8.94 to +3.44)   |
| Spreads                                        | 364   | -3.07%        | -3.09% (-3.42 to -2.76)         | -3.19% (-3.58 to -2.82)              | -6.05% (-15.82 to +3.99)  |
| Totals                                         | 556   | -3.43%        | -3.69% (-3.96 to -3.44)         | -4.05% (-4.35 to -3.76)              | -2.86% (-10.86 to +5.41)  |
| Moneylines                                     | 408   | -2.53%        | -2.61% (-2.97 to -2.27)         | -2.57% (-2.90 to -2.26)              | +1.21% (-8.51 to +11.09)  |
| Moneylines from −200 to +200                   | 231   | -2.64%        | -2.85% (-3.31 to -2.38)         | -2.78% (-3.20 to -2.36)              | +2.99% (-10.62 to +16.53) |
| 2020                                           | 264   | -2.81%        | -2.84% (-3.30 to -2.33)         | -2.89% (-3.35 to -2.39)              | +3.81% (-9.41 to +16.95)  |
| 2021                                           | 274   | -2.94%        | -3.15% (-3.62 to -2.68)         | -3.23% (-3.74 to -2.71)              | -12.26% (-25.81 to +1.75) |
| 2022                                           | 296   | -3.18%        | -3.17% (-3.58 to -2.77)         | -3.08% (-3.53 to -2.64)              | +7.97% (-3.92 to +19.96)  |
| 2023                                           | 248   | -3.44%        | -3.78% (-4.25 to -3.34)         | -3.75% (-4.27 to -3.25)              | -10.67% (-23.61 to +2.31) |
| 2024                                           | 246   | -2.89%        | -3.05% (-3.57 to -2.54)         | -3.11% (-3.59 to -2.64)              | -2.68% (-17.26 to +12.63) |
| Moved under 1.5 points                         | 167   | -4.10%        | -4.24% (-4.87 to -3.64)         | -4.57% (-5.29 to -3.94)              | -5.77% (-21.83 to +11.24) |
| Moved 1.5 to 3 points                          | 263   | -3.16%        | -3.32% (-3.73 to -2.93)         | -3.34% (-3.80 to -2.90)              | -4.35% (-16.49 to +8.19)  |
| Moved 3 points or more                         | 898   | -2.83%        | -2.96% (-3.21 to -2.71)         | -2.93% (-3.18 to -2.68)              | -1.33% (-8.84 to +6.08)   |
| Games read before noon                         | 10    | -3.10%        | –                               | –                                    | –                         |
| Leans that had flipped                         | 2,858 | -2.60%        | -2.49% (-2.64 to -2.34)         | -2.67% (-2.81 to -2.52)              | -0.25% (-4.44 to +3.84)   |
| The other side of each steady lean             | 1,328 | -3.29%        | -3.09% (-3.32 to -2.86)         | -3.05% (-3.29 to -2.82)              | -3.51% (-9.79 to +3.07)   |

**In plain words:** knowing which way Pinnacle had moved was worth nothing. The leaned side and the other side cost about the same, and so did leans dealt to the wrong games. By noon the move is already in the price, and betting at even the best of the five books cost about 3%. Where the best price did beat Pinnacle's fair price, value was near zero; that is 79 prices, too few to say more.

_Added by hand after the run: the paragraph above, and clearer labels on two counts. No number changed._

Only the bold row is a test. The rest is shown beside it and never claimed. A lean's size is in percentage points of chance at Pinnacle's noon line.

## Counts

- **Games:** 1,408, of which 1,408 have a usable Pinnacle look at their reading time. 15 were read 2 hours before kickoff because they start at or before noon.
- **Games and markets looked at:** 4,224. 38 had no move, 4,186 a lean, 1,328 of them steady.
- **Steady leans without a usable price at the five books:** 0. **Without a last pregame price:** 0.
- **Left out as errors** (worth more than 10% at noon)**:** 1.
- **How far back the first stored price is:** a median of 6.6 days before the noon look.
- **Circa agreeing:** not tested. The files have no Circa price for these seasons.

## Lean directions dealt to the wrong games

Each steady lean's direction is given to another game of the same market and season, 1,000 times. That should show only what betting costs.

| Measure                         | Games and markets | True leans | Dealt leans, mean and 95% range |
| ------------------------------- | ----------------- | ---------- | ------------------------------- |
| Value at the last pregame price | 1,328             | -3.19%     | -3.26% (-3.43 to -3.10)         |
| Actual profit                   | 1,328             | -2.48%     | -2.48% (-7.78 to +2.60)         |

_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._
