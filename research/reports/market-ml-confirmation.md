# Market ML on minute-level state: confirmation (MS-046)

_Generated 2026-12-18 19:37 UTC · commit `6fe75ac` · reproduce with `research/src/marketscope_research/run_market_ml.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum G, committed before this code). Units at 48, 24, 6 and 1 hours before kickoff; features use only line changes up to that time. Intervals resample games (5,000 draws, seed 2026). Value is closing-line value against Pinnacle's no-vig close, not results. **Analysis, not betting advice.**

**Sample:** models chosen and fitted on weeks 1–6, scored once on weeks 7–14. G1 units: 458; G2 units: 3616. Models chosen by discovery walk-forward loss: G1 `gbm` (log loss ridge 1.578, gbm 1.447); G2 `gbm` (MSE ridge 0.0018, gbm 0.0018).

## G1: can the model predict Pinnacle's direction to the close?

Log loss, model minus class-frequency baseline (negative = better): +0.407 (+0.239 to +0.576). **Primary result:** **the opposite**.

| Hours before kickoff | Units | Model log loss | Baseline log loss | Difference |
| -------------------- | ----- | -------------- | ----------------- | ---------- |
| 48                   | 115   | 1.577          | 1.096             | +0.480     |
| 24                   | 114   | 1.525          | 1.098             | +0.427     |
| 6                    | 114   | 1.403          | 1.020             | +0.383     |
| 1                    | 115   | 1.189          | 0.854             | +0.335     |

Class shares (toward home / no change / toward away): 30% / 50% / 20%.

Exploratory, standardised ridge coefficients on all discovery units (positive = more likely toward home): imbalance -1.35, pin_line +1.35, retail_min -0.99, key +0.86, retail_mean +0.84, steam_24h -0.66, bookmaker_eu_present -0.45, retail_max -0.43.

## G2: which retail numbers carry value against Pinnacle's close?

Positions: units the model scores above 0. 69 of 3616. Mean realised value per unit staked: +0.017 (-0.017 to +0.057). **Primary result:** not distinguishable: no claim.

Comparison (no model): book's line better than Pinnacle's for the side at −125 or better: 669 units, mean value -0.018 (-0.027 to -0.009). All units: -0.045 (-0.046 to -0.045) (the bookmakers' margin).

| Hours before kickoff | Units | Model positions | Model positions' value    | Rule's value              |
| -------------------- | ----- | --------------- | ------------------------- | ------------------------- |
| 48                   | 904   | 20              | +0.020 (-0.032 to +0.080) | -0.015 (-0.031 to +0.003) |
| 24                   | 894   | 11              | +0.016 (-0.031 to +0.076) | -0.017 (-0.030 to -0.001) |
| 6                    | 904   | 18              | +0.012 (-0.026 to +0.058) | -0.020 (-0.029 to -0.011) |
| 1                    | 914   | 20              | +0.019 (-0.011 to +0.066) | -0.020 (-0.026 to -0.013) |

| Retail book | Model positions | Value                     |
| ----------- | --------------- | ------------------------- |
| DraftKings  | 11              | -0.012 (-0.057 to +0.049) |
| FanDuel     | 10              | -0.009 (-0.044 to +0.051) |
| Hard Rock   | 19              | -0.021 (-0.035 to -0.005) |
| Caesars     | 29              | +0.062 (-0.002 to +0.121) |

Exploratory, standardised ridge coefficients (G2, value per unit): side_diff +0.024, price +0.008, side_home +0.005, retail_min +0.002, retail_mean -0.001, at_pin_previous -0.001, retail_max -0.001, changes_6h -0.001.

## Stale numbers re-scored with price (exploratory, added after the first run)

MS-043's S2 measured stale retail numbers in points, ignoring the price. Re-scored with the same price-aware value as G2 (expected profit per unit at Pinnacle's no-vig close):

| S2 cases                      | Count | Points CLV | Price-aware value per unit |
| ----------------------------- | ----- | ---------- | -------------------------- |
| All stale numbers             | 2299  | +0.47      | -0.018 (-0.024 to -0.012)  |
| At −110 or better             | 1130  | +0.51      | -0.008 (-0.017 to +0.002)  |
| At −111 to −125               | 1169  | +0.44      | -0.028 (-0.034 to -0.022)  |
| Crossing or landing on 3 or 7 | 371   | +0.16      | -0.029 (-0.045 to -0.013)  |

Retail books keep the old number but charge for it: in points it looks like a head start, at the price it is not. Registered as Addendum H for the confirmation weeks before any of them were played.

## What this can't see

Who bet; point-in-time injury news before 2026-10-18; exchange order books; moves more than 14 days out. Value is closing-line value (expected profit at Pinnacle's no-vig close), not results. The margin model is an empirical table by spread bucket, oriented to the favourite, calibrated to Pinnacle's close.

## Addendum V sensitivities (confirmation)

The registered game-bootstrap results above decide. Beside them: resampling weeks (shared weekly shocks) and the frozen-first subset (units decided after the rule's addendum landed on `main`).

**G1 log loss, model minus baseline**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.407 (+0.239 to +0.576) | 458  | 115      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.407 (+0.266 to +0.569) | 458  | 8        | 0.000       |
| Frozen first: decided after 2026-10-21 02:36 UTC (Addendum G) | +0.409 (+0.242 to +0.577) | 457  | 115      | 0.000       |

**G2 value of model-selected positions (per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.017 (-0.017 to +0.057) | 69   | 25       | 0.385       |
| Weeks resampled (shared weekly shocks)                        | +0.017 (-0.019 to +0.047) | 69   | 7        | 0.479       |
| Frozen first: decided after 2026-10-21 02:36 UTC (Addendum G) | +0.017 (-0.017 to +0.057) | 69   | 25       | 0.385       |

**S2c price-aware value of stale numbers at −110 or better (per unit)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | -0.008 (-0.017 to +0.002) | 1130 | 102      | 0.108       |
| Weeks resampled (shared weekly shocks)                        | -0.008 (-0.020 to +0.004) | 1130 | 8        | 0.222       |
| Frozen first: decided after 2026-10-21 02:36 UTC (Addendum H) | -0.008 (-0.018 to +0.002) | 1087 | 99       | 0.098       |
