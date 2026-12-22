# MS-106 diagnostics: the site's player values, taken apart

_Exploratory, research only (`research_only/ms106_diagnostics.py`), run before MS-106 was designed. Values as of
2026-12-22 12:00 UTC from MS-067b's forecast value (ADR-093), the number the `/players` board ranks._

## How a forecast value is built

points per game = (blend − replacement) × plays per game, where blend = w × c2 + (1 − w) × c1, w = n / (n + 400),
n = snaps in the last 365 days, c1 = the frozen 2023–25 lineup value, c2 = the box-score model's value from the last
365 days' rates (unshrunk), and plays per game = snaps / games over the same 365 days.

| player             | group | snaps 365d | games 365d | games 2026 | snaps 2026 | c1 window | c2 box score | w    | blend   | replacement | plays/game | points/game |
| ------------------ | ----- | ---------- | ---------- | ---------- | ---------- | --------- | ------------ | ---- | ------- | ----------- | ---------- | ----------- |
| Jaxson Dart        | QB    | 215        | 4          | 2          | 76         | +0.0180   | +0.0357      | 0.35 | +0.0242 | -0.0035     | 53.8       | +1.49       |
| Malik Willis       | QB    | 560        | 10         | 9          | 521        | +0.0459   | +0.0061      | 0.58 | +0.0227 | -0.0035     | 56.0       | +1.47       |
| Kyren Williams     | RB    | 826        | 19         | 14         | 605        | +0.0166   | +0.0049      | 0.67 | +0.0087 | +0.0020     | 43.5       | +0.29       |
| Blake Corum        | RB    | 529        | 19         | 14         | 408        | +0.0023   | +0.0073      | 0.57 | +0.0051 | +0.0020     | 27.8       | +0.09       |
| Emmett Johnson     | RB    | 345        | 13         | 13         | 345        | none      | +0.0129      | 0.46 | +0.0129 | +0.0020     | 26.5       | +0.29       |
| Kenneth Walker III | RB    | 658        | 15         | 10         | 476        | +0.0081   | +0.0086      | 0.62 | +0.0084 | +0.0020     | 43.9       | +0.28       |
| Audric Estime      | RB    | 288        | 9          | 7          | 190        | +0.0114   | +0.0073      | 0.42 | +0.0097 | +0.0020     | 32.0       | +0.25       |
| Kenny Gainwell     | RB    | 393        | 14         | 11         | 266        | +0.0103   | +0.0108      | 0.50 | +0.0105 | +0.0020     | 28.1       | +0.24       |
| Ty Johnson         | RB    | 262        | 14         | 12         | 208        | +0.0145   | +0.0124      | 0.40 | +0.0137 | +0.0020     | 18.7       | +0.22       |
| Samaje Perine      | RB    | 383        | 16         | 14         | 326        | +0.0077   | +0.0101      | 0.49 | +0.0089 | +0.0020     | 23.9       | +0.16       |
| Ray Davis          | RB    | 216        | 18         | 14         | 111        | +0.0157   | +0.0147      | 0.35 | +0.0154 | +0.0020     | 12.0       | +0.16       |
| James Cook         | RB    | 722        | 18         | 14         | 593        | +0.0083   | +0.0040      | 0.64 | +0.0055 | +0.0020     | 40.1       | +0.14       |
| Jahmyr Gibbs       | RB    | 748        | 15         | 13         | 652        | +0.0162   | +0.0080      | 0.65 | +0.0109 | +0.0020     | 49.9       | +0.44       |
| Alec Pierce        | WR    | 203        | 5          | 2          | 49         | +0.0113   | +0.0155      | 0.34 | +0.0127 | +0.0007     | 40.6       | +0.49       |
| Darnell Washington | TE    | 585        | 15         | 14         | 576        | +0.0031   | +0.0004      | 0.59 | +0.0015 | -0.0039     | 39.0       | +0.21       |
| Dalton Kincaid     | TE    | 591        | 16         | 13         | 515        | +0.0309   | +0.0081      | 0.60 | +0.0173 | -0.0039     | 36.9       | +0.78       |
| Trey McBride       | TE    | 944        | 16         | 14         | 837        | +0.0151   | +0.0066      | 0.70 | +0.0091 | -0.0039     | 59.0       | +0.77       |
| Brock Bowers       | TE    | 499        | 10         | 10         | 499        | -0.0010   | +0.0187      | 0.56 | +0.0099 | -0.0039     | 49.9       | +0.69       |
| Isaiah Likely      | TE    | 806        | 16         | 14         | 728        | +0.0075   | +0.0088      | 0.67 | +0.0084 | -0.0039     | 50.4       | +0.62       |
| Tucker Kraft       | TE    | 657        | 13         | 13         | 657        | +0.0200   | +0.0032      | 0.62 | +0.0096 | -0.0039     | 50.5       | +0.68       |
| Trent Williams     | OL    | 1016       | 18         | 14         | 836        | +0.0165   | +0.0066      | 0.72 | +0.0094 | -0.0011     | 56.4       | +0.60       |
| Quenton Nelson     | OL    | 875        | 14         | 11         | 697        | +0.0072   | +0.0041      | 0.69 | +0.0051 | -0.0011     | 62.5       | +0.39       |
| Penei Sewell       | OL    | 797        | 13         | 12         | 739        | +0.0113   | +0.0018      | 0.67 | +0.0050 | -0.0011     | 61.3       | +0.38       |
| O'Cyrus Torrence   | OL    | 1230       | 18         | 14         | 938        | +0.0207   | +0.0102      | 0.75 | +0.0128 | -0.0011     | 68.3       | +0.95       |
| Graham Barton      | OL    | 1081       | 16         | 14         | 947        | +0.0151   | +0.0104      | 0.73 | +0.0117 | -0.0011     | 67.6       | +0.87       |
| Patrick Mahomes    | QB    | 820        | 13         | 13         | 820        | +0.0282   | +0.0164      | 0.67 | +0.0202 | -0.0035     | 63.1       | +1.50       |
| Josh Allen         | QB    | 1149       | 18         | 14         | 931        | +0.0313   | +0.0203      | 0.74 | +0.0232 | -0.0035     | 63.8       | +1.70       |

