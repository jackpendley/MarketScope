# Alternate ladders: confirmation (MS-055b)

_Generated 2026-12-18 23:00 UTC · commit `8625561` · reproduce with `research/src/marketscope_research/run_alt_ladders.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum Q, committed before this code; corrections in Addendum R). Every retail alternate spread and total (−300 to +300) priced against the sharp-consensus fair probability at its exact line (engine v2, Shin devig); candidates are the ones worth more than 0 at decision time, scored at the sharp-consensus close. Game bootstrap (5,000, seed 2026). **Analysis, not betting advice.**

**Sample:** 115 games; 7686 candidate alternates as registered, 7651 after the coherence rule.

## As registered (Addendum Q)

Mean value at the close: +3.64% (+2.65 to +4.60). **Primary result:** **retail alternates above the sharp consensus carry positive value**.

| Alternates                        | Positions | Value expected at decision time | Value at the close      |
| --------------------------------- | --------- | ------------------------------- | ----------------------- |
| Spread alternates spanning 3 or 7 | 1801      | +2.22%                          | +2.00% (+0.78 to +3.21) |
| Other spread alternates           | 974       | +2.99%                          | +2.96% (+1.71 to +3.98) |
| Total alternates                  | 4911      | +5.26%                          | +4.38% (+3.05 to +5.69) |
| 0.5–1 point from the main line    | 163       | +1.48%                          | +1.23% (-0.15 to +3.22) |
| 1.5–3 points                      | 659       | +1.42%                          | +0.98% (+0.27 to +1.76) |
| More than 3 points                | 6864      | +4.60%                          | +3.95% (+2.90 to +4.95) |
| Caesars                           | 626       | +4.90%                          | +4.06% (+2.41 to +5.57) |
| DraftKings                        | 1419      | +4.32%                          | +3.66% (+2.48 to +4.76) |
| FanDuel                           | 2476      | +4.78%                          | +4.22% (+3.12 to +5.29) |
| Hard Rock                         | 3165      | +3.71%                          | +3.10% (+2.13 to +4.04) |

## Corrected (Addendum R): ghost markets removed, direct scoring

The engine moves a sharp price to another line by adding the main-line calibration shift unchanged at every line, which overstates the tails far from the main line. Direct value scores half-point alternates against the sharp books' own prices at that exact line instead (Pinnacle, Circa, Bookmaker.eu, Shin devig). The coherence rule removes ghost markets.

Engine-scored +3.60% (+2.60 to +4.56); direct-scored -6.21% (-7.48 to -4.85) on 1786 alternates with a direct price.

**Primary result (Addendum R):** no claim (both intervals must lie above 0). Secondary, alternates within 1 point (direct): -2.72% (-5.17 to +0.50).

| Alternates                        | Count | Engine-scored value     | With a direct price | Direct-scored value      |
| --------------------------------- | ----- | ----------------------- | ------------------- | ------------------------ |
| All                               | 7651  | +3.60% (+2.60 to +4.56) | 1786                | -6.21% (-7.48 to -4.85)  |
| Spread alternates spanning 3 or 7 | 1793  | +1.96% (+0.74 to +3.18) | 402                 | -4.06% (-5.72 to -2.57)  |
| Other spread alternates           | 956   | +2.77% (+1.49 to +3.82) | 246                 | -5.83% (-7.56 to -4.07)  |
| Total alternates                  | 4902  | +4.37% (+3.04 to +5.68) | 1138                | -7.05% (-8.57 to -5.33)  |
| 0.5–1 point from the main line    | 159   | +0.85% (-0.24 to +2.46) | 91                  | -2.72% (-5.17 to +0.50)  |
| 1.5–3 points                      | 639   | +0.63% (+0.00 to +1.28) | 255                 | -0.79% (-2.32 to +0.77)  |
| More than 3 points                | 6853  | +3.94% (+2.88 to +4.94) | 1440                | -7.39% (-8.61 to -5.96)  |
| Caesars                           | 602   | +3.62% (+1.90 to +5.10) | 144                 | -9.05% (-11.34 to -6.61) |
| DraftKings                        | 1415  | +3.65% (+2.47 to +4.76) | 399                 | -7.00% (-8.49 to -5.43)  |
| FanDuel                           | 2476  | +4.22% (+3.12 to +5.29) | 704                 | -5.94% (-7.35 to -4.32)  |
| Hard Rock                         | 3158  | +3.10% (+2.12 to +4.04) | 539                 | -5.22% (-6.46 to -3.93)  |

## Engine v3 (Addendum T secondary)

Candidates selected and scored with the MS-059 line conversion (logit scale for spreads and totals, fitted to the sharp books' own alternate prices), coherence rule applied. Secondary: the registered primary stays on engine v2.

3202 candidates. Engine-scored +1.46% (+0.64 to +2.25); direct-scored -3.53% (-5.20 to -1.70) on 789 with a direct price. Within 1 point of the main line (direct): -2.74% (-5.19 to +0.23).

| Alternates                        | Count | Engine-scored value     | With a direct price | Direct-scored value     |
| --------------------------------- | ----- | ----------------------- | ------------------- | ----------------------- |
| Spread alternates spanning 3 or 7 | 1379  | +1.61% (+0.48 to +2.67) | 309                 | -4.16% (-6.43 to -1.92) |
| Other spread alternates           | 2037  | +1.74% (+0.91 to +2.50) | 512                 | -4.37% (-6.10 to -2.66) |
| Total alternates                  | 1165  | +0.98% (-0.44 to +2.37) | 277                 | -1.97% (-4.31 to +0.63) |
| 0.5–1 point from the main line    | 174   | +0.67% (-0.39 to +2.12) | 102                 | -2.74% (-5.19 to +0.23) |
| 1.5–3 points                      | 534   | +0.71% (-0.03 to +1.49) | 201                 | -1.19% (-3.18 to +0.93) |
| More than 3 points                | 2494  | +1.68% (+0.78 to +2.54) | 486                 | -4.66% (-6.94 to -1.88) |
| Caesars                           | 186   | +2.81% (+1.23 to +4.23) | 52                  | -3.89% (-5.98 to -0.72) |
| DraftKings                        | 498   | +1.13% (+0.03 to +2.18) | 139                 | -4.18% (-6.93 to -1.20) |
| FanDuel                           | 1014  | +1.96% (+0.90 to +3.12) | 295                 | -4.38% (-6.93 to -1.74) |
| Hard Rock                         | 1504  | +1.07% (+0.30 to +1.85) | 303                 | -2.33% (-3.62 to -1.10) |

## What this can't see

Retail limits on alternates (usually lower than on main lines); whether a price would have been accepted; sharp alternate prices carry more margin than main lines, so the direct fair price is itself approximate.

## Addendum V sensitivities (confirmation)

Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset (positions decided after Addenda Q and R landed on `main`).

**Alternates, engine-scored (coherence rule)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.036 (+0.026 to +0.046) | 7651 | 115      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.036 (+0.028 to +0.042) | 7651 | 8        | 0.000       |
| Frozen first: decided after 2026-10-22 17:07 UTC (Addendum R) | +0.036 (+0.026 to +0.046) | 7630 | 115      | 0.000       |

**Alternates, direct-scored**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.062 (-0.075 to -0.048) | 1786 | 114      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | -0.062 (-0.073 to -0.050) | 1786 | 8        | 0.000       |
| Frozen first: decided after 2026-10-22 17:07 UTC (Addendum R) | -0.062 (-0.075 to -0.048) | 1780 | 114      | 0.000       |
