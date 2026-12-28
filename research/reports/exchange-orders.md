# Limit orders and automatic watching on exchanges, 2026 (MS-151)

_Generated 2026-12-27 23:27 UTC · commit `9510b53` · reproduce with `marketscope_research.exchange_orders`._

Rules: `research/PREREGISTRATION.md`, Addendum BC. 209 games. Value is at Pinnacle's last price, after fees; 97.5% intervals, resampling games. **Analysis, not betting advice; no order was placed.**

- **BC-1, orders left at +2%:** -2.4% (-3.0 to -1.9). It **doesn't hold**.
- **BC-2, a computer taking +2% within seconds:** +0.7% (+0.3 to +1.0). It **holds**.
- **The same prices five minutes later, for a person:** -0.1% (-0.5 to +0.2).

## BC-1: orders left at a price worth +2%

Only fills where the market came to our price can be seen, so this is a floor.

|                | Bets  | Value after fees     | Weeks 1–9             | Week 10 on           | Median size shown | $100 or more |
| -------------- | ----- | -------------------- | --------------------- | -------------------- | ----------------- | ------------ |
| All three      | 1,062 | -2.4% (-3.0 to -1.9) | -2.3% (-3.1 to -1.7)  | -2.6% (-3.5 to -1.8) | $213              | 61%          |
| Novig          | 370   | -2.4% (-2.9 to -1.9) | -2.3% (-3.0 to -1.7)  | -2.6% (-3.4 to -1.8) | $2,112            | 82%          |
| ProphetX       | 635   | -1.9% (-2.4 to -1.5) | -1.9% (-2.5 to -1.4)  | -2.0% (-2.9 to -1.2) | $86               | 46%          |
| Kalshi         | 57    | -7.9% (-9.5 to -6.4) | -8.2% (-10.5 to -5.8) | -7.7% (-9.4 to -6.0) | $32,006           | 86%          |
| Kalshi, no fee | 208   | -3.8% (-4.6 to -3.0) | -3.5% (-4.6 to -2.6)  | -4.2% (-5.3 to -3.2) | $70,715           | 87%          |
| Spreads        | 349   | -2.4% (-3.1 to -1.7) | -2.1% (-2.9 to -1.4)  | -2.8% (-4.0 to -1.6) | $128              | 54%          |
| Totals         | 400   | -3.1% (-3.7 to -2.4) | -3.2% (-4.0 to -2.3)  | -2.9% (-4.1 to -1.8) | $378              | 70%          |
| Moneyline      | 313   | -1.7% (-2.7 to -0.8) | -1.4% (-2.7 to -0.4)  | -2.1% (-3.8 to -0.4) | $176              | 57%          |

By how much better a price was asked. If every order filled whatever happened next, its value would be the ceiling:

| Asked | Orders | Filled | Value of a fill (the floor) | Value if all filled (the ceiling) | Value per order posted, floor |
| ----- | ------ | ------ | --------------------------- | --------------------------------- | ----------------------------- |
| +1%   | 8,131  | 26%    | -2.3% (-2.8 to -1.9)        | +1.4% (+1.2 to +1.6)              | -0.6% (-0.7 to -0.5)          |
| +2%   | 8,417  | 18%    | -2.4% (-3.0 to -1.9)        | +2.3% (+2.2 to +2.5)              | -0.4% (-0.6 to -0.3)          |
| +3%   | 8,473  | 13%    | -2.3% (-3.0 to -1.8)        | +3.3% (+3.2 to +3.5)              | -0.3% (-0.4 to -0.2)          |

Orders that could be filled at once are prices taken and are left out: 1.2% of those at +2%.

## BC-2: watching for a price worth +2%

Taken by a computer five seconds after it appears:

|                | Bets  | Value after fees     | Weeks 1–9            | Week 10 on           | Median size shown | $100 or more |
| -------------- | ----- | -------------------- | -------------------- | -------------------- | ----------------- | ------------ |
| All three      | 5,505 | +0.7% (+0.3 to +1.0) | +0.4% (+0.0 to +0.9) | +1.0% (+0.3 to +1.6) | $560              | 74%          |
| Novig          | 2,830 | +0.8% (+0.5 to +1.1) | +0.8% (+0.4 to +1.2) | +0.9% (+0.4 to +1.4) | $957              | 78%          |
| ProphetX       | 2,314 | +0.6% (+0.1 to +1.1) | +0.1% (-0.5 to +0.6) | +1.2% (+0.3 to +2.2) | $288              | 68%          |
| Kalshi         | 361   | +0.0% (-0.8 to +0.9) | -0.0% (-0.9 to +1.0) | +0.1% (-1.6 to +1.7) | $8,089            | 82%          |
| Kalshi, no fee | 2,541 | +1.7% (+1.4 to +2.0) | +1.7% (+1.3 to +2.1) | +1.7% (+1.2 to +2.3) | $5,901            | 77%          |
| Spreads        | 2,498 | +0.7% (+0.2 to +1.1) | +0.4% (-0.1 to +0.9) | +1.2% (+0.4 to +2.1) | $550              | 73%          |
| Totals         | 2,586 | +0.4% (-0.1 to +1.0) | +0.3% (-0.3 to +0.9) | +0.6% (-0.3 to +1.5) | $556              | 76%          |
| Moneyline      | 421   | +1.8% (+0.8 to +3.0) | +1.2% (+0.0 to +2.5) | +2.8% (+0.9 to +4.7) | $720              | 70%          |

| Asked | Taken by | Bets  | Value after fees     | Median time it stayed good | Median time to kickoff |
| ----- | -------- | ----- | -------------------- | -------------------------- | ---------------------- |
| +1%   | computer | 9,601 | +0.1% (-0.1 to +0.4) | 90 s                       | 20 h                   |
| +1%   | person   | 7,763 | -0.5% (-0.8 to -0.3) | 512 s                      | 19 h                   |
| +2%   | computer | 5,505 | +0.7% (+0.3 to +1.0) | 37 s                       | 16 h                   |
| +2%   | person   | 3,878 | -0.1% (-0.5 to +0.2) | 134 s                      | 16 h                   |
| +3%   | computer | 2,758 | +1.3% (+0.8 to +1.9) | 17 s                       | 16 h                   |
| +3%   | person   | 1,660 | +0.5% (-0.1 to +1.1) | 30 s                       | 15 h                   |

## How fast is fast enough? (looked at after the result, never claimed)

The same +2% prices, taken later:

| Taken after | Bets  | Value after fees     |
| ----------- | ----- | -------------------- |
| 5 s         | 5,505 | +0.7% (+0.3 to +1.0) |
| 15 s        | 4,916 | +0.5% (+0.1 to +0.9) |
| 30 s        | 4,713 | +0.4% (-0.0 to +0.8) |
| 60 s        | 4,571 | +0.3% (-0.1 to +0.7) |
| 120 s       | 4,294 | +0.2% (-0.2 to +0.5) |
| 300 s       | 3,878 | -0.1% (-0.5 to +0.2) |

What made the price good, at five seconds:

| Cause              | Bets  | Value after fees     |
| ------------------ | ----- | -------------------- |
| Pinnacle moved     | 3,872 | +0.9% (+0.4 to +1.3) |
| the exchange moved | 1,633 | +0.2% (-0.3 to +0.7) |

A feed that shows the exchange a few seconds late would produce exactly this: value only right after Pinnacle moves, gone within half a minute. This history can't tell the two apart.