## Box-score rates the model read (last 365 days, not shrunk for sample size)

| player             | group | snaps 365d | epa_per_db | cpoe   | sack_rate | pressure_to_sack | qb_fault_sacks | rush_epa | rush_epa_per_carry | carries_per_play | targets_per_play | rec_epa_per_target | ryoe_per_att | air_yards_per_play | rec_epa_per_play | drops_per_target | created_per_target |
| ------------------ | ----- | ---------- | ---------- | ------ | --------- | ---------------- | -------------- | -------- | ------------------ | ---------------- | ---------------- | ------------------ | ------------ | ------------------ | ---------------- | ---------------- | ------------------ |
| Jaxson Dart        | QB    | 215        | 0.309      | 7.407  | 0.077     | 0.276            | 0.019          | 0.044    |                    |                  |                  |                    |              |                    |                  |                  |                    |
| Malik Willis       | QB    | 560        | -0.034     | -1.545 | 0.106     | 0.352            | 0.018          | 0.027    |                    |                  |                  |                    |              |                    |                  |                  |                    |
| Patrick Mahomes    | QB    | 820        | 0.155      | 1.187  | 0.035     | 0.167            | 0.007          | 0.004    |                    |                  |                  |                    |              |                    |                  |                  |                    |
| Josh Allen         | QB    | 1149       | 0.141      | 1.921  | 0.062     | 0.337            | 0.020          | 0.038    |                    |                  |                  |                    |              |                    |                  |                  |                    |
| Kyren Williams     | RB    | 826        |            |        |           |                  |                |          | -0.000             | 0.286            | 0.096            | 0.093              | 0.307        |                    |                  |                  |                    |
| Blake Corum        | RB    | 529        |            |        |           |                  |                |          | 0.103              | 0.448            | 0.066            | 0.103              | 1.158        |                    |                  |                  |                    |
| Emmett Johnson     | RB    | 345        |            |        |           |                  |                |          | 0.021              | 0.261            | 0.099            | 0.567              | 0.800        |                    |                  |                  |                    |
| Kenneth Walker III | RB    | 658        |            |        |           |                  |                |          | 0.056              | 0.447            | 0.091            | 0.218              | 0.993        |                    |                  |                  |                    |
| Audric Estime      | RB    | 288        |            |        |           |                  |                |          | 0.051              | 0.347            | 0.035            | 0.264              | 0.844        |                    |                  |                  |                    |
| Kenny Gainwell     | RB    | 393        |            |        |           |                  |                |          | -0.075             | 0.216            | 0.125            | -0.052             | 2.175        |                    |                  |                  |                    |
| Ty Johnson         | RB    | 262        |            |        |           |                  |                |          | -0.222             | 0.111            | 0.149            | 0.669              | 0.154        |                    |                  |                  |                    |
| Samaje Perine      | RB    | 383        |            |        |           |                  |                |          | -0.029             | 0.258            | 0.070            | 0.337              | 1.122        |                    |                  |                  |                    |
| Ray Davis          | RB    | 216        |            |        |           |                  |                |          | 0.008              | 0.208            | 0.056            | 0.341              | 2.354        |                    |                  |                  |                    |
| James Cook         | RB    | 722        |            |        |           |                  |                |          | 0.047              | 0.486            | 0.051            | 0.036              | 0.721        |                    |                  |                  |                    |
| Jahmyr Gibbs       | RB    | 748        |            |        |           |                  |                |          | 0.050              | 0.430            | 0.107            | 0.159              | 0.892        |                    |                  |                  |                    |
| Darnell Washington | TE    | 585        |            |        |           |                  |                |          |                    |                  | 0.072            |                    |              | 0.383              | 0.012            | 0.048            | 0.024              |
| Dalton Kincaid     | TE    | 591        |            |        |           |                  |                |          |                    |                  | 0.124            |                    |              | 1.117              | 0.042            | 0.055            | 0.068              |
| Trey McBride       | TE    | 944        |            |        |           |                  |                |          |                    |                  | 0.167            |                    |              | 1.120              | 0.028            | 0.025            | 0.038              |
| Brock Bowers       | TE    | 499        |            |        |           |                  |                |          |                    |                  | 0.176            |                    |              | 1.623              | 0.083            | 0.023            | 0.068              |
| Isaiah Likely      | TE    | 806        |            |        |           |                  |                |          |                    |                  | 0.146            |                    |              | 1.148              | 0.041            | 0.042            | 0.051              |
| Tucker Kraft       | TE    | 657        |            |        |           |                  |                |          |                    |                  | 0.102            |                    |              | 0.597              | 0.019            | 0.075            | 0.015              |
| Alec Pierce        | WR    | 203        |            |        |           |                  |                |          |                    |                  | 0.113            |                    |              | 2.039              | 0.076            | 0.043            | 0.087              |

