# MS-074 locks, middles and best-price hold, 2026 (209 games, 2026-09-10 to 2026-12-18)

Pre-registered in research/PREREGISTRATION.md Addendum Z (commit 371277c), **descriptive: no claim rule**. Research lake prices at 48, 24, 6 and 1 hours before kickoff, each book's main line under the dead-market rules. Intervals: 2,000 game-clustered bootstrap resamples (seed 2026). Hypothetical analysis, not advice; a lock or middle on paper says nothing about limits, fills or delays.

## Z1 best-price hold

Margin left after taking the best price on each side of the same exact line, against each book's own margin.

| Market    | Line-times | Median best-price hold | Mean, 95%    | Below 0 (a lock) | Median single-book margin |
| --------- | ---------- | ---------------------- | ------------ | ---------------- | ------------------------- |
| spreads   | 1,186      | 2.93%                  | 2.9% to 3.1% | 0.00%            | 4.71%                     |
| totals    | 1,283      | 3.41%                  | 3.5% to 3.6% | 0.00%            | 4.76%                     |
| moneyline | 836        | 1.91%                  | 1.7% to 1.9% | 2.15%            | 4.01%                     |

By horizon (all markets):

| Before kickoff | Line-times | Median best-price hold |
| -------------- | ---------- | ---------------------- |
| 48 h           | 812        | 3.03%                  |
| 24 h           | 816        | 3.08%                  |
| 6 h            | 818        | 2.89%                  |
| 1 h            | 859        | 2.71%                  |

Single-book margins by book (median, all markets):

| Book       | Median margin |
| ---------- | ------------- |
| Bookmaker  | 4.75%         |
| Caesars    | 4.56%         |
| Circa      | 4.77%         |
| DraftKings | 4.56%         |
| FanDuel    | 4.71%         |
| Hard Rock  | 4.71%         |
| Pinnacle   | 3.14%         |

## Z2 locks (best-price hold below 0)

18 lock-times in 13 games (18 distinct). Prices are not listed (provider terms).

| Market    | At   | Books                  | Locked return | Minutes both prices stood | Our collector saw both |
| --------- | ---- | ---------------------- | ------------- | ------------------------- | ---------------------- |
| moneyline | 6 h  | Bookmaker + Pinnacle   | 1.05%         | 77                        | can't check            |
| moneyline | 1 h  | Bookmaker + Pinnacle   | 3.92%         | 25                        | can't check            |
| moneyline | 48 h | FanDuel + Pinnacle     | 0.78%         | 1,649                     | can't check            |
| moneyline | 6 h  | FanDuel + Circa        | 0.23%         | 651                       | can't check            |
| moneyline | 48 h | FanDuel + Circa        | 1.75%         | 529                       | can't check            |
| moneyline | 48 h | Hard Rock + FanDuel    | 1.00%         | 32                        | no                     |
| moneyline | 1 h  | Pinnacle + Bookmaker   | 0.09%         | 35                        | can't check            |
| moneyline | 48 h | Bookmaker + DraftKings | 0.36%         | 9                         | can't check            |
| moneyline | 48 h | FanDuel + Bookmaker    | 2.59%         | 1,475                     | can't check            |
| moneyline | 24 h | DraftKings + Bookmaker | 3.87%         | 44                        | can't check            |
| moneyline | 6 h  | DraftKings + Bookmaker | 6.14%         | 53                        | can't check            |
| moneyline | 1 h  | Pinnacle + Bookmaker   | 6.24%         | 36                        | can't check            |
| moneyline | 24 h | Bookmaker + DraftKings | 0.21%         | 4                         | can't check            |
| moneyline | 1 h  | FanDuel + Bookmaker    | 0.41%         | 59                        | can't check            |
| moneyline | 6 h  | Pinnacle + Bookmaker   | 0.75%         | 181                       | can't check            |
| moneyline | 1 h  | Circa + Bookmaker      | 0.75%         | 450                       | can't check            |
| moneyline | 6 h  | Circa + FanDuel        | 0.44%         | 312                       | can't check            |
| moneyline | 1 h  | Bookmaker + Pinnacle   | 1.88%         | 5                         | can't check            |

## Z3 middles

