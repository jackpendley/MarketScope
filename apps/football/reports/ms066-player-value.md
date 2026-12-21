# MS-066: player value for every position

_Generated 2026-12-21 01:04 UTC · code `2f22aca`. Design pre-registered in `ratings/design_ms066.py` (4181a49, merged before any candidate was computed). Model estimates, not betting advice._

## Result

**Kept: OL-b pass-protection plus-minus.** Per group, the candidate with the lowest 2018–22 in-sample margin MAE was chosen before any validation; it is kept only if on 2023–24, paired against ratings-v1.2 refitted on 2018–22, Δ margin MAE ≤ 0 and Δ log loss ≤ 0 (new features also need the expected sign with |t| ≥ 2).

| Group  | Chosen candidate                    | Coef   | t    | Holm p | Δ margin MAE 2023–24      | Δ log loss                   | Kept    |
| ------ | ----------------------------------- | ------ | ---- | ------ | ------------------------- | ---------------------------- | ------- |
| ol     | OL-b pass-protection plus-minus     | -0.79  | -2.3 | 0.178  | -0.028 (-0.062 to +0.006) | -0.0021 (-0.0040 to -0.0003) | **yes** |
| front7 | F7-c stops per snap                 | -0.69  | -1.7 | 0.556  | -0.002 (-0.021 to +0.016) | +0.0003 (-0.0008 to +0.0014) | no      |
| db     | DB-a market prior                   | -0.91  | -2.4 | 0.178  | +0.004 (-0.031 to +0.041) | +0.0007 (-0.0013 to +0.0029) | no      |
| skill  | WR-d target share x EPA per target  | -4.35  | -2.2 | 0.192  | +0.019 (+0.001 to +0.037) | +0.0005 (-0.0006 to +0.0016) | no      |
| rb     | RB-c touch share x market prior     | -2.77  | -1.2 | 0.556  | -0.001 (-0.031 to +0.030) | -0.0006 (-0.0024 to +0.0012) | no      |
| qb     | QB-a CPOE                           | -0.66  | -2.3 | 0.178  | +0.034 (-0.037 to +0.104) | +0.0018 (-0.0027 to +0.0063) | no      |
| qb2    | QB-b pressure-to-sack rate          | -7.35  | -0.6 | 0.556  | +0.006 (-0.020 to +0.033) | +0.0004 (-0.0013 to +0.0022) | no      |
| k      | K-a field-goal points over expected | +10.13 | +1.6 | 0.556  | -0.016 (-0.047 to +0.013) | -0.0006 (-0.0024 to +0.0010) | no      |
| team_p | T-a pass rush vs pass protection    | -13.73 | -1.4 | 0.556  | -0.005 (-0.037 to +0.027) | +0.0005 (-0.0013 to +0.0023) | no      |
| team_x | T-b explosive plays                 | +67.38 | +1.6 | 0.556  | -0.022 (-0.069 to +0.026) | -0.0017 (-0.0046 to +0.0010) | no      |

## Every candidate (in-sample 2018–22; base MAE 9.9133)

