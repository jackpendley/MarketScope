# MS-073 favourite–longshot bias at the close: discovery (2016–2022)

Pre-registered in research/PREREGISTRATION.md Addendum Y (commit abb455a). Read-only. Prices are nflverse's closing moneylines; probabilities are devigged with Shin unless stated. A close is a benchmark, not a price anyone could be sure to take: every return here is hypothetical analysis, not advice.

Games: 1,895 (final, not tied, both prices with a margin; 1 excluded for no margin).

## Y1 calibration slope (primary)

Logistic regression of home win on logit(Shin p). A slope above 1 is the favourite–longshot bias (favourites win more often than their price says); below 1 is the reverse.

| Slope | Intercept | Season-block 95% | Week-block 95% |
| ----- | --------- | ---------------- | -------------- |
| 1.030 | -0.055    | 0.947 to 1.118   | 0.902 to 1.178 |

Claim interval: season-block (0.947 to 1.118). **No claim:** the interval includes 1. Not detected at this power (minimum detectable change in slope about 0.18); this is not evidence of no bias.

Note (reporting only, the rule is unchanged): the season-block interval is narrower than the week-block one. With 7 blocks a block bootstrap tends to run narrow, so the week-block interval is the more cautious reading.

## Y2 where the margin sits (descriptive)

| Devig          | Log loss | Brier   | Calibration slope |
| -------------- | -------- | ------- | ----------------- |
| multiplicative | 0.60905  | 0.21082 | 1.069             |
| power          | 0.60892  | 0.21079 | 1.010             |
| shin           | 0.60891  | 0.21079 | 1.030             |

Log-loss advantage over proportional (positive = better than proportional):

| Method | Mean per game | 95% interval         |
| ------ | ------------- | -------------------- |
| power  | +0.00013      | -0.00053 to +0.00079 |
| shin   | +0.00015      | -0.00028 to +0.00057 |

## Y3 calibration by price (descriptive)

| Favourite's price | Games | Mean Shin p | Won   | Won − price | 95% interval   |
| ----------------- | ----- | ----------- | ----- | ----------- | -------------- |
| 50–60%            | 559   | 55.4%       | 53.7% | -1.7%       | -5.7% to +1.4% |
| 60–70%            | 617   | 64.8%       | 59.8% | -5.0%       | -7.5% to -1.8% |
| 70–80%            | 504   | 74.7%       | 78.6% | +3.9%       | +1.8% to +6.0% |
| 80%+              | 215   | 84.9%       | 84.7% | -0.3%       | -3.0% to +3.9% |

## Y4 is it a strategy? (descriptive, at the closing price)

| Rule                          | Sides | Won   | Mean Shin p | Return per unit | 95% interval    | Return if prices were fair |
| ----------------------------- | ----- | ----- | ----------- | --------------- | --------------- | -------------------------- |
| Every side with Shin p ≥ 0.70 | 719   | 80.4% | 77.7%       | +1.7%           | -1.0% to +4.5%  | -1.8%                      |
| Every side with Shin p ≤ 0.30 | 719   | 19.6% | 22.3%       | -16.6%          | -25.5% to -8.6% | -6.6%                      |

Intervals: 2,000 bootstrap resamples (seed 2026) of whole seasons (seven or more seasons) or whole season-weeks (Addendum Y).
