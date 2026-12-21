# ratings-v1.2: fit and gate 1

_Generated 2026-12-21 00:38 UTC · code `f828012` · params sha256 `dd7707d7e94b`. Design pre-registered in `ratings/design_v1_2.py` (02a6963) and `ratings/design_v1_2_timing.py` (1b7a780), merged before this fit. Model estimates, not betting advice._

## Result

**Gate 1 passed.** 2023–24, walk-forward, paired against ratings-v1.1: Δ margin MAE -0.096 (-0.212 to +0.018), Δ log loss -0.0060 (-0.0131 to +0.0010) (rule: both ≤ 0; the full harness reproduces the fitted layer: yes).

ratings-v1.2 runs live beside v1.1 from the next run; the site keeps showing v1.1 until gate 2 (40 forward games estimated by both before kickoff; Δ margin MAE ≤ +0.10 and Δ log loss ≤ +0.005).

Gate 1 is optimistic by construction: the pieces were chosen on 2023–24 (MS-063/064/065). It can stop v1.2, not prove it; the live forward test is the honest test.

## The fitted game layer (2016–22)

| Feature          | ratings-v1.1 | ratings-v1.2 | HC1 t |
| ---------------- | ------------ | ------------ | ----- |
| pass             | +0.088       | +0.055       | +0.3  |
| rush             | +0.128       | +0.155       | +0.5  |
| succ             | +56.817      | +54.600      | +2.9  |
| ppd              | +0.612       | +0.568       | +3.1  |
| st               | +0.844       | +0.797       | +2.5  |
| qb               | +0.540       | +0.389       | +2.4  |
| avail_mem_ol     | –            | -0.518       | -1.6  |
| avail_mem_skill  | –            | -2.602       | -1.4  |
| avail_mem_front7 | –            | -1.051       | -2.7  |
| avail_mem_db     | –            | -0.712       | -2.1  |
| qb_hc_new_diff   | –            | -1.585       | -2.9  |
| home             | +0.161       | +0.273       | +0.6  |

In-sample margin MAE 9.920 (v1.1 9.967). Margin scale 12.976; season-simulation game scale 12.552.

## 2023–24 (gate 1 and what each piece adds)

**Walk-forward, paired by game**

| Model                  | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.1 | Δ log loss                   |
| ---------------------- | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.1           | 570   | 10.228     | 0.6332   | –                            | –                            |
| ratings-v1.2           | 570   | 10.132     | 0.6271   | -0.096 (-0.212 to +0.018)    | -0.0060 (-0.0131 to +0.0010) |
| v1.2 without inactives | 570   | 10.144     | 0.6293   | -0.083 (-0.188 to +0.022)    | -0.0038 (-0.0099 to +0.0024) |
| v1.1 + inactives       | 570   | 10.232     | 0.6322   | +0.004 (-0.046 to +0.054)    | -0.0009 (-0.0043 to +0.0022) |

"v1.2 without inactives" is the form of v1.2's estimates made before the inactive lists are out (the daily runs); "v1.1 + inactives" is what the inactive list adds to v1.1 by itself. Reported, not part of the gate.

## 2025 (seen: ratings-v1's one-time test season, a labelled re-run)

**2025**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.1 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.1 | 285   | 10.050     | 0.6335   | –                            | –                            |
| ratings-v1.2 | 285   | 10.052     | 0.6345   | +0.002 (-0.155 to +0.158)    | +0.0010 (-0.0084 to +0.0103) |

## 2026 to date (retrospective, rebuilt from today's files)

**2026 to date**

| Model        | Games | Margin MAE | Log loss | Δ margin MAE vs ratings-v1.1 | Δ log loss                   |
| ------------ | ----- | ---------- | -------- | ---------------------------- | ---------------------------- |
| ratings-v1.1 | 211   | 9.527      | 0.6063   | –                            | –                            |
| ratings-v1.2 | 211   | 9.582      | 0.6104   | +0.055 (-0.090 to +0.202)    | +0.0041 (-0.0048 to +0.0128) |

News inputs (ESPN, Sleeper) start 2026-12-20 and change no replayed game; they act only on live estimates.