| Group  | Candidate                                       | In-sample MAE | Coef   | t    | 2023–24 Δ MAE             | 2025 Δ MAE (seen)         | 2026 Δ MAE (retro)        |
| ------ | ----------------------------------------------- | ------------- | ------ | ---- | ------------------------- | ------------------------- | ------------------------- |
| db     | DB-a market prior ←                             | 9.9106        | -0.91  | -2.4 | +0.004 (-0.031 to +0.041) | +0.004 (-0.045 to +0.053) | +0.021 (-0.039 to +0.082) |
| db     | DB-b coverage yards allowed per snap            | 9.9126        | -1.05  | -2.2 | +0.009 (-0.011 to +0.028) | +0.019 (-0.010 to +0.047) | +0.006 (-0.025 to +0.036) |
| db     | DB-c interceptions and passes defensed per snap | 9.9148        | -0.90  | -2.6 | +0.007 (-0.018 to +0.031) | -0.005 (-0.037 to +0.027) | +0.002 (-0.002 to +0.006) |
| front7 | F7-c stops per snap ←                           | 9.9063        | -0.69  | -1.7 | -0.002 (-0.021 to +0.016) | -0.001 (-0.024 to +0.023) | +0.000 (-0.025 to +0.026) |
| front7 | F7-b pressures per snap                         | 9.9164        | -0.53  | -1.3 | +0.006 (-0.004 to +0.017) | -0.010 (-0.023 to +0.003) | +0.002 (-0.011 to +0.015) |
| front7 | F7-a market prior                               | 9.9196        | -0.55  | -1.3 | -0.002 (-0.024 to +0.021) | -0.020 (-0.050 to +0.008) | +0.032 (-0.002 to +0.068) |
| k      | K-a field-goal points over expected ←           | 9.9052        | +10.13 | +1.6 | -0.016 (-0.047 to +0.013) | -0.030 (-0.091 to +0.032) | +0.044 (+0.010 to +0.082) |
| ol     | OL-b pass-protection plus-minus ←               | 9.9169        | -0.79  | -2.3 | -0.028 (-0.062 to +0.006) | -0.005 (-0.056 to +0.043) | -0.005 (-0.049 to +0.039) |
| ol     | OL-c run-block plus-minus                       | 9.9193        | -0.51  | -1.5 | -0.003 (-0.023 to +0.018) | -0.001 (-0.027 to +0.026) | +0.039 (+0.009 to +0.070) |
| ol     | OL-a market prior                               | 9.9242        | +0.03  | +0.1 | +0.034 (-0.011 to +0.079) | +0.011 (-0.055 to +0.077) | +0.051 (-0.018 to +0.120) |
| ol     | OL-d market prior x pass protection             | 9.9262        | -0.28  | -0.7 | +0.017 (-0.013 to +0.047) | +0.001 (-0.041 to +0.044) | +0.033 (-0.013 to +0.078) |
| qb     | QB-a CPOE ←                                     | 9.9004        | -0.66  | -2.3 | +0.034 (-0.037 to +0.104) | +0.077 (-0.041 to +0.200) | -0.069 (-0.185 to +0.047) |
| qb2    | QB-b pressure-to-sack rate ←                    | 9.9034        | -7.35  | -0.6 | +0.006 (-0.020 to +0.033) | -0.008 (-0.040 to +0.022) | -0.015 (-0.058 to +0.027) |
| rb     | RB-c touch share x market prior ←               | 9.8973        | -2.77  | -1.2 | -0.001 (-0.031 to +0.030) | +0.011 (-0.030 to +0.053) | -0.023 (-0.068 to +0.021) |
| rb     | RB-a expected-fantasy-points share              | 9.9018        | -3.50  | -1.0 | -0.011 (-0.038 to +0.018) | +0.002 (-0.032 to +0.037) | -0.008 (-0.051 to +0.035) |
| rb     | RB-b carry share x RYOE                         | 9.9076        | -1.11  | -0.9 | -0.011 (-0.036 to +0.014) | -0.002 (-0.032 to +0.029) | +0.006 (-0.032 to +0.046) |
| skill  | WR-d target share x EPA per target ←            | 9.9125        | -4.35  | -2.2 | +0.019 (+0.001 to +0.037) | -0.006 (-0.029 to +0.018) | +0.003 (-0.027 to +0.032) |
| skill  | WR-b WOPR                                       | 9.9128        | -1.98  | -2.2 | -0.000 (-0.009 to +0.008) | +0.003 (-0.011 to +0.017) | +0.005 (-0.008 to +0.019) |
| skill  | WR-a air-yards share                            | 9.9143        | -3.68  | -2.3 | +0.002 (-0.020 to +0.023) | +0.008 (-0.027 to +0.043) | +0.015 (-0.019 to +0.049) |
| skill  | WR-c expected-fantasy-points share              | 9.9163        | -5.50  | -2.0 | +0.002 (-0.006 to +0.011) | -0.002 (-0.015 to +0.010) | -0.004 (-0.014 to +0.006) |
| skill  | WR-e target share x market prior                | 9.9214        | -2.47  | -1.3 | +0.003 (-0.025 to +0.032) | -0.017 (-0.065 to +0.031) | +0.000 (-0.050 to +0.052) |
| team_p | T-a pass rush vs pass protection ←              | 9.9104        | -13.73 | -1.4 | -0.005 (-0.037 to +0.027) | +0.015 (-0.041 to +0.072) | +0.006 (-0.042 to +0.055) |
| team_x | T-b explosive plays ←                           | 9.9135        | +67.38 | +1.6 | -0.022 (-0.069 to +0.026) | -0.046 (-0.111 to +0.020) | -0.052 (-0.128 to +0.026) |

The 2023–24 values of candidates not chosen are reported after the choice was fixed; they are not part of any rule.

## Deviations recorded before computation

- K-a: nflfastR publishes no make probability; a logistic make-by-distance model fitted on earlier seasons is used.
- Standardization by the previous season: a source's first season (PFR 2018) has multipliers of 1.
- The ridge plus-minus standardizes within its own window.

## External checks of the OL and front-seven measures

In `reports/ms066-external-checks.md` (`research_only/ms066_external.py`; research-only data, never in the product): each free OL measure against a play-level pass-protection plus-minus from on-field lineups.
