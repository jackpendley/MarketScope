# Is the value in crossed prices real? Checks on 2023–24 (MS-174)

_Generated 2026-12-31 18:17 UTC · commit `0c59014` · reproduce with `marketscope_research.crossed_checks`._

Addendum BM lists these checks. They can't change the rule or prove it. 95% intervals, resampling games. **Analysis, not betting advice.**

## The bets

Value never counts a bet made at the last look, because the same snapshot would choose it and judge it.

| Bets                            | Found | Settled | With a value | Value at Pinnacle's last price (95%) | Profit per unit (95%)  |
| ------------------------------- | ----- | ------- | ------------ | ------------------------------------ | ---------------------- |
| **All, the rule as registered** | 881   | 877     | 546          | +2.9% (+2.3 to +3.4)                 | +7.9% (+0.8 to +14.9)  |
| Without the last look           | 597   | 593     | 546          | +2.9% (+2.3 to +3.4)                 | +11.0% (+2.4 to +19.1) |

## Is Pinnacle's price stale?

The feed gives the time it last read each book's market, not the time a price last changed. The last three rows need the same line still posted.

| Bets                                                | Found | Settled | With a value | Value at Pinnacle's last price (95%) | Profit per unit (95%)   |
| --------------------------------------------------- | ----- | ------- | ------------ | ------------------------------------ | ----------------------- |
| The book's quote read within a minute of Pinnacle's | 562   | 560     | 348          | +2.7% (+2.0 to +3.3)                 | +7.6% (-0.6 to +16.2)   |
| The book's read 1 to 20 minutes later               | 137   | 136     | 77           | +2.5% (+1.1 to +4.0)                 | +6.1% (-11.6 to +24.3)  |
| The book's read 1 to 20 minutes earlier             | 182   | 181     | 121          | +3.7% (+2.5 to +4.8)                 | +10.3% (-4.1 to +24.9)  |
| Pinnacle's price the same at the last look          | 16    | 16      | 16           | +6.7% (+5.8 to +7.5)                 | +44.3% (-9.4 to +101.8) |
| It moved toward the bet                             | 75    | 75      | 75           | +9.8% (+8.8 to +10.9)                | +9.5% (-16.1 to +36.7)  |
| It moved away from the bet                          | 333   | 333     | 333          | +1.4% (+0.8 to +2.0)                 | +6.5% (-4.3 to +17.9)   |

## What opened the gap, and does it last an hour?

| Bets                                        | Found | Settled | With a value | Value at Pinnacle's last price (95%) | Profit per unit (95%)   |
| ------------------------------------------- | ----- | ------- | ------------ | ------------------------------------ | ----------------------- |
| Player stats first crossed at 12 or 6 hours | 165   | 163     | 143          | +2.8% (+1.8 to +3.9)                 | +13.2% (-2.3 to +27.5)  |
| In the hour before, only Pinnacle moved     | 46    | 45      | 36           | +3.7% (+1.6 to +5.9)                 | +19.5% (-5.8 to +43.7)  |
| Only the book moved                         | 7     | 7       | 7            | –                                    | –                       |
| Both                                        | 11    | 11      | 9            | –                                    | +21.1% (-32.5 to +73.9) |
| Neither: already crossed an hour before     | 85    | 84      | 77           | +3.0% (+1.6 to +4.4)                 | +1.4% (-20.0 to +22.2)  |
| Line not posted at both an hour before      | 16    | 16      | 14           | +0.7% (-2.9 to +3.9)                 | +16.1% (-25.5 to +59.5) |
| Still up an hour later                      | 132   | 131     | 116          | +2.9% (+1.7 to +4.1)                 | +12.0% (-5.4 to +28.0)  |
| Worse or gone an hour later                 | 33    | 32      | 27           | +2.7% (+0.6 to +4.8)                 | +18.2% (-16.9 to +49.9) |

## A few games, players or lines?

423 of 570 games have a bet, at most 9 in one. 308 players or teams, at most 14 bets on one. Leaving out the best games or players must lower the figures: the question is whether anything is left.

| Bets                                           | Found | Settled | With a value | Value at Pinnacle's last price (95%) | Profit per unit (95%) |
| ---------------------------------------------- | ----- | ------- | ------------ | ------------------------------------ | --------------------- |
| Pinnacle's line listed twice at two prices     | 2     | 2       | 1            | –                                    | –                     |
| One bet per game and player or team, the first | 821   | 817     | 520          | +2.8% (+2.2 to +3.4)                 | +6.5% (-0.8 to +13.8) |
| One bet per game, the first                    | 423   | 421     | 318          | +2.7% (+2.0 to +3.4)                 | +5.3% (-4.9 to +15.7) |
| Without the 5 most profitable games            | 865   | 861     | 538          | +2.9% (+2.3 to +3.4)                 | +5.6% (-1.0 to +12.3) |
| Without the 10 players with the most value     | 830   | 826     | 508          | +2.4% (+1.9 to +3.0)                 | +8.2% (+1.0 to +15.2) |
| Without the 10 most profitable players         | 834   | 830     | 508          | +2.8% (+2.3 to +3.4)                 | +2.4% (-4.6 to +9.1)  |

## Would any price look good this way?

With Pinnacle's prices at the first five looks and the last dealt to other games at the same line, crossed prices carry no information, and the method must show a loss. Over 20 deals the value averaged -7.5% (from -7.7% to -7.4%) and the profit -7.5%.

| Bets                                                   | Found  | Settled | With a value | Value at Pinnacle's last price (95%) | Profit per unit (95%) |
| ------------------------------------------------------ | ------ | ------- | ------------ | ------------------------------------ | --------------------- |
| Pinnacle's prices dealt to the wrong games, first deal | 18,204 | 18,204  | 15,222       | -7.5% (-7.7 to -7.3)                 | -7.9% (-9.3 to -6.4)  |
| 20,000 listed prices drawn at random                   | 20,000 | 19,890  | 17,571       | -8.6% (-8.8 to -8.5)                 | -7.6% (-9.3 to -5.8)  |

## Is a moved line priced right?

At the last look Pinnacle sometimes posts more than one line. Its real chance on the other lines, beside the chance moved from its evenest line as Addendum BM does. A plus means the moved chance is too high for the over or home side.

| Market             | Lines  | Average error | Average size of the error |
| ------------------ | ------ | ------------- | ------------------------- |
| All                | 13,038 | +0.2 points   | 1.7 points                |
| Alternate spreads  | 6,473  | -0.1 points   | 2.2 points                |
| Alternate totals   | 6,561  | +0.5 points   | 1.2 points                |
| Passing touchdowns | 2      | +11.9 points  | 11.9 points               |
| Rushing yards      | 2      | -7.4 points   | 29.3 points               |

## The second calculation

`check_crossed` finds the bets again from the raw answers with DuckDB and shares no code with the first.

| Compared                   | Bets |
| -------------------------- | ---- |
| Found by both              | 881  |
| Only in the second         | 0    |
| Only in the first          | 0    |
| A different look           | 0    |
| A different line           | 0    |
| A different price          | 0    |
| A different Pinnacle price | 0    |
| A different result         | 0    |
| A different value          | 0    |
| A different book           | 0    |

_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
