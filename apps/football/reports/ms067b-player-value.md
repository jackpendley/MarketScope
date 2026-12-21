# MS-067b: season value and forecast value for every player

_Generated 2026-12-21 18:21 UTC · code `a55f97f`. Design pre-registered in `ratings/design_ms067b.py` (e1e3d0c, merged before any value was computed); scored under the evaluation protocol (a9d5b45). Lineups: nflverse participation, 2016–22 NGS-sourced, 2023–25 FTN Data via nflverse (CC-BY-SA 4.0); player values derived from them are published under CC-BY-SA 4.0. Model estimates, not betting advice._

## Result: the model tests (rolling origin 2019–26, against ratings-v1.2 refitted the same way)

| Variant  | Rule     | Δ margin MAE (season blocks) | Δ log loss (season blocks)   | Holm p | Weight by test season                                                                          |
| -------- | -------- | ---------------------------- | ---------------------------- | ------ | ---------------------------------------------------------------------------------------------- |
| C3       | passes   | -0.001 (-0.094 to +0.079)    | -0.0008 (-0.0072 to +0.0041) | 1.000  | 2019 +0.05, 2020 +0.01, 2021 -0.07, 2022 -0.52, 2023 -0.59, 2024 -0.45, 2025 -0.75, 2026 -0.87 |
| C3b      | fails    | +0.005 (-0.029 to +0.039)    | +0.0020 (+0.0004 to +0.0038) | 1.000  | 2019 +0.66, 2020 +0.52, 2021 +0.34, 2022 +0.16, 2023 +0.36, 2024 +0.55, 2025 +0.67, 2026 +0.88 |
| C3 + C3b | reported | +0.002 (-0.116 to +0.101)    | +0.0014 (-0.0049 to +0.0061) | –      | –                                                                                              |

2182 games. A variant is kept for ratings-v1.4 if both differences are ≤ 0; significant if its Holm-adjusted season-block p is below 0.05 with a lower MAE. Expected weights: about −1 for the availability term (a point of missing value costs a point), about +1 for the QB term.

## A. Season value (what he did)

**V1, scale:** offenses that changed QB within a season moved 2.81× the season values' difference (95% interval 2.50 to 3.20, 183 pairs; MS-067's window value: 3.69). The interval excludes 1, so the season value is published with this slope stated beside it (no rescaling).

Penalties chosen by cross-validation (λ per group):

| Season | QB    | RB    | WR    | TE    | OL    | DL    | LB    | DB    |
| ------ | ----- | ----- | ----- | ----- | ----- | ----- | ----- | ----- |
| 2016   | 300   | 1000  | 10000 | 10000 | 10000 | 10000 | 3000  | 3000  |
| 2017   | 10000 | 3000  | 1000  | 3000  | 10000 | 3000  | 10000 | 10000 |
| 2018   | 1000  | 3000  | 10000 | 3000  | 10000 | 10000 | 10000 | 10000 |
| 2019   | 3000  | 10000 | 10000 | 1000  | 10000 | 10000 | 1000  | 3000  |
| 2020   | 1000  | 3000  | 10000 | 10000 | 10000 | 10000 | 10000 | 3000  |
| 2021   | 10000 | 1000  | 10000 | 3000  | 10000 | 10000 | 3000  | 10000 |
| 2022   | 1000  | 1000  | 10000 | 10000 | 3000  | 10000 | 10000 | 10000 |
| 2023   | 1000  | 1000  | 10000 | 3000  | 10000 | 10000 | 10000 | 10000 |
| 2024   | 1000  | 10000 | 10000 | 1000  | 10000 | 3000  | 10000 | 10000 |
| 2025   | 1000  | 10000 | 10000 | 1000  | 10000 | 10000 | 3000  | 3000  |

Replacement level per play (fill-ins: non-regulars playing when a regular was out):

| Season | QB     | RB     | WR     | TE     | OL     | DL     | LB     | DB     |
| ------ | ------ | ------ | ------ | ------ | ------ | ------ | ------ | ------ |
| 2016   | -0.032 | -0.000 | +0.001 | -0.001 | -0.002 | +0.002 | -0.003 | +0.004 |
| 2017   | -0.003 | +0.000 | -0.007 | -0.001 | -0.001 | +0.002 | -0.002 | +0.005 |
| 2018   | -0.010 | -0.001 | +0.000 | -0.003 | -0.002 | +0.001 | +0.002 | +0.001 |
| 2019   | -0.010 | +0.000 | -0.000 | -0.003 | -0.001 | +0.001 | +0.001 | -0.001 |
| 2020   | -0.007 | +0.002 | +0.011 | +0.000 | -0.001 | -0.000 | +0.002 | -0.002 |
| 2021   | -0.003 | +0.001 | +0.001 | -0.001 | -0.001 | +0.001 | +0.003 | +0.000 |
| 2022   | -0.013 | -0.001 | +0.000 | -0.003 | -0.003 | +0.001 | +0.002 | +0.001 |
| 2023   | -0.011 | -0.002 | -0.002 | -0.003 | -0.002 | +0.000 | +0.001 | +0.001 |
| 2024   | -0.012 | +0.000 | -0.000 | -0.012 | -0.002 | +0.001 | +0.002 | +0.000 |
| 2025   | -0.009 | +0.002 | +0.001 | -0.010 | -0.001 | +0.001 | +0.003 | -0.001 |