814 distinct pairs in 155 games (retail legs, lines within 3 points of Pinnacle's, prices −200 to +200, each pair once at its earliest decision time).

A pair counts only if both sides can win, as Addendum Z defines a candidate: a whole-number result must lie strictly between the two lines. The addendum's coverage count (3,677 pair-horizons) also counted 0.5-point gaps, where one side can at best push; those are not middles. A 6-game smoke run of the first runner counted them too, which is how the error was found; it was fixed before this run.

| Market  | Gap (points) | Pairs | Spans a key number | Median break-even | Median hours open |
| ------- | ------------ | ----- | ------------------ | ----------------- | ----------------- |
| spreads | 1            | 283   | 6%                 | 8.0%              | 3.3               |
| spreads | 1.5–3        | 53    | 2%                 | 8.9%              | 1.7               |
| spreads | over 3       | 8     | 62%                | 6.8%              | 1.3               |
| totals  | 1            | 431   | 52%                | 7.8%              | 4.0               |
| totals  | 1.5–3        | 38    | 79%                | 6.2%              | 11.2              |
| totals  | over 3       | 1     | 100%               | 6.9%              | 71.1              |

Scored once, after the tables above:

| Pairs                 | n   | Landed | Mean break-even | Return per unit | 95%            | Scorable at the close | Value at the sharp same-line close | 95%            |
| --------------------- | --- | ------ | --------------- | --------------- | -------------- | --------------------- | ---------------------------------- | -------------- |
| All pairs             | 814 | 4.1%   | 8.2%            | -2.3%           | -5.0% to +0.8% | 734                   | -3.7%                              | -3.8% to -3.5% |
| Spanning a key number | 279 | 5.4%   | 8.2%            | -0.7%           | -5.8% to +6.4% | 239                   | -3.6%                              | -3.8% to -3.4% |
| Not spanning one      | 535 | 3.4%   | 8.1%            | -3.2%           | -5.6% to +0.0% | 495                   | -3.7%                              | -3.9% to -3.5% |

Engine-selected pairs (the frozen engine's value of the pair above 0 at the decision time): 13 in 5 games.

| Market  | At   | Books (side 1 / side 2) | Gap | Key number | Break-even | Engine value | Value at close | Result | Return |
| ------- | ---- | ----------------------- | --- | ---------- | ---------- | ------------ | -------------- | ------ | ------ |
| spreads | 48 h | FanDuel / Caesars       | 2   | no         | 7.6%       | +0.8%        | +1.1%          | no     | -7.5%  |
| totals  | 48 h | DraftKings / Caesars    | 2   | yes        | 5.6%       | +1.4%        | –              | no     | -3.7%  |
| totals  | 48 h | FanDuel / Caesars       | 2   | yes        | 5.5%       | +1.4%        | –              | no     | -3.5%  |
| totals  | 48 h | Hard Rock / Caesars     | 2   | yes        | 5.6%       | +0.9%        | –              | no     | -4.5%  |
| totals  | 48 h | Hard Rock / Caesars     | 3   | yes        | 6.8%       | +2.5%        | –              | no     | -6.5%  |
| totals  | 48 h | FanDuel / Caesars       | 3   | yes        | 4.8%       | +3.6%        | –              | no     | -4.5%  |
| totals  | 48 h | DraftKings / Caesars    | 3   | yes        | 6.8%       | +2.5%        | –              | no     | -6.5%  |
| totals  | 6 h  | DraftKings / FanDuel    | 1   | no         | 6.9%       | +0.4%        | -3.2%          | no     | -5.3%  |
| totals  | 6 h  | Hard Rock / Caesars     | 3   | yes        | 4.8%       | +3.6%        | –              | no     | -4.5%  |
| totals  | 6 h  | DraftKings / Caesars    | 3   | yes        | 5.6%       | +3.2%        | –              | no     | -5.3%  |
| spreads | 1 h  | Caesars / Hard Rock     | 2   | no         | 4.7%       | +2.7%        | +1.5%          | no     | -4.5%  |
| spreads | 1 h  | Caesars / FanDuel       | 2   | no         | 2.9%       | +3.7%        | +2.4%          | no     | -2.5%  |
| spreads | 1 h  | Caesars / DraftKings    | 2   | no         | 5.5%       | +2.3%        | +1.1%          | no     | -5.3%  |
