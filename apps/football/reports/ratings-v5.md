# ratings-v5: fit and gate 1

_Generated 2026-12-29 01:09 UTC · code `b505b1d` · params sha256 `c8b49bddb7dc`. Design pre-registered in `ratings/design_v5.py` (MS-162), merged before this fit. Model estimates, not betting advice._

## Result

**Gate 1 failed.** Paired against ratings-v3, walk-forward (rule: Δ margin MAE ≤ 0 and Δ log loss ≤ 0 in both periods; the harness reproduces the fitted layer: yes).

- 2023–24 (optimistic: MS-157 saw these seasons): Δ margin MAE +0.008 (-0.011 to +0.028), Δ log loss +0.0006 (-0.0004 to +0.0017): fails.
- 2026 to date (MS-157 saw it through week 16): Δ margin MAE +0.037 (+0.005 to +0.074), Δ log loss +0.0026 (+0.0007 to +0.0047): fails.

ratings-v5 is not run live; its files are removed and this report is the record.

## The fitted game layer

Points of margin per unit of each feature (home minus away). The QB terms are in points per point of v3's QB term (league dropbacks × rating gap); qb_debut is points per first start, beyond the replacement-level rating. ratings-v3's single qb weight is +0.869.

| Feature          | ratings-v3 (2016–22) | ratings-v5 (2016–22) | HC1 t | ratings-v5m (research, close-taught) |
| ---------------- | -------------------- | -------------------- | ----- | ------------------------------------ |
| pass             | +0.200               | +0.201               | +1.1  | +0.214                               |
| rush             | +0.362               | +0.360               | +1.0  | +0.381                               |
| succ             | +44.033              | +44.125              | +2.5  | +44.202                              |
| ppd              | +0.485               | +0.487               | +2.7  | +0.491                               |
| st               | +1.073               | +1.063               | +2.6  | +1.125                               |
| qb_change        | –                    | +1.036               | +1.6  | +1.971                               |
| qb_same          | –                    | +0.865               | +2.0  | +1.000                               |
| qb_debut         | –                    | +1.466               | +0.9  | -0.809                               |
| avail_mem_ol     | -0.501               | -0.491               | -1.5  | -0.502                               |
| avail_mem_skill  | -2.524               | -2.552               | -1.3  | -2.450                               |
| avail_mem_front7 | -1.068               | -1.067               | -2.8  | -1.038                               |
| avail_mem_db     | -0.708               | -0.717               | -2.1  | -0.679                               |
| qb_hc_new_diff   | -1.606               | -1.638               | -3.1  | -1.326                               |
| home             | +0.544               | +0.539               | +1.2  | +0.533                               |

The close-taught weights' own HC1 standard errors (OLS of the close, 1906 games): qb_change +1.971 (SE 0.169); qb_same +1.000 (SE 0.116); qb_debut -0.809 (SE 0.408). ratings-v5m is research only (football rule 7): it is scored below and never run live.

In-sample margin MAE 9.913. Margin scale 12.972; season-simulation game scale 12.625.

## 2023–24 (gate 1)

**Walk-forward, paired by game**

| Model       | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ----------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3  | 570   | 10.153     | 0.6258   | –                          | –                            |
| ratings-v5  | 570   | 10.161     | 0.6264   | +0.008 (-0.011 to +0.028)  | +0.0006 (-0.0004 to +0.0017) |
| ratings-v5m | 570   | 10.140     | 0.6241   | -0.012 (-0.068 to +0.042)  | -0.0016 (-0.0047 to +0.0015) |

## 2026 to date (gate 1, retrospective)

**2026 to date**

| Model       | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ----------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3  | 224   | 9.663      | 0.6184   | –                          | –                            |
| ratings-v5  | 224   | 9.700      | 0.6209   | +0.037 (+0.005 to +0.074)  | +0.0026 (+0.0007 to +0.0047) |
| ratings-v5m | 224   | 9.719      | 0.6199   | +0.056 (-0.033 to +0.152)  | +0.0016 (-0.0038 to +0.0077) |

## 2025 (seen, labeled)

**2025**

| Model       | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ----------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3  | 285   | 10.096     | 0.6354   | –                          | –                            |
| ratings-v5  | 285   | 10.119     | 0.6356   | +0.022 (-0.008 to +0.054)  | +0.0002 (-0.0015 to +0.0018) |
| ratings-v5m | 285   | 10.104     | 0.6342   | +0.007 (-0.069 to +0.082)  | -0.0012 (-0.0060 to +0.0034) |

## Quarterback games (reported)

**Expected change, 2023–24 and 2026 (137 games)**

| Model       | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ----------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3  | 137   | 11.200     | 0.6205   | –                          | –                            |
| ratings-v5  | 137   | 11.306     | 0.6281   | +0.106 (+0.009 to +0.203)  | +0.0075 (+0.0024 to +0.0127) |
| ratings-v5m | 137   | 11.209     | 0.6163   | +0.009 (-0.263 to +0.268)  | -0.0042 (-0.0200 to +0.0114) |

**First start, 2023–24 and 2026 (26 games)**

| Model       | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ----------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3  | 26    | 12.043     | 0.5779   | –                          | –                            |
| ratings-v5  | 26    | 12.495     | 0.6133   | +0.452 (+0.002 to +0.892)  | +0.0354 (+0.0128 to +0.0571) |
| ratings-v5m | 26    | 11.934     | 0.5568   | -0.110 (-0.815 to +0.620)  | -0.0211 (-0.0583 to +0.0225) |

MS-157's Q1 on each version: in anticipated changes 2023–26 (2025 seen), the slope of the residual on the version's own QB contribution (0 = the term is the right size; game bootstrap).

| Version    | Slope                  | Games |
| ---------- | ---------------------- | ----- |
| ratings-v3 | +1.42 (-0.31 to +3.16) | 189   |
| ratings-v5 | +0.29 (-1.30 to +1.87) | 189   |

## Every season

| Season           | Games | Δ margin MAE vs v3        | Δ log loss                   |
| ---------------- | ----- | ------------------------- | ---------------------------- |
| 2016 (in-sample) | 267   | +0.003 (-0.025 to +0.031) | +0.0001 (-0.0015 to +0.0017) |
| 2017 (in-sample) | 267   | -0.004 (-0.020 to +0.011) | +0.0002 (-0.0005 to +0.0010) |
| 2018 (in-sample) | 267   | +0.008 (-0.013 to +0.029) | +0.0001 (-0.0012 to +0.0013) |
| 2019 (in-sample) | 267   | -0.024 (-0.057 to +0.006) | -0.0001 (-0.0016 to +0.0013) |
| 2020 (in-sample) | 269   | -0.003 (-0.027 to +0.022) | +0.0001 (-0.0013 to +0.0016) |
| 2021 (in-sample) | 285   | +0.018 (-0.015 to +0.055) | +0.0007 (-0.0013 to +0.0026) |
| 2022 (in-sample) | 284   | -0.010 (-0.034 to +0.014) | +0.0004 (-0.0008 to +0.0017) |
| 2023             | 285   | +0.016 (-0.014 to +0.049) | +0.0010 (-0.0007 to +0.0029) |
| 2024             | 285   | +0.001 (-0.022 to +0.025) | +0.0003 (-0.0009 to +0.0015) |
| 2025 (seen)      | 285   | +0.022 (-0.008 to +0.054) | +0.0002 (-0.0015 to +0.0018) |
| 2026             | 224   | +0.037 (+0.005 to +0.074) | +0.0026 (+0.0007 to +0.0047) |
