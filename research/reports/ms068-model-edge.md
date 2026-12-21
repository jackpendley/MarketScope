# MS-068: model edge, line movement and systems, 2016–2026

_Generated 2026-12-21 02:16 UTC · code `3c3786e` · margins sha256 `a61facb980c2`. Pre-registered in `research/PREREGISTRATION.md` Addendum X (61caa0d) and the evaluation protocol (a9d5b45), both merged before any outcome was computed. Analysis of historical lines; hypothetical results, not betting advice._

Openers: Sportsbook Reviews 2016–21 (research only, local) and Pinnacle at kickoff − 6 days for 2026; closes: nflverse. Model margins out of sample (each season's layer fitted on earlier seasons only); the opener-time margin uses ratings only. Returns at −110; intervals resample whole seasons; Holm within each family.

| Season | Games | With an opener |
| ------ | ----- | -------------- |
| 2017   | 267   | 267            |
| 2018   | 267   | 267            |
| 2019   | 267   | 267            |
| 2020   | 269   | 269            |
| 2021   | 285   | 285            |
| 2022   | 284   | 0              |
| 2023   | 285   | 0              |
| 2024   | 285   | 0              |
| 2025   | 285   | 0              |
| 2026   | 222   | 145            |

## E1: model edge against the close (2019–26)

Primary, logistic slope of "home covers" on the edge: +0.0065 (-0.0244 to +0.0315) per point of edge, 2132 games: no claim.

| Bet the edge's side when \|edge\| ≥ | Bets | Cover rate | Return per bet          | Holm p | Without 2025–26         |          |
| ----------------------------------- | ---- | ---------- | ----------------------- | ------ | ----------------------- | -------- |
| 1                                   | 1546 | 49.9%      | -4.7% (-9.2% to -0.2%)  | 0.220  | -2.9% (-8.0% to +2.1%)  | no claim |
| 2                                   | 978  | 50.8%      | -2.9% (-7.1% to +1.3%)  | 0.796  | -2.2% (-7.5% to +3.0%)  | no claim |
| 3                                   | 570  | 51.3%      | -2.1% (-9.2% to +3.9%)  | 1.000  | +0.1% (-7.7% to +6.5%)  | no claim |
| 4                                   | 316  | 50.3%      | -3.9% (-12.7% to +4.1%) | 1.000  | -1.9% (-12.0% to +6.0%) | no claim |
| 5                                   | 165  | 54.0%      | +3.1% (-9.8% to +18.3%) | 1.000  | +6.4% (-6.6% to +24.1%) | no claim |

## E2: model edge at the opener (2019–21, 2026)

Primary, OLS slope of the move (close − open) on the opener-time edge: +0.381 (+0.159 to +0.582) points per point of edge, 966 games: **claim** (MS-057's 2026 slope was +0.122).

Robustness (reported, not part of the rule). With four seasons the season-block bootstrap has too few clusters for a reliable p-value, so each season is shown and a game bootstrap beside it:

| Season | Games | Slope of move on edge | CLV, \|edge\| ≥ 3 | Return, \|edge\| ≥ 3 | Return, \|edge\| ≥ 5 (bets) |
| ------ | ----- | --------------------- | ----------------- | -------------------- | --------------------------- |
| 2019   | 267   | +0.181                | +0.57             | +4.7%                | +10.0% (20)                 |
| 2020   | 269   | +0.242                | +1.61             | +6.6%                | +43.2% (12)                 |
| 2021   | 285   | +0.644                | +2.46             | +4.8%                | +38.6% (20)                 |
| 2026   | 145   | +0.098                | +0.40             | -4.4%                | +9.1% (7)                   |

Game bootstrap: slope +0.227 to +0.511; return at \|edge\| ≥ 3 -7.6% to +15.9%; at \|edge\| ≥ 5 +3.7% to +48.8% (59 bets).

| \|edge\| ≥ | Bets | CLV (points)           | Cover rate at the opener | Return per bet           | Holm p |           |
| ---------- | ---- | ---------------------- | ------------------------ | ------------------------ | ------ | --------- |
| 1          | 678  | +0.67 (+0.39 to +0.96) | 52.4%                    | -0.1% (-2.1% to +2.2%)   | 0.850  | no claim  |
| 2          | 432  | +1.02 (+0.59 to +1.53) | 56.0%                    | +6.6% (-1.1% to +11.8%)  | 0.244  | no claim  |
| 3          | 241  | +1.37 (+0.51 to +2.17) | 54.5%                    | +3.9% (-0.7% to +6.0%)   | 0.244  | no claim  |
| 4          | 134  | +1.93 (+0.72 to +3.62) | 57.4%                    | +9.2% (-0.5% to +16.1%)  | 0.244  | no claim  |
| 5          | 59   | +3.34 (+1.24 to +5.99) | 66.7%                    | +26.3% (+9.8% to +40.3%) | 0.000  | **claim** |

## E3: sizing (descriptive)

Every game with an opener, the edge's side at the opener; P(cover) calibrated on earlier seasons only.

| Stakes                             | Bets | Return per unit staked | Log growth | Max drawdown |
| ---------------------------------- | ---- | ---------------------- | ---------- | ------------ |
| flat 1 unit                        | 966  | -1.9%                  | -0.197     | 32%          |
| proportional (                     | edge | / 3, capped at 2)      | 966        | +3.4%        | +0.206 | 13% |
| quarter-Kelly (calibrated, cap 2%) | 269  | +11.0%                 | +0.230     | 7%           |

## D3: line-movement model (2019–21, 2026)

966 games. Move MAE: hgb 1.73, ridge 1.72, hgb_market 1.79, ridge_market 1.75, no move 1.78. Direction right on moves ≥ 0.5: hgb 63.9%, ridge 65.3%, hgb_market 61.8%, ridge_market 62.2%.

| Bet the predicted move's side at the opener when \|pred\| ≥ | Bets | CLV (points)           | Return per bet           | Holm p |           |
| ----------------------------------------------------------- | ---- | ---------------------- | ------------------------ | ------ | --------- |
| 0.5                                                         | 503  | +1.10 (+0.66 to +1.28) | +4.1% (-7.3% to +16.9%)  | 0.000  | **claim** |
| 1.0                                                         | 203  | +1.56 (+0.85 to +1.82) | +3.1% (-10.5% to +25.1%) | 0.000  | **claim** |
| 1.5                                                         | 77   | +2.22 (+1.25 to +3.13) | +1.8% (-11.3% to +21.3%) | 0.000  | **claim** |

## D4: systems catalogue

| System                                                                                       | Seasons       | Bets | Cover rate | Return per bet            | CLV (points)           | Holm p |           |
| -------------------------------------------------------------------------------------------- | ------------- | ---- | ---------- | ------------------------- | ---------------------- | ------ | --------- |
| 1. Open edge ≥ 3 crossing 3 or 7                                                             | 2019–21, 2026 | 146  | 55.2%      | +5.3% (-1.5% to +10.3%)   | +1.64 (+0.52 to +2.92) | 0.702  | no claim  |
| 2. Home underdog with close edge ≥ 3                                                         | 2019–26       | 180  | 54.0%      | +3.0% (-11.6% to +15.5%)  | –                      | 1.000  | no claim  |
| 3. Divisional underdog with close edge ≥ 3                                                   | 2019–26       | 136  | 55.2%      | +5.3% (-6.7% to +17.2%)   | –                      | 1.000  | no claim  |
| 4. Line moved ≥ 1 against the model; close edge still ≥ 3 (bet at the close)                 | 2019–21, 2026 | 126  | 50.0%      | -4.3% (-27.1% to +9.3%)   | –                      | 1.000  | no claim  |
| 5. Model total vs the opening total ≥ 3 (over/under)                                         | 2019–21       | 192  | 52.4%      | +0.0% (-8.7% to +9.0%)    | +2.31 (+1.87 to +2.74) | 1.000  | no claim  |
| 6. Primetime underdog with close edge ≥ 2                                                    | 2019–26       | 148  | 53.7%      | +2.6% (-9.2% to +16.3%)   | –                      | 1.000  | no claim  |
| 7. Favourite of 7+ with close edge ≥ 3 against it                                            | 2019–26       | 114  | 44.6%      | -14.5% (-29.7% to +0.0%)  | –                      | 0.357  | no claim  |
| 8. Open edge ≥ 3 and the line then moved ≥ 1 toward it (HINDSIGHT upper bound, not a system) | 2019–21, 2026 | 124  | 62.5%      | +18.7% (+14.4% to +34.0%) | +3.71 (+2.47 to +5.00) | –      | hindsight |

A claim needs the season-block interval above 0 and, within a family, a Holm p ≤ 0.05. Break-even at −110 is a 52.4% cover rate. CLV is not profit: a positive CLV with a negative return is the market moving toward a number that still loses.
