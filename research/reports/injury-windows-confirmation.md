# Injury-report windows and the line: confirmation (MS-047)

_Generated 2026-12-18 19:37 UTC · commit `6fe75ac` · reproduce with `research/src/marketscope_research/run_injury_windows.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum I, committed before this code). The window runs from 4 hours before to 2 hours after the 4 pm ET game-status deadline (the day before Thursday games, two days before others). Events: starters newly listed Out (R2w's definition). Intervals resample games (5,000 draws, seed 2026). Value is closing-line value at Pinnacle's no-vig close. **Analysis, not betting advice.**

**Sample:** 115 games from week 7; 115 with Pinnacle on the board at both window edges; 63 with net news (N ≠ 0); 147 events in qualifying games.

## I1: does Pinnacle price the news inside the window?

Slope of Pinnacle's window move (margin points, toward the healthier side) on N: +0.06 (-0.03 to +0.16) points per net event. Gate: 30 events (met). **Primary result:** not distinguishable: no claim.

| N (away − home events) | Games | Mean window move (points) |
| ---------------------- | ----- | ------------------------- |
| -3                     | 1     | +0.00                     |
| -2                     | 9     | -0.39                     |
| -1                     | 16    | +0.06                     |
| 0                      | 52    | -0.08                     |
| 1                      | 29    | +0.00                     |
| 2                      | 6     | -0.08                     |
| 3                      | 1     | +0.00                     |
| 4                      | 1     | +0.50                     |

Exploratory: in games with N ≠ 0, the window holds -3% of the net move from 6 days out to the close, oriented by the news.

## I2: are retail books slower on injury news?

News-window cases: 33 stale retail numbers after a Pinnacle move in the direction of the news, inside the window. Gate: 50 (not met).

Mean price-aware value: +5.1% (-0.1 to +9.8). **Primary result:** inconclusive (gate not met).

Difference from all other stale numbers: +7.0% (+1.8 to +11.9). Secondary: inconclusive (gate not met).

| Cases             | Count | Median time the old number stayed up | Mean value per unit |
| ----------------- | ----- | ------------------------------------ | ------------------- |
| News-window cases | 33    | 280 min                              | +5.1%               |
| All other cases   | 2266  | 140 min                              | -1.9%               |

## When does Pinnacle price the news? (exploratory, added after the first run)

Games with N ≠ 0 (46): Pinnacle's cumulative move since 6 days before kickoff, toward the side the news favours (points), and its share of the move to the close. The filing deadline is a median 45 hours before kickoff.

| Before kickoff | Mean move since 6 days out | Share of the move to the close |
| -------------- | -------------------------- | ------------------------------ |
| 5 days         | +0.09                      | 23%                            |
| 4 days         | +0.16                      | 43%                            |
| 3 days         | +0.18                      | 49%                            |
| 2 days         | +0.20                      | 51%                            |
| 1 day          | +0.16                      | 41%                            |
| 6 hours        | +0.20                      | 51%                            |
| close          | +0.38                      | 100%                           |

## What this can't see

The minute each designation became public (only the deadline is known); practice-report news earlier in the week; Questionable and Doubtful designations.

## Addendum V sensitivities (confirmation)

Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset (games whose window opened, or cases decided, after Addendum I landed on `main`).

**I1 slope of the window move on net news (points per event)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.055 (-0.031 to +0.165) | 115  | 115      | 0.265       |
| Weeks resampled (shared weekly shocks)                        | +0.055 (-0.044 to +0.186) | 115  | 8        | 0.334       |
| Frozen first: decided after 2026-10-21 03:00 UTC (Addendum I) | +0.055 (-0.031 to +0.165) | 115  | 115      | 0.265       |

**I2 value of retail numbers lagging injury news (per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.051 (-0.001 to +0.098) | 33   | 11       | 0.053       |
| Weeks resampled (shared weekly shocks)                        | +0.051 (+0.017 to +0.083) | 33   | 6        | 0.002       |
| Frozen first: decided after 2026-10-21 03:00 UTC (Addendum I) | +0.051 (-0.001 to +0.098) | 33   | 11       | 0.053       |
