# Why live betting looked good in weeks 1–9 (MS-176)

_Generated 2026-12-31 23:26 UTC · commit `0bfbf39` · reproduce with `marketscope_research.run_in_play_checks`._

**Written after seeing the results in `live-betting-weeks-1-9.md`, so nothing here is a registered claim.** Those results judge a gap by Pinnacle's own later price. These ask sources that had no part in making it. 95% intervals resample games. Analysis, not betting advice.

## What everyone else thought at the moment of the bet

The same price, valued at the middle no-vig chance of the other sportsbooks (at least three on the same line) and at the middle of Kalshi's two sides.

|                                             | Gaps  | At Pinnacle's price | At the other sportsbooks' | At Kalshi's             | Actual profit           |
| ------------------------------------------- | ----- | ------------------- | ------------------------- | ----------------------- | ----------------------- |
| **The registered rule**                     | 4,534 | +4.7%               | +0.1% (-0.2 to +0.4)      | +1.4% (+1.1 to +1.7)    | +3.7% (-1.4 to +8.7)    |
| Price changed in the last 3 minutes         | 4,054 | +4.5%               | -0.6% (-0.8 to -0.4)      | +0.9% (+0.6 to +1.1)    | +2.5% (-2.9 to +7.9)    |
| Price unchanged for over 3 minutes          | 480   | +6.2%               | +6.3% (+5.7 to +6.8)      | +5.6% (+5.1 to +6.1)    | +13.3% (+0.1 to +27.9)  |
| Gaps over 10%                               | 1,568 | +25.7%              | +23.7% (+21.6 to +25.7)   | +22.9% (+20.8 to +24.8) | +28.3% (+11.7 to +44.7) |
| Gaps over 10%, unchanged for over 3 minutes | 789   | +30.3%              | +30.3% (+28.3 to +32.3)   | +27.7% (+25.5 to +29.9) | +38.2% (+13.9 to +62.9) |

## Five minutes later, by different judges

Each row uses only bets both judges could price five minutes on.

|                                                        | Gaps  | Games | Judged by Pinnacle   | Judged by the other source |
| ------------------------------------------------------ | ----- | ----- | -------------------- | -------------------------- |
| Other sportsbooks                                      | 1,717 | 136   | +4.4% (+3.7 to +5.1) | +1.8% (+1.0 to +2.5)       |
| Kalshi                                                 | 1,206 | 135   | +4.2% (+3.2 to +5.1) | +2.5% (+1.5 to +3.5)       |
| Other sportsbooks, price changed in the last 3 minutes | 1,500 | 136   | +4.0% (+3.3 to +4.8) | +1.1% (+0.3 to +1.9)       |
| Kalshi, price changed in the last 3 minutes            | 1,049 | 135   | +3.9% (+2.9 to +4.9) | +2.1% (+1.0 to +3.1)       |
| **What a person could catch**, other sportsbooks       | 9,467 | 136   | +3.5% (+3.0 to +4.1) | +0.9% (+0.3 to +1.6)       |
| **What a person could catch**, Kalshi                  | 6,624 | 135   | +3.1% (+2.4 to +3.9) | +1.5% (+0.6 to +2.2)       |

The last two rows are BO's person (prices every 40 seconds, 23 seconds to get the bet down), price changed in the last 3 minutes, all eight starting points together, so counts are about eight times too high.

## Actual profit against other games' results

If a bet's own game says no more than anyone else's final score, its profit isn't evidence of a good price.

|                 | Gaps  | Actual profit           | With other games' scores | The difference          |
| --------------- | ----- | ----------------------- | ------------------------ | ----------------------- |
| **All**         | 4,534 | +3.7% (-1.4 to +8.7)    | +4.9% (+2.7 to +7.0)     | -1.2% (-7.2 to +4.8)    |
| Moneyline, home | 160   | -42.4% (-65.2 to -16.3) | +10.5% (+6.9 to +14.0)   | -53.0% (-76.4 to -26.4) |
| Moneyline, away | 135   | +28.1% (-5.8 to +61.7)  | +16.0% (+10.6 to +21.4)  | +12.2% (-23.5 to +47.3) |
| Spreads, home   | 1,118 | -10.6% (-27.3 to +6.0)  | -0.5% (-9.1 to +8.2)     | -10.1% (-30.0 to +10.1) |
| Spreads, away   | 997   | +23.2% (+6.0 to +40.8)  | +23.3% (+14.9 to +31.4)  | -0.1% (-18.5 to +19.6)  |
| Totals, over    | 924   | +16.4% (+0.8 to +31.0)  | +0.3% (-7.3 to +7.8)     | +16.1% (-3.1 to +34.0)  |
| Totals, under   | 1,200 | -5.6% (-21.3 to +9.8)   | -3.9% (-10.8 to +2.8)    | -1.7% (-20.8 to +17.5)  |
