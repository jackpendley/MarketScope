# Prices after injury news, 2020–24 (MS-121)

_Generated 2026-12-23 04:04 UTC · commit `fbf72be` · reproduce with `marketscope_research.run_injury_lag`._

Registered in `research/PREREGISTRATION.md`, Addendum AN, before any of these prices was compared with a report's time. Every bet is against the team that lost a player. Intervals: 95%, resampling games. **Analysis, not betting advice.**

| Test                                                               | Count | Value expected | Value at Pinnacle's close (95%) | Actual profit (95%)    | Verdict    |
| ------------------------------------------------------------------ | ----- | -------------- | ------------------------------- | ---------------------- | ---------- |
| AN-1: A US price at least 1% better than Pinnacle's within 6 hours | 31    | +2.0%          | +2.3% (+0.3 to +4.9)            | +9.5% (-28.3 to +48.2) | **passes** |
| AN-2: The best US spread at the first look after the news          | 325   | -2.6%          | -2.2% (-2.8 to -1.5)            | +1.1% (-9.1 to +11.3)  | **fails**  |

341 pieces of news in 316 games: 235 from injury reports and 106 at the inactives.

## AN-1 in parts (never claimed)

| Bets                            | Count | Value expected | Value at Pinnacle's close (95%) | Actual profit (95%)     |
| ------------------------------- | ----- | -------------- | ------------------------------- | ----------------------- |
| **All (registered)**            | 31    | +2.0%          | +2.3% (+0.3 to +4.9)            | +9.5% (-28.3 to +48.2)  |
| Inactives                       | 9     | +2.1%          | –                               | –                       |
| Injury reports                  | 22    | +1.9%          | +2.6% (-0.2 to +6.3)            | +2.7% (-37.4 to +44.1)  |
| Players worth at least 1 point  | 18    | +2.0%          | +1.5% (-0.2 to +3.3)            | +16.2% (-33.0 to +58.7) |
| Players worth at least 2 points | 5     | +2.2%          | –                               | –                       |
| Quarterbacks                    | 4     | +1.5%          | –                               | –                       |
| Everyone else                   | 27    | +2.0%          | +2.8% (+0.5 to +5.8)            | +20.2% (-21.1 to +60.6) |
| 2020                            | 10    | +1.9%          | –                               | –                       |
| 2021                            | 9     | +2.0%          | –                               | –                       |
| 2022                            | 6     | +2.5%          | –                               | –                       |
| 2023                            | 3     | +1.4%          | –                               | –                       |
| 2024                            | 3     | +1.6%          | –                               | –                       |
| Moneylines                      | 11    | +2.0%          | -0.4% (-3.2 to +2.0)            | +17.1% (-48.2 to +85.7) |
| Spreads                         | 20    | +2.0%          | +3.8% (+1.2 to +7.2)            | +5.4% (-41.6 to +44.5)  |
| BetMGM                          | 12    | +2.0%          | +2.2% (+0.9 to +3.6)            | +8.2% (-40.4 to +58.2)  |
| BetRivers                       | 8     | +1.5%          | –                               | –                       |
| DraftKings                      | 3     | +2.4%          | –                               | –                       |
| FanDuel                         | 5     | +1.5%          | –                               | –                       |
| PointsBet                       | 3     | +3.2%          | –                               | –                       |

## AN-2 in parts (never claimed)

