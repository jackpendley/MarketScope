# How much to stake (MS-170)

_Generated 2026-12-30 15:36 UTC · commit `03c76ff` · reproduce with `marketscope_research.bet_size`._

20,000 simulated runs from a $10,000 bankroll, 130 bets a season, drawn from the odds and predicted values of the live rule's 259 alerts on 2023–24. **A simulation of bet sizes, not evidence of profit and not betting advice.**

Full Kelly, value ÷ (decimal odds − 1), is 1.6% of the bankroll on the middle alert and 3.6% on 1 in 20. The site uses half, because the value is an estimate: half is exactly right if the true value is half of what we predict.

## If the value is what we predict: 1 season

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between    | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------ | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | +$109          | +$91          | −$790 to +$1,065   | 44%                  | 5%                 | 11%                 |
| A flat $100                           | $100        | +$219          | +$151         | −$1,543 to +$2,205 | 45%                  | 11%                | 20%                 |
| A flat $200                           | $200        | +$442          | +$177         | −$2,936 to +$4,712 | 47%                  | 21%                | 37%                 |
| Quarter Kelly                         | $45         | +$116          | +$110         | −$729 to +$997     | 42%                  | 5%                 | 10%                 |
| **Half Kelly, at most 2% (the site)** | $89         | +$228          | +$188         | −$1,394 to +$1,998 | 43%                  | 10%                | 19%                 |
| Full Kelly                            | $181        | +$471          | +$281         | −$2,737 to +$4,392 | 45%                  | 19%                | 35%                 |

## If the value is what we predict: 5 seasons

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between     | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------- | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | +$526          | +$444         | −$1,518 to +$2,804  | 36%                  | 12%                | 22%                 |
| A flat $100                           | $100        | +$1,082        | +$740         | −$2,914 to +$6,141  | 39%                  | 22%                | 39%                 |
| A flat $200                           | $200        | +$2,295        | +$842         | −$5,282 to +$14,476 | 43%                  | 41%                | 65%                 |
| Quarter Kelly                         | $45         | +$549          | +$487         | −$1,390 to +$2,682  | 34%                  | 11%                | 20%                 |
| **Half Kelly, at most 2% (the site)** | $89         | +$1,100        | +$836         | −$2,628 to +$5,715  | 37%                  | 20%                | 36%                 |
| Full Kelly                            | $181        | +$2,403        | +$1,151       | −$4,942 to +$13,887 | 41%                  | 38%                | 62%                 |

## If the value is half what we predict: 1 season

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between    | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------ | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | +$57           | +$41          | −$833 to +$1,008   | 47%                  | 6%                 | 11%                 |
| A flat $100                           | $100        | +$115          | +$51          | −$1,624 to +$2,081 | 48%                  | 11%                | 21%                 |
| A flat $200                           | $200        | +$231          | −$23          | −$3,068 to +$4,418 | 50%                  | 21%                | 38%                 |
| Quarter Kelly                         | $45         | +$61           | +$52          | −$780 to +$933     | 46%                  | 5%                 | 10%                 |
| **Half Kelly, at most 2% (the site)** | $89         | +$120          | +$83          | −$1,495 to +$1,872 | 47%                  | 10%                | 19%                 |
| Full Kelly                            | $181        | +$247          | +$46          | −$2,893 to +$4,070 | 49%                  | 20%                | 36%                 |

## If the value is half what we predict: 5 seasons

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between     | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------- | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | +$259          | +$180         | −$1,728 to +$2,486  | 44%                  | 12%                | 23%                 |
| A flat $100                           | $100        | +$528          | +$204         | −$3,260 to +$5,352  | 47%                  | 23%                | 42%                 |
| A flat $200                           | $200        | +$1,095        | −$212         | −$5,729 to +$12,144 | 52%                  | 43%                | 67%                 |
| Quarter Kelly                         | $45         | +$268          | +$215         | −$1,624 to +$2,354  | 43%                  | 11%                | 22%                 |
| **Half Kelly, at most 2% (the site)** | $89         | +$532          | +$281         | −$3,019 to +$4,945  | 45%                  | 21%                | 39%                 |
| Full Kelly                            | $181        | +$1,134        | +$41          | −$5,468 to +$11,516 | 50%                  | 40%                | 65%                 |

## If there is no value: 1 season

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between    | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------ | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | +$5            | −$12          | −$878 to +$953     | 51%                  | 6%                 | 11%                 |
| A flat $100                           | $100        | +$10           | −$55          | −$1,705 to +$1,958 | 52%                  | 11%                | 22%                 |
| A flat $200                           | $200        | +$20           | −$233         | −$3,205 to +$4,122 | 54%                  | 22%                | 39%                 |
| Quarter Kelly                         | $45         | +$6            | −$3           | −$826 to +$873     | 50%                  | 5%                 | 11%                 |
| **Half Kelly, at most 2% (the site)** | $89         | +$13           | −$29          | −$1,576 to +$1,742 | 51%                  | 10%                | 20%                 |
| Full Kelly                            | $181        | +$25           | −$173         | −$3,033 to +$3,757 | 53%                  | 20%                | 37%                 |

## If there is no value: 5 seasons

| Bet size                              | Average bet | Average result | Middle result | 9 in 10 between     | Ends below the start | Typical worst drop | Worst drop, 1 in 20 |
| ------------------------------------- | ----------- | -------------- | ------------- | ------------------- | -------------------- | ------------------ | ------------------- |
| A flat $50                            | $50         | −$2            | −$72          | −$1,948 to +$2,174  | 52%                  | 13%                | 25%                 |
| A flat $100                           | $100        | −$2            | −$294         | −$3,614 to +$4,590  | 55%                  | 25%                | 44%                 |
| A flat $200                           | $200        | +$4            | −$1,146       | −$6,164 to +$10,020 | 60%                  | 45%                | 70%                 |
| Quarter Kelly                         | $45         | −$6            | −$60          | −$1,839 to +$2,021  | 52%                  | 12%                | 23%                 |
| **Half Kelly, at most 2% (the site)** | $89         | −$10           | −$253         | −$3,359 to +$4,154  | 54%                  | 23%                | 41%                 |
| Full Kelly                            | $181        | −$11           | −$1,009       | −$5,916 to +$9,268  | 59%                  | 43%                | 68%                 |

## What it leaves out

Bets on one game that win and lose together (the site splits one stake between a spread and moneyline), prices that are gone, account limits, and any change in the value over time.
