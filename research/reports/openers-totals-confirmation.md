# Openers and totals, price-aware: confirmation (MS-050)

_Generated 2026-12-18 19:38 UTC · commit `6fe75ac` · reproduce with `research/src/marketscope_research/run_openers_totals.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum J, committed before this code). Value is expected profit per unit at Pinnacle's no-vig close, converted between lines with empirical 2016–25 margin and total-points distributions. Intervals resample games (5,000 draws, seed 2026). **Analysis, not betting advice.**

**Sample:** 115 games; 115 with Pinnacle spreads, 115 with Pinnacle totals.

## J1: retail openers better than Pinnacle's line at the time

22 positions. Mean value: -1.8% (-4.5 to +1.2). **Primary result:** not distinguishable: no claim.

| Retail book | Positions | Value                |
| ----------- | --------- | -------------------- |
| Hard Rock   | 22        | -1.8% (-4.5 to +1.2) |

| Opened                          | Positions | Value                |
| ------------------------------- | --------- | -------------------- |
| More than 7 days before kickoff | 3         | -2.8% (-4.4 to -0.3) |
| 2–7 days                        | 19        | -1.6% (-4.7 to +1.9) |
| Within 2 days                   | 0         | –                    |

## J2: stale totals

2100 cases. Mean value: -1.2% (-2.0 to -0.3). **Primary result:** **the opposite**.

| Cases             | Count | Points CLV | Value                |
| ----------------- | ----- | ---------- | -------------------- |
| All stale totals  | 2100  | +0.67      | -1.2% (-2.0 to -0.3) |
| At −110 or better | 1247  | +0.62      | -0.5% (-1.5 to +0.7) |
| At −111 to −125   | 853   | +0.73      | -2.2% (-3.0 to -1.3) |

## J3: totals at fixed horizons (secondary)

845 retail totals better than Pinnacle's for the side, at −125 or better. Mean value: -3.0% (-3.7 to -2.3). Secondary: **the opposite**.

| Hours before kickoff | Positions | Value                |
| -------------------- | --------- | -------------------- |
| 48                   | 199       | -3.4% (-5.0 to -1.6) |
| 24                   | 195       | -3.1% (-4.4 to -1.8) |
| 6                    | 212       | -2.7% (-3.5 to -1.8) |
| 1                    | 239       | -2.9% (-3.5 to -2.3) |

| Side  | Positions | Value                |
| ----- | --------- | -------------------- |
| over  | 437       | -2.8% (-3.9 to -1.6) |
| under | 408       | -3.2% (-4.6 to -2.0) |

## What this can't see

Openers more than 14 days before kickoff appear as the line in effect 14 days out; exchange totals; who bet.

## Addendum V sensitivities (confirmation)

Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset (positions decided after Addendum J landed on `main`).

**J1 retail openers better than Pinnacle (value per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.018 (-0.045 to +0.012) | 22   | 22       | 0.240       |
| Weeks resampled (shared weekly shocks)                        | -0.018 (-0.049 to +0.025) | 22   | 8        | 0.347       |
| Frozen first: decided after 2026-10-21 03:09 UTC (Addendum J) | -0.023 (-0.054 to +0.012) | 19   | 19       | 0.162       |

**J2 stale totals (value per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.012 (-0.020 to -0.003) | 2100 | 114      | 0.007       |
| Weeks resampled (shared weekly shocks)                        | -0.012 (-0.020 to -0.003) | 2100 | 8        | 0.006       |
| Frozen first: decided after 2026-10-21 03:09 UTC (Addendum J) | -0.011 (-0.020 to -0.003) | 2040 | 113      | 0.015       |
