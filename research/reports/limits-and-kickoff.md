# Book limits, opposite moves and the opening kickoff (MS-187)

_Generated 2027-01-02 16:22 UTC · commit `4d18209` · reproduce with `marketscope_research.limits_and_kickoff`._

Rules: `research/PREREGISTRATION.md`, Addendum BW. **Exploratory, on opened seasons: nothing here is a claim. Analysis, not betting advice.** 95% intervals, resampling games.

## A. What losing a sportsbook costs

The live rule's alerts on 2023–24, two seasons together, at Jack's five books.

| Books              | Alerts | Total value, units | Value each              |
| ------------------ | ------ | ------------------ | ----------------------- |
| **All five**       | 259    | +4.46              | +1.72% (+0.98 to +2.45) |
| Without DraftKings | 207    | +3.30              | +1.59% (+0.72 to +2.50) |
| Without FanDuel    | 203    | +4.37              | +2.15% (+1.15 to +3.14) |
| Without BetMGM     | 226    | +3.34              | +1.48% (+0.70 to +2.23) |
| Without Caesars    | 229    | +3.67              | +1.60% (+0.83 to +2.37) |
| Without Hard Rock  | 230    | +3.92              | +1.71% (+0.92 to +2.53) |
| Only DraftKings    | 90     | +2.20              | +2.44% (+1.40 to +3.50) |
| Only FanDuel       | 88     | +0.19              | +0.22% (-1.16 to +1.59) |
| Only BetMGM        | 66     | +1.75              | +2.65% (+0.97 to +4.49) |
| Only Caesars       | 43     | +0.89              | +2.07% (-0.70 to +5.14) |
| Only Hard Rock     | 46     | +0.42              | +0.91% (-1.23 to +2.86) |

**Room to spread out:** when an alert appeared, a second book had the same side 7% at 1% or more, 14% at 0.5% or more.

**What a book sees:** the share of alerts that beat Pinnacle's last price.

| Alerts         | With a close | Beat it |
| -------------- | ------------ | ------- |
| **All alerts** | 259          | 63%     |
| Moneylines     | 160          | 61%     |
| Spreads        | 43           | 72%     |
| Totals         | 56           | 62%     |

## B. Books moving against Pinnacle

Prices the rule's first step calls 0.5% good or better, 2020–24. The last column is value the rule doesn't already predict.

| Last 15 minutes                                       | Prices | Predicted value | Value at the close      | Beyond the prediction   |
| ----------------------------------------------------- | ------ | --------------- | ----------------------- | ----------------------- |
| Pinnacle moved toward our side, the book away from it | 316    | +0.52%          | +1.23% (+0.48 to +1.97) | +0.70% (-0.01 to +1.42) |
| Pinnacle moved toward our side, the book didn't move  | 1109   | +0.81%          | +1.24% (+0.83 to +1.64) | +0.43% (+0.03 to +0.82) |
| Only the book moved, away from our side               | 1004   | -0.29%          | -0.69% (-1.06 to -0.31) | -0.40% (-0.75 to -0.04) |
| Neither                                               | 2082   | +0.18%          | -0.03% (-0.30 to +0.24) | -0.21% (-0.46 to +0.05) |

## C. Who gets the ball first

**Can it be predicted?** 1,855 regular-season games, 2018–24. Log loss gained over a coin toss: -0.0342 (-0.0497 to -0.0188).

| Forecast for the likelier team | Games | Share of games | Said | Happened |
| ------------------------------ | ----- | -------------- | ---- | -------- |
| 50% or more                    | 1855  | 100%           | 63%  | 53%      |
| 60% or more                    | 1100  | 59%            | 68%  | 53%      |
| 70% or more                    | 378   | 20%            | 76%  | 56%      |

**Does it matter?** In an even game, the team that receives scores the first touchdown 56.7% of the time (54.8 to 58.7), 2016–24.

**Do first-touchdown prices know?** First touchdowns ÷ what Pinnacle-based fair prices expected, 15 minutes before kickoff:

| Player's team                     | Players | Both seasons        | 2023                | 2024                |
| --------------------------------- | ------- | ------------------- | ------------------- | ------------------- |
| Forecast to receive (60% or more) | 2,865   | 1.01 (0.89 to 1.12) | 1.05 (0.88 to 1.21) | 0.97 (0.80 to 1.13) |
| In between                        | 3,678   | 1.02 (0.97 to 1.06) | 1.07 (1.02 to 1.11) | 0.96 (0.87 to 1.05) |
| Forecast to kick (40% or less)    | 2,876   | 0.94 (0.83 to 1.06) | 0.94 (0.78 to 1.10) | 0.95 (0.79 to 1.12) |
| Team received (hindsight)         | 4,726   | 1.17 (1.08 to 1.26) | 1.19 (1.06 to 1.32) | 1.16 (1.03 to 1.29) |
| Team kicked off (hindsight)       | 4,693   | 0.81 (0.72 to 0.90) | 0.86 (0.74 to 0.99) | 0.76 (0.63 to 0.89) |

| Difference                                 | Both seasons           |
| ------------------------------------------ | ---------------------- |
| Forecast to receive, less forecast to kick | +0.07 (-0.15 to +0.28) |
| Received, less kicked (hindsight)          | +0.36 (+0.19 to +0.53) |

