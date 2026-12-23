# Which prop price gaps are real: choosing one rule on 2023–24 (MS-128)

_Generated 2026-12-23 05:10 UTC · commit `458ede9` · reproduce with `marketscope_research.run_prop_gaps`._

Procedure registered in `research/PREREGISTRATION.md`, Addendum AP. **Development on opened seasons: nothing here is a claim.** The rule it ends with is tested once, on sealed 2025 and 2026 (MS-132). Intervals: 95%, resampling games. Analysis, not betting advice.

**The rule that goes forward: the plain rule, at 6 looks.**

## Step 1: more looks

| Bets                        | Count | Unders | Profit per unit (95%) | Value at Pinnacle's last price |
| --------------------------- | ----- | ------ | --------------------- | ------------------------------ |
| Six looks                   | 6168  | 52%    | +3.9% (+1.6 to +6.1)  | +0.6% (+0.3 to +0.8)           |
| Hourly looks                | 8247  | 52%    | +2.4% (+0.5 to +4.3)  | +0.4% (+0.3 to +0.6)           |
| Added by hourly looks, 2023 | 1090  | 52%    | -3.4% (-9.2 to +2.5)  | -1.7% (-2.1 to -1.2)           |
| Added by hourly looks, 2024 | 989   | 49%    | -1.5% (-7.5 to +4.4)  | -0.5% (-0.9 to +0.0)           |

The hourly version is used if the added bets are worth more than zero at Pinnacle's last price in both seasons.

## Step 2: the plain rule or a model

Each candidate is fitted on one season and bets the other.

| Bets                        | Count | Unders | Profit per unit (95%) | Value at Pinnacle's last price | Better in both seasons | Better in resamples |
| --------------------------- | ----- | ------ | --------------------- | ------------------------------ | ---------------------- | ------------------- |
| **Plain rule**              | 6168  | 52%    | +3.9% (+1.6 to +6.1)  | +0.6% (+0.3 to +0.8)           | –                      | –                   |
| Corrected price             | 5629  | 77%    | +2.3% (-0.3 to +4.8)  | -0.3% (-0.5 to +0.0)           | no                     | 8%                  |
| Ridge model of results      | 5422  | 61%    | +3.0% (+0.5 to +5.5)  | -0.2% (-0.5 to +0.0)           | no                     | 25%                 |
| Boosted trees on line moves | 5642  | 77%    | +2.0% (-0.4 to +4.6)  | +0.1% (-0.1 to +0.4)           | no                     | 8%                  |

| Bets                              | Count | Unders | Profit per unit (95%) | Value at Pinnacle's last price |
| --------------------------------- | ----- | ------ | --------------------- | ------------------------------ |
| Plain rule, 2023                  | 4090  | 54%    | +3.2% (+0.4 to +5.9)  | +0.5% (+0.2 to +0.8)           |
| Plain rule, 2024                  | 2078  | 49%    | +5.1% (+1.3 to +9.0)  | +0.7% (+0.3 to +1.1)           |
| Corrected price, 2023             | 3195  | 90%    | +2.6% (-1.0 to +6.0)  | -0.2% (-0.6 to +0.2)           |
| Corrected price, 2024             | 2434  | 59%    | +1.8% (-1.9 to +5.3)  | -0.3% (-0.7 to +0.1)           |
| Ridge model of results, 2023      | 2640  | 69%    | +3.2% (-0.2 to +6.7)  | +0.2% (-0.2 to +0.5)           |
| Ridge model of results, 2024      | 2782  | 55%    | +2.8% (-0.8 to +6.4)  | -0.7% (-1.0 to -0.3)           |
| Boosted trees on line moves, 2023 | 2685  | 92%    | +1.6% (-2.1 to +5.3)  | +0.3% (-0.1 to +0.6)           |
| Boosted trees on line moves, 2024 | 2957  | 63%    | +2.4% (-0.9 to +5.5)  | -0.0% (-0.4 to +0.4)           |

A candidate needs a higher profit in both seasons and in 90% of resamples.

## Pinnacle's lean, by stat

How far Pinnacle's price for the over was from what happened, in points of chance near even odds. Below zero: overs priced too high. Zero: odd and even weeks disagreed.

