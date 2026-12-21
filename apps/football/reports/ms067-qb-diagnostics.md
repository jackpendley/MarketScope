# MS-067 QB diagnostics (exploratory)

_Research only. Lineups: nflverse participation (2023–25 FTN Data via nflverse, CC-BY-SA 4.0). Nothing here changes MS-067's registered result (ADR-091); a revised method is pre-registered before it is tested in the model._

## 1–2. What the 2025 value is made of

The reported 2025 value is the plus-minus over the window 2023–25 (three seasons, equally weighted). Raw = the QB's own EPA per dropback (nflverse `qb_epa`); single = a one-season plus-minus at λ 3000; per-play values, positive is good.

| QB               | Window 2023–25 | Raw 2023 | Raw 2024 | Raw 2025 | Single 2025 | Single 2025, QB λ 300 | Dropbacks 2025 |
| ---------------- | -------------- | -------- | -------- | -------- | ----------- | --------------------- | -------------- |
| Patrick Mahomes  | +0.042         | +0.163   | +0.149   | +0.168   | +0.019      | +0.103                | 589            |
| Tua Tagovailoa   | +0.045         | +0.163   | +0.221   | +0.030   | +0.005      | +0.034                | 426            |
| Dak Prescott     | +0.035         | +0.202   | -0.023   | +0.185   | +0.011      | +0.069                | 657            |
| Jordan Love      | +0.039         | +0.163   | +0.135   | +0.273   | +0.013      | +0.079                | 533            |
| Josh Allen       | +0.037         | +0.199   | +0.297   | +0.178   | +0.015      | +0.089                | 639            |
| Brock Purdy      | +0.034         | +0.301   | +0.184   | +0.160   | +0.006      | +0.046                | 384            |
| Matthew Stafford | +0.029         | +0.132   | +0.073   | +0.231   | +0.016      | +0.097                | 750            |
| Drake Maye       | +0.031         | –        | +0.018   | +0.225   | +0.013      | +0.080                | 757            |
| Jared Goff       | +0.029         | +0.138   | +0.277   | +0.177   | +0.008      | +0.055                | 619            |
| Justin Herbert   | +0.027         | +0.084   | +0.101   | +0.052   | +0.003      | +0.023                | 659            |
| Jameis Winston   | +0.034         | -0.200   | -0.053   | +0.267   | +0.005      | +0.045                | 70             |
| Lamar Jackson    | +0.032         | +0.122   | +0.356   | +0.092   | +0.002      | +0.022                | 368            |

Single-season 2025 leaders (≥ 250 dropbacks): Patrick Mahomes +0.019, Daniel Jones +0.018, Matthew Stafford +0.016, Josh Allen +0.015, Drake Maye +0.013, Jordan Love +0.013, Dak Prescott +0.011, Sam Darnold +0.008.

## 3. How much the ridge compresses a known effect

Real 2023–25 lineups; planted per-play effects (QBs sd 0.10, others sd 0.02) plus play noise with the observed EPA sd; refitted; slope of recovered on planted for players with ≥ 200 plays (1 = no compression; mean of 3 draws).

| λ    | QBs  | Everyone else |
| ---- | ---- | ------------- |
| 300  | 0.40 | 0.57          |
| 1000 | 0.29 | 0.34          |
| 3000 | 0.17 | 0.19          |

## 6. A separate penalty for QBs (grouped 5-fold CV, 2023–25)

Change in out-of-fold squared error per play against the registered single λ 3000 (negative is better).

| QB λ | Δ MSE per play |
| ---- | -------------- |
| 3000 | +0.000000      |
| 1000 | -0.000373      |
| 300  | -0.000613      |
| 100  | -0.000485      |

Every group, one at a time (the others at λ 3000), Δ MSE per play ×10⁶:

| Group | λ 1000 | λ 300 | λ 100 |
| ----- | ------ | ----- | ----- |
| QB    | -433   | -762  | -710  |
| RB    | +108   | +619  | +1523 |
| WR    | +305   | +1501 | +3243 |
| TE    | +26    | +465  | +1195 |
| OL    | +181   | +1673 | +4569 |
| DL    | +549   | +2308 | +4698 |
| LB    | +183   | +1142 | +2738 |
| DB    | +746   | +3002 | +6439 |

## 4. QB changes within a season: do the values predict the offense's change?

183 pairs in 147 team-seasons, 2016–25: the most-used QB against each other QB with ≥ 2 games as the primary passer. Observed = difference in the offense's EPA per play (adjusted for the opponent's defense in its other games). Slope of observed on predicted, weighted by plays; intervals resample team-seasons. A slope near 1 means the values are in real points per play; above 1, they are compressed; below 1, inflated. In-sample (the values use the same games), which favours a slope of 1.