**Profit** at the best of five books, first look:

| Players                  | Team                              | 2023                     | 2024                    | Both                    | Bets |
| ------------------------ | --------------------------------- | ------------------------ | ----------------------- | ----------------------- | ---- |
| Every listed player      | Forecast to receive (60% or more) | -23.8% (-40.4 to -5.6)   | -24.1% (-41.4 to -4.2)  | -23.9% (-36.1 to -11.5) | 3029 |
| Every listed player      | In between                        | -20.5% (-31.2 to -8.7)   | -10.4% (-25.3 to +6.4)  | -15.9% (-24.9 to -6.5)  | 3874 |
| Every listed player      | Forecast to kick (40% or less)    | -22.2% (-39.7 to -3.3)   | -36.5% (-50.2 to -21.5) | -29.0% (-40.4 to -16.9) | 3052 |
| Worth 5% to 30% (MS-134) | Forecast to receive (60% or more) | -2.7% (-47.8 to +47.0)   | +19.7% (-28.3 to +76.7) | +9.0% (-25.1 to +46.1)  | 430  |
| Worth 5% to 30% (MS-134) | In between                        | +22.2% (-18.0 to +65.8)  | +7.7% (-34.5 to +53.6)  | +15.2% (-13.5 to +46.2) | 542  |
| Worth 5% to 30% (MS-134) | Forecast to kick (40% or less)    | +72.8% (+11.5 to +137.7) | -5.3% (-39.7 to +34.8)  | +29.1% (-4.7 to +66.2)  | 484  |

**If you could bet after the coin toss** (Amendment 1, added after seeing the tables above). Worth 5% to 30% at the best of five books. It assumes the price of 15 minutes before kickoff is still there, which this data can't show.

| Prices                          | Side            | Bets | Value expected | Profit, 2023             | Profit, 2024             | Both                     |
| ------------------------------- | --------------- | ---- | -------------- | ------------------------ | ------------------------ | ------------------------ |
| 15 minutes before, toss unknown | All             | 1011 | +12.6%         | +40.0% (+5.4 to +78.8)   | +24.9% (-6.3 to +60.0)   | +32.6% (+9.0 to +58.5)   |
| 15 minutes before, toss unknown | Team received   | 503  | +12.7%         | +99.2% (+36.7 to +167.4) | +37.0% (-9.8 to +89.5)   | +69.7% (+30.0 to +113.5) |
| 15 minutes before, toss unknown | Team kicked off | 508  | +12.6%         | -23.4% (-56.6 to +14.3)  | +14.0% (-29.8 to +62.7)  | -4.2% (-31.6 to +25.0)   |
| Same prices, toss known         | All             | 1476 | +15.3%         | +13.9% (-11.2 to +39.2)  | +9.5% (-13.4 to +34.4)   | +11.5% (-5.0 to +29.5)   |
| Same prices, toss known         | Team received   | 1410 | +15.5%         | +11.9% (-12.7 to +37.5)  | +16.3% (-8.9 to +42.0)   | +14.2% (-3.4 to +32.8)   |
| Same prices, toss known         | Team kicked off | 66   | +11.5%         | –                        | -76.3% (-100.0 to -25.0) | -47.0% (-100.0 to +37.7) |

## D. Player roles in anytime-touchdown prices

Touchdowns ÷ what Pinnacle expected, then profit on every listed player at the best of five books, first look.

| Role                     | Players | Touchdowns ÷ expected | Profit, 2023            | Profit, 2024            | Both                    |
| ------------------------ | ------- | --------------------- | ----------------------- | ----------------------- | ----------------------- |
| Back, first              | 1,112   | 1.03 (0.96 to 1.10)   | -0.3% (-9.9 to +9.0)    | -4.6% (-13.2 to +4.4)   | -2.5% (-8.8 to +4.3)    |
| Back, second             | 979     | 0.93 (0.81 to 1.06)   | -36.3% (-50.0 to -21.7) | -11.9% (-29.3 to +6.0)  | -25.0% (-36.2 to -13.5) |
| Back, third or lower     | 441     | 0.60 (0.38 to 0.86)   | -50.9% (-75.1 to -23.5) | -34.3% (-69.6 to +6.9)  | -44.0% (-65.1 to -20.5) |
| Receiver, first          | 1,119   | 1.09 (1.01 to 1.17)   | -0.8% (-12.8 to +11.2)  | +1.1% (-11.2 to +13.3)  | +0.1% (-8.4 to +8.8)    |
| Receiver, second         | 1,090   | 1.10 (0.99 to 1.22)   | -12.6% (-26.9 to +1.5)  | +10.7% (-5.3 to +27.2)  | -1.2% (-12.0 to +9.7)   |
| Receiver, third or lower | 1,860   | 0.94 (0.82 to 1.07)   | -16.6% (-31.7 to -1.8)  | -29.9% (-44.6 to -14.3) | -22.5% (-33.1 to -11.2) |
| Tight ends               | 1,857   | 0.99 (0.89 to 1.10)   | -19.7% (-33.1 to -5.5)  | -16.3% (-31.1 to +0.0)  | -18.0% (-27.9 to -7.6)  |

_Plays, stats and closing spreads: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
