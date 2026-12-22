# Player props on free history: discovery (MS-096)

_Generated 2026-12-22 02:01 UTC · commit `bd4d5bd` · reproduce with `marketscope_research.run_props --phase discovery`._

Pre-registered in `research/PREREGISTRATION.md`, Addendum AE, merged before any of these prices were downloaded. Intervals: 5,000 game bootstrap resamples, seed 2026. **Analysis, not betting advice.**

**Sample:** 136 games, 5311 player-stat pairs.

## AE-1: crossed prop prices

**Result:** **passes discovery**. Mean value at the close +2.87% (+2.42 to +3.33) over 456 positions in 135 games.

| Positions            | Count | Games | Value at the decision | Value at the close (95%) |
| -------------------- | ----- | ----- | --------------------- | ------------------------ |
| **All (registered)** | 456   | 135   | +3.72%                | +2.87% (+2.42 to +3.33)  |
| Passing yards        | 9     | 9     | +3.07%                | +1.33% (-0.74 to +2.75)  |
| Receiving yards      | 70    | 53    | +3.13%                | +1.69% (+0.76 to +2.62)  |
| Receptions           | 338   | 129   | +3.90%                | +3.25% (+2.73 to +3.77)  |
| Rushing yards        | 39    | 38    | +3.32%                | +2.08% (+0.93 to +3.12)  |
| Over                 | 211   | 103   | +3.75%                | +2.83% (+2.20 to +3.46)  |
| Under                | 245   | 113   | +3.68%                | +2.90% (+2.24 to +3.58)  |
| bet365               | 155   | 89    | +4.03%                | +3.85% (+2.99 to +4.69)  |
| BetMGM               | 2     | 2     | +2.58%                | +0.83% (-2.91 to +4.57)  |
| BetRivers            | 9     | 9     | +3.24%                | +2.03% (-0.83 to +4.48)  |
| Caesars              | 34    | 25    | +3.68%                | +2.00% (+0.01 to +3.84)  |
| DraftKings           | 69    | 48    | +3.63%                | +2.94% (+2.14 to +3.71)  |
| Fanatics             | 24    | 20    | +3.60%                | +3.01% (+1.48 to +4.40)  |
| FanDuel              | 60    | 44    | +3.42%                | +2.20% (+1.28 to +3.14)  |
| Hard Rock            | 47    | 36    | +3.77%                | +2.39% (+0.90 to +3.77)  |
| theScore             | 56    | 42    | +3.41%                | +1.85% (+0.62 to +3.21)  |
| 24 h before          | 160   | 96    | +3.85%                | +2.74% (+1.79 to +3.71)  |
| 6 h before           | 125   | 83    | +3.56%                | +2.60% (+1.75 to +3.53)  |
| 1 h before           | 171   | 91    | +3.71%                | +3.19% (+2.64 to +3.76)  |
| Minimum value 1%     | 727   | 135   | +2.80%                | +1.97% (+1.62 to +2.32)  |
| Minimum value 3%     | 260   | 111   | +4.70%                | +3.96% (+3.41 to +4.50)  |
| Minimum value 5%     | 103   | 71    | +6.60%                | +6.25% (+5.41 to +7.11)  |

- **Left out:** 121 positions (21%) whose line no sharp book quoted at the close; 28 prices worth more than 10%, treated as errors.
- **How long prices stood:** median 2.8 hours before the decision and 1.0 hours after it.
- **Actual results, never a claim:** -4.74% (-12.96 to +3.96) per unit over 497 graded positions.
- **Did the sharp price just stand still? (post hoc)** No: it had changed by the close for 374 of 456 positions, worth +2.76% (+2.24 to +3.31).
- **What the other retail books said at the close (post hoc):** +0.59% (+0.11 to +1.10) over 512 positions; +1.17% (+0.63 to +1.72) over the 356 with at least three other books.
- **Noise found:** 4.5% per position from decision to close.

## AE-2: unders at the best price

**Result:** **fails discovery**. Profit per unit -0.19% (-4.23 to +3.78) over 3410 unders in 136 games.

| Props                        | Unders bet | Went under | Unders, profit per unit (95%) | Overs beside them         |
| ---------------------------- | ---------- | ---------- | ----------------------------- | ------------------------- |
| **All (registered: unders)** | 3410       | 52.7%      | -0.19% (-4.23 to +3.78)       | -8.02% (-12.15 to -3.80)  |
| Passing yards                | 181        | 45.9%      | -13.04% (-28.02 to +1.60)     | +2.98% (-12.21 to +17.85) |
| Receiving yards              | 1294       | 52.1%      | -0.77% (-5.85 to +4.43)       | -8.98% (-14.11 to -3.93)  |
| Receptions                   | 1435       | 52.8%      | -0.68% (-5.28 to +4.14)       | -5.40% (-10.74 to -0.20)  |
| Rushing yards                | 500        | 56.4%      | +7.40% (-0.28 to +14.69)      | -17.13% (-24.39 to -9.48) |

- **Grading:** 3443 of 3904 props graded; 408 have a player ID without a name, 0 didn't play (void), 53 had no match in the box score.
- **Best-price margin:** median 4.99% after the best price on each side; below 0 in 1.2% of props.

## Coverage

| Book       | Games with props |
| ---------- | ---------------- |
| BetRivers  | 136              |
| Caesars    | 136              |
| DraftKings | 136              |
| Fanatics   | 136              |
| FanDuel    | 136              |
| Hard Rock  | 136              |
| Pinnacle   | 136              |
| theScore   | 136              |
| bet365     | 135              |
| BetMGM     | 132              |
| Circa      | 132              |
| Bookmaker  | 84               |

## What this can't see

Prop limits are low, and winning prop bettors are limited quickly. We have no prop snapshots of our own, so nothing here checks that the feed's prices could really be bet.

_Player results: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
