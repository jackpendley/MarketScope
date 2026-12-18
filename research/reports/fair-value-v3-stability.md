# Fair-value engine v3: line conversion (stability, MS-059)

_Generated 2026-12-18 23:03 UTC · commit `8625561` · reproduce with `research/src/marketscope_research/run_ladder_fit.py --phase stability`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum T, committed before this code). Each sharp book's (Pinnacle, Circa, Bookmaker.eu) Shin-devigged prices at its own half-point alternates, and its own moneyline, predicted from the same book's main line by four conversions of the frozen engine v2 distributions; loss is the binary KL divergence, game bootstrap (5,000, seed 2026); weeks 7–14 re-scored with the frozen choice. **Uses no game outcomes; this is model building, not a claim about value.**

**Adopted conversion:** spreads scale (β = 0.98), totals scale (β = 1.06), moneyline v2.

## Spread alternates

Selection: 0 observations over 0 games. Validation: 6401 over 115 games.

Validation, S logit scale minus V2, mean KL ×1000: -0.079 (-0.116 to -0.042). V2 0.657, S logit scale 0.578; mean absolute error 1.06 against 1.01 points.

No flag: v3 is not worse than V2 on weeks 7–14.

| Observations                   | Count | V2 KL ×1000 | Chosen KL ×1000 | V2 abs. error (pts) | Chosen abs. error (pts) |
| ------------------------------ | ----- | ----------- | --------------- | ------------------- | ----------------------- |
| All                            | 6401  | 0.66        | 0.58            | 1.06                | 1.01                    |
| 0.5–1 point from the main line | 2168  | 0.08        | 0.08            | 0.48                | 0.48                    |
| 1.5–3 points                   | 2400  | 0.25        | 0.24            | 0.78                | 0.77                    |
| More than 3 points             | 1833  | 1.87        | 1.61            | 2.10                | 1.95                    |
| Spanning 3 or 7                | 3336  | 0.69        | 0.57            | 1.06                | 0.99                    |
| Not spanning 3 or 7            | 3065  | 0.62        | 0.58            | 1.05                | 1.03                    |
| pinnacle                       | 3804  | 0.85        | 0.77            | 1.22                | 1.18                    |
| circasports                    | 203   | 1.24        | 0.91            | 1.72                | 1.51                    |
| bookmaker.eu                   | 2394  | 0.30        | 0.25            | 0.75                | 0.69                    |
| 48 h before kickoff            | 1181  | 0.55        | 0.46            | 0.96                | 0.90                    |
| 24 h before kickoff            | 1209  | 0.61        | 0.53            | 1.02                | 0.97                    |
| 6 h before kickoff             | 1269  | 0.66        | 0.60            | 1.06                | 1.03                    |
| 1 h before kickoff             | 1382  | 0.70        | 0.63            | 1.11                | 1.06                    |
| Close                          | 1360  | 0.74        | 0.65            | 1.12                | 1.06                    |

## Total alternates

Selection: 0 observations over 0 games. Validation: 6664 over 115 games.

Validation, S logit scale minus V2, mean KL ×1000: -0.371 (-0.473 to -0.279). V2 0.789, S logit scale 0.418; mean absolute error 1.30 against 1.04 points.

No flag: v3 is not worse than V2 on weeks 7–14.

| Observations                   | Count | V2 KL ×1000 | Chosen KL ×1000 | V2 abs. error (pts) | Chosen abs. error (pts) |
| ------------------------------ | ----- | ----------- | --------------- | ------------------- | ----------------------- |
| All                            | 6664  | 0.79        | 0.42            | 1.30                | 1.04                    |
| 0.5–1 point from the main line | 2216  | 0.13        | 0.15            | 0.62                | 0.66                    |
| 1.5–3 points                   | 2728  | 0.46        | 0.41            | 1.20                | 1.15                    |
| More than 3 points             | 1720  | 2.17        | 0.77            | 2.34                | 1.37                    |
| pinnacle                       | 3938  | 0.87        | 0.41            | 1.46                | 1.04                    |
| circasports                    | 206   | 2.32        | 0.79            | 2.40                | 1.39                    |
| bookmaker.eu                   | 2520  | 0.53        | 0.40            | 0.96                | 1.03                    |
| 48 h before kickoff            | 1226  | 0.63        | 0.37            | 1.19                | 1.00                    |
| 24 h before kickoff            | 1261  | 0.64        | 0.36            | 1.21                | 1.00                    |
| 6 h before kickoff             | 1319  | 0.82        | 0.43            | 1.32                | 1.06                    |
| 1 h before kickoff             | 1434  | 0.93        | 0.45            | 1.39                | 1.07                    |
| Close                          | 1424  | 0.89        | 0.47            | 1.37                | 1.08                    |

## Moneylines from the spread

Selection: 0 observations over 0 games. Validation: 1615 over 115 games.

Validation, V2 additive shift minus V2, mean KL ×1000: 0.000 (0.000 to 0.000). V2 1.647, V2 additive shift 1.647; mean absolute error 1.33 against 1.33 points.

No flag: v3 is not worse than V2 on weeks 7–14.

| Observations                   | Count | V2 KL ×1000 | Chosen KL ×1000 | V2 abs. error (pts) | Chosen abs. error (pts) |
| ------------------------------ | ----- | ----------- | --------------- | ------------------- | ----------------------- |
| All                            | 1615  | 1.65        | 1.65            | 1.33                | 1.33                    |
| 0.5–1 point from the main line | 45    | 0.13        | 0.13            | 0.62                | 0.62                    |
| 1.5–3 points                   | 504   | 0.30        | 0.30            | 1.03                | 1.03                    |
| More than 3 points             | 1066  | 2.35        | 2.35            | 1.50                | 1.50                    |
| pinnacle                       | 573   | 1.74        | 1.74            | 1.35                | 1.35                    |
| circasports                    | 511   | 1.47        | 1.47            | 1.31                | 1.31                    |
| bookmaker.eu                   | 531   | 1.72        | 1.72            | 1.32                | 1.32                    |
| 48 h before kickoff            | 325   | 1.61        | 1.61            | 1.26                | 1.26                    |
| 24 h before kickoff            | 328   | 1.51        | 1.51            | 1.31                | 1.31                    |
| 6 h before kickoff             | 328   | 1.51        | 1.51            | 1.38                | 1.38                    |
| 1 h before kickoff             | 322   | 1.83        | 1.83            | 1.36                | 1.36                    |
| Close                          | 312   | 1.78        | 1.78            | 1.33                | 1.33                    |

## What this can't see

Sharp alternates carry more margin than main lines, so the Shin fair price at an alternate is itself approximate. The books may share a pricing model, so agreement with them is agreement with the market's ladder, not with outcomes.
