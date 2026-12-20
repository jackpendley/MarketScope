# MS-065: usage shares for skill players

_Generated 2026-12-20 22:04 UTC · code `d54c983`. Design pre-registered in `ratings/design_ms065.py` (merged before any feature was computed). Model estimates, not betting advice._

## Result

- **Q, receivers by target share instead of snap share: passes.** 2023–24 vs ratings-v1.1: Δ margin MAE -0.006 (-0.025 to +0.012), Δ log loss -0.0004 (-0.0014 to +0.0006).
- **R, running backs by touch share (added): does not pass.** 2016–22 coefficient -3.89 (t -1.4, needs ≤ −2); 2023–24 Δ margin MAE -0.006 (-0.041 to +0.028), Δ log loss -0.0006 (-0.0026 to +0.0014).

## In-sample (2016–22)

| Feature                            | Weight (pts per starter-equivalent) | HC1 t | Holm p |
| ---------------------------------- | ----------------------------------- | ----- | ------ |
| WR/TE by snap share (ratings-v1.1) | -0.88                               | -1.5  | –      |
| WR/TE by target share (Q)          | -4.38                               | -1.8  | 0.142  |
| RB by touch share (R, added)       | -3.89                               | -1.4  | 0.157  |

A target share of 1 would be a receiver who gets every target, so the weights are not on the same scale as snap shares (a full-time receiver plays about 90% of snaps but sees about 20–25% of targets).

## Out of sample and labelled seasons

| Seasons                      | Q: Δ margin MAE           | Q: Δ log loss                | R: Δ margin MAE           | R: Δ log loss                |
| ---------------------------- | ------------------------- | ---------------------------- | ------------------------- | ---------------------------- |
| 2023–24 (the rule)           | -0.006 (-0.025 to +0.012) | -0.0004 (-0.0014 to +0.0006) | -0.006 (-0.041 to +0.028) | -0.0006 (-0.0026 to +0.0014) |
| 2025 (seen)                  | -0.002 (-0.029 to +0.026) | -0.0006 (-0.0023 to +0.0011) | +0.011 (-0.035 to +0.056) | +0.0019 (-0.0008 to +0.0046) |
| 2026 to date (retrospective) | -0.007 (-0.039 to +0.024) | -0.0010 (-0.0028 to +0.0007) | +0.019 (-0.036 to +0.078) | +0.0004 (-0.0025 to +0.0036) |

Q in the 2023–24 games where either team has a WR/TE with a recent target share ≥ 20% out (54 games): Δ margin MAE -0.049 (-0.191 to +0.093), Δ log loss -0.0006 (-0.0089 to +0.0082).

## Illustration: what each measure says a missing receiver is worth (2026, not a test)

Value when playing = weight × his share over his last three games played. v1.1 uses snaps; Q uses targets.

| Player            | Team | Pos | Snap share | Value by snaps (pts) | Target share | Value by targets (pts) |
| ----------------- | ---- | --- | ---------- | -------------------- | ------------ | ---------------------- |
| Puka Nacua        | LA   | WR  | 91%        | 0.80                 | 43%          | 1.88                   |
| Michael Wilson    | ARI  | WR  | 84%        | 0.74                 | 26%          | 1.15                   |
| A.J. Brown        | NE   | WR  | 71%        | 0.63                 | 25%          | 1.12                   |
| Chimere Dike      | TEN  | WR  | 89%        | 0.78                 | 19%          | 0.82                   |
| Dontayvion Wicks  | PHI  | WR  | 79%        | 0.70                 | 17%          | 0.74                   |
| Terry McLaurin    | WAS  | WR  | 48%        | 0.42                 | 17%          | 0.73                   |
| Wan'Dale Robinson | TEN  | WR  | 63%        | 0.55                 | 16%          | 0.71                   |
| Tyquan Thornton   | KC   | WR  | 56%        | 0.49                 | 16%          | 0.70                   |
| Will Mallory      | IND  | TE  | 34%        | 0.30                 | 15%          | 0.66                   |
| Davante Adams     | LA   | WR  | 81%        | 0.71                 | 14%          | 0.63                   |
| Kendrick Bourne   | ARI  | WR  | 48%        | 0.42                 | 14%          | 0.61                   |
| Terrance Ferguson | LA   | TE  | 45%        | 0.40                 | 13%          | 0.55                   |
