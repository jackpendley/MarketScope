# Live betting on game lines, weeks 1–9 of 2026 (MS-176)

_Generated 2026-12-31 23:23 UTC · commit `5153d92` · reproduce with `marketscope_research.run_in_play --phase explore`._

Rules: `research/PREREGISTRATION.md`, Addendum BO. 136 games. Jack's five books against Pinnacle's no-vig price at the same line, in play; 95% intervals resample games. Weeks 1–9 explore and prove nothing. **Analysis, not betting advice.**

## BO-1, any time in play

|                                  | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)     |
| -------------------------------- | ----- | ----- | -------------- | --------------------------- | ----------------------- |
| **The registered rule**          | 4,534 | 136   | +4.7%          | +3.6% (+1.8 to +5.4)        | +3.7% (-1.4 to +8.7)    |
| Books' clocks moved by their lag | 3,707 | 136   | +4.7%          | +3.6% (+1.6 to +5.7)        | +4.2% (-1.4 to +9.6)    |
| The opposite side, same moment   | 4,534 | 136   | -15.9%         | -14.4% (-15.9 to -13.0)     | -14.1% (-18.2 to -10.0) |

- Yes: the lower limit of the mean value is above zero
- Yes: mean actual profit is above zero
- Yes: the lower limit is still above zero with the books' clocks moved
- Yes: at least 50 gaps in 25 games

Judged on time 40%, later in the next five minutes 30%, by the result 30%. Results from other games: +4.8% (+0.6 to +9.4) (middle 95% of 300 deals).

## BO-2, halftime

|                                  | Gaps | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)    |
| -------------------------------- | ---- | ----- | -------------- | --------------------------- | ---------------------- |
| **The registered rule**          | 189  | 95    | +4.1%          | +1.6% (-2.2 to +5.1)        | +7.0% (-11.6 to +25.3) |
| Books' clocks moved by their lag | 170  | 94    | +4.1%          | +1.2% (-2.9 to +5.2)        | +8.4% (-10.5 to +26.7) |
| The opposite side, same moment   | 189  | 95    | -15.8%         | -13.2% (-16.6 to -9.7)      | -17.0% (-32.5 to -1.4) |

- **No**: the lower limit of the mean value is above zero
- Yes: mean actual profit is above zero
- **No**: the lower limit is still above zero with the books' clocks moved
- Yes: at least 50 gaps in 25 games

Judged on time 62%, later in the next five minutes 31%, by the result 7%. Results from other games: +3.8% (-9.9 to +18.0) (middle 95% of 300 deals).

## How long gaps last

Every stretch with a price worth 2% to 10%, each line and side counted by itself, whether or not it was bet.