| Predictor                                              | Slope | 95% interval  | Pairs |
| ------------------------------------------------------ | ----- | ------------- | ----- |
| Single-season plus-minus, λ 3000 (registered)          | 9.08  | 8.12 to 10.09 | 183   |
| Single-season plus-minus, QB λ 300                     | 1.82  | 1.67 to 1.99  | 183   |
| MS-067 window value (2018–25)                          | 3.69  | 3.14 to 4.19  | 152   |
| Raw EPA per dropback (the QB takes all passing credit) | 0.55  | 0.49 to 0.61  | 183   |

Out of sample: the same pairs, each QB valued by his previous season only (a QB with no previous value gets replacement: 0 for the plus-minus, the 33+ ranked QBs' raw mean for raw EPA). This is the scale a forecast needs.

| Predictor (previous season)        | Slope | 95% interval  | Pairs |
| ---------------------------------- | ----- | ------------- | ----- |
| Single-season plus-minus, λ 3000   | 1.52  | -0.68 to 3.96 | 168   |
| Single-season plus-minus, QB λ 300 | 0.35  | -0.03 to 0.76 | 168   |
| MS-067 window value                | 0.93  | 0.21 to 1.81  | 79    |
| Raw EPA per dropback               | 0.11  | 0.05 to 0.19  | 168   |

Mean observed drop from the most-used QB to the other: +0.058 EPA per play.

## 5. Replacement level

MS-067's QB replacement: the mean plus-minus of QBs ranked below 32nd by plays. Because backups play little, the ridge shrinks them toward average, so replacement sits near zero.

| Season | MS-067 replacement (per play) | Raw EPA per dropback, QBs ranked 33+ | Raw, top 32 |
| ------ | ----------------------------- | ------------------------------------ | ----------- |
| 2018   | -0.008                        | -0.078                               | +0.096      |
| 2019   | -0.012                        | -0.124                               | +0.091      |
| 2020   | -0.008                        | -0.029                               | +0.120      |
| 2021   | -0.006                        | -0.038                               | +0.074      |
| 2022   | -0.009                        | -0.090                               | +0.070      |
| 2023   | -0.011                        | -0.110                               | +0.058      |
| 2024   | -0.005                        | -0.053                               | +0.096      |
| 2025   | -0.006                        | -0.096                               | +0.089      |

## 7. Two kinds of value: what he did, and what to expect

Descriptive 2025 season value: one-season plus-minus with the QB penalty cross-validation prefers (λ 300), replacement = the QBs ranked 33+ by plays under the same fit (-0.017 per play), 35.3 points per win. Raw-credit WAR gives the QB all of his dropbacks' EPA above the 33+ ranked QBs' (an upper bound: section 4 shows the offense moves by about 0.55 of it in-season). MS-067's WAR is the registered window value (forecast scale).

| QB (≥ 250 plays) | Season value per play | Points per game above replacement | WAR, season | WAR, raw credit | WAR, MS-067 |
| ---------------- | --------------------- | --------------------------------- | ----------- | --------------- | ----------- |
| Matthew Stafford | +0.097                | +7.16                             | 4.1         | 6.9             | 1.3         |
| Drake Maye       | +0.080                | +5.66                             | 3.4         | 6.9             | 1.4         |
| Josh Allen       | +0.089                | +6.19                             | 3.3         | 5.0             | 1.4         |
| Patrick Mahomes  | +0.103                | +7.49                             | 3.0         | 4.4             | 1.3         |
| Dak Prescott     | +0.069                | +5.31                             | 2.6         | 5.2             | 1.3         |
| Jordan Love      | +0.079                | +5.50                             | 2.5         | 5.6             | 1.2         |
| Sam Darnold      | +0.056                | +4.19                             | 2.4         | 4.7             | 1.1         |
| Daniel Jones     | +0.102                | +6.42                             | 2.4         | 3.2             | 0.6         |
| Caleb Williams   | +0.050                | +4.39                             | 2.4         | 4.4             | 0.6         |
| Jared Goff       | +0.055                | +4.41                             | 2.1         | 4.8             | 1.1         |
| Bo Nix           | +0.043                | +3.77                             | 1.9         | 4.5             | 0.8         |
| Trevor Lawrence  | +0.038                | +3.38                             | 1.7         | 3.5             | 0.7         |
| Baker Mayfield   | +0.041                | +3.50                             | 1.7         | 2.9             | 0.9         |
| Jaxson Dart      | +0.047                | +3.32                             | 1.3         | 2.0             | 0.7         |
| Jalen Hurts      | +0.025                | +2.44                             | 1.2         | 2.9             | 0.8         |

Tua Tagovailoa ranks 18 of 42 by 2025 season value (1.1 WAR), against 2nd by MS-067's window value.
