# How bets in one NFL game move together, 2018–24 (MS-177)

_Generated 2026-12-31 18:01 UTC · commit `c64af1c` · reproduce with `marketscope_research.run_same_game`._

Rules: `research/PREREGISTRATION.md`, Addendum BP-2, committed first. Links fitted on 2018–21 and checked on 2022–24. 95% intervals, resampling games. **A check of a tool on closing lines and our own player estimates, not on sportsbook prices for these bets, and not betting advice.**

## 1. The check

A family passes when its log loss beats multiplying the chances, and hits divided by expected hits is within 5% with an interval inside 0.90 to 1.10, for pairs that help each other and pairs that hurt.

| Bets | Combinations | Change in log loss × 1,000 | Pairs that help: hits ÷ expected | if multiplied | Pairs that hurt: hits ÷ expected | if multiplied | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Result, total and team points | 30,228 | -26.64 (-27.92 to -25.39) | 1.00 (0.99 to 1.01) | 1.32 | 1.01 (0.98 to 1.03) | 0.68 | **passes** |
| Quarterback and his receivers | 41,332 | -4.19 (-5.09 to -3.32) | 1.01 (0.99 to 1.03) | 1.13 | 0.99 (0.97 to 1.01) | 0.87 | **passes** |
| Scorer and the result, points or total | 123,142 | -3.74 (-4.68 to -2.80) | 1.03 (0.99 to 1.08) | 1.23 | 1.00 (0.97 to 1.04) | 0.81 | **passes** |
| Runner and the result, points or total | 61,244 | -3.62 (-4.56 to -2.69) | 1.04 (1.02 to 1.06) | 1.14 | 0.96 (0.93 to 0.98) | 0.86 | **passes** |
| Quarterback or receiver and the result, points or total | 232,708 | -0.59 (-0.86 to -0.33) | 1.00 (0.99 to 1.01) | 1.05 | 1.00 (0.99 to 1.01) | 0.95 | **passes** |
| Scorer and yards on his team | 218,138 | -1.63 (-1.88 to -1.36) | 1.02 (0.98 to 1.05) | 1.08 | 1.02 (0.99 to 1.06) | 0.94 | **passes** |
| Two scorers | 85,246 | -0.03 (-0.22 to +0.18) | 1.05 (0.98 to 1.12) | 1.10 | 1.08 (1.01 to 1.15) | 0.97 | doesn't pass |
| Other yards, and opponents | 667,856 | -0.07 (-0.12 to -0.01) | 1.00 (0.99 to 1.01) | 1.02 | 1.01 (1.00 to 1.02) | 0.99 | **passes** |
| 3 legs | 25,620 | -2.23 (-3.02 to -1.42) | 1.04 (0.98 to 1.09) | 1.17 | 0.99 (0.92 to 1.06) | 0.87 | **passes** |
| 4 legs | 25,620 | -1.82 (-2.46 to -1.19) | 1.07 (0.98 to 1.16) | 1.27 | 0.96 (0.87 to 1.06) | 0.79 | doesn't pass |

## 2. The proof: each second bet taken from another game

Nothing links them, so the links must lose to multiplying (a change above zero).

| Bets | Change in log loss × 1,000 |
| --- | --- |
| Result, total and team points | +30.01 (+26.98 to +33.00) |
| Quarterback and his receivers | +2.75 (+1.55 to +3.97) |
| Scorer and the result, points or total | +2.82 (+1.86 to +3.81) |
| Runner and the result, points or total | +2.57 (+1.97 to +3.16) |
| Quarterback or receiver and the result, points or total | +0.82 (+0.59 to +1.06) |
| Scorer and yards on his team | +1.50 (+1.21 to +1.81) |
| Two scorers | +0.52 (+0.29 to +0.77) |
| Other yards, and opponents | +0.09 (+0.04 to +0.15) |

## 3. Estimate → what happened, by fifths of the estimate

| Bets | Lowest | Second | Middle | Fourth | Highest |
| --- | --- | --- | --- | --- | --- |
| Result, total and team points | 9.9% → 10.0% | 16.6% → 16.9% | 24.9% → 24.5% | 32.9% → 33.2% | 40.7% → 40.4% |
| Quarterback and his receivers | 6.5% → 5.9% | 14.1% → 14.4% | 23.2% → 23.3% | 32.8% → 33.5% | 48.4% → 48.0% |
| Scorer and the result, points or total | 4.7% → 4.5% | 7.4% → 7.0% | 9.9% → 9.8% | 13.7% → 14.2% | 21.8% → 23.3% |
| Runner and the result, points or total | 12.5% → 11.8% | 19.0% → 18.7% | 24.6% → 24.1% | 30.4% → 30.7% | 38.5% → 39.8% |
| Quarterback or receiver and the result, points or total | 12.6% → 13.2% | 19.3% → 19.8% | 24.7% → 24.7% | 29.8% → 29.4% | 38.5% → 37.9% |
| Scorer and yards on his team | 4.2% → 4.1% | 7.0% → 6.7% | 9.6% → 9.5% | 13.5% → 14.1% | 22.8% → 24.0% |
| Two scorers | 1.6% → 1.6% | 2.7% → 2.7% | 4.0% → 4.2% | 5.8% → 6.2% | 11.0% → 12.2% |
| Other yards, and opponents | 6.7% → 6.5% | 12.8% → 13.2% | 18.7% → 19.3% | 25.9% → 26.0% | 39.1% → 38.5% |