|                 | Gaps    | Median | Over 10 s      | Over 30 s      | Over 60 s     | Over 120 s |
| --------------- | ------- | ------ | -------------- | -------------- | ------------- | ---------- |
| **Jack's five** | 135,901 | 9 s    | 64,899 (47.8%) | 24,274 (17.9%) | 5,067 (3.7%)  | 653 (0.5%) |
| – during play   | 118,127 | 8 s    | 53,035 (44.9%) | 17,706 (15.0%) | 2,042 (1.7%)  | 340 (0.3%) |
| – other break   | 16,115  | 18 s   | 10,613 (65.9%) | 5,808 (36.0%)  | 2,631 (16.3%) | 263 (1.6%) |
| – halftime      | 1,659   | 26 s   | 1,251 (75.4%)  | 760 (45.8%)    | 394 (23.7%)   | 50 (3.0%)  |
| Bally Bet       | 57,963  | 9 s    | 27,739 (47.9%) | 9,564 (16.5%)  | 2,513 (4.3%)  | 231 (0.4%) |
| bet365          | 13,221  | 13 s   | 7,662 (58.0%)  | 3,013 (22.8%)  | 563 (4.3%)    | 109 (0.8%) |
| Betfred         | 20,889  | 5 s    | 6,945 (33.2%)  | 1,981 (9.5%)   | 524 (2.5%)    | 59 (0.3%)  |
| BetMGM          | 30,238  | 15 s   | 18,842 (62.3%) | 7,817 (25.9%)  | 1,458 (4.8%)  | 152 (0.5%) |
| BetRivers       | 81,082  | 11 s   | 42,515 (52.4%) | 15,517 (19.1%) | 4,020 (5.0%)  | 475 (0.6%) |
| Bookmaker.eu    | 20,494  | 7 s    | 8,415 (41.1%)  | 2,576 (12.6%)  | 448 (2.2%)    | 62 (0.3%)  |
| Caesars         | 15,991  | 10 s   | 7,903 (49.4%)  | 1,827 (11.4%)  | 521 (3.3%)    | 102 (0.6%) |
| Circa           | 2,205   | 9 s    | 1,019 (46.2%)  | 298 (13.5%)    | 100 (4.5%)    | 6 (0.3%)   |
| Desert Diamond  | 41,884  | 10 s   | 20,887 (49.9%) | 7,899 (18.9%)  | 1,958 (4.7%)  | 169 (0.4%) |
| DraftKings      | 39,837  | 5 s    | 15,892 (39.9%) | 6,037 (15.2%)  | 1,321 (3.3%)  | 172 (0.4%) |
| Fanatics        | 17,045  | 11 s   | 9,000 (52.8%)  | 3,540 (20.8%)  | 677 (4.0%)    | 34 (0.2%)  |
| FanDuel         | 34,722  | 7 s    | 14,734 (42.4%) | 6,129 (17.7%)  | 1,333 (3.8%)  | 177 (0.5%) |
| Hard Rock       | 15,113  | 10 s   | 7,528 (49.8%)  | 2,464 (16.3%)  | 434 (2.9%)    | 50 (0.3%)  |
| Kalshi          | 24,663  | 9 s    | 11,921 (48.3%) | 4,189 (17.0%)  | 736 (3.0%)    | 109 (0.4%) |
| Novig           | 59,163  | 11 s   | 30,570 (51.7%) | 12,454 (21.1%) | 3,446 (5.8%)  | 682 (1.2%) |
| ProphetX        | 16,813  | 4 s    | 5,119 (30.4%)  | 1,447 (8.6%)   | 440 (2.6%)    | 64 (0.4%)  |
| theScore Bet    | 32,549  | 12 s   | 19,243 (59.1%) | 5,156 (15.8%)  | 1,291 (4.0%)  | 140 (0.4%) |

## Value by how long the gap had stood

|                 | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)     |
| --------------- | ----- | ----- | -------------- | --------------------------- | ----------------------- |
| 10 s            | 6,868 | 136   | +4.6%          | +2.3% (+0.7 to +3.8)        | +3.3% (-0.8 to +7.2)    |
| 30 s            | 4,534 | 136   | +4.7%          | +3.6% (+1.8 to +5.4)        | +3.7% (-1.4 to +8.7)    |
| 60 s            | 1,852 | 136   | +4.6%          | +3.6% (+0.8 to +6.5)        | +5.8% (-1.5 to +13.2)   |
| 120 s           | 350   | 116   | +4.4%          | +4.3% (-2.5 to +11.4)       | +5.1% (-8.7 to +18.7)   |
| 10 s, halftime  | 198   | 99    | +4.0%          | +0.7% (-2.9 to +4.1)        | +4.4% (-13.7 to +22.0)  |
| 30 s, halftime  | 189   | 95    | +4.1%          | +1.6% (-2.2 to +5.1)        | +7.0% (-11.6 to +25.3)  |
| 60 s, halftime  | 146   | 85    | +4.2%          | +1.9% (-3.1 to +6.7)        | +8.7% (-11.3 to +28.0)  |
| 120 s, halftime | 33    | 29    | +3.7%          | +3.8% (-5.2 to +12.3)       | +14.3% (-22.1 to +46.1) |

## By book, market and moment

Each book is counted alone, so these rows don't add up to the pooled one.

