# How long does a good prop price last? (MS-131)

_Generated 2026-12-23 05:13 UTC · commit `8558e1d` · reproduce with `marketscope_research.gap_life`._

20 games from 2024, looked at every 5 minutes over the last three hours. A gap is a price on DraftKings, FanDuel, BetMGM, Caesars or Hard Rock 2% to 10% better than Pinnacle's no-vig price at the same line. **No results were read, and nothing here is a claim.**

| Gaps       | Count | Still there after 5 min | Still there after 10 min | Still there after 15 min | Still there after 30 min | Still there after 60 min |
| ---------- | ----- | ----------------------- | ------------------------ | ------------------------ | ------------------------ | ------------------------ |
| **All**    | 250   | 71%                     | 54%                      | 40%                      | 26%                      | 11%                      |
| BetMGM     | 78    | 80%                     | 59%                      | 46%                      | 29%                      | 9%                       |
| DraftKings | 28    | 46%                     | 35%                      | 30%                      | 13%                      | 0%                       |
| FanDuel    | 54    | 91%                     | 85%                      | 65%                      | 49%                      | 27%                      |
| Hard Rock  | 70    | 58%                     | 34%                      | 18%                      | 13%                      | 6%                       |
| Caesars    | 20    | 61%                     | 50%                      | 38%                      | 15%                      | 8%                       |

New gaps per game in those three hours: 12. Gaps already open at the first look are left out.

## What ended them

|                              | Share |
| ---------------------------- | ----- |
| Pinnacle moved               | 35%   |
| the book moved               | 23%   |
| quote or line gone           | 19%   |
| still there at the last look | 17%   |
| both moved                   | 6%    |

## How old the feed's prices are

| Book       | Median age at the snapshot, minutes |
| ---------- | ----------------------------------- |
| Pinnacle   | 0.2                                 |
| DraftKings | 0.2                                 |
| FanDuel    | 0.3                                 |
| BetMGM     | 0.2                                 |
| Caesars    | 2.1                                 |
| Hard Rock  | 0.2                                 |

## What this can't see

Whether the price was really in the app, and the largest bet allowed. A gap that opened and closed between two looks is missed.
