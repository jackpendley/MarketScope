# Exchanges, price-aware with fees: confirmation (MS-051)

_Generated 2026-12-18 19:38 UTC · commit `6fe75ac` · reproduce with `research/src/marketscope_research/run_exchanges.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum K, committed before any exchange import or study code). Value is expected profit per unit at Pinnacle's no-vig close after fees (Novig none; ProphetX 2% of net winnings; Kalshi 0.07·p·(1−p) per contract). Size floor: 100 at the top of book. Intervals resample games (5,000 draws, seed 2026). **Analysis, not betting advice.**

**Sample:** 115 games. Exchange rows: Kalshi 63,048, Novig 372,407, ProphetX 156,037.

## K1: stale exchange prices

2493 cases: an exchange still offering Pinnacle's old line 60 s after it moved, on the side Pinnacle moved toward, at −125 or better with size ≥ 100. Mean value after fees: -1.4% (-1.9 to -0.9). **Primary result:** **the opposite**.

| Exchange | Cases | Median time the old line stayed up | Value                |
| -------- | ----- | ---------------------------------- | -------------------- |
| Kalshi   | 856   | 253 min                            | -2.5% (-3.0 to -1.9) |
| Novig    | 850   | 130 min                            | +0.1% (-0.5 to +0.6) |
| ProphetX | 787   | 43 min                             | -1.8% (-2.4 to -1.2) |

| Market  | Cases | Points CLV | Value                |
| ------- | ----- | ---------- | -------------------- |
| spreads | 1395  | +0.34      | -1.6% (-2.2 to -1.0) |
| totals  | 1098  | +0.44      | -1.1% (-1.7 to -0.5) |

Exploratory: with a size floor of 1,000: 1740 cases, -1.4% (-1.8 to -1.0). With ProphetX at 1%: -1.2% (-1.7 to -0.8).

### K1n: Novig only (Addendum L; registered after discovery, tested on confirmation)

Novig cases: 850, mean value +0.1% (-0.5 to +0.6); with a size floor of 1,000: 637, +0.3% (-0.2 to +0.8). **Primary (confirmation):** not distinguishable: no claim

## K2: exchange prices better than Pinnacle's at fixed horizons (secondary)

1075 positions. Mean value after fees: -3.1% (-3.5 to -2.7). Secondary: **the opposite**.

| Exchange | Positions | Value                |
| -------- | --------- | -------------------- |
| Kalshi   | 464       | -4.6% (-5.1 to -4.2) |
| Novig    | 426       | -1.6% (-2.0 to -1.2) |
| ProphetX | 185       | -2.8% (-3.5 to -2.0) |

| Hours before kickoff | Positions | Value                |
| -------------------- | --------- | -------------------- |
| 48                   | 237       | -3.8% (-4.7 to -2.8) |
| 24                   | 240       | -3.4% (-4.2 to -2.5) |
| 6                    | 281       | -3.0% (-3.5 to -2.5) |
| 1                    | 317       | -2.5% (-2.8 to -2.1) |

## What this can't see

Depth beyond the top of book; whether an order would have filled before the price moved; exchange account limits; Kalshi fees rounded to cents.

## Addendum V sensitivities (confirmation)

Beside the registered results: resampling weeks (shared weekly shocks) and the frozen-first subset (cases decided after Addenda K and L landed on `main`).

**K1 stale exchange prices (value per unit, after fees)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.014 (-0.019 to -0.009) | 2493 | 115      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | -0.014 (-0.021 to -0.006) | 2493 | 8        | 0.000       |
| Frozen first: decided after 2026-10-21 04:16 UTC (Addendum K) | -0.014 (-0.018 to -0.009) | 2424 | 115      | 0.000       |

**K1n stale Novig prices (value per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.001 (-0.005 to +0.006) | 850  | 115      | 0.816       |
| Weeks resampled (shared weekly shocks)                        | +0.001 (-0.008 to +0.009) | 850  | 8        | 0.897       |
| Frozen first: decided after 2026-10-21 04:16 UTC (Addendum L) | +0.001 (-0.005 to +0.007) | 828  | 115      | 0.663       |