| Stat               | 2023 | 2024 |
| ------------------ | ---- | ---- |
| Receptions         | +0.0 | -2.5 |
| Receiving yards    | -0.4 | -1.9 |
| Rushing yards      | -2.5 | -1.8 |
| Passing yards      | +1.7 | +0.0 |
| Rushing attempts   | +0.0 | +0.0 |
| Passing attempts   | +0.0 | +0.0 |
| Completions        | +1.1 | +0.0 |
| Passing touchdowns | +0.0 | +1.9 |

## Who closes a gap?

| The plain rule's bets          | Share of the gap |
| ------------------------------ | ---------------- |
| The book moved toward Pinnacle | 26%              |
| Pinnacle moved toward the book | 31%              |
| Still there at the last look   | 43%              |
| Bets counted                   | 2966             |

## Step 3: the short list

The same rule at 5.5% or better, at most 2 per game: about 15 bets a week.

| Bets           | Count | Unders | Profit per unit (95%)  | Value at Pinnacle's last price |
| -------------- | ----- | ------ | ---------------------- | ------------------------------ |
| **Short list** | 655   | 47%    | +6.3% (-1.2 to +13.6)  | +2.0% (+1.2 to +2.7)           |
| 2023           | 456   | 48%    | +7.8% (-0.9 to +16.6)  | +1.5% (+0.5 to +2.4)           |
| 2024           | 199   | 47%    | +2.7% (-11.1 to +16.3) | +3.2% (+2.0 to +4.3)           |

Its cutoff was chosen on these same seasons.

## The rule that goes forward, in parts

| Bets                | Count | Unders | Profit per unit (95%)  | Value at Pinnacle's last price |
| ------------------- | ----- | ------ | ---------------------- | ------------------------------ |
| Passing attempts    | 352   | 39%    | +14.7% (+5.2 to +24.2) | +0.7% (+0.1 to +1.3)           |
| Completions         | 372   | 48%    | +10.2% (+1.0 to +19.4) | +0.4% (-0.3 to +1.0)           |
| Passing touchdowns  | 403   | 47%    | -1.2% (-10.7 to +8.1)  | +0.8% (-0.2 to +1.7)           |
| Passing yards       | 273   | 72%    | +6.0% (-4.6 to +16.6)  | +0.2% (-0.7 to +1.0)           |
| Receiving yards     | 1514  | 56%    | +3.5% (-0.9 to +7.8)   | +0.6% (+0.2 to +1.1)           |
| Receptions          | 2428  | 52%    | +2.9% (-0.7 to +6.5)   | +0.5% (+0.2 to +0.8)           |
| Rushing yards       | 826   | 51%    | +1.6% (-4.7 to +8.0)   | +0.7% (+0.0 to +1.5)           |
| BetMGM              | 1604  | 57%    | +2.6% (-2.2 to +7.5)   | +1.9% (+1.4 to +2.3)           |
| DraftKings          | 1283  | 64%    | +3.1% (-2.2 to +8.3)   | -0.2% (-0.6 to +0.3)           |
| FanDuel             | 2120  | 39%    | +3.6% (-0.3 to +7.6)   | +0.1% (-0.2 to +0.4)           |
| Hard Rock           | 397   | 47%    | +11.1% (+1.5 to +20.1) | +1.8% (+0.7 to +2.8)           |
| Caesars             | 764   | 62%    | +4.8% (-1.7 to +11.5)  | -0.2% (-0.7 to +0.4)           |
| Last half hour      | 1161  | 59%    | +5.8% (-0.0 to +11.4)  | –                              |
| 1 to 3 hours before | 1022  | 51%    | +2.2% (-3.9 to +8.2)   | +1.5% (+1.1 to +1.8)           |
| 4 to 12             | 1811  | 47%    | +7.0% (+2.7 to +11.4)  | +1.0% (+0.6 to +1.4)           |
| 13 to 24            | 1062  | 52%    | +1.5% (-4.5 to +7.5)   | -0.3% (-0.8 to +0.2)           |
| 48                  | 1112  | 54%    | +0.6% (-5.2 to +6.4)   | -0.2% (-0.7 to +0.4)           |

_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
