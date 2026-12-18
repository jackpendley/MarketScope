# ratings-v1.1: who plays, corrected (MS-060)

_Generated 2026-12-18 19:14 UTC · code `6874d3d` · params sha256 `2a7020841d55`. Design pre-registered in `ratings/design_v1_1.py` (merged before any fit). Model estimates, not betting advice._

## Result

**Adopted.** Rule (all must hold):

- ✓ R6 names the actual starter at least as often as R5 on 2016–22 (93.5% vs 92.5%)
- ✓ 2023–24 Δ margin MAE ≤ +0.02 (-0.031)
- ✓ 2023–24 Δ log loss ≤ +0.001 (-0.0013)

## What changed in the fit (2016–22)

QB settings: half-life 730 days (v1 730), prior 250 dropbacks (v1 250), baseline half-life 112 days (v1 112). Margin scale 13.047 (v1 13.051); season-simulation game scale 12.565 (v1 12.640).

| Game-layer weight | ratings-v1 | ratings-v1.1 |
| ----------------- | ---------- | ------------ |
| pass              | +0.203     | +0.088       |
| rush              | +0.263     | +0.128       |
| succ              | +53.631    | +56.817      |
| ppd               | +0.506     | +0.612       |
| st                | +0.904     | +0.844       |
| qb                | +0.486     | +0.540       |
| avail_ol          | -0.729     | -0.685       |
| avail_skill       | -0.897     | -0.881       |
| avail_front7      | -0.588     | -0.664       |
| avail_db          | -0.581     | -0.469       |

In-sample margin MAE: v1.1 9.967; with the actual starter in hindsight 9.923.

## Attribution: the corrected inputs alone (2023–24)

Frozen ratings-v1 was fitted in October, before later data corrections (ADR-045's coaching fixes change the rating filters' continuity flags). Refitting ratings-v1's own inputs on today's data by the same procedure separates the two: the pass and rush weights move the same way there (pass +0.101, rush +0.133), so that shift is the data, not the starters. Against that refit, the only difference is who plays:

| Model                     | Margin MAE | Log loss |
| ------------------------- | ---------- | -------- |
| ratings-v1 refitted today | 10.263     | 0.6348   |
| ratings-v1.1              | 10.228     | 0.6332   |

v1.1 minus the refit: Δ margin MAE -0.035 (-0.083 to +0.008); Δ log loss -0.0017 (-0.0039 to +0.0005); QB weight +0.479 → v1.1's.

Games where the two expect a different QB (44): Δ margin MAE -0.477 (-1.007 to +0.045); Δ log loss -0.0217 (-0.0467 to +0.0042).

## Validation, 2023–24 (walk-forward, paired by game; the adoption rule)

| Model        | Margin MAE | Brier  | Log loss |
| ------------ | ---------- | ------ | -------- |
| ratings-v1   | 10.259     | 0.2216 | 0.6344   |
| ratings-v1.1 | 10.228     | 0.2210 | 0.6332   |

2023–24: 570 games. v1.1 minus v1 (negative = better): Δ margin MAE -0.031 (-0.081 to +0.017); Δ Brier -0.0006 (-0.0017 to +0.0005); Δ log loss -0.0013 (-0.0038 to +0.0012).

Games where the two versions expect a different QB (44): Δ margin MAE -0.503 (-1.045 to +0.033); Δ log loss -0.0211 (-0.0475 to +0.0060).

## 2025 (seen: ratings-v1's one-time test season, so a labelled re-run, never a test for v1.1)

| Model        | Margin MAE | Brier  | Log loss |
| ------------ | ---------- | ------ | -------- |
| ratings-v1   | 10.060     | 0.2218 | 0.6351   |
| ratings-v1.1 | 10.050     | 0.2213 | 0.6335   |

2025: 285 games. v1.1 minus v1 (negative = better): Δ margin MAE -0.010 (-0.105 to +0.081); Δ Brier -0.0006 (-0.0033 to +0.0021); Δ log loss -0.0017 (-0.0078 to +0.0042).

Games where the two versions expect a different QB (39): Δ margin MAE -0.315 (-0.951 to +0.315); Δ log loss -0.0254 (-0.0694 to +0.0146).

## 2026 to date (retrospective: rebuilt from today's nflverse files, not a forward test)

| Model        | Margin MAE | Brier  | Log loss |
| ------------ | ---------- | ------ | -------- |
| ratings-v1   | 9.762      | 0.2136 | 0.6177   |
| ratings-v1.1 | 9.746      | 0.2135 | 0.6175   |

2026 to date: 209 games. v1.1 minus v1 (negative = better): Δ margin MAE -0.016 (-0.103 to +0.077); Δ Brier -0.0002 (-0.0026 to +0.0024); Δ log loss -0.0001 (-0.0053 to +0.0054).

Games where the two versions expect a different QB (31): Δ margin MAE +0.039 (-0.447 to +0.539); Δ log loss +0.0057 (-0.0249 to +0.0372).

## Season simulation, 2016–24 (weeks 1+, v1.1 minus v1; 95% interval resampling seasons)

| Metric     | Difference | Low     | High    |
| ---------- | ---------- | ------- | ------- |
| Playoffs   | -0.0006    | -0.0011 | -0.0001 |
| Division   | -0.0004    | -0.0010 | +0.0004 |
| #1 seed    | +0.0001    | -0.0002 | +0.0005 |
| Conference | +0.0001    | -0.0002 | +0.0004 |
| Super Bowl | +0.0001    | +0.0000 | +0.0003 |
| Wins MAE   | -0.0032    | -0.0057 | -0.0008 |

Brier scores for v1.1 by bucket:

| Bucket     | Projections | Playoffs | Division | #1 seed | Conference | Super Bowl | Wins MAE |
| ---------- | ----------- | -------- | -------- | ------- | ---------- | ---------- | -------- |
| Preseason  | 9           | 0.2166   | 0.1603   | 0.0564  | 0.0539     | 0.0286     | 2.31     |
| Weeks 1-4  | 36          | 0.1793   | 0.1313   | 0.0510  | 0.0505     | 0.0285     | 2.01     |
| Weeks 5-8  | 36          | 0.1339   | 0.0924   | 0.0419  | 0.0451     | 0.0279     | 1.56     |
| Weeks 9-12 | 36          | 0.1083   | 0.0850   | 0.0267  | 0.0456     | 0.0284     | 1.14     |
| Weeks 13+  | 40          | 0.0678   | 0.0505   | 0.0137  | 0.0449     | 0.0289     | 0.65     |

Starter accuracy by era and the miss analysis: `reports/starter-audit.md`.
