# ratings-v4: fit and gate 1

_Generated 2026-12-23 02:42 UTC · code `f44158f` · params sha256 `167cfb272202`. Design pre-registered in `ratings/design_v4.py`, merged before this fit. Player values: MS-106 (MS-114's value history; derived from FTN Data via nflverse, CC-BY-SA 4.0). Model estimates, not betting advice._

## Result

**Gate 1 failed.** Paired against ratings-v3, walk-forward (rule: Δ margin MAE ≤ 0 and Δ log loss ≤ 0 in both periods; the harness reproduces the fitted layer: yes).

- 2023–24 (optimistic: MS-114 saw these seasons): Δ margin MAE -0.003 (-0.019 to +0.013), Δ log loss -0.0003 (-0.0012 to +0.0006): passes.
- 2026 to date (never seen by MS-114): Δ margin MAE +0.030 (-0.004 to +0.066), Δ log loss +0.0009 (-0.0011 to +0.0029): fails.

ratings-v4 is not run live; its files are removed and this report is the record.

## The fitted game layer

The value term's weight is -0.263 (HC1 SE 0.416) points of margin per point of (p − a) × value; MS-114's C5b slope was −0.38. The term is 0 before 2019.

| Feature          | ratings-v3 (2016–22) | ratings-v4 (2016–22) | HC1 t |
| ---------------- | -------------------- | -------------------- | ----- |
| pass             | +0.200               | +0.200               | +1.1  |
| rush             | +0.362               | +0.364               | +1.0  |
| succ             | +44.033              | +44.830              | +2.6  |
| ppd              | +0.485               | +0.485               | +2.7  |
| st               | +1.073               | +1.071               | +2.7  |
| qb               | +0.869               | +0.859               | +2.4  |
| avail_mem_ol     | -0.501               | -0.498               | -1.6  |
| avail_mem_skill  | -2.524               | -1.980               | -1.0  |
| avail_mem_front7 | -1.068               | -1.046               | -2.7  |
| avail_mem_db     | -0.708               | -0.678               | -1.9  |
| avail_value_v4   | –                    | -0.263               | -0.6  |
| qb_hc_new_diff   | -1.606               | -1.602               | -3.0  |
| home             | +0.544               | +0.535               | +1.2  |

In-sample margin MAE 9.906. Margin scale 12.973; season-simulation game scale 12.623.

## 2023–24 (gate 1)

**Walk-forward, paired by game**

| Model      | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ---------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3 | 570   | 10.153     | 0.6258   | –                          | –                            |
| ratings-v4 | 570   | 10.149     | 0.6255   | -0.003 (-0.019 to +0.013)  | -0.0003 (-0.0012 to +0.0006) |

## 2026 to date (gate 1, retrospective)

**2026 to date**

| Model      | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ---------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3 | 224   | 9.663      | 0.6184   | –                          | –                            |
| ratings-v4 | 224   | 9.694      | 0.6193   | +0.030 (-0.004 to +0.066)  | +0.0009 (-0.0011 to +0.0029) |

## 2025 (seen, labeled)

**2025**

| Model      | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ---------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3 | 285   | 10.096     | 0.6354   | –                          | –                            |
| ratings-v4 | 285   | 10.097     | 0.6354   | +0.001 (-0.026 to +0.026)  | +0.0001 (-0.0014 to +0.0015) |

## Big absences (|AVAIL_V4| ≥ 2 points), 2023–24 and 2026 (reported)

**45 games**

| Model      | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v3 | Δ log loss                   |
| ---------- | ----- | ---------- | -------- | -------------------------- | ---------------------------- |
| ratings-v3 | 45    | 9.418      | 0.5849   | –                          | –                            |
| ratings-v4 | 45    | 9.471      | 0.5819   | +0.053 (-0.137 to +0.248)  | -0.0030 (-0.0140 to +0.0073) |

## Every season

| Season           | Games | Δ margin MAE vs v3        | Δ log loss                   |
| ---------------- | ----- | ------------------------- | ---------------------------- |
| 2016 (in-sample) | 267   | -0.006 (-0.016 to +0.005) | -0.0002 (-0.0008 to +0.0003) |
| 2017 (in-sample) | 267   | -0.001 (-0.011 to +0.008) | -0.0002 (-0.0007 to +0.0004) |
| 2018 (in-sample) | 267   | -0.001 (-0.011 to +0.008) | +0.0001 (-0.0004 to +0.0006) |
| 2019 (in-sample) | 267   | -0.014 (-0.044 to +0.018) | -0.0005 (-0.0023 to +0.0015) |
| 2020 (in-sample) | 269   | -0.006 (-0.037 to +0.024) | -0.0002 (-0.0019 to +0.0015) |
| 2021 (in-sample) | 285   | -0.025 (-0.050 to +0.001) | -0.0013 (-0.0031 to +0.0002) |
| 2022 (in-sample) | 284   | -0.004 (-0.027 to +0.018) | -0.0005 (-0.0018 to +0.0008) |
| 2023             | 285   | +0.019 (+0.001 to +0.038) | +0.0014 (+0.0004 to +0.0024) |
| 2024             | 285   | -0.026 (-0.052 to -0.000) | -0.0019 (-0.0034 to -0.0004) |
| 2025 (seen)      | 285   | +0.001 (-0.026 to +0.026) | +0.0001 (-0.0014 to +0.0015) |
| 2026             | 224   | +0.030 (-0.004 to +0.066) | +0.0009 (-0.0011 to +0.0029) |