|                               | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)    |
| ----------------------------- | ----- | ----- | -------------- | --------------------------- | ---------------------- |
| DraftKings                    | 1,626 | 136   | +4.4%          | +2.2% (-1.4 to +5.9)        | -0.3% (-8.9 to +8.5)   |
| FanDuel                       | 2,007 | 136   | +4.2%          | +2.5% (-0.7 to +5.7)        | +2.5% (-5.9 to +11.1)  |
| BetMGM                        | 1,709 | 132   | +5.4%          | +5.0% (+2.1 to +7.8)        | +4.2% (-2.9 to +11.4)  |
| Caesars                       | 912   | 110   | +4.1%          | +2.6% (-1.9 to +7.2)        | +6.2% (-5.0 to +17.4)  |
| Hard Rock                     | 651   | 100   | +4.3%          | +1.4% (-4.1 to +6.6)        | +6.4% (-6.5 to +18.9)  |
| Bally Bet                     | 1,730 | 136   | +4.4%          | +1.6% (-1.8 to +5.0)        | +5.7% (-2.0 to +13.3)  |
| bet365                        | 1,234 | 122   | +5.2%          | +5.7% (+2.5 to +8.8)        | +2.9% (-5.1 to +11.2)  |
| Betfred                       | 1,037 | 136   | +4.8%          | +5.0% (+1.7 to +8.0)        | +4.2% (-3.4 to +12.0)  |
| BetRivers                     | 2,471 | 136   | +4.4%          | +4.0% (+1.2 to +6.6)        | +6.7% (-0.0 to +13.2)  |
| Bookmaker.eu                  | 686   | 71    | +3.9%          | +0.4% (-4.2 to +5.1)        | +2.5% (-7.1 to +11.8)  |
| Circa                         | 142   | 27    | +4.9%          | +3.6% (-4.8 to +12.0)       | -5.6% (-31.7 to +21.8) |
| Desert Diamond                | 1,293 | 73    | +4.4%          | +4.9% (+1.4 to +8.4)        | +3.1% (-5.3 to +11.2)  |
| Fanatics                      | 1,157 | 120   | +4.8%          | +5.4% (+1.5 to +9.3)        | +9.6% (-1.5 to +20.3)  |
| theScore Bet                  | 2,040 | 136   | +4.5%          | +3.9% (+1.5 to +6.4)        | +6.3% (-0.8 to +13.2)  |
| Without BetMGM                | 3,575 | 136   | +4.3%          | +2.5% (+0.2 to +4.8)        | +1.8% (-4.4 to +8.0)   |
| Books beyond the five, pooled | 5,804 | 136   | +4.7%          | +4.3% (+2.9 to +5.8)        | +4.6% (+0.7 to +8.5)   |
| Moneyline                     | 295   | 86    | +4.1%          | +1.8% (-1.4 to +4.9)        | -10.1% (-27.7 to +7.9) |
| Spreads                       | 2,115 | 136   | +4.7%          | +4.3% (+1.1 to +7.4)        | +5.3% (-2.1 to +12.9)  |
| Totals                        | 2,124 | 136   | +4.8%          | +3.2% (+0.7 to +5.7)        | +3.9% (-2.6 to +10.1)  |
| During play                   | 2,824 | 136   | +4.8%          | +2.7% (+0.2 to +5.1)        | +2.4% (-3.3 to +8.1)   |
| Other break                   | 1,537 | 136   | +4.6%          | +5.4% (+2.5 to +8.5)        | +6.0% (-1.6 to +13.4)  |
| Halftime                      | 173   | 91    | +4.1%          | +1.9% (-1.8 to +5.6)        | +4.4% (-13.4 to +22.2) |
| Opened because Pinnacle moved | 3,260 | 136   | +4.9%          | +3.7% (+1.7 to +5.8)        | +4.5% (-1.1 to +9.8)   |
| Opened because the book moved | 1,274 | 136   | +4.3%          | +3.2% (-0.2 to +6.8)        | +1.6% (-5.6 to +8.7)   |

Halftime alone, by book:

|                | Gaps | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)     |
| -------------- | ---- | ----- | -------------- | --------------------------- | ----------------------- |
| DraftKings     | 49   | 42    | +3.6%          | -4.0% (-11.0 to +1.8)       | +4.6% (-25.8 to +33.0)  |
| FanDuel        | 85   | 57    | +3.9%          | +0.6% (-5.1 to +6.4)        | +2.0% (-26.3 to +31.8)  |
| BetMGM         | 42   | 31    | +5.1%          | +7.5% (+3.7 to +14.0)       | +12.9% (-19.8 to +48.1) |
| Caesars        | 50   | 32    | +4.3%          | -0.5% (-8.7 to +6.9)        | +3.5% (-26.1 to +32.7)  |
| Hard Rock      | 18   | 14    | +3.5%          | +10.9% (+1.1 to +25.7)      | +35.2% (-18.9 to +78.8) |
| Bally Bet      | 60   | 46    | +3.8%          | +3.0% (-1.8 to +8.4)        | -3.2% (-26.4 to +20.4)  |
| bet365         | 29   | 22    | +5.6%          | +13.7% (+5.9 to +23.3)      | +8.8% (-35.1 to +53.5)  |
| Betfred        | 51   | 43    | +4.7%          | +10.7% (+4.7 to +17.8)      | +21.3% (-6.1 to +47.7)  |
| BetRivers      | 94   | 67    | +4.1%          | +5.1% (+0.9 to +10.2)       | +5.8% (-13.4 to +26.2)  |
| Bookmaker.eu   | 30   | 20    | +3.5%          | +5.7% (-6.6 to +18.7)       | +29.1% (-23.6 to +81.1) |
| Circa          | 6    | 6     | +4.9%          | –                           | –                       |
| Desert Diamond | 48   | 34    | +4.0%          | +3.3% (-3.3 to +10.2)       | -5.2% (-34.2 to +23.1)  |
| Fanatics       | 25   | 17    | +4.8%          | +9.4% (+3.4 to +22.1)       | -17.3% (-64.4 to +22.7) |
| theScore Bet   | 71   | 55    | +4.1%          | +5.5% (-0.2 to +11.3)       | +6.3% (-18.5 to +31.8)  |
| Without BetMGM | 160  | 86    | +3.9%          | +0.9% (-3.1 to +4.7)        | +5.8% (-14.7 to +25.8)  |

## Is it real, or one feed running late?

Seconds each feed runs behind Pinnacle's. After a score: the first time its moneyline closes or moves, less Pinnacle's, on the same play. Best match: the shift at which its price changes line up best with Pinnacle's.

| Feed           | Scoring plays | After a score, median (middle half) | Best match | How well it matches | Best match with Kalshi | Clock check |
| -------------- | ------------- | ----------------------------------- | ---------- | ------------------- | ---------------------- | ----------- |
| Bally Bet      | 418           | +6 s (+4 to +8)                     | +10 s      | 0.31                | +7 s                   |             |
| bet365         | 117           | +135 s (+110 to +154)               | +50 s      | 0.01                | -73 s                  |             |
| Betfred        | 419           | +6 s (+3 to +11)                    | +10 s      | 0.08                | +9 s                   |             |
| BetMGM         | 260           | +9 s (+4 to +24)                    | +6 s       | 0.09                | +4 s                   | 10 s        |
| BetRivers      | 427           | +6 s (+4 to +8)                     | +9 s       | 0.37                | +7 s                   |             |
| Bookmaker.eu   | 184           | +2 s (+0 to +4)                     | +2 s       | 0.36                | +1 s                   |             |
| Caesars        | 346           | +15 s (+8 to +25)                   | +16 s      | 0.25                | +14 s                  | 16 s        |
| Circa          | 34            | +11 s (+6 to +14)                   | +11 s      | 0.18                | +10 s                  |             |
| Desert Diamond | 233           | +6 s (+4 to +8)                     | +8 s       | 0.38                | +6 s                   |             |
| DraftKings     | 447           | +9 s (+6 to +11)                    | +4 s       | 0.39                | +3 s                   | 10 s        |
| Fanatics       | 390           | +8 s (+4 to +13)                    | +10 s      | 0.21                | +8 s                   |             |
| FanDuel        | 475           | +9 s (+7 to +12)                    | +6 s       | 0.46                | +4 s                   | 10 s        |
| Hard Rock      | 294           | +5 s (+2 to +10)                    | +9 s       | 0.28                | +7 s                   | 10 s        |
| Kalshi         | 420           | +6 s (+4 to +14)                    | +3 s       | 0.29                | – s                    |             |
| Novig          | 286           | +9 s (+3 to +25)                    | +1 s       | 0.27                | +0 s                   |             |
| ProphetX       | 474           | +6 s (+3 to +10)                    | +4 s       | 0.21                | +2 s                   |             |
| theScore Bet   | 400           | +11 s (+8 to +15)                   | +17 s      | 0.23                | +15 s                  |             |