| Bets                            | Count | Value expected | Value at Pinnacle's close (95%) | Actual profit (95%)     |
| ------------------------------- | ----- | -------------- | ------------------------------- | ----------------------- |
| **All (registered)**            | 325   | -2.6%          | -2.2% (-2.8 to -1.5)            | +1.1% (-9.1 to +11.3)   |
| Inactives                       | 106   | -2.8%          | -1.9% (-2.5 to -1.2)            | -3.9% (-21.9 to +13.6)  |
| Injury reports                  | 219   | -2.5%          | -2.3% (-3.2 to -1.5)            | +3.5% (-8.5 to +15.7)   |
| Players worth at least 1 point  | 175   | -2.5%          | -2.3% (-3.2 to -1.5)            | +0.2% (-13.0 to +13.5)  |
| Players worth at least 2 points | 67    | -2.7%          | -1.9% (-3.4 to -0.4)            | -0.8% (-24.0 to +21.1)  |
| Quarterbacks                    | 71    | -2.9%          | -2.6% (-4.1 to -1.0)            | -10.5% (-32.1 to +11.6) |
| Everyone else                   | 254   | -2.5%          | -2.1% (-2.8 to -1.4)            | +4.3% (-7.2 to +15.6)   |
| 2020                            | 54    | -2.4%          | -1.2% (-3.2 to +0.9)            | -6.0% (-31.0 to +18.7)  |
| 2021                            | 66    | -2.1%          | -1.7% (-2.9 to -0.4)            | -3.0% (-26.0 to +20.0)  |
| 2022                            | 69    | -2.7%          | -1.8% (-3.0 to -0.6)            | -1.1% (-24.4 to +20.8)  |
| 2023                            | 61    | -2.8%          | -3.3% (-4.6 to -2.0)            | -2.8% (-24.7 to +18.1)  |
| 2024                            | 75    | -2.8%          | -2.8% (-4.1 to -1.4)            | +14.9% (-4.6 to +35.8)  |
| Spreads                         | 325   | -2.6%          | -2.2% (-2.8 to -1.5)            | +1.1% (-9.1 to +11.3)   |
| Barstool                        | 25    | -2.9%          | -1.9% (-3.7 to -0.2)            | +3.0% (-35.8 to +40.6)  |
| BetMGM                          | 86    | -2.5%          | -2.8% (-4.2 to -1.5)            | -10.2% (-30.0 to +8.8)  |
| BetRivers                       | 58    | -2.1%          | -1.5% (-2.7 to -0.3)            | +2.4% (-21.8 to +27.0)  |
| DraftKings                      | 42    | -3.0%          | -2.7% (-4.7 to -0.8)            | -5.4% (-35.2 to +24.2)  |
| theScore/ESPN Bet               | 17    | -3.2%          | -3.4% (-5.5 to -0.8)            | +53.9% (+14.4 to +87.4) |
| FanDuel                         | 44    | -2.6%          | -1.9% (-4.0 to +0.6)            | +23.7% (-4.1 to +50.0)  |
| Hard Rock                       | 9     | -2.4%          | –                               | –                       |
| PointsBet                       | 30    | -2.3%          | -1.6% (-3.4 to +0.0)            | -23.2% (-55.1 to +11.2) |
| Caesars                         | 14    | -2.6%          | -1.4% (-4.5 to +1.7)            | -2.6% (-58.1 to +51.5)  |

## How fast the spread moves

Average points toward the helped team, from the last look before the news. A negative time is before it: a negative number there means the line had already been moving that way.

| News           | Minutes after | Events | Pinnacle | US books (median) |
| -------------- | ------------- | ------ | -------- | ----------------- |
| Inactives      | -360          | 105    | -0.10    | -0.11             |
| Inactives      | 15            | 106    | +0.07    | +0.07             |
| Inactives      | 30            | 106    | +0.12    | +0.12             |
| Inactives      | 60            | 106    | +0.18    | +0.15             |
| Injury reports | -360          | 226    | -0.04    | -0.08             |
| Injury reports | 15            | 227    | +0.01    | +0.01             |
| Injury reports | 30            | 227    | +0.02    | +0.03             |
| Injury reports | 60            | 227    | +0.02    | +0.04             |
| Injury reports | 180           | 227    | +0.02    | +0.05             |
| Injury reports | 360           | 226    | +0.03    | +0.05             |

## What this can't see

News that broke on social media before the report, limits, and refused bets. A report's time is its last edit.

_Injury reports: nflverse (CC-BY 4.0). Player values derived from FTN Data via nflverse (CC-BY-SA 4.0)._
