# Are S1 and S2 real, or was the free feed late? (MS-149)

_Generated 2026-12-27 23:14 UTC · commit `9154a94` · reproduce with `marketscope_research.run_late_feed`._

Rules: `research/PREREGISTRATION.md`, Addendum BA. Paid prices for 1,343 regular-season games, 2020–24, seen every 10 to 20 minutes. Intervals resample games: 97.5% in the first table, 95% elsewhere. **Analysis, not betting advice.**

| Test                                                              | Count | Result (97.5%)       | Needed    | Verdict           |
| ----------------------------------------------------------------- | ----- | -------------------- | --------- | ----------------- |
| BA-1 Share of matched changes where Pinnacle was first            | 1,579 | 26.9% (24.1 to 30.1) | above 50% | **does not hold** |
| BA-2 Value of an old number at −110 or better, one snapshot later | 1,115 | -2.0% (-2.6 to -1.3) | above 0   | **does not hold** |

## Who moves first (BA-1)

Pairs are the same change at both books within an hour. A tie means both changes came in the same snapshot; ties are left out of the share.

| Changes              | Pairs | Ties, share of all | Pinnacle first (95%) |
| -------------------- | ----- | ------------------ | -------------------- |
| **All**              | 1,579 | 32%                | 26.9% (24.4 to 29.7) |
| 2020                 | 567   | 29%                | 23.6% (19.8 to 27.7) |
| 2021                 | 390   | 39%                | 32.1% (26.9 to 37.7) |
| 2022                 | 189   | 21%                | 23.3% (15.8 to 31.5) |
| 2023                 | 218   | 27%                | 25.2% (17.6 to 33.3) |
| 2024                 | 215   | 36%                | 31.2% (23.8 to 39.5) |
| DraftKings           | 511   | 31%                | 29.4% (25.4 to 33.4) |
| FanDuel              | 416   | 30%                | 26.9% (22.7 to 31.4) |
| Hard Rock            | 94    | 31%                | 39.4% (29.3 to 48.9) |
| Caesars              | 558   | 34%                | 22.6% (19.3 to 26.1) |
| Over 48 hours before | 518   | 32%                | 21.8% (17.6 to 26.3) |
| 6 to 48 hours        | 327   | 27%                | 30.6% (25.3 to 36.1) |
| Under 6 hours        | 734   | 33%                | 28.9% (25.0 to 32.8) |

## Old numbers (BA-2)

Points count the old number against Pinnacle's last line. They split into the head start it begins with and Pinnacle's later movement.