## 4. Hits ÷ expected for pairs that help each other, other ways (never claimed)

| Way | Result, total, points | QB + receivers | Scorer + game | Runner + game | Passing + game | Scorer + yards | Two scorers | Other |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Without the 17-week shift | 1.00 (0.98 to 1.01) | 1.01 (0.99 to 1.03) | 1.02 (0.98 to 1.07) | 1.04 (1.02 to 1.06) | 1.00 (0.99 to 1.01) | 1.02 (0.99 to 1.05) | 1.05 (0.98 to 1.12) | 1.00 (0.99 to 1.01) |
| Each season right on average | 1.00 (0.99 to 1.01) | 1.01 (0.99 to 1.02) | 1.01 (0.96 to 1.05) | 1.04 (1.02 to 1.06) | 1.00 (0.99 to 1.01) | 1.00 (0.97 to 1.03) | 1.02 (0.95 to 1.08) | 0.99 (0.98 to 1.00) |
| 2022 | 1.00 (0.98 to 1.02) | 1.00 (0.97 to 1.03) | 1.01 (0.93 to 1.09) | 1.05 (1.01 to 1.08) | 1.00 (0.99 to 1.02) | 1.01 (0.95 to 1.07) | 1.06 (0.94 to 1.18) | 0.99 (0.98 to 1.01) |
| 2023 | 1.00 (0.98 to 1.02) | 1.02 (0.99 to 1.04) | 1.04 (0.96 to 1.12) | 1.04 (1.00 to 1.08) | 0.99 (0.97 to 1.01) | 1.01 (0.95 to 1.07) | 1.06 (0.95 to 1.19) | 1.00 (0.99 to 1.02) |
| 2024 | 0.99 (0.97 to 1.01) | 1.01 (0.98 to 1.04) | 1.04 (0.97 to 1.12) | 1.02 (0.98 to 1.05) | 1.00 (0.98 to 1.02) | 1.02 (0.98 to 1.08) | 1.03 (0.92 to 1.15) | 1.00 (0.98 to 1.01) |

## 5. Each kind of bet on its own, 2022–24

| Kind | Bets | Expected | Happened |
| --- | --- | --- | --- |
| cover | 826 | 49.8% | 50.4% |
| over | 844 | 47.4% | 48.2% |
| pass | 1,766 | 55.8% | 55.9% |
| points | 1,708 | 47.5% | 48.6% |
| rec1 | 2,107 | 51.2% | 51.8% |
| rec2 | 7,872 | 43.6% | 44.1% |
| rush | 3,091 | 46.7% | 46.4% |
| td_catch | 7,539 | 21.4% | 21.8% |
| td_qb | 1,183 | 17.7% | 19.0% |
| td_run | 3,710 | 27.9% | 28.2% |
| win | 852 | 55.3% | 56.0% |

## 6. The links

0 is no link, 1 is moving in lockstep. Margins are from the player's team's side, or the favorite's with a total. `rec1` is a receiver projected for 50 yards or more, `rec2` for fewer.

