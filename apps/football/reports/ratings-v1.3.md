# ratings-v1.3: fit and gate 1

_Generated 2026-12-21 01:12 UTC · code `49813a8` · params sha256 `d5b6f1df9bab`. Design pre-registered in `ratings/design_v1_3.py` (5b4cba9), merged before this fit. Model estimates, not betting advice._

## Result

**Gate 1 failed.** 2023–24, walk-forward, paired against ratings-v1.2: Δ margin MAE +0.008 (-0.072 to +0.089), Δ log loss -0.0016 (-0.0064 to +0.0033) (rule: both ≤ 0; the harness reproduces the fitted layer: yes).

ratings-v1.3 is not run live; its files are removed and this report is the record.

Optimistic by construction (MS-066 chose OL-b on 2023–24). Fitted on 2018–22, two seasons fewer than v1.2, because the pass-protection input (PFR pressures) starts in 2018.

## The fitted game layer

| Feature          | ratings-v1.2 (2016–22) | ratings-v1.3 (2018–22) | HC1 t |
| ---------------- | ---------------------- | ---------------------- | ----- |
| pass             | +0.055                 | -0.060                 | -0.3  |
| rush             | +0.155                 | +0.541                 | +1.5  |
| succ             | +54.600                | +54.713                | +2.6  |
| ppd              | +0.568                 | +0.591                 | +2.6  |
| st               | +0.797                 | +0.392                 | +1.0  |
| qb               | +0.389                 | +0.280                 | +1.5  |
| avail_mem_ol     | -0.518                 | -0.785                 | -2.3  |
| avail_mem_skill  | -2.602                 | -4.358                 | -2.1  |
| avail_mem_front7 | -1.051                 | -0.644                 | -1.4  |
| avail_mem_db     | -0.712                 | -0.912                 | -2.4  |
| qb_hc_new_diff   | -1.585                 | -1.911                 | -3.2  |
| home             | +0.273                 | +0.152                 | +0.3  |

In-sample margin MAE 9.917. Margin scale 12.951; season-simulation game scale 12.482.

## 2023–24 (gate 1)

**Walk-forward, paired by game**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 570   | 10.132     | 0.6271   | –                            | –                            |
| ratings-v1.3 | 570   | 10.140     | 0.6255   | +0.008 (-0.072 to +0.089)    | -0.0016 (-0.0064 to +0.0033) |

## 2025 (seen, labelled)

**2025**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 285   | 10.052     | 0.6345   | –                            | –                            |
| ratings-v1.3 | 285   | 10.141     | 0.6394   | +0.089 (-0.020 to +0.202)    | +0.0049 (-0.0014 to +0.0112) |

## 2026 to date (retrospective)

**2026 to date**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 222   | 9.644      | 0.6148   | –                            | –                            |
| ratings-v1.3 | 222   | 9.703      | 0.6183   | +0.059 (-0.055 to +0.173)    | +0.0035 (-0.0025 to +0.0097) |
