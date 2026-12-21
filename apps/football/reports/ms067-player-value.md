# MS-067: player value for every position

_Generated 2026-12-21 05:22 UTC · code `94d7824`. Design pre-registered in `ratings/design_ms067.py` (ef9a2ac, merged before any value was computed); scored under the evaluation protocol (a9d5b45). Lineups: nflverse participation, 2016–22 NGS-sourced, 2023–25 FTN Data via nflverse (CC-BY-SA 4.0); player values derived from them are published under CC-BY-SA 4.0. Model estimates, not betting advice._

## Result

**Passes the rule** (rolling origin 2019–26, against ratings-v1.2 refitted the same way): Δ margin MAE -0.005 (game bootstrap -0.070 to +0.059; season blocks -0.096 to +0.075), Δ log loss -0.0011 (season blocks -0.0075 to +0.0038), 2182 games. Not significant.

Fitted weight of the value term (expected about −1: a point of missing value costs a point): 2019 +0.17, 2020 +0.12, 2021 -0.21, 2022 -0.69, 2023 -0.72, 2024 -0.57, 2025 -0.81, 2026 -0.89.

## C1: lineup plus-minus

Ridge lambda by grouped 5-fold cross-validation per window: 2016 3000, 2017 3000, 2018 3000, 2019 3000, 2020 3000, 2021 3000, 2022 3000, 2023 3000, 2024 3000, 2025 3000. Points per win (2016–25): 35.3.

## C2: box-score model (fitted 2018–22)

| Group | Held-out player-seasons 2023–25 | Correlation with plus-minus |
| ----- | ------------------------------- | --------------------------- |
| QB    | 141                             | +0.70                       |
| RB    | 220                             | +0.25                       |
| WR    | 437                             | +0.42                       |
| OL    | 688                             | +0.41                       |
| DL    | 618                             | +0.22                       |
| DB    | 732                             | +0.19                       |
| TE    | 260                             | +0.36                       |
| LB    | 489                             | +0.21                       |

Stability, the box-score value in consecutive seasons (players with ≥ 200 snaps in both):

| Group | Pairs | Year-to-year r |
| ----- | ----- | -------------- |
| DB    | 2253  | +0.42          |
| DL    | 1953  | +0.43          |
| LB    | 1502  | +0.66          |
| OL    | 2086  | +0.73          |
| QB    | 401   | +0.44          |
| RB    | 647   | +0.25          |
| TE    | 789   | +0.50          |
| WR    | 1281  | +0.40          |

## Leaders, 2025 (points per game above replacement; WAR over the season)

**QB:** Patrick Mahomes +3.22 (+1.3 WAR); Tua Tagovailoa +2.81 (+1.1 WAR); Dak Prescott +2.76 (+1.3 WAR); Jordan Love +2.71 (+1.2 WAR); Josh Allen +2.68 (+1.4 WAR).
**RB:** Kyren Williams +1.37 (+0.8 WAR); Christian McCaffrey +1.01 (+0.5 WAR); Jonathan Taylor +0.91 (+0.4 WAR); De'Von Achane +0.88 (+0.4 WAR); Jahmyr Gibbs +0.88 (+0.4 WAR).
**WR:** Ja'Marr Chase +2.05 (+0.9 WAR); Puka Nacua +1.90 (+1.0 WAR); Jaxon Smith-Njigba +1.89 (+1.1 WAR); George Pickens +1.87 (+0.9 WAR); Amon-Ra St. Brown +1.70 (+0.8 WAR).
**TE:** Sam LaPorta +1.84 (+0.5 WAR); Trey McBride +1.58 (+0.8 WAR); Travis Kelce +1.50 (+0.7 WAR); Dawson Knox +1.40 (+0.8 WAR); George Kittle +1.40 (+0.5 WAR).
**OL:** Patrick Mekari +2.19 (+0.9 WAR); Morgan Moses +2.11 (+1.3 WAR); Tyler Biadasz +2.08 (+0.9 WAR); O'Cyrus Torrence +2.07 (+1.1 WAR); Ronnie Stanley +1.98 (+0.9 WAR).
**DL:** Malcolm Roach +1.47 (+0.6 WAR); Montez Sweat +1.07 (+0.6 WAR); Will Anderson Jr. +1.01 (+0.5 WAR); Moro Ojomo +1.01 (+0.5 WAR); Devonte Wyatt +0.97 (+0.3 WAR).
**LB:** Myles Garrett +1.54 (+0.7 WAR); Eric Wilson +1.49 (+0.7 WAR); Blake Cashman +1.33 (+0.5 WAR); Azeez Al-Shaair +1.29 (+0.7 WAR); Nick Bolton +1.29 (+0.6 WAR).
**DB:** Kyle Hamilton +1.85 (+0.8 WAR); Cooper DeJean +1.80 (+0.9 WAR); Quinyon Mitchell +1.58 (+0.8 WAR); Cordale Flott +1.46 (+0.6 WAR); Grant Delpit +1.41 (+0.7 WAR).

## Deviations recorded before computation

- Point-in-time values for 2017–18 (training rows for the first test seasons) use the shorter windows that exist (2016; 2016–17), so every value uses only earlier seasons. Both models in C3 are fitted on 2017…s−1.
- WPA plus-minus reuses the EPA window's cross-validated lambda.
- Box-score exposure is snaps (available for 2026), not lineup plays.
