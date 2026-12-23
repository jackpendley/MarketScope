# First-touchdown and 2+ touchdown prices: 2023–24 (MS-134)

_Generated 2026-12-23 13:24 UTC · commit `59198d7` · reproduce with `marketscope_research.run_touchdown_prices`._

Registered in `research/PREREGISTRATION.md`, Addendum AQ, before any of these prices was compared with a result. Every estimate is fitted on one season and scored on the other. Intervals: 95%, resampling games. **Development on opened seasons: no claim, and not betting advice.**

## 1. Is the fair price right?

| Estimate                | Players | Touchdowns ÷ expected | Usable | Fitted on each season  |
| ----------------------- | ------- | --------------------- | ------ | ---------------------- |
| **Anytime**             | 9,419   | 1.02 (0.99 to 1.06)   | yes    | 2023: 0.62, 2024: 0.58 |
| **First, direct**       | 3,255   | 1.02 (0.95 to 1.09)   | yes    | 2023: 0.41, 2024: 0.36 |
| **First, from anytime** | 9,419   | 0.99 (0.96 to 1.02)   | yes    | 2023: 1.05, 2024: 1.01 |
| **2+, from anytime**    | 4,353   | 1.08 (0.93 to 1.23)   | no     | 2023: 0.96, 2024: 1.01 |

On 3,161 players with both first-touchdown estimates, the one built from anytime prices has the lower log loss (gain +0.00053, -0.00111 to +0.00211).

| Estimate            | Players by chance | Expected | Happened | Players |
| ------------------- | ----------------- | -------- | -------- | ------- |
| Anytime             | lowest quarter    | 6.9%     | 5.9%     | 2,358   |
| Anytime             | second            | 13.2%    | 13.2%    | 2,355   |
| Anytime             | third             | 22.2%    | 22.8%    | 2,358   |
| Anytime             | highest quarter   | 40.3%    | 42.5%    | 2,348   |
| First, direct       | lowest quarter    | 6.0%     | 5.8%     | 815     |
| First, direct       | second            | 8.0%     | 6.3%     | 814     |
| First, direct       | third             | 10.0%    | 10.5%    | 812     |
| First, direct       | highest quarter   | 14.3%    | 16.6%    | 814     |
| First, from anytime | lowest quarter    | 1.5%     | 1.0%     | 2,355   |
| First, from anytime | second            | 3.0%     | 2.8%     | 2,355   |
| First, from anytime | third             | 5.3%     | 4.9%     | 2,354   |
| First, from anytime | highest quarter   | 10.9%    | 12.0%    | 2,355   |
| 2+, from anytime    | lowest quarter    | 0.2%     | 0.3%     | 1,089   |
| 2+, from anytime    | second            | 1.0%     | 1.2%     | 1,091   |
| 2+, from anytime    | third             | 2.9%     | 4.1%     | 1,085   |
| 2+, from anytime    | highest quarter   | 10.5%    | 10.2%    | 1,088   |

## 2. Do the five books pay more than that?

Bets worth 5% to 30% at the held-out estimate, first look, best price.

| Bets                    | Count | Value expected | Value at the last look  | Profit per unit (95%)  |
| ----------------------- | ----- | -------------- | ----------------------- | ---------------------- |
| **First, direct**       | 1,435 | +13.1%         | +12.3% (+11.6 to +12.9) | +8.2% (-8.3 to +24.4)  |
| **First, from anytime** | 1,456 | +10.8%         | +8.9% (+8.2 to +9.7)    | +18.0% (-1.0 to +36.8) |
| **2+, from anytime**    | 444   | +10.9%         | +8.6% (+7.3 to +9.8)    | -0.6% (-32.5 to +32.3) |

**Goes on: first, from anytime.**

## Beside it (never claimed)

Betting every listed player the estimate covers, at the best of five prices:

| Bets                | Count | Value expected | Value at the last look  | Profit per unit (95%)   |
| ------------------- | ----- | -------------- | ----------------------- | ----------------------- |
| Anytime             | 9,955 | -14.6%         | -13.1% (-13.5 to -12.7) | -14.6% (-18.5 to -10.5) |
| First, direct       | 3,566 | -2.0%          | -2.4% (-3.1 to -1.7)    | -5.6% (-12.7 to +1.3)   |
| First, from anytime | 9,955 | -15.5%         | -13.9% (-14.4 to -13.3) | -22.4% (-27.7 to -16.9) |
| 2+, from anytime    | 4,305 | -35.4%         | -32.4% (-33.9 to -31.0) | -24.3% (-39.1 to -8.7)  |