**V2, stability** (season value in consecutive seasons, ≥ 200 plays in both): DB +0.17 (1555), DL +0.18 (1320), LB +0.15 (1020), OL +0.55 (1467), QB +0.28 (271), RB +0.19 (431), TE +0.16 (520), WR +0.25 (895).

**V3:** Mahomes ranks 4 and Tagovailoa 21 of 42 QBs (≥ 250 plays) by 2025 season WAR (MS-067's window: 1st and 2nd).

## Season leaders, 2025 (points per game above replacement; WAR)

**QB:** Matthew Stafford +3.88 (+2.2 WAR); Josh Allen +3.78 (+2.0 WAR); Drake Maye +3.17 (+1.9 WAR); Patrick Mahomes +4.61 (+1.8 WAR); Jordan Love +3.59 (+1.6 WAR); Caleb Williams +2.92 (+1.6 WAR).
**RB:** Christian McCaffrey +0.44 (+0.2 WAR); Kyren Williams +0.39 (+0.2 WAR); Jahmyr Gibbs +0.38 (+0.2 WAR); Bijan Robinson +0.38 (+0.2 WAR); Rhamondre Stevenson +0.31 (+0.2 WAR); D'Andre Swift +0.28 (+0.1 WAR).
**WR:** Puka Nacua +1.55 (+0.8 WAR); Jaxon Smith-Njigba +1.15 (+0.7 WAR); George Pickens +1.06 (+0.5 WAR); Stefon Diggs +0.77 (+0.5 WAR); Amon-Ra St. Brown +0.78 (+0.4 WAR); Ja'Marr Chase +0.74 (+0.3 WAR).
**TE:** Hunter Henry +2.95 (+1.8 WAR); Jake Ferguson +2.58 (+1.2 WAR); Colby Parkinson +1.99 (+1.0 WAR); AJ Barner +1.65 (+0.9 WAR); Dawson Knox +1.69 (+0.9 WAR); Sam LaPorta +3.48 (+0.9 WAR).
**OL:** Alaric Jackson +0.85 (+0.5 WAR); O'Cyrus Torrence +0.75 (+0.4 WAR); Colton McKivitz +0.65 (+0.4 WAR); Morgan Moses +0.55 (+0.3 WAR); Connor McGovern +0.63 (+0.3 WAR); Dion Dawkins +0.63 (+0.3 WAR).
**DL:** Will Anderson Jr. +0.49 (+0.3 WAR); Leonard Williams +0.44 (+0.3 WAR); Danielle Hunter +0.44 (+0.2 WAR); Jared Verse +0.28 (+0.2 WAR); Byron Murphy II +0.27 (+0.2 WAR); Moro Ojomo +0.29 (+0.2 WAR).
**LB:** Eric Wilson +1.05 (+0.5 WAR); Azeez Al-Shaair +0.98 (+0.5 WAR); Jalyx Hunt +0.87 (+0.4 WAR); Myles Garrett +0.84 (+0.4 WAR); Byron Young +0.68 (+0.4 WAR); K'Lavon Chaisson +0.62 (+0.4 WAR).
**DB:** Kamari Lassiter +1.35 (+0.7 WAR); Derek Stingley Jr. +1.27 (+0.7 WAR); Calen Bullock +1.25 (+0.7 WAR); Quinyon Mitchell +1.32 (+0.6 WAR); Christian Gonzalez +1.14 (+0.6 WAR); Nick Emmanwori +1.08 (+0.5 WAR).

## B. Forecast value (what to expect)

Season decay and penalty chosen per season from earlier seasons only (squared error predicting each play's EPA in the next season):

| Season | Decay | λ     |
| ------ | ----- | ----- |
| 2017   | 1     | 3000  |
| 2018   | 1     | 3000  |
| 2019   | 1     | 3000  |
| 2020   | 1     | 10000 |
| 2021   | 1     | 3000  |
| 2022   | 1     | 3000  |
| 2023   | 0.75  | 3000  |
| 2024   | 0.75  | 3000  |
| 2025   | 1     | 10000 |
| 2026   | 1     | 10000 |

## Notes

- Stage 1 uses MS-067's cross-validated λ (3000, chosen in every window) without repeating the CV.
- Seasons before any selection data (2017, 2018) use MS-067's window: equal weights, λ 3000.
- C3b's expected starter enters as v1.2 weights it (probability he plays × his value + the alternative's), values × the league's offensive plays per team-game in the previous season; a QB with no value is at replacement.
