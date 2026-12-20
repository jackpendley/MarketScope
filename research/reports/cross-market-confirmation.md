# Cross-market value on main markets: confirmation (MS-054)

_Generated 2026-12-18 22:51 UTC · commit `8625561` · reproduce with `research/src/marketscope_research/run_cross_market.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum P, committed before this code; corrections in Addendum R). Data: the research lake (full ladders). Fair probabilities from the frozen engine v2 and Shin devig; the sharp consensus is the equal-weight mean of Pinnacle, Circa, Bookmaker.eu and Novig. Values are per unit at the sharp-consensus close. Game bootstrap (5,000, seed 2026). **Analysis, not betting advice.**

**Sample:** 115 games in the lake for this phase.

## As registered (Addendum P)

### A: moneylines priced better than the book's own spread

48 positions. Mean value at the close: -3.57% (-5.36 to -1.59). **Primary result:** **the opposite**.

| Retail book | Positions | Value expected at decision time | Value at the close      |
| ----------- | --------- | ------------------------------- | ----------------------- |
| Caesars     | 27        | +10.65%                         | -4.47% (-6.47 to -2.63) |
| DraftKings  | 8         | +0.78%                          | -3.01% (-9.01 to +1.71) |
| FanDuel     | 2         | +0.57%                          | -3.40% (-3.70 to -3.09) |
| Hard Rock   | 11        | +1.03%                          | -1.80% (-5.86 to +2.63) |

### B: retail prices better than the sharp consensus at the same line

126 positions. Mean value at the close: +4.69% (+1.84 to +8.31). **Primary result:** **same-line prices above the sharp consensus carry positive value**.

| Market    | Positions | Value expected at decision time | Value at the close       |
| --------- | --------- | ------------------------------- | ------------------------ |
| moneyline | 14        | +1.19%                          | +3.58% (+0.15 to +7.33)  |
| spreads   | 65        | +4.02%                          | +3.89% (+1.11 to +7.64)  |
| totals    | 47        | +7.51%                          | +6.13% (+0.64 to +11.98) |

| Retail book | Positions | Value at the close       |
| ----------- | --------- | ------------------------ |
| Caesars     | 65        | +8.15% (+3.67 to +12.51) |
| DraftKings  | 14        | -1.04% (-1.74 to +1.47)  |
| FanDuel     | 23        | +2.64% (+0.65 to +5.99)  |
| Hard Rock   | 24        | +0.63% (-1.03 to +2.75)  |

| Hours before kickoff | Positions | Value at the close       |
| -------------------- | --------- | ------------------------ |
| 48                   | 27        | +5.42% (+1.16 to +10.22) |
| 24                   | 27        | +5.50% (+1.90 to +10.05) |
| 6                    | 36        | +3.68% (+1.20 to +7.73)  |
| 1                    | 36        | +4.55% (+2.37 to +7.85)  |

## Corrected (Addendum R): ghost markets removed, direct scoring

The feed sometimes leaves a sportsbook market marked active after the book stopped updating it. The registered main-line rule can pick such a ghost when it is priced closer to even than the real line. The coherence rule keeps a market only if its price is consistent with the book's fresher markets. Direct value scores half-point spreads and totals against the sharp books' own prices at that exact line, with no engine conversion.

A: 40 positions, -3.19% (-5.41 to -1.08): **the opposite**. B: 109 positions, engine-scored +3.77% (+1.17 to +7.72); direct-scored -2.39% (-6.30 to +4.12) on 53 positions with a direct price. Corroborated by our own collector: 30 of 61 checkable positions (DraftKings, FanDuel, Hard Rock).

**Primary result (Addendum S):** no claim (on corroborated positions, both intervals must lie above 0).

| Positions                         | Count | Engine-scored value      | With a direct price | Direct-scored value      |
| --------------------------------- | ----- | ------------------------ | ------------------- | ------------------------ |
| All                               | 109   | +3.77% (+1.17 to +7.72)  | 53                  | -2.39% (-6.30 to +4.12)  |
| moneyline                         | 14    | +3.58% (+0.15 to +7.33)  | 0                   | –                        |
| spreads                           | 57    | +3.10% (+0.38 to +7.40)  | 38                  | -0.78% (-4.10 to +4.53)  |
| totals                            | 38    | +4.86% (-0.06 to +11.52) | 15                  | -6.48% (-11.44 to +4.23) |
| Caesars                           | 48    | +7.29% (+2.38 to +12.64) | 21                  | -0.30% (-5.73 to +5.67)  |
| DraftKings                        | 14    | -1.04% (-1.74 to +1.47)  | 8                   | -6.83% (-8.90 to -0.57)  |
| FanDuel                           | 23    | +2.64% (+0.65 to +5.99)  | 14                  | -2.95% (-7.69 to +5.05)  |
| Hard Rock                         | 24    | +0.63% (-1.03 to +2.75)  | 10                  | -2.45% (-6.42 to +3.80)  |
| Corroborated (Addendum S primary) | 30    | +0.31% (-1.02 to +3.15)  | 16                  | -5.41% (-8.27 to +3.73)  |

## Engine v3 (Addendum T secondary)

Positions selected and scored with the MS-059 line conversion (logit scale for spreads and totals, fitted to the sharp books' own alternate prices), coherence rule applied. Moneyline conversion stayed v2, so A is the corrected A above. Secondary: the registered primaries stay on engine v2.

B: 115 positions, engine-scored +3.66% (+1.13 to +7.47); direct-scored -2.58% (-6.21 to +3.36) on 56 positions with a direct price. Corroborated: 33 positions, engine-scored +0.54% (-0.90 to +3.59); direct-scored -5.25% (-8.16 to +2.93) on 17.

## What this can't see

Alternate ladders (MS-055b); retail limits; whether a price would have been accepted at size; feed errors that are not ghost markets.

## Addendum V sensitivities (confirmation)

Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset (positions decided after Addenda P–S landed on `main`). Values per unit at the sharp-consensus close.

**A: moneylines better than their own spread (coherence rule)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.032 (-0.054 to -0.011) | 40   | 21       | 0.004       |
| Weeks resampled (shared weekly shocks)                        | -0.032 (-0.065 to +0.003) | 40   | 7        | 0.072       |
| Frozen first: decided after 2026-10-22 17:07 UTC (Addendum R) | -0.032 (-0.054 to -0.011) | 40   | 21       | 0.004       |

**B corroborated, engine-scored**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.003 (-0.010 to +0.032) | 30   | 16       | 0.735       |
| Weeks resampled (shared weekly shocks)                        | +0.003 (-0.007 to +0.032) | 30   | 6        | 0.654       |
| Frozen first: decided after 2026-10-22 17:07 UTC (Addendum S) | +0.004 (-0.009 to +0.035) | 29   | 15       | 0.614       |

**B corroborated, direct-scored**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.054 (-0.083 to +0.037) | 16   | 7        | 0.514       |
| Weeks resampled (shared weekly shocks)                        | -0.054 (-0.081 to +0.025) | 16   | 4        | 0.630       |
| Frozen first: decided after 2026-10-22 17:07 UTC (Addendum S) | -0.054 (-0.083 to +0.037) | 16   | 7        | 0.514       |
