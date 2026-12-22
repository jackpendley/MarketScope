# ratings-v3: v1.2's design on nflfastR 7.0 play-by-play

_Generated 2026-12-22 12:17 UTC · code `d176cd5` (run as its pre-rebase twin 50eb022, identical code) · params sha256 `4ba7380d2550`. Design pre-registered in `ratings/design_v3.py`, merged before this fit (ADR-122). Model estimates, not betting advice._

## Result

**Not non-inferior everywhere: ratings-v3 runs live as a candidate with gate 2.** Rule: in both periods and against both references, Δ margin MAE ≤ +0.10 and Δ log loss ≤ +0.005; the harness reproduces the fitted layer: yes.

| Period             | Against      | Games | Δ margin MAE              | Δ log loss                   | Within the bounds |
| ------------------ | ------------ | ----- | ------------------------- | ---------------------------- | ----------------- |
| validation 2023–25 | ratings-v1.2 | 855   | +0.029 (-0.009 to +0.066) | -0.0006 (-0.0028 to +0.0016) | yes               |
| validation 2023–25 | ratings-v1.1 | 855   | -0.035 (-0.134 to +0.062) | -0.0043 (-0.0103 to +0.0015) | yes               |
| retrospective 2026 | ratings-v1.2 | 222   | +0.042 (-0.029 to +0.111) | +0.0002 (-0.0039 to +0.0044) | yes               |
| retrospective 2026 | ratings-v1.1 | 222   | +0.101 (-0.057 to +0.260) | +0.0039 (-0.0056 to +0.0135) | no                |

Each version is scored in its own data world on the same games and actual results: ratings-v3 on nflfastR 7.0 throughout; v1.1 and v1.2 on the pinned pre-7.0 files for 2012–25 and the current files for 2026, as production runs them. The 2026 rows are rebuilt from final files after the games (retrospective).

## Every season (walk-forward; 2016–22 are in-sample for both)

| Season | v3 margin MAE | v1.2   | v1.1   | v3 log loss | v1.2   | v1.1   |
| ------ | ------------- | ------ | ------ | ----------- | ------ | ------ |
| 2016   | 9.252         | 9.335  | 9.385  | 0.6323      | 0.6348 | 0.6357 |
| 2017   | 10.318        | 10.338 | 10.258 | 0.6076      | 0.6084 | 0.6077 |
| 2018   | 9.982         | 9.941  | 10.032 | 0.6116      | 0.6097 | 0.6149 |
| 2019   | 10.409        | 10.413 | 10.313 | 0.6381      | 0.6380 | 0.6330 |
| 2020   | 9.871         | 9.849  | 9.896  | 0.6041      | 0.6021 | 0.6110 |
| 2021   | 10.695        | 10.686 | 10.873 | 0.6285      | 0.6287 | 0.6382 |
| 2022   | 8.888         | 8.892  | 9.012  | 0.6170      | 0.6181 | 0.6297 |
| 2023   | 10.407        | 10.395 | 10.504 | 0.6464      | 0.6477 | 0.6557 |
| 2024   | 9.898         | 9.869  | 9.952  | 0.6052      | 0.6065 | 0.6106 |
| 2025   | 10.096        | 10.052 | 10.050 | 0.6354      | 0.6345 | 0.6335 |
| 2026   | 9.686         | 9.644  | 9.585  | 0.6150      | 0.6148 | 0.6111 |

## The fitted game layer

| Feature          | ratings-v1.2 (pre-7.0) | ratings-v3 (7.0) | HC1 t |
| ---------------- | ---------------------- | ---------------- | ----- |
| pass             | +0.055                 | +0.200           | +1.1  |
| rush             | +0.155                 | +0.362           | +1.0  |
| succ             | +54.600                | +44.033          | +2.5  |
| ppd              | +0.568                 | +0.485           | +2.7  |
| st               | +0.797                 | +1.073           | +2.7  |
| qb               | +0.389                 | +0.869           | +2.4  |
| avail_mem_ol     | -0.518                 | -0.501           | -1.6  |
| avail_mem_skill  | -2.602                 | -2.524           | -1.3  |
| avail_mem_front7 | -1.051                 | -1.068           | -2.8  |
| avail_mem_db     | -0.712                 | -0.708           | -2.1  |
| qb_hc_new_diff   | -1.585                 | -1.606           | -3.0  |
| home             | +0.273                 | +0.544           | +1.2  |