| First | Second | Who | Link | Pairs |
| --- | --- | --- | --- | --- |
| margin | pass | own | +0.05 | 2,175 |
| margin | points | own | +0.70 | 2,130 |
| margin | rec1 | own | +0.04 | 2,893 |
| margin | rec2 | own | -0.02 | 9,968 |
| margin | rush | own | +0.24 | 3,896 |
| margin | td_catch | own | +0.15 | 7,522 |
| margin | td_qb | own | +0.16 | 961 |
| margin | td_run | own | +0.27 | 3,611 |
| margin | total | favorite | +0.03 | 1,053 |
| pass | pass | opponent | +0.16 | 1,137 |
| pass | rec1 | opponent | +0.07 | 3,034 |
| pass | rec1 | team | +0.38 | 3,042 |
| pass | rec2 | opponent | +0.04 | 10,385 |
| pass | rec2 | team | +0.22 | 10,424 |
| pass | rush | opponent | -0.02 | 4,063 |
| pass | rush | team | -0.09 | 4,082 |
| pass | td_catch | opponent | +0.11 | 7,849 |
| pass | td_catch | team | +0.17 | 7,837 |
| pass | td_qb | opponent | +0.09 | 994 |
| pass | td_qb | self | +0.01 | 922 |
| pass | td_run | opponent | +0.04 | 3,764 |
| pass | td_run | team | +0.05 | 3,773 |
| points | pass | opponent | +0.21 | 2,222 |
| points | pass | team | +0.28 | 2,222 |
| points | points | opponent | +0.02 | 1,088 |
| points | rec1 | opponent | +0.11 | 2,949 |
| points | rec1 | team | +0.18 | 2,949 |
| points | rec2 | opponent | +0.08 | 10,192 |
| points | rec2 | team | +0.06 | 10,192 |
| points | rush | opponent | -0.14 | 3,977 |
| points | rush | team | +0.19 | 3,977 |
| points | td_catch | opponent | +0.08 | 7,642 |
| points | td_catch | team | +0.29 | 7,642 |
| points | td_qb | opponent | -0.02 | 976 |
| points | td_qb | team | +0.20 | 976 |
| points | td_run | opponent | -0.03 | 3,674 |
| points | td_run | team | +0.35 | 3,674 |
| rec1 | rec1 | opponent | +0.04 | 2,068 |
| rec1 | rec1 | team | -0.01 | 1,344 |
| rec1 | rec2 | opponent | +0.01 | 13,815 |
| rec1 | rec2 | team | -0.01 | 12,396 |
| rec1 | rush | opponent | -0.01 | 5,406 |
| rec1 | rush | team | -0.05 | 5,370 |
| rec1 | td_catch | opponent | +0.05 | 10,695 |
| rec1 | td_catch | self | +0.46 | 2,235 |
| rec1 | td_catch | team | +0.02 | 8,652 |
| rec1 | td_qb | opponent | -0.00 | 1,346 |
| rec1 | td_qb | team | -0.05 | 1,408 |
| rec1 | td_run | opponent | +0.04 | 5,087 |
| rec1 | td_run | team | +0.01 | 5,141 |
| rec2 | rec2 | opponent | +0.01 | 23,878 |
| rec2 | rec2 | team | +0.00 | 21,204 |
| rec2 | rush | opponent | +0.01 | 18,696 |
| rec2 | rush | self | +0.11 | 2,531 |
| rec2 | rush | team | -0.04 | 16,405 |
| rec2 | td_catch | opponent | +0.04 | 35,562 |
| rec2 | td_catch | self | +0.48 | 4,598 |
| rec2 | td_catch | team | -0.01 | 31,561 |
| rec2 | td_qb | opponent | +0.02 | 4,573 |
| rec2 | td_qb | team | -0.02 | 4,437 |
| rec2 | td_run | opponent | +0.02 | 17,158 |
| rec2 | td_run | self | +0.25 | 2,153 |
| rec2 | td_run | team | -0.02 | 15,080 |
| rush | rush | opponent | -0.09 | 3,632 |
| rush | rush | team | -0.00 | 2,207 |
| rush | td_catch | opponent | -0.03 | 13,887 |
| rush | td_catch | team | -0.01 | 13,874 |
| rush | td_qb | opponent | -0.04 | 1,783 |
| rush | td_qb | team | +0.07 | 1,767 |
| rush | td_run | opponent | -0.06 | 6,678 |
| rush | td_run | self | +0.42 | 2,882 |
| rush | td_run | team | -0.07 | 4,298 |
| td_catch | td_catch | opponent | +0.04 | 17,713 |
| td_catch | td_catch | team | -0.06 | 15,115 |
| td_catch | td_qb | opponent | -0.03 | 4,543 |
| td_catch | td_qb | team | -0.10 | 4,674 |
| td_run | td_catch | opponent | +0.02 | 17,092 |
| td_run | td_catch | team | -0.08 | 17,049 |
| td_run | td_qb | opponent | +0.03 | 2,186 |
| td_run | td_qb | team | -0.10 | 2,192 |
| td_run | td_run | opponent | -0.02 | 4,096 |
| td_run | td_run | team | -0.07 | 2,720 |
| total | pass | game | +0.35 | 2,199 |
| total | points | game | +0.71 | 2,152 |
| total | rec1 | game | +0.20 | 2,916 |
| total | rec2 | game | +0.10 | 10,083 |
| total | rush | game | +0.03 | 3,939 |
| total | td_catch | game | +0.27 | 7,550 |
| total | td_qb | game | +0.13 | 965 |
| total | td_run | game | +0.23 | 3,630 |

## What this can't see

What sportsbooks charge for these slips: no past price is free. Our own estimates of each player know less than a sportsbook's, so links between two players' yards may be a little too high for use with market prices. The closing line has no time stamp.

_Schedules, closing lines, plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
