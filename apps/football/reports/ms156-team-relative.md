# MS-156: player values relative to the team

_Pre-registered in `ratings/design_ms156.py` (14ac50b) before any MS-156 quantity was computed. Code a25aaef. MS-106 season values 2016–25 (the site's); OL charted rates from NFL Big Data Bowl data via Kaggle (non-commercial, ADR-129). Model estimates._

## Decision

- **U1, movers' year to year (rule F ≥ MS-106):** +0.234 against +0.160 (570 mover pairs, OL/DL/LB/DB pooled). Passes.
- **U2, OL against charted pass protection (rule F ≥ MS-106):** Spearman +0.174 against +0.239 (293 lineman-seasons, 2021 and 2023–25). Fails.
- **U3, team share at most 0.10 above chance after F:** passes (table below).
- **Outcome:** the site keeps MS-106; F is a published result.

## T1: does the shared part travel with movers?

Next season's value at the new team on the player's own part (his value minus his old team-season's mean of the group's regulars) and his old team's part (that mean minus the league's). Player bootstrap.

| group  | movers | own part               | old team part          |
| ------ | ------ | ---------------------- | ---------------------- |
| OL     | 166    | +0.24 (+0.00 to +0.45) | +0.22 (+0.04 to +0.38) |
| DL     | 94     | +0.13 (-0.17 to +0.42) | +0.06 (-0.29 to +0.41) |
| LB     | 116    | +0.17 (-0.10 to +0.40) | +0.27 (+0.05 to +0.46) |
| DB     | 194    | +0.19 (-0.08 to +0.44) | +0.02 (-0.16 to +0.22) |
| pooled | 570    | +0.17 (-0.02 to +0.35) | +0.06 (-0.08 to +0.19) |

## Team share and movers, by group

| group | MS-106 | F    | by chance | F excess | movers MS-106 | movers F |
| ----- | ------ | ---- | --------- | -------- | ------------- | -------- |
| QB    | 1.00   | 1.00 | 0.99      | +0.01    | +0.05         | +0.05    |
| RB    | 0.91   | 0.91 | 0.93      | -0.03    | +0.18         | +0.18    |
| WR    | 0.41   | 0.41 | 0.41      | -0.01    | +0.28         | +0.28    |
| TE    | 0.83   | 0.83 | 0.82      | +0.01    | +0.09         | +0.09    |
| OL    | 0.61   | 0.10 | 0.23      | -0.13    | +0.24         | +0.22    |
| DL    | 0.53   | 0.31 | 0.37      | -0.06    | +0.07         | +0.08    |
| LB    | 0.62   | 0.27 | 0.37      | -0.10    | +0.22         | +0.09    |
| DB    | 0.62   | 0.06 | 0.20      | -0.14    | +0.08         | +0.14    |

## Reported: the All-Pro + Pro Bowl panel (mean percentile by WAR)

F 0.815 against MS-106 0.814 (883 player-seasons). Pro Bowl voting leans toward good teams, so this isn't a rule.

| group | new   | old   |
| ----- | ----- | ----- |
| DB    | 0.865 | 0.852 |
| DL    | 0.837 | 0.821 |
| LB    | 0.801 | 0.781 |
| OL    | 0.718 | 0.752 |
| QB    | 0.859 | 0.859 |
| RB    | 0.77  | 0.77  |
| TE    | 0.896 | 0.896 |
| WR    | 0.904 | 0.904 |

## Named players, 2025

| player             | group | team | 2025 WAR MS-106 | WAR F | rank MS-106 | rank F | team component per 100 plays |
| ------------------ | ----- | ---- | --------------- | ----- | ----------- | ------ | ---------------------------- |
| Trent Williams     | OL    | SF   | +0.02           | +0.02 | 41          | 56     | +0.022                       |
| Penei Sewell       | OL    | DET  | +0.03           | +0.02 | 30          | 46     | +0.038                       |
| Quenton Nelson     | OL    | IND  | +0.05           | +0.03 | 13          | 7      | +0.047                       |
| Derek Stingley Jr. | DB    | HOU  | +0.56           | +0.21 | 2           | 18     | +1.294                       |
| Sauce Gardner      | DB    | NYJ  | +0.04           | +0.18 | 108         | 28     | -0.869                       |

## 2025 line units (points over the season)

| rank | team | line unit | shrink λ |
| ---- | ---- | --------- | -------- |
| 1    | BUF  | +6.7      | 0.83     |
| 2    | LA   | +5.7      | 0.85     |
| 3    | BAL  | +5.2      | 0.83     |
| 4    | CHI  | +2.4      | 0.85     |
| 5    | IND  | +2.4      | 0.83     |
| 8    | DEN  | +1.5      | 0.85     |
| 13   | PHI  | +0.5      | 0.83     |
