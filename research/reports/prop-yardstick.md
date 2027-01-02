# Which book to trust on player stats (MS-186)

Addendum BV, commit `44b001e19b6e919f0cae8bf1ec5384155522bc40`, 2027-01-02 15:40 UTC. **Exploratory, on 2023–24, which other tests have opened: nothing here is a claim. Analysis, not betting advice.** Every comparison is at the exact same line. 95% intervals resample games.

## 1. Whose chances were closer to what happened?

Log loss less Pinnacle's, in thousandths. Below zero: that book was closer than Pinnacle.

| Book              | Lines and looks | Both seasons           | 2023                   | 2024                   |
| ----------------- | --------------- | ---------------------- | ---------------------- | ---------------------- |
| DraftKings        | 82647           | +0.60 (+0.16 to +1.07) | +0.75 (-0.01 to +1.49) | +0.41 (-0.07 to +0.86) |
| FanDuel           | 43608           | +1.17 (+0.35 to +1.94) | +1.40 (+0.21 to +2.65) | +0.97 (-0.08 to +2.02) |
| BetMGM            | 76940           | +0.90 (+0.39 to +1.43) | +1.01 (-0.01 to +1.98) | +0.83 (+0.29 to +1.36) |
| BetRivers         | 53604           | +0.47 (-0.18 to +1.13) | +0.76 (-0.21 to +1.72) | +0.19 (-0.70 to +1.08) |
| Caesars           | 82310           | +0.85 (+0.33 to +1.38) | +1.10 (+0.26 to +1.90) | +0.53 (-0.08 to +1.12) |
| Hard Rock         | 61187           | +0.96 (+0.45 to +1.49) | +1.48 (+0.05 to +2.90) | +0.79 (+0.30 to +1.25) |
| theScore/ESPN Bet | 46683           | +0.72 (-0.09 to +1.53) | +0.80 (-0.57 to +2.17) | +0.64 (-0.13 to +1.38) |
| BetOnline         | 76153           | +0.38 (+0.01 to +0.75) | +0.37 (-0.16 to +0.92) | +0.39 (-0.10 to +0.86) |

FanDuel, by look and by stat:

|                    | Lines | FanDuel less Pinnacle  |
| ------------------ | ----- | ---------------------- |
| 48 hours before    | 4503  | +1.44 (-0.08 to +2.87) |
| 24 hours before    | 6630  | +0.59 (-0.56 to +1.72) |
| 12 hours before    | 7758  | +0.84 (-0.21 to +1.87) |
| 6 hours before     | 8103  | +1.29 (+0.17 to +2.36) |
| 1.5 hours before   | 8256  | +1.06 (+0.06 to +2.08) |
| 0.25 hours before  | 8358  | +1.78 (+0.73 to +2.85) |
| Passing attempts   | 2832  | +2.73 (-0.48 to +6.04) |
| Rushing attempts   | 4     | –                      |
| Completions        | 3228  | +2.48 (-0.60 to +5.63) |
| Passing touchdowns | 5944  | +3.57 (+0.82 to +6.35) |
| Passing yards      | 571   | +1.63 (-2.27 to +5.78) |
| Receiving yards    | 7372  | +0.99 (-0.23 to +2.26) |
| Receptions         | 20309 | +0.28 (-0.91 to +1.52) |
| Rushing yards      | 3348  | +0.06 (-1.91 to +2.03) |

## 2. Who follows whom?

Of the gap between the two books, how much each closed by the next look. The one that closes less is leading.

| Book              | Pairs | It moved toward Pinnacle | Pinnacle moved toward it |
| ----------------- | ----- | ------------------------ | ------------------------ |
| DraftKings        | 48563 | 11% (10 to 12)           | 22% (21 to 23)           |
| FanDuel           | 28808 | 9% (9 to 10)             | 19% (18 to 20)           |
| BetMGM            | 43958 | 13% (12 to 13)           | 11% (10 to 12)           |
| BetRivers         | 33029 | 15% (14 to 16)           | 17% (16 to 18)           |
| Caesars           | 47749 | 11% (10 to 12)           | 18% (17 to 19)           |
| Hard Rock         | 34507 | 11% (10 to 12)           | 12% (10 to 13)           |
| theScore/ESPN Bet | 29585 | 11% (10 to 12)           | 12% (11 to 13)           |
| BetOnline         | 45261 | 3% (2 to 4)              | 28% (26 to 29)           |

## 3. Who moves first?

291 moves in 20 games of 2024, looked at every 5 minutes for the last three hours. Share of the time each book had already moved when half of them had.

| Book              | Already moved | Moves it priced |
| ----------------- | ------------- | --------------- |
| Hard Rock         | 91%           | 272             |
| theScore/ESPN Bet | 90%           | 203             |
| BetMGM            | 89%           | 289             |
| DraftKings        | 76%           | 266             |
| Pinnacle          | 56%           | 253             |
| BetOnline         | 40%           | 263             |
| Caesars           | 28%           | 239             |
| BetRivers         | 13%           | 215             |
| FanDuel           | 12%           | 186             |

## 4. Better together?

Log loss of the mix less Pinnacle's, in thousandths, on the season it wasn't fitted on.

| Season scored        | Weight on FanDuel | Mix less Pinnacle      |
| -------------------- | ----------------- | ---------------------- |
| 2024, fitted on 2023 | 0%                | -0.00 (-0.00 to -0.00) |
| 2024, half and half  | 50%               | +0.22 (-0.30 to +0.75) |
| 2023, fitted on 2024 | 5%                | +0.01 (-0.05 to +0.07) |
| 2023, half and half  | 50%               | +0.36 (-0.24 to +0.99) |

## 5. Does it pay?

First price at DraftKings, BetMGM, Caesars or Hard Rock worth 2% to 10% by each yardstick, only where Pinnacle and FanDuel both post the line.

| Yardstick                         | Bets | Profit per unit       | 2023                   | 2024                   | Value at the last look |
| --------------------------------- | ---- | --------------------- | ---------------------- | ---------------------- | ---------------------- |
| Pinnacle                          | 2024 | +2.1% (-2.4 to +6.5)  | +1.6% (-3.9 to +7.2)   | +3.2% (-4.7 to +10.9)  | -0.3% (-0.6 to -0.1)   |
| FanDuel                           | 2357 | -0.8% (-4.7 to +2.9)  | +2.3% (-3.5 to +7.9)   | -3.4% (-8.5 to +1.7)   | +0.2% (-0.1 to +0.4)   |
| The average of the two            | 922  | +4.4% (-2.4 to +11.1) | +7.6% (-1.0 to +16.3)  | +0.4% (-10.1 to +11.0) | +2.8% (+2.5 to +3.2)   |
| Both agree                        | 362  | +6.9% (-4.2 to +18.3) | +11.6% (-2.8 to +26.0) | +0.6% (-17.4 to +20.0) | +3.5% (+2.9 to +4.1)   |
| FanDuel's own prices, by Pinnacle | 2711 | +2.7% (-0.8 to +6.2)  | +2.8% (-1.6 to +7.3)   | +2.6% (-3.1 to +8.0)   | -2.0% (-2.2 to -1.8)   |