| Old numbers                                    | Count | Value per unit (95%) | Points                 | Head start             | Later movement         |
| ---------------------------------------------- | ----- | -------------------- | ---------------------- | ---------------------- | ---------------------- |
| **Next snapshot, −110 or better (registered)** | 1,115 | -2.0% (-2.6 to -1.4) | +0.50 (+0.41 to +0.59) | +0.62 (+0.59 to +0.65) | -0.12 (-0.21 to -0.03) |
| 2020                                           | 407   | -3.3% (-4.2 to -2.5) | +0.26 (+0.11 to +0.41) | +0.60 (+0.56 to +0.64) | -0.35 (-0.49 to -0.19) |
| 2021                                           | 275   | -1.3% (-2.2 to -0.2) | +0.58 (+0.45 to +0.73) | +0.55 (+0.53 to +0.59) | +0.03 (-0.10 to +0.16) |
| 2022                                           | 180   | -0.3% (-1.8 to +1.3) | +0.79 (+0.53 to +1.06) | +0.67 (+0.60 to +0.75) | +0.12 (-0.14 to +0.39) |
| 2023                                           | 129   | -1.8% (-3.6 to -0.2) | +0.54 (+0.28 to +0.77) | +0.68 (+0.60 to +0.78) | -0.14 (-0.42 to +0.10) |
| 2024                                           | 124   | -1.7% (-3.7 to +0.8) | +0.65 (+0.34 to +0.96) | +0.69 (+0.58 to +0.82) | -0.04 (-0.32 to +0.26) |
| DraftKings                                     | 368   | -1.7% (-2.5 to -0.8) | +0.55 (+0.42 to +0.69) | +0.62 (+0.59 to +0.66) | -0.07 (-0.20 to +0.07) |
| FanDuel                                        | 256   | -1.5% (-2.3 to -0.7) | +0.50 (+0.38 to +0.63) | +0.60 (+0.57 to +0.64) | -0.10 (-0.22 to +0.03) |
| Hard Rock                                      | 45    | -2.5% (-4.8 to +0.0) | +0.62 (+0.27 to +0.97) | +0.72 (+0.59 to +0.89) | -0.10 (-0.41 to +0.20) |
| Caesars                                        | 446   | -2.4% (-3.0 to -1.8) | +0.44 (+0.34 to +0.55) | +0.62 (+0.59 to +0.65) | -0.18 (-0.28 to -0.07) |
| Over 48 hours before                           | 372   | -0.8% (-2.1 to +0.5) | +0.66 (+0.44 to +0.87) | +0.69 (+0.63 to +0.75) | -0.03 (-0.24 to +0.18) |
| 6 to 48 hours                                  | 378   | -2.0% (-2.8 to -1.2) | +0.48 (+0.36 to +0.61) | +0.59 (+0.56 to +0.63) | -0.11 (-0.23 to +0.02) |
| Under 6 hours                                  | 365   | -3.1% (-3.6 to -2.6) | +0.35 (+0.28 to +0.43) | +0.58 (+0.54 to +0.62) | -0.22 (-0.31 to -0.14) |
| Next snapshot, −125 or better                  | 2,297 | -2.7% (-3.1 to -2.3) | +0.50 (+0.43 to +0.56) | +0.61 (+0.59 to +0.63) | -0.11 (-0.18 to -0.05) |
| First snapshot, −110 or better                 | 1,215 | -1.7% (-2.3 to -1.1) | +0.53 (+0.45 to +0.63) | +0.62 (+0.59 to +0.64) | -0.08 (-0.17 to +0.01) |
| First snapshot, −125 or better                 | 2,503 | -2.5% (-2.9 to -2.1) | +0.53 (+0.47 to +0.59) | +0.61 (+0.59 to +0.64) | -0.09 (-0.15 to -0.02) |

How often a retail book on Pinnacle's old number still shows it, at any price:

| Book       | Pinnacle changes | When the change shows | At the next snapshot | Median time it stays, if up |
| ---------- | ---------------- | --------------------- | -------------------- | --------------------------- |
| **All**    | 3,360            | 72%                   | 66%                  | 200 min                     |
| DraftKings | 982              | 70%                   | 65%                  | 180 min                     |
| FanDuel    | 1,128            | 79%                   | 73%                  | 225 min                     |
| Hard Rock  | 186              | 70%                   | 60%                  | 150 min                     |
| Caesars    | 1,064            | 66%                   | 61%                  | 210 min                     |

## Is the free feed the reason? (never claimed)

| Prices                                       | Games | Pairs | Ties, share of all | Pinnacle first (95%) | Old number up when the change shows | At the next snapshot |
| -------------------------------------------- | ----- | ----- | ------------------ | -------------------- | ----------------------------------- | -------------------- |
| Week 5 of 2026, paid prices                  | 15    | 7     | 46%                | –                    | 81%                                 | –                    |
| Week 5 of 2026, free feed, same moments      | 15    | 16    | 52%                | –                    | 85%                                 | –                    |
| S1's 2026 games, free feed, exact times      | 208   | 793   | 0%                 | 73.4% (69.3 to 77.3) | –                                   | –                    |
| S1's 2026 games, free feed, every 15 minutes | 208   | 277   | 48%                | 70.4% (64.4 to 76.4) | 85%                                 | 79%                  |

Why the two feeds disagree about who is first was checked afterward: `late-feed-lines.md`.

## What this can't see

Leads shorter than a snapshot, whether the provider reads some books later than others, why a book moved, and who bet.