Pinnacle against Kalshi, whose feed never pauses: -6 s after a score, best match -3 s.

**The same bets, if the book's feed ran late by this much.** The bet is refused when the price had closed or got worse.

|                | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)     | Share still there |
| -------------- | ----- | ----- | -------------- | --------------------------- | ----------------------- | ----------------- |
| 5 s            | 4,174 | 136   | +4.7%          | +3.6% (+1.6 to +5.6)        | +3.7% (-1.5 to +8.9)    | 92%               |
| 10 s           | 3,746 | 136   | +4.7%          | +3.4% (+1.4 to +5.5)        | +4.4% (-1.3 to +9.8)    | 83%               |
| 20 s           | 2,925 | 136   | +4.7%          | +3.7% (+1.4 to +6.1)        | +5.3% (-0.6 to +10.9)   | 65%               |
| 30 s           | 2,640 | 136   | +4.7%          | +2.6% (+0.1 to +5.1)        | +3.7% (-2.5 to +9.7)    | 58%               |
| 60 s           | 1,967 | 136   | +4.8%          | +0.1% (-2.9 to +3.1)        | +3.6% (-2.8 to +9.8)    | 43%               |
| 5 s, halftime  | 179   | 95    | +4.2%          | +1.4% (-2.5 to +5.2)        | +8.5% (-10.5 to +26.8)  | 95%               |
| 10 s, halftime | 174   | 94    | +4.1%          | +1.3% (-2.7 to +5.2)        | +10.4% (-8.0 to +27.9)  | 92%               |
| 20 s, halftime | 161   | 92    | +4.0%          | +1.2% (-3.1 to +5.5)        | +10.2% (-9.6 to +29.7)  | 85%               |
| 30 s, halftime | 153   | 87    | +4.0%          | +0.0% (-4.1 to +4.0)        | +10.1% (-10.6 to +29.6) | 81%               |
| 60 s, halftime | 79    | 57    | +4.1%          | +0.3% (-4.6 to +4.8)        | +10.4% (-14.0 to +34.3) | 42%               |

**The whole rule run again with the books' clocks moved.** Plus means the book's feed is taken to run late by that much.

|                 | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)    |
| --------------- | ----- | ----- | -------------- | --------------------------- | ---------------------- |
| -60 s           | 6,197 | 136   | +5.4%          | +4.0% (+2.6 to +5.3)        | +4.6% (+1.0 to +8.1)   |
| -30 s           | 5,967 | 136   | +5.2%          | +3.7% (+2.2 to +5.2)        | +4.3% (+0.4 to +8.2)   |
| -20 s           | 4,890 | 136   | +4.9%          | +3.5% (+1.8 to +5.2)        | +3.9% (-0.8 to +8.4)   |
| -10 s           | 4,449 | 136   | +4.8%          | +3.2% (+1.5 to +4.9)        | +3.9% (-0.9 to +8.6)   |
| +0 s            | 4,534 | 136   | +4.7%          | +3.6% (+1.8 to +5.4)        | +3.7% (-1.4 to +8.7)   |
| +10 s           | 4,381 | 136   | +4.8%          | +1.9% (+0.0 to +3.8)        | +3.3% (-2.0 to +8.5)   |
| +20 s           | 3,862 | 136   | +5.0%          | +2.9% (+0.7 to +4.9)        | +3.8% (-1.6 to +9.1)   |
| +30 s           | 3,657 | 136   | +5.0%          | +3.6% (+1.3 to +5.8)        | +3.7% (-2.0 to +9.3)   |
| +60 s           | 5,808 | 136   | +5.5%          | -0.6% (-2.2 to +0.9)        | +0.4% (-3.2 to +4.0)   |
| -60 s, halftime | 229   | 106   | +4.2%          | +1.0% (-2.2 to +4.2)        | +5.8% (-9.8 to +20.8)  |
| -30 s, halftime | 212   | 100   | +4.2%          | +1.9% (-1.8 to +5.6)        | +5.9% (-10.6 to +22.2) |
| -20 s, halftime | 204   | 100   | +4.1%          | +1.4% (-2.5 to +5.1)        | +7.4% (-10.1 to +25.0) |
| -10 s, halftime | 191   | 96    | +4.1%          | +1.0% (-2.7 to +4.7)        | +4.5% (-13.7 to +21.7) |
| +0 s, halftime  | 189   | 95    | +4.1%          | +1.6% (-2.2 to +5.1)        | +7.0% (-11.6 to +25.3) |
| +10 s, halftime | 177   | 92    | +4.2%          | +1.5% (-1.8 to +4.8)        | +4.6% (-12.3 to +21.6) |
| +20 s, halftime | 171   | 91    | +4.2%          | +2.3% (-1.1 to +5.8)        | -5.3% (-23.7 to +12.6) |
| +30 s, halftime | 170   | 86    | +4.2%          | +1.5% (-2.2 to +5.3)        | +0.6% (-18.4 to +19.3) |
| +60 s, halftime | 183   | 92    | +4.0%          | +2.6% (-3.2 to +8.6)        | +7.8% (-10.6 to +24.7) |

