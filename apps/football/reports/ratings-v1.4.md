# ratings-v1.4: fit and gate 1

_Generated 2026-12-21 22:46 UTC · code `267aff0` · params sha256 `b0e281487575`. Design pre-registered in `ratings/design_v1_4.py` (f24e417), merged before this fit; player values `ratings/player_values_v1_4.json` (CC-BY-SA 4.0, FTN Data via nflverse). Model estimates, not betting advice._

## Result

**Gate 1 failed.** 2023–24, walk-forward, paired against ratings-v1.2: Δ margin MAE +0.113 (+0.016 to +0.214), Δ log loss +0.0050 (-0.0007 to +0.0106) (rule: both ≤ 0; the harness reproduces the fitted layer: yes).

ratings-v1.4 is not run live; its files are removed and this report is the record.

Optimistic by construction (MS-067b's rolling origin 2019–26, which chose this term, includes 2023–24). Fitted on 2017–22, one season fewer than v1.2, because player values need a previous season's lineup window.

## The fitted game layer

| Feature          | ratings-v1.2 (2016–22) | ratings-v1.4 (2017–22) | HC1 t |
| ---------------- | ---------------------- | ---------------------- | ----- |
| avail_mem_ol     | -0.518                 | –                      | –     |
| avail_mem_skill  | -2.602                 | –                      | –     |
| avail_mem_front7 | -1.051                 | –                      | –     |
| avail_mem_db     | -0.712                 | –                      | –     |
| pass             | +0.055                 | -0.038                 | -0.2  |
| rush             | +0.155                 | +0.239                 | +0.7  |
| succ             | +54.600                | +59.821                | +3.0  |
| ppd              | +0.568                 | +0.647                 | +3.2  |
| st               | +0.797                 | +0.508                 | +1.4  |
| qb               | +0.389                 | +0.471                 | +2.8  |
| avail_value      | +nan                   | -0.588                 | -1.6  |
| qb_hc_new_diff   | -1.585                 | -1.510                 | -2.6  |
| home             | +0.273                 | +0.070                 | +0.1  |

In-sample margin MAE 10.039. Margin scale 13.169; season-simulation game scale 12.659.

## 2023–24 (gate 1)

**Walk-forward, paired by game**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 570   | 10.132     | 0.6271   | –                            | –                            |
| ratings-v1.4 | 570   | 10.245     | 0.6321   | +0.113 (+0.016 to +0.214)    | +0.0050 (-0.0007 to +0.0106) |

## 2025 (seen, labeled)

**2025**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 285   | 10.052     | 0.6345   | –                            | –                            |
| ratings-v1.4 | 285   | 10.060     | 0.6362   | +0.008 (-0.118 to +0.135)    | +0.0017 (-0.0055 to +0.0091) |

## 2026 to date (retrospective)

**2026 to date**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.2 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.2 | 222   | 9.644      | 0.6148   | –                            | –                            |
| ratings-v1.4 | 222   | 9.749      | 0.6173   | +0.104 (-0.042 to +0.248)    | +0.0025 (-0.0056 to +0.0103) |
