# Do the two feeds name the same main line? (MS-149)

_Generated 2026-12-27 23:14 UTC · commit `9154a94` · reproduce with `marketscope_research.run_late_feed --lines`._

**Made after BA-1's result was seen, to explain it. It decides nothing.** Week 5 of 2026, 15 games, spreads: each paid quote beside the free feed's at the same moment. A gap is the difference in the home side's chance to cover the paid line, in points of probability, after the free feed's price is moved to that line.

| Book       | Quotes | Same line | Gap, same line | Gap, different lines | Gap, all | Gap to the free feed 4 hours earlier |
| ---------- | ------ | --------- | -------------- | -------------------- | -------- | ------------------------------------ |
| Pinnacle   | 2,225  | 62%       | 0.05           | 0.39                 | 0.18     | 0.40                                 |
| DraftKings | 2,309  | 81%       | 0.07           | 4.01                 | 0.81     | 1.06                                 |
| FanDuel    | 2,493  | 84%       | 0.04           | 1.12                 | 0.21     | 0.45                                 |
| Caesars    | 2,447  | 89%       | 0.09           | 2.34                 | 0.33     | 0.56                                 |
| Hard Rock  | 2,393  | 98%       | 0.03           | 0.25                 | 0.03     | 0.29                                 |

Where the Pinnacle lines differ, the paid price leans toward the free feed's line 99% of the time: a favored −3 in one is a near-even −3.5 in the other.

**Reading it.** Pinnacle's paid prices are current: they agree with the free feed at the same moment, and less well with its earlier prices. What differs is the line. The free feed's main line is the one closest to even, by our own rule; the paid history keeps the line it names as the main one and lets the price move. So a "line change" at Pinnacle happens at different times in each.

**What this can't see.** One week of 2026. Which definition matches what a reader would call the line, and whether 2020–24 behaves the same.