## What a person could catch

Prices seen every 40 seconds, 15 seconds to act, 8 seconds held by the book, refused if worse by then. All eight starting points together, so counts are divided by eight.

|                  | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)    | Bets a game |
| ---------------- | ----- | ----- | -------------- | --------------------------- | ---------------------- | ----------- |
| Any time in play | 3,753 | 136   | +4.9%          | +2.2% (+0.5 to +3.9)        | +3.4% (-1.2 to +7.9)   | 27.6        |
| Halftime         | 201   | 118   | +4.1%          | +1.7% (-1.8 to +5.2)        | +16.1% (-0.2 to +31.7) | 1.5         |

## Closed and silent

Share of the time in play with no line open, and with the feed quiet for over a minute.

|                | Games | Moneyline closed | Spreads closed | Totals closed | Feed quiet |
| -------------- | ----- | ---------------- | -------------- | ------------- | ---------- |
| Bally Bet      | 136   | 29%              | 24%            | 27%           | 12%        |
| bet365         | 136   | 50%              | 22%            | 22%           | 21%        |
| Betfred        | 136   | 30%              | 87%            | 26%           | 11%        |
| BetMGM         | 132   | 56%              | 27%            | 27%           | 19%        |
| BetRivers      | 136   | 28%              | 25%            | 28%           | 13%        |
| Bookmaker.eu   | 89    | 55%              | 52%            | 52%           | 29%        |
| Caesars        | 134   | 34%              | 28%            | 31%           | 20%        |
| Circa          | 88    | 90%              | 88%            | 88%           | 80%        |
| Desert Diamond | 73    | 30%              | 27%            | 30%           | 15%        |
| DraftKings     | 136   | 25%              | 14%            | 16%           | 12%        |
| Fanatics       | 136   | 46%              | 73%            | 45%           | 35%        |
| FanDuel        | 136   | 19%              | 14%            | 17%           | 8%         |
| Hard Rock      | 129   | 51%              | 43%            | 43%           | 33%        |
| Kalshi         | 135   | 12%              | 4%             | 4%            | 4%         |
| Novig          | 136   | 45%              | 39%            | 40%           | 39%        |
| Pinnacle       | 136   | 46%              | 45%            | 46%           | 17%        |
| ProphetX       | 136   | 12%              | 25%            | 30%           | 1%         |
| theScore Bet   | 136   | 35%              | 34%            | 35%           | 16%        |

## Exchanges, after fees

Size is the dollars shown at the top when the price appeared.

