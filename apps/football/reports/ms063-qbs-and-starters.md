# MS-063: do quarterbacks and missing starters deserve more weight?

_Generated 2026-12-20 21:36 UTC · code `828d6d4`. Design pre-registered in `ratings/design_ms063.py` (merged as d1bfbde before any candidate was computed). Model estimates and analysis of closing lines, not betting advice._

## Result

**Kept: new QB-head coach pairing, new QB-play-caller pairing.** Rule (MS-032's, for new factors): the 2016–22 coefficient has the expected sign with |t| ≥ 2 (HC1), and on 2023–24, paired against ratings-v1.1, Δ margin MAE ≤ 0 and Δ log loss ≤ 0. Six candidates, so about half a false pass is expected by chance; Holm-adjusted p-values are shown as well.

B1 (the close when a team's starting QB is missing, 2016–24): **no claim**, 559 games, actual minus closing margin from that team's side -0.27 (-1.31 to +0.73) points.

## Part A: each candidate added to ratings-v1.1 (fit 2016–22, validate 2023–24)

| Candidate                  | Team-games affected (2016–22) | Coef (pts) | 95% CI         | t    | Holm p | Δ margin MAE 2023–24      | Δ log loss                   | Kept    |
| -------------------------- | ----------------------------- | ---------- | -------------- | ---- | ------ | ------------------------- | ---------------------------- | ------- |
| starting QB missing        | 21.7% of games                | -0.18      | -1.58 to +1.23 | -0.2 | 1.000  | -0.004 (-0.011 to +0.002) | -0.0001 (-0.0005 to +0.0003) | no      |
| inexperienced starter      | 13.9% of games                | -0.25      | -2.06 to +1.57 | -0.3 | 1.000  | +0.000 (-0.007 to +0.007) | +0.0000 (-0.0004 to +0.0004) | no      |
| starters out (count)       | 78.1% of games                | -0.20      | -0.48 to +0.08 | -1.4 | 0.613  | -0.040 (-0.072 to -0.008) | -0.0018 (-0.0037 to +0.0000) | no      |
| 6+ starters out            | 22.9% of games                | -0.40      | -1.77 to +0.96 | -0.6 | 1.000  | -0.003 (-0.017 to +0.012) | -0.0001 (-0.0009 to +0.0007) | no      |
| new QB-head coach pairing  | 43.0% of games                | -1.44      | -2.49 to -0.38 | -2.7 | 0.043  | -0.021 (-0.087 to +0.046) | -0.0010 (-0.0048 to +0.0029) | **yes** |
| new QB-play-caller pairing | 41.7% of games                | -1.46      | -2.53 to -0.40 | -2.7 | 0.043  | -0.028 (-0.099 to +0.042) | -0.0019 (-0.0059 to +0.0021) | **yes** |

Definitions: **starting QB missing** (qb_missing_diff, home minus away): an extra penalty beyond the rating gap: the backup's shrunk rating may understate the drop; **inexperienced starter** (qb_inexperienced_diff, home minus away): expected starter with fewer than 150 career dropbacks; **starters out (count)** (starters_out_diff, home minus away): regular non-QB starters out, including absences longer than the three-game window; **6+ starters out** (many_out_diff, home minus away): indicator of 6 or more starters out, counting a missing starting QB as one; **new QB-head coach pairing** (qb_hc_new_diff, home minus away): expected starter with fewer than 8 starts under this head coach; **new QB-play-caller pairing** (qb_caller_new_diff, home minus away): expected starter with fewer than 8 starts with this play-caller.

Within the 2023–24 games each candidate touches (reported, not part of the rule):

| Candidate                  | Games | Δ margin MAE              | Δ log loss                   |
| -------------------------- | ----- | ------------------------- | ---------------------------- |
| starting QB missing        | 145   | -0.015 (-0.039 to +0.008) | -0.0004 (-0.0018 to +0.0011) |
| inexperienced starter      | 74    | -0.006 (-0.054 to +0.043) | -0.0000 (-0.0028 to +0.0028) |
| starters out (count)       | 453   | -0.049 (-0.087 to -0.010) | -0.0030 (-0.0052 to -0.0008) |
| 6+ starters out            | 148   | -0.012 (-0.064 to +0.038) | -0.0009 (-0.0038 to +0.0021) |
| new QB-head coach pairing  | 236   | -0.075 (-0.216 to +0.064) | -0.0025 (-0.0107 to +0.0055) |
| new QB-play-caller pairing | 264   | -0.056 (-0.199 to +0.086) | -0.0039 (-0.0119 to +0.0042) |

2025 (seen: ratings-v1's one-time test season) and 2026 to date (retrospective), labelled, not tests:

| Candidate                  | 2025 Δ MAE                | 2025 Δ log loss              | 2026 Δ MAE                | 2026 Δ log loss              |
| -------------------------- | ------------------------- | ---------------------------- | ------------------------- | ---------------------------- |
| starting QB missing        | -0.004 (-0.014 to +0.006) | -0.0002 (-0.0008 to +0.0003) | +0.002 (-0.009 to +0.014) | +0.0004 (-0.0002 to +0.0010) |
| inexperienced starter      | -0.006 (-0.016 to +0.003) | -0.0003 (-0.0008 to +0.0002) | -0.010 (-0.019 to -0.000) | -0.0002 (-0.0007 to +0.0003) |
| starters out (count)       | -0.021 (-0.063 to +0.021) | -0.0002 (-0.0027 to +0.0023) | -0.039 (-0.091 to +0.012) | -0.0001 (-0.0029 to +0.0027) |
| 6+ starters out            | -0.015 (-0.035 to +0.005) | -0.0007 (-0.0018 to +0.0004) | -0.011 (-0.033 to +0.011) | +0.0004 (-0.0009 to +0.0016) |
| new QB-head coach pairing  | -0.007 (-0.104 to +0.085) | +0.0001 (-0.0052 to +0.0051) | +0.024 (-0.080 to +0.132) | +0.0038 (-0.0027 to +0.0102) |
| new QB-play-caller pairing | +0.019 (-0.076 to +0.108) | -0.0001 (-0.0055 to +0.0053) | -0.114 (-0.230 to +0.003) | -0.0033 (-0.0101 to +0.0036) |

## Part B: the closing line and the model in those games (2016–24)

Residual = actual margin minus the closing (or model) margin, from the side of the team with the problem; negative means that team did worse than the close expected (the close under-adjusted). 95% game bootstrap.

| Games                                       | n   | Actual − close         | Actual − ratings-v1.1  |
| ------------------------------------------- | --- | ---------------------- | ---------------------- |
| B1: starting QB missing (opponent's isn't)  | 559 | -0.27 (-1.31 to +0.73) | -0.64 (-1.72 to +0.39) |
| B2: 6+ starters out, more than the opponent | 693 | -0.64 (-1.59 to +0.32) | -0.76 (-1.72 to +0.23) |
| B1 in 2025 (seen)                           | 76  | -1.89 (-5.07 to +1.31) | -3.23 (-6.65 to +0.22) |

B1 gate: at least 150 games (met). The 2016–22 model residual is in-sample (v1.1 was fitted on those seasons); 2023–24 alone is out of sample.

### Records (the college statistic, NFL 2016–24)

| Team                                   | Games | Straight up        | Against the close   | Underdog |
| -------------------------------------- | ----- | ------------------ | ------------------- | -------- |
| Starting QB missing (opponent's isn't) | 559   | 224-334-1 (40%)    | 285-263-11 (52%)    | 70%      |
| Starting QB missing (all)              | 633   | 261-371-1 (41%)    | 320-298-15 (52%)    | 68%      |
| 6+ starters out (QB counts as one)     | 853   | 346-506-1 (41%)    | 419-414-20 (50%)    | 69%      |
| 6+ out, more than the opponent         | 693   | 252-440-1 (36%)    | 336-341-16 (50%)    | 77%      |
| Neither                                | 3702  | 1936-1750-16 (53%) | 1790-1812-100 (50%) | 44%      |

Straight-up records mostly measure that these teams are underdogs; the against-the-close column is what says whether the market adjusted enough.

## Part C: QB–play-caller pairing on sourced team-weeks

Play-callers are sourced for part of the team-weeks and default to the coordinator elsewhere (ADR-031). On games where both teams' callers are sourced (553 in 2016–22, 553 in 2023–24): coefficient +0.51 (t +0.5); 2023–24 Δ margin MAE +0.024 (-0.001 to +0.049), Δ log loss +0.0014 (+0.0000 to +0.0028).

## Exploratory (added after the design; claims nothing)

QB term × starting QB missing, added to v1.1 on 2016–22: -0.360 (t -1.1) on top of the QB weight +0.540. Positive would mean the rating gap between starter and backup counts for more than the model gives it.

Starting QB missing (2016–24) by the model's net QB term for that team (points):

| Net QB term | Games | Actual − close         | Actual − ratings-v1.1   |
| ----------- | ----- | ---------------------- | ----------------------- |
| < −4        | 17    | -3.79 (-9.97 to +2.06) | -3.52 (-10.43 to +3.24) |
| −4 to −2    | 122   | +2.32 (+0.25 to +4.39) | +1.46 (-0.76 to +3.67)  |
| −2 to 0     | 272   | -0.97 (-2.49 to +0.53) | -1.33 (-2.87 to +0.19)  |
| ≥ 0         | 148   | -0.71 (-2.80 to +1.39) | -0.79 (-2.97 to +1.36)  |