## 2026 offensive snap share by week (%)

| player             | 1     | 2    | 3    | 4    | 5    | 6    | 7    | 8    | 9    | 10   | 12   | 13   | 14   | 15   |
| ------------------ | ----- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- | ---- |
| Blake Corum        | 23.0  | 45.0 | 29.0 | 15.0 | 27.0 | 28.0 | 44.0 | 31.0 | 36.0 | 51.0 | 74.0 | 83.0 | 32.0 | 81.0 |
| Kyren Williams     | 64.0  | 55.0 | 71.0 | 83.0 | 73.0 | 72.0 | 51.0 | 69.0 | 64.0 | 51.0 | 49.0 | 57.0 | 71.0 | 42.0 |
| player             | 1     | 2    |
| ---                | ---   | ---  |
| Alec Pierce        | 59.0  | 26.0 |
| player             | 1     | 2    |
| ---                | ---   | ---  |
| Jaxson Dart        | 100.0 | 12.0 |
| player             | 1     | 2    | 3    | 4    | 5    | 6    | 7    | 8    | 10   | 11   | 12   | 13   | 14   | 15   |
| ---                | ---   | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  |
| Darnell Washington | 64.0  | 53.0 | 76.0 | 71.0 | 63.0 | 71.0 | 56.0 | 63.0 | 49.0 | 58.0 | 77.0 | 66.0 | 54.0 | 64.0 |
| player             | 1     | 2    | 3    | 4    | 6    | 7    | 8    | 9    | 10   | 11   | 12   | 13   | 14   |
| ---                | ---   | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  |
| Emmett Johnson     | 36.0  | 18.0 | 27.0 | 27.0 | 30.0 | 26.0 | 19.0 | 30.0 | 88.0 | 82.0 | 96.0 | 42.0 | 19.0 |
| Kenneth Walker III | 68.0  | 82.0 | 73.0 | 75.0 | 74.0 | 74.0 | 81.0 | 65.0 | –    | –    | –    | 62.0 | 81.0 |
| player             | 1     | 2    | 3    | 4    | 5    | 6    | 8    | 9    | 10   | 11   | 12   | 13   | 14   | 15   |
| ---                | ---   | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  | ---  |
| James Cook         | 72.0  | 74.0 | 67.0 | 59.0 | 62.0 | 66.0 | 54.0 | 64.0 | 61.0 | 53.0 | 62.0 | 66.0 | 60.0 | 64.0 |
| Ray Davis          | 9.0   | 14.0 | 8.0  | 7.0  | 16.0 | 13.0 | 21.0 | 14.0 | 21.0 | 12.0 | 10.0 | 3.0  | 8.0  | 8.0  |
| Ty Johnson         | –     | –    | 23.0 | 32.0 | 22.0 | 18.0 | 24.0 | 21.0 | 18.0 | 36.0 | 28.0 | 28.0 | 31.0 | 28.0 |

## What this shows

1. **Small samples go in raw.** A rate from 76 snaps (Dart) or a few dozen targets (Ty Johnson's receiving EPA per
   target) enters the box-score model as if it were a full season's.
2. **The window value ignores its own sample size.** Willis's +0.046 per play comes from a few hundred backup snaps
   in 2023–25 and still gets 42% weight against 560 snaps of below-average 2026 play.
3. **Role is a 365-day average.** Plays per game mixes late 2025 with 2026, so Kyren Williams keeps his 2025 role
   after Corum took most snaps (74–83% in weeks 12–15), and Pierce's "5 games" are 3 from 2025 and 2 from 2026.
4. **One EPA plus-minus spreads shared credit.** Linemen who play every snap with the same quarterback share his
   value, so whole lines rank together (Buffalo, Tampa Bay, the Rams); it is also why quarterback values are
   compressed about 2.8× (ADR-093).
5. **Blocking isn't measured.** The tight-end box-score model reads receiving only (Washington's c2 is +0.0004),
   and nothing individual reaches linemen beyond snap share and a team pressure split.
6. **The board ranks per game when playing.** A player with 2 games this season ranks beside one with 14.
