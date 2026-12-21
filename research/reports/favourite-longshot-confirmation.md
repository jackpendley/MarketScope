# MS-073 favourite–longshot bias at the close: confirmation (2023–2026)

Pre-registered in research/PREREGISTRATION.md Addendum Y (commit a55818d). Read-only. Prices are nflverse's closing moneylines; probabilities are devigged with Shin unless stated. A close is a benchmark, not a price anyone could be sure to take: every return here is hypothetical analysis, not advice.

Games: 1,075 (final, not tied, both prices with a margin; 0 excluded for no margin).

## Y1 calibration slope (primary)

Logistic regression of home win on logit(Shin p). A slope above 1 is the favourite–longshot bias (favourites win more often than their price says); below 1 is the reverse.

| Slope | Intercept | Season-block 95% | Week-block 95% |
| ----- | --------- | ---------------- | -------------- |
| 1.035 | -0.037    | 0.925 to 1.191   | 0.879 to 1.215 |

Claim interval: week-block (0.879 to 1.215). **Nothing to confirm:** discovery made no claim. Reported as a second, independent estimate.

Without 2026 (incomplete): slope 1.034, week-block 0.867 to 1.227, 854 games.

## Y2 where the margin sits (descriptive)

| Devig          | Log loss | Brier   | Calibration slope |
| -------------- | -------- | ------- | ----------------- |
| multiplicative | 0.60777  | 0.21020 | 1.092             |
| power          | 0.60719  | 0.21008 | 1.004             |
| shin           | 0.60732  | 0.21009 | 1.035             |

Log-loss advantage over proportional (positive = better than proportional):

| Method | Mean per game | 95% interval         |
| ------ | ------------- | -------------------- |
| power  | +0.00057      | -0.00108 to +0.00226 |
| shin   | +0.00045      | -0.00059 to +0.00151 |

## Y3 calibration by price (descriptive)

| Favourite's price | Games | Mean Shin p | Won   | Won − price | 95% interval   |
| ----------------- | ----- | ----------- | ----- | ----------- | -------------- |
| 50–60%            | 353   | 55.8%       | 57.8% | +2.0%       | -3.6% to +7.1% |
| 60–70%            | 348   | 64.7%       | 67.5% | +2.8%       | -2.2% to +7.7% |
| 70–80%            | 241   | 75.0%       | 71.4% | -3.6%       | -9.8% to +2.2% |
| 80%+              | 133   | 85.5%       | 88.0% | +2.5%       | -3.2% to +7.4% |

## Y4 is it a strategy? (descriptive, at the closing price)

| Rule                          | Sides | Won   | Mean Shin p | Return per unit | 95% interval     | Return if prices were fair |
| ----------------------------- | ----- | ----- | ----------- | --------------- | ---------------- | -------------------------- |
| Every side with Shin p ≥ 0.70 | 374   | 77.3% | 78.7%       | -4.5%           | -9.9% to +0.8%   | -2.6%                      |
| Every side with Shin p ≤ 0.30 | 374   | 22.7% | 21.3%       | -6.9%           | -24.2% to +11.3% | -9.8%                      |

## Y5 venues, 2026 (descriptive)

Each venue's last active moneyline before kickoff from the research lake, on the games every venue priced. Shin where the two prices carry a margin, proportional otherwise.

| Venue               | Games | Median margin | Slope | Week-block 95% | Same favourite as nflverse |
| ------------------- | ----- | ------------- | ----- | -------------- | -------------------------- |
| Pinnacle            | 104   | 2.73%         | 1.112 | 0.684 to 1.769 | 98.1%                      |
| Circa               | 104   | 3.47%         | 1.017 | 0.624 to 1.644 | 96.2%                      |
| Caesars             | 104   | 4.19%         | 1.056 | 0.657 to 1.684 | 97.1%                      |
| DraftKings          | 104   | 4.19%         | 1.058 | 0.651 to 1.688 | 98.1%                      |
| FanDuel             | 104   | 4.07%         | 1.048 | 0.649 to 1.670 | 97.1%                      |
| Hard Rock           | 104   | 4.27%         | 1.057 | 0.668 to 1.669 | 98.1%                      |
| Bookmaker           | 104   | 3.49%         | 1.097 | 0.697 to 1.721 | 98.1%                      |
| Kalshi (exchange)   | 104   | 1.00%         | 1.096 | 0.688 to 1.729 | 97.1%                      |
| Novig (exchange)    | 104   | 0.50%         | 1.095 | 0.690 to 1.723 | 98.1%                      |
| ProphetX (exchange) | 104   | 0.54%         | 1.096 | 0.686 to 1.731 | 98.1%                      |

Intervals: 2,000 bootstrap resamples (seed 2026) of whole seasons (seven or more seasons) or whole season-weeks (Addendum Y).