|                     | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)    | Median size |
| ------------------- | ----- | ----- | -------------- | --------------------------- | ---------------------- | ----------- |
| Novig, 10 s         | 4,420 | 63    | +4.0%          | +2.3% (+0.8 to +3.9)        | +2.8% (-1.3 to +7.1)   | $540        |
| Novig, 30 s         | 2,898 | 63    | +4.0%          | +1.9% (+0.3 to +3.6)        | +0.1% (-5.4 to +5.7)   | $681        |
| Novig, 60 s         | 1,359 | 63    | +3.8%          | +3.8% (+0.9 to +6.8)        | +2.5% (-5.9 to +11.5)  | $745        |
| Novig, 120 s        | 416   | 62    | +3.9%          | +2.3% (-2.7 to +7.2)        | +0.6% (-12.9 to +15.2) | $797        |
| ProphetX, 10 s      | 2,346 | 135   | +3.6%          | +2.5% (+0.3 to +4.7)        | +4.7% (-1.7 to +11.1)  | $130        |
| ProphetX, 30 s      | 958   | 131   | +3.5%          | +2.0% (-1.2 to +5.3)        | +2.8% (-5.6 to +11.5)  | $115        |
| ProphetX, 60 s      | 339   | 112   | +3.4%          | -0.9% (-6.3 to +4.4)        | +1.2% (-11.5 to +14.3) | $158        |
| ProphetX, 120 s     | 59    | 40    | +3.5%          | -5.1% (-20.0 to +9.5)       | +21.1% (-8.0 to +50.5) | $81         |
| Kalshi, 10 s        | 3,866 | 135   | +4.1%          | +1.3% (-0.5 to +3.1)        | -0.2% (-4.7 to +4.1)   | $455        |
| Kalshi, 30 s        | 2,030 | 135   | +4.1%          | +1.3% (-1.2 to +3.7)        | +0.7% (-5.0 to +6.5)   | $656        |
| Kalshi, 60 s        | 530   | 127   | +3.9%          | -0.9% (-6.2 to +4.1)        | -2.7% (-12.8 to +7.3)  | $792        |
| Kalshi, 120 s       | 97    | 65    | +3.4%          | -2.5% (-13.5 to +9.1)       | +3.0% (-20.2 to +26.4) | $807        |
| All three, 30 s     | 4,559 | 136   | +4.1%          | +1.7% (+0.2 to +3.2)        | +1.5% (-2.8 to +5.7)   | $595        |
| All three, halftime | 323   | 106   | +3.5%          | -1.3% (-4.0 to +1.1)        | +0.8% (-12.7 to +14.8) | $750        |

## Other ways to count

|                                 | Gaps  | Games | Value when bet | Value five minutes on (95%) | Actual profit (95%)      |
| ------------------------------- | ----- | ----- | -------------- | --------------------------- | ------------------------ |
| Odds −400 to −200               | 55    | 40    | +4.0%          | +1.3% (-8.3 to +10.6)       | +12.7% (-3.1 to +27.1)   |
| Odds +200 to +400               | 331   | 104   | +5.0%          | +10.1% (+3.6 to +17.2)      | +9.9% (-25.4 to +48.6)   |
| Gaps over 10%                   | 1,568 | 128   | +25.7%         | +24.8% (+19.3 to +30.4)     | +28.3% (+11.7 to +44.7)  |
| Silence rule at 30 s            | 3,879 | 136   | +4.7%          | +3.0% (+0.8 to +5.1)        | +3.3% (-2.3 to +8.8)     |
| Silence rule at 120 s           | 4,629 | 136   | +4.7%          | +3.5% (+1.7 to +5.4)        | +3.8% (-1.2 to +8.6)     |
| No silence rule                 | 4,637 | 136   | +4.7%          | +3.7% (+1.9 to +5.5)        | +3.5% (-1.4 to +8.5)     |
| Odds −400 to −200, halftime     | 1     | 1     | +4.7%          | –                           | –                        |
| Odds +200 to +400, halftime     | 16    | 10    | +4.7%          | +3.5% (-1.0 to +8.2)        | -7.5% (-100.0 to +129.4) |
| Gaps over 10%, halftime         | 31    | 21    | +28.9%         | +30.4% (+18.4 to +43.9)     | +42.9% (-6.3 to +91.4)   |
| Silence rule at 30 s, halftime  | 164   | 86    | +4.1%          | +1.8% (-2.3 to +6.0)        | +9.2% (-10.3 to +27.9)   |
| Silence rule at 120 s, halftime | 197   | 100   | +4.0%          | +2.6% (-0.9 to +6.1)        | +9.8% (-7.9 to +27.2)    |
| No silence rule, halftime       | 177   | 98    | +3.9%          | +1.7% (-2.2 to +5.6)        | +3.1% (-13.5 to +20.5)   |
