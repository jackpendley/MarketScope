# MS-068 confirmation: 2022–25 openers from free sources (Addendum AA)

_Pre-registered in research/PREREGISTRATION.md Addendum AA (861b5fa) before any 2022–25 outcome was computed. Openers: AusSportsBetting (aussportsbetting.com/data/, personal research use, never redistributed) and ESPN's per-game odds (one approved pull), both local only; closes from nflverse. Hypothetical analysis, not betting advice._

## Opener sources

| Season | AusSportsBetting: close within 0.5 / coverage | ESPN BET: close within 0.5 / coverage | Primary          |
| ------ | --------------------------------------------- | ------------------------------------- | ---------------- |
| 2022   | 94% / 100% ✓                                  | –                                     | AusSportsBetting |
| 2023   | 92% / 100% ✓                                  | 95% / 52%                             | AusSportsBetting |
| 2024   | 98% / 100% ✓                                  | 92% / 100% ✓                          | AusSportsBetting |
| 2025   | 57% / 95%                                     | 78% / 68%                             | left out         |

## The confirmation family (pooled, primary openers; week-clustered bootstrap; Holm across five)

854 games, 77 with |edge| ≥ 5.

| Claim     | Estimate (95% interval)   | Holm p | Confirmation |
| --------- | ------------------------- | ------ | ------------ |
| AA-E2     | +0.231 (+0.154 to +0.312) | 0.000  | met          |
| AA-E2-5   | +7.9% (-11.6% to +27.4%)  | 0.402  | not met      |
| AA-D3-0.5 | +0.824 (+0.578 to +1.040) | 0.000  | met          |
| AA-D3-1.0 | +0.962 (+0.587 to +1.299) | 0.000  | met          |
| AA-D3-1.5 | +1.187 (+0.472 to +1.809) | 0.002  | met          |

AA-E2's season-block interval (four seasons, reported only): +0.231 (+0.106 to +0.339).
Move direction predicted correctly on moves of 0.5+: 63%.

## Each season (primary openers)

| Season | Games | E2 slope | |edge| ≥ 5: bets, return |
| --- | --- | --- | --- |
| 2022 | 284 | +0.272 (+0.139 to +0.403) | 30, +5.2% (-17.9% to +32.8%) |
| 2023 | 285 | +0.339 (+0.180 to +0.508) | 18, +16.7% (-29.7% to +67.0%) |
| 2024 | 285 | +0.106 (+0.029 to +0.190) | 29, +5.3% (-31.3% to +38.9%) |

## Bridge: 2019–21 with AusSportsBetting's opener in place of Sportsbook Reviews'

E2 slope +0.010 (-0.050 to +0.077); |edge| ≥ 5: 50 bets, return +8.9% (-17.2% to +33.3%); D3-0.5 CLV +0.457 (+0.273 to +0.631); D3-1.0 CLV +0.893 (+0.496 to +1.272); D3-1.5 CLV +1.228 (+0.653 to +1.814). MS-068's discovery (Sportsbook Reviews, with 2026): E2 slope +0.38 (+0.16 to +0.58).

## Sensitivities

- **ESPN BET wherever it has an opener (2023–25):** 626 games, E2 slope +0.055 (-0.003 to +0.120); |edge| ≥ 5: 51 bets, return -19.4% (-43.6% to +5.1%).
- **AusSportsBetting 2025 (betr):** 271 games, E2 slope +0.379 (+0.200 to +0.574); |edge| ≥ 5: 29 bets, return -7.8% (-54.5% to +27.3%).

## All opener seasons pooled (2019–21, 2026 and the primary 2022–25; descriptive)

1820 games. E2 slope +0.311 (+0.165 to +0.483); |edge| ≥ 5: 136 bets, return +15.9% (+1.3% to +31.4%), CLV +2.493 (+1.290 to +4.185) points.

## E1 at the close, 2022–25 (as Addendum X)

Logistic slope of covering the close on the close-time edge: +0.002 (-0.044 to +0.048) (1110 games).
