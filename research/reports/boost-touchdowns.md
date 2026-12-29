# Do the boost finder's touchdown choices score as often as it says? 2023–24 (MS-163)

_Generated 2026-12-29 14:30 UTC · commit `a63f3a2` · reproduce with `marketscope_research.run_boost_touchdowns`._

Registered in `research/PREREGISTRATION.md`, Addendum BI, before the choices were joined to a result. Opened seasons only. Intervals: 95%, resampling games. **A check of a tool: no claim, hypothetical results, and not betting advice.**

## 1. Touchdowns against the finder's estimate

1,231 choices on 125 days in 350 games. The share of Pinnacle's margin on "yes", fitted on the other season: 2024: 0.62, 2023: 0.58.

| Choices                                                | Bets   | Touchdowns ÷ expected |
| ------------------------------------------------------ | ------ | --------------------- |
| **Top 5 a day at each book, 1.5 hours before kickoff** | 1,231  | 0.96 (0.85 to 1.07)   |
| Top 1                                                  | 242    | 0.99 (0.75 to 1.25)   |
| Top 3                                                  | 735    | 0.97 (0.83 to 1.12)   |
| Every price the rule allows                            | 13,485 | 1.04 (1.00 to 1.08)   |
| DraftKings                                             | 620    | 0.94 (0.82 to 1.06)   |
| FanDuel                                                | 611    | 0.98 (0.85 to 1.11)   |
| 2023                                                   | 606    | 0.99 (0.81 to 1.16)   |
| 2024                                                   | 625    | 0.93 (0.80 to 1.07)   |
| 24 hours before                                        | 1,229  | 1.02 (0.91 to 1.13)   |
| 6 hours before                                         | 1,228  | 0.91 (0.81 to 1.02)   |
| 0.25 hours before                                      | 1,244  | 0.94 (0.84 to 1.05)   |
| Chance 10% to 20%                                      | 524    | 0.88 (0.66 to 1.13)   |
| Chance 20% to 35%                                      | 421    | 0.92 (0.73 to 1.11)   |
| Chance 35% to 100%                                     | 286    | 1.04 (0.88 to 1.20)   |
| Price worse than fair                                  | 661    | 0.96 (0.84 to 1.08)   |
| Price 0% to 5% better than fair                        | 242    | 0.85 (0.67 to 1.03)   |
| Price 5% to 20% better than fair                       | 328    | 1.08 (0.83 to 1.33)   |
| Error limit at 10%                                     | 1,236  | 0.93 (0.83 to 1.03)   |
| Error limit at 30%                                     | 1,227  | 0.96 (0.86 to 1.07)   |

**Correction in the finder: every anytime-touchdown chance × 0.96.**

Each season's own value applied to the other: 2023 1.06 (0.87 to 1.24), 2024 0.94 (0.81 to 1.09).

## 2. What a boost returned (hypothetical)

Profit per dollar staked, ranked with that boost and the corrected chances. Days with no choice above zero have no bet.

| Boost | Choices | Bets  | Expected | Scored | Both books             | DraftKings              | FanDuel                 |
| ----- | ------- | ----- | -------- | ------ | ---------------------- | ----------------------- | ----------------------- |
| 20%   | Top 1   | 237   | +18.8%   | 22%    | +29.9% (-8.2 to +74.4) | +10.2% (-34.3 to +60.4) | +49.1% (-1.5 to +104.6) |
| 20%   | Top 3   | 679   | +14.9%   | 24%    | +14.6% (-5.9 to +36.7) | +13.2% (-13.5 to +41.5) | +15.8% (-8.5 to +41.3)  |
| 20%   | Top 5   | 1,030 | +13.3%   | 24%    | +7.4% (-8.1 to +24.6)  | +3.7% (-15.8 to +24.7)  | +10.5% (-6.2 to +28.6)  |
| 25%   | Top 1   | 240   | +22.7%   | 21%    | +30.0% (-8.5 to +74.3) | +7.0% (-37.3 to +57.8)  | +53.0% (+0.7 to +111.4) |
| 25%   | Top 3   | 713   | +17.9%   | 23%    | +15.0% (-5.6 to +36.8) | +10.7% (-14.0 to +38.1) | +19.2% (-5.0 to +44.6)  |
| 25%   | Top 5   | 1,125 | +15.7%   | 24%    | +12.9% (-3.0 to +29.8) | +6.9% (-11.8 to +27.6)  | +18.4% (+0.1 to +37.9)  |
| 30%   | Top 1   | 242   | +26.6%   | 20%    | +31.6% (-7.5 to +77.4) | +5.5% (-39.6 to +57.5)  | +58.2% (+4.0 to +118.7) |
| 30%   | Top 3   | 729   | +21.3%   | 22%    | +17.8% (-3.2 to +40.9) | +16.0% (-8.8 to +43.3)  | +19.6% (-6.1 to +47.0)  |
| 30%   | Top 5   | 1,188 | +18.4%   | 24%    | +14.5% (-1.5 to +31.0) | +9.5% (-7.9 to +29.4)   | +19.3% (+1.0 to +39.2)  |
| 50%   | Top 1   | 241   | +43.2%   | 17%    | +43.6% (-4.6 to +97.9) | +23.4% (-31.1 to +83.8) | +64.4% (+3.9 to +130.7) |
| 50%   | Top 3   | 734   | +36.4%   | 20%    | +28.5% (+4.4 to +54.6) | +28.2% (-0.0 to +60.6)  | +28.9% (-1.3 to +59.7)  |
| 50%   | Top 5   | 1,232 | +32.2%   | 23%    | +28.8% (+9.9 to +47.8) | +23.1% (+3.2 to +43.7)  | +34.7% (+11.8 to +58.1) |

## What this can't see

Whether the app showed the same price; the day's look is each game's own last 1.5 hours, not one moment for the whole slate; offers with minimum odds or fewer allowed bets; and other markets, which have no check. The same player is often chosen at both books, so the two books aren't independent.

_Prices: The Odds API. Plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