| Bets                                  | Count | Value expected | Value at the last look  | Profit per unit (95%)     |
| ------------------------------------- | ----- | -------------- | ----------------------- | ------------------------- |
| First, from anytime: at least 2%      | 1,882 | +8.2%          | +6.7% (+6.1 to +7.3)    | +8.6% (-6.7 to +23.8)     |
| First, from anytime: at least 10%     | 882   | +15.4%         | +13.2% (+12.3 to +14.1) | +21.9% (-4.6 to +49.6)    |
| First, direct: at least 2%            | 1,710 | +10.6%         | +10.0% (+9.4 to +10.6)  | +3.5% (-11.0 to +17.9)    |
| First, direct: at least 10%           | 1,053 | +17.0%         | +16.0% (+15.3 to +16.8) | +3.3% (-16.1 to +23.5)    |
| 2+, from anytime: at least 2%         | 577   | +8.4%          | +6.6% (+5.5 to +7.7)    | +1.3% (-25.5 to +30.9)    |
| 2+, from anytime: at least 10%        | 264   | +15.2%         | +11.6% (+9.9 to +13.3)  | -17.3% (-53.0 to +26.9)   |
| Anytime at AO-1's rule, fitted margin | 825   | +4.3%          | +1.4% (+0.8 to +2.0)    | +5.6% (-4.8 to +16.6)     |
| First, direct, 2023                   | 950   | +13.7%         | +13.7% (+13.0 to +14.5) | +5.4% (-12.0 to +23.7)    |
| First, direct, 2024                   | 485   | +11.9%         | +9.3% (+8.1 to +10.5)   | +13.6% (-18.3 to +46.3)   |
| First, direct, BetMGM                 | 452   | +13.4%         | +12.8% (+11.8 to +13.9) | +36.4% (+3.9 to +71.0)    |
| First, direct, DraftKings             | 533   | +12.9%         | +13.0% (+11.8 to +14.3) | +1.0% (-25.3 to +26.9)    |
| First, direct, FanDuel                | 441   | +13.0%         | +10.9% (+9.8 to +12.1)  | -12.7% (-43.8 to +20.5)   |
| First, direct, Hard Rock              | 3     | +13.3%         | –                       | –                         |
| First, direct, Caesars                | 6     | +11.4%         | –                       | –                         |
| First, direct, price 1 to 5           | 1     | +11.8%         | –                       | –                         |
| First, direct, price 5 to 10          | 230   | +10.3%         | +9.9% (+8.6 to +11.1)   | +41.0% (+5.6 to +77.0)    |
| First, direct, price 10 to 26         | 1,204 | +13.6%         | +12.7% (+11.9 to +13.5) | +1.7% (-17.0 to +20.8)    |
| First, from anytime, 2023             | 700   | +10.8%         | +9.4% (+8.1 to +10.7)   | +30.3% (+2.6 to +59.2)    |
| First, from anytime, 2024             | 756   | +10.9%         | +8.6% (+7.7 to +9.5)    | +6.6% (-16.8 to +32.0)    |
| First, from anytime, BetMGM           | 426   | +11.1%         | +9.9% (+8.7 to +11.0)   | +28.7% (-6.2 to +66.7)    |
| First, from anytime, DraftKings       | 658   | +10.5%         | +8.5% (+7.1 to +9.7)    | +21.1% (-6.1 to +51.3)    |
| First, from anytime, FanDuel          | 349   | +11.0%         | +8.2% (+7.0 to +9.4)    | +1.1% (-38.9 to +42.2)    |
| First, from anytime, Hard Rock        | 6     | +8.9%          | –                       | –                         |
| First, from anytime, Caesars          | 17    | +11.8%         | +9.4% (+2.7 to +15.2)   | +17.6% (-100.0 to +223.5) |
| First, from anytime, price 1 to 5     | 7     | +8.1%          | –                       | –                         |
| First, from anytime, price 5 to 10    | 275   | +9.3%          | +7.1% (+5.8 to +8.4)    | +14.5% (-15.2 to +45.4)   |
| First, from anytime, price 10 to 26   | 1,174 | +11.2%         | +9.3% (+8.5 to +10.1)   | +18.4% (-4.7 to +41.9)    |
| 2+, from anytime, 2024                | 444   | +10.9%         | +8.6% (+7.3 to +9.8)    | -0.6% (-32.5 to +32.3)    |
| 2+, from anytime, BetMGM              | 164   | +11.5%         | +11.1% (+9.2 to +12.9)  | -12.7% (-59.4 to +45.2)   |
| 2+, from anytime, DraftKings          | 41    | +10.3%         | +7.4% (+4.7 to +10.6)   | -50.0% (-100.0 to +30.8)  |
| 2+, from anytime, FanDuel             | 238   | +10.6%         | +6.8% (+5.1 to +8.4)    | +6.8% (-36.3 to +56.6)    |
| 2+, from anytime, Hard Rock           | 1     | +6.9%          | –                       | –                         |
| 2+, from anytime, price 1 to 5        | 20    | +8.9%          | +5.7% (+2.1 to +9.3)    | +5.0% (-70.0 to +90.0)    |
| 2+, from anytime, price 5 to 10       | 138   | +11.1%         | +9.2% (+7.3 to +11.0)   | -57.7% (-82.1 to -30.3)   |
| 2+, from anytime, price 10 to 26      | 286   | +11.0%         | +8.5% (+6.8 to +10.2)   | +26.6% (-18.3 to +77.2)   |

## What this can't see

Stake limits, which are lowest in these markets; refused bets; a price that was gone minutes later; and each book's own rule for a player who enters after the first touchdown.

_Plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
