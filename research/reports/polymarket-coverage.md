# MS-075 Polymarket in the research lake: coverage and agreement, 2026 (209 games)

Descriptive (ADR-102). Polymarket moneylines from OddsPapi's free history, stored as a lake add-on beside the core dataset, which is unchanged. No game result is read. Prices are summarized, never listed. Polymarket's fee is its published sports taker fee, 0.05 × p × (1 − p) per share; Kalshi 0.07 × p × (1 − p), ProphetX 2% of net winnings, Novig none (as in MS-051). Not advice.

## Coverage

| Games in the lake | With Polymarket history | Both sides | Median entries per game | Median first entry, days before kickoff |
| ----------------- | ----------------------- | ---------- | ----------------------- | --------------------------------------- |
| 209               | 209                     | 209        | 7,409                   | 40.0                                    |

## Two-way margin and agreement with Pinnacle, by horizon

Margin is the venue's two prices summed as probabilities, minus 1: before fees and after the taker's fee. Agreement is the venue's no-vig home probability minus Pinnacle's (Shin), in percentage points.

| Venue      | Before kickoff | Games quoted | Median margin | After fees | Median gap to Pinnacle (abs.) | Over 3 points | Median minutes since last change |
| ---------- | -------------- | ------------ | ------------- | ---------- | ----------------------------- | ------------- | -------------------------------- |
| Polymarket | 48 h           | 209          | 1.00%         | 3.31%      | 0.5                           | 0%            | 820                              |
| Polymarket | 24 h           | 209          | 1.00%         | 3.27%      | 0.5                           | 0%            | 913                              |
| Polymarket | 6 h            | 209          | 1.00%         | 3.27%      | 0.5                           | 0%            | 362                              |
| Polymarket | 1 h            | 209          | 1.00%         | 3.27%      | 0.5                           | 0%            | 106                              |
| Kalshi     | 48 h           | 209          | 1.00%         | 4.17%      | 0.5                           | 0%            | 942                              |
| Kalshi     | 24 h           | 209          | 1.00%         | 4.10%      | 0.5                           | 0%            | 1076                             |
| Kalshi     | 6 h            | 209          | 1.00%         | 4.10%      | 0.5                           | 0%            | 1151                             |
| Kalshi     | 1 h            | 209          | 1.00%         | 4.17%      | 0.5                           | 0%            | 464                              |
| Novig      | 48 h           | 209          | 0.50%         | 0.50%      | 0.4                           | 0%            | 101                              |
| Novig      | 24 h           | 209          | 0.50%         | 0.50%      | 0.5                           | 0%            | 129                              |
| Novig      | 6 h            | 209          | 0.50%         | 0.50%      | 0.5                           | 0%            | 92                               |
| Novig      | 1 h            | 209          | 0.50%         | 0.50%      | 0.5                           | 0%            | 19                               |
| ProphetX   | 48 h           | 205          | 0.68%         | 1.57%      | 0.4                           | 0%            | 46                               |
| ProphetX   | 24 h           | 209          | 0.63%         | 1.47%      | 0.5                           | 0%            | 43                               |
| ProphetX   | 6 h            | 209          | 0.47%         | 1.35%      | 0.4                           | 0%            | 18                               |
| ProphetX   | 1 h            | 209          | 0.39%         | 1.28%      | 0.4                           | 0%            | 4                                |
| Pinnacle   | 48 h           | 209          | 3.26%         | 3.26%      | –                             | –             | 218                              |
| Pinnacle   | 24 h           | 208          | 3.22%         | 3.22%      | –                             | –             | 198                              |
| Pinnacle   | 6 h            | 208          | 3.02%         | 3.02%      | –                             | –             | 81                               |
| Pinnacle   | 1 h            | 209          | 2.71%         | 2.71%      | –                             | –             | 14                               |

## Line shopping: does adding Polymarket lower the best-price margin?

Best price on each side after fees, with and without Polymarket. Exchanges: Kalshi, Novig, ProphetX. All: those plus Pinnacle and the four retail books. Only games where every set quotes both sides.

| Before kickoff | Games | Exchanges | Exchanges + Polymarket | All books | All books + Polymarket | Sides where Polymarket is strictly best |
| -------------- | ----- | --------- | ---------------------- | --------- | ---------------------- | --------------------------------------- |
| 48 h           | 209   | 0.50%     | 0.50%                  | 0.50%     | 0.50%                  | 1%                                      |
| 24 h           | 209   | 0.50%     | 0.50%                  | 0.50%     | 0.50%                  | 0%                                      |
| 6 h            | 209   | 0.49%     | 0.49%                  | 0.49%     | 0.49%                  | 0%                                      |
| 1 h            | 209   | 0.49%     | 0.49%                  | 0.49%     | 0.49%                  | 0%                                      |

## Size at the top of the book

OddsPapi's size field for the best price, median over games and horizons. Units are as each venue serves them (shares or contracts at about $1 each on the prediction markets), so compare within a venue more than across venues.

| Venue      | Median size |
| ---------- | ----------- |
| Polymarket | 26,395      |
| Kalshi     | 232,901     |
| Novig      | 10,540      |
| ProphetX   | 1,595       |

## Power check: would K1 on Polymarket be worth registering?

A moneyline analogue of K1 (Addendum K): Pinnacle's no-vig probability moves, and 60 s later Polymarket still shows its earlier price on the side Pinnacle moved toward (−125 or better, size at least 100). Counted on decision-time prices only: the value is after Polymarket's fee at Pinnacle's new no-vig price, which the rule could see. No close and no result is read.

| Pinnacle move      | Cases | Games | Median value at the decision | Value above 0 |
| ------------------ | ----- | ----- | ---------------------------- | ------------- |
| 0.5 points or more | 985   | 186   | -3.3%                        | 8%            |
| 1.0 points or more | 214   | 104   | -2.6%                        | 14%           |
| 2.0 points or more | 21    | 17    | -0.7%                        | 29%           |

K1 scores value at Pinnacle's no-vig close, and Pinnacle's current price is close to an unbiased forecast of its close. A rule whose cases are already worth about −3% when they are taken has a known sign, so the test is not registered (MS-075b, ADR-102): it would add a foregone result to the trials ledger. The 2-point row is closest to 0 but has 21 cases in 17 games, too few to decide anything. MS-051's K1 found Kalshi, whose fee is similar, at −2.5%.

## What this does not show

- Whether any Polymarket price was worth taking at the close or in results: none is read.
- Fills at size, delays or account limits. The prices are OddsPapi's record of each venue's best price.
- Spreads and totals: the add-on holds moneylines only.
