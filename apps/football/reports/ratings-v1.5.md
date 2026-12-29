# ratings-v1.5: a better starter rule, tested days before kickoff (MS-166)

_Generated 2026-12-29 15:25 UTC · code `2cb50b0`. Design pre-registered in `ratings/design_v1_5.py`. Model estimates, not betting advice._

## Result

**Passed.** Starters at least as good at every lead: yes. Margin error not worse, pooled: yes (-0.0055 points, -0.0159 to +0.0045).

ESPN's part of the rule isn't tested: our ESPN history starts on 2026-12-20. It can only be judged forward.

## Naming the starter, 2016–26 (the rule's first half)

Every team-game with an earlier game that season whose teams' previous games were over. The probability score is the squared error of the chance given to the actual starter (lower is better).

|                                    | Team-games | ratings-v1.1       | ratings-v1.5       | Calls that changed  | Net (95% interval) | Δ probability score |
| ---------------------------------- | ---------- | ------------------ | ------------------ | ------------------- | ------------------ | ------------------- |
| 6 days                             | 4,372      | 89.6% (454 misses) | 90.4% (421 misses) | 79 fixed, 46 broken | +33 (+13 to +53)   | -0.0089             |
| 4 days                             | 5,442      | 89.9% (549 misses) | 90.6% (511 misses) | 99 fixed, 61 broken | +38 (+13 to +64)   | -0.0086             |
| 2 days                             | 5,648      | 90.9% (514 misses) | 91.4% (485 misses) | 77 fixed, 48 broken | +29 (+5 to +54)    | -0.0063             |
| 2 days, this week's roster visible | 5,648      | 91.9% (460 misses) | 92.2% (438 misses) | 72 fixed, 50 broken | +22 (-2 to +46)    | -0.0052             |
| 1 day                              | 5,648      | 92.7% (414 misses) | 92.7% (414 misses) | 10 fixed, 10 broken | +0 (-8 to +9)      | -0.0002             |
| 1 day, this week's roster visible  | 5,648      | 93.5% (366 misses) | 93.5% (366 misses) | 12 fixed, 12 broken | +0 (-9 to +9)      | -0.0003             |

Left out because a previous game wasn't over yet: 638 games at 6 days, 103 games at 4 days, 0 games at 2 days, 0 games at 1 day.

### By era

|                      | Team-games | ratings-v1.1       | ratings-v1.5       | Calls that changed  | Net (95% interval) | Δ probability score |
| -------------------- | ---------- | ------------------ | ------------------ | ------------------- | ------------------ | ------------------- |
| 2016–22, 6 days      | 2,806      | 90.0% (281 misses) | 90.4% (268 misses) | 27 fixed, 14 broken | +13 (+2 to +24)    | -0.0060             |
| 2016–22, 4 days      | 3,460      | 90.1% (344 misses) | 90.6% (325 misses) | 36 fixed, 17 broken | +19 (+5 to +32)    | -0.0067             |
| 2016–22, 2 days      | 3,586      | 90.9% (327 misses) | 91.3% (313 misses) | 25 fixed, 11 broken | +14 (+3 to +25)    | -0.0047             |
| 2016–22, 1 day       | 3,586      | 92.1% (283 misses) | 92.2% (279 misses) | 7 fixed, 3 broken   | +4 (-2 to +10)     | -0.0013             |
| 2023–24, 6 days      | 818        | 89.0% (90 misses)  | 89.7% (84 misses)  | 13 fixed, 7 broken  | +6 (-2 to +14)     | -0.0099             |
| 2023–24, 4 days      | 1,032      | 88.7% (117 misses) | 89.1% (113 misses) | 17 fixed, 13 broken | +4 (-5 to +14)     | -0.0080             |
| 2023–24, 2 days      | 1,076      | 90.1% (107 misses) | 90.1% (107 misses) | 12 fixed, 12 broken | +0 (-9 to +9)      | -0.0037             |
| 2023–24, 1 day       | 1,076      | 91.0% (97 misses)  | 90.8% (99 misses)  | 1 fixed, 3 broken   | -2 (-6 to +2)      | +0.0013             |
| 2025 (seen), 6 days  | 404        | 88.4% (47 misses)  | 90.1% (40 misses)  | 23 fixed, 16 broken | +7 (-5 to +19)     | -0.0184             |
| 2025 (seen), 4 days  | 514        | 90.3% (50 misses)  | 91.6% (43 misses)  | 27 fixed, 20 broken | +7 (-9 to +22)     | -0.0146             |
| 2025 (seen), 2 days  | 538        | 90.5% (51 misses)  | 92.0% (43 misses)  | 28 fixed, 20 broken | +8 (-9 to +26)     | -0.0156             |
| 2025 (seen), 1 day   | 538        | 96.5% (19 misses)  | 96.3% (20 misses)  | 0 fixed, 1 broken   | -1 (-3 to +0)      | +0.0019             |
| 2026, 6 days         | 344        | 89.5% (36 misses)  | 91.6% (29 misses)  | 16 fixed, 9 broken  | +7 (-1 to +16)     | -0.0194             |
| 2026, 4 days         | 436        | 91.3% (38 misses)  | 93.1% (30 misses)  | 19 fixed, 11 broken | +8 (-3 to +19)     | -0.0175             |
| 2026, 2 days         | 448        | 93.5% (29 misses)  | 95.1% (22 misses)  | 12 fixed, 5 broken  | +7 (-2 to +17)     | -0.0148             |
| 2026, 1 day          | 448        | 96.7% (15 misses)  | 96.4% (16 misses)  | 2 fixed, 3 broken   | -1 (-4 to +2)      | +0.0022             |
| without 2025, 6 days | 3,968      | 89.7% (407 misses) | 90.4% (381 misses) | 56 fixed, 30 broken | +26 (+9 to +43)    | -0.0079             |
| without 2025, 4 days | 4,928      | 89.9% (499 misses) | 90.5% (468 misses) | 72 fixed, 41 broken | +31 (+10 to +52)   | -0.0080             |
| without 2025, 2 days | 5,110      | 90.9% (463 misses) | 91.4% (442 misses) | 49 fixed, 28 broken | +21 (+4 to +39)    | -0.0053             |
| without 2025, 1 day  | 5,110      | 92.3% (395 misses) | 92.3% (394 misses) | 10 fixed, 9 broken  | +1 (-7 to +9)      | -0.0004             |

### Each change left out (reported only)

The row shows R7 without that change, against ratings-v1.1. back = rule 1, hurt = rule 3, replacement = rule 4.

|                             | Team-games | ratings-v1.1       | ratings-v1.5       | Calls that changed   | Net (95% interval) | Δ probability score |
| --------------------------- | ---------- | ------------------ | ------------------ | -------------------- | ------------------ | ------------------- |
| without back, 6 days        | 4,372      | 89.6% (454 misses) | 90.3% (425 misses) | 52 fixed, 23 broken  | +29 (+13 to +45)   | -0.0080             |
| without back, 4 days        | 5,442      | 89.9% (549 misses) | 90.5% (517 misses) | 64 fixed, 32 broken  | +32 (+14 to +51)   | -0.0075             |
| without back, 2 days        | 5,648      | 90.9% (514 misses) | 91.3% (490 misses) | 49 fixed, 25 broken  | +24 (+8 to +41)    | -0.0055             |
| without back, 1 day         | 5,648      | 92.7% (414 misses) | 92.7% (414 misses) | 8 fixed, 8 broken    | +0 (-8 to +8)      | -0.0002             |
| without hurt, 6 days        | 4,372      | 89.6% (454 misses) | 89.7% (451 misses) | 27 fixed, 24 broken  | +3 (-9 to +15)     | -0.0007             |
| without hurt, 4 days        | 5,442      | 89.9% (549 misses) | 90.0% (545 misses) | 34 fixed, 30 broken  | +4 (-12 to +19)    | -0.0007             |
| without hurt, 2 days        | 5,648      | 90.9% (514 misses) | 90.9% (512 misses) | 28 fixed, 26 broken  | +2 (-13 to +17)    | -0.0005             |
| without hurt, 1 day         | 5,648      | 92.7% (414 misses) | 92.6% (417 misses) | 7 fixed, 10 broken   | -3 (-10 to +4)     | +0.0003             |
| without replacement, 6 days | 4,372      | 89.6% (454 misses) | 90.4% (420 misses) | 80 fixed, 46 broken  | +34 (+14 to +55)   | -0.0091             |
| without replacement, 4 days | 5,442      | 89.9% (549 misses) | 90.6% (510 misses) | 100 fixed, 61 broken | +39 (+14 to +65)   | -0.0088             |
| without replacement, 2 days | 5,648      | 90.9% (514 misses) | 91.4% (484 misses) | 76 fixed, 46 broken  | +30 (+7 to +54)    | -0.0064             |
| without replacement, 1 day  | 5,648      | 92.7% (414 misses) | 92.7% (411 misses) | 5 fixed, 2 broken    | +3 (-1 to +8)      | -0.0005             |

## Margin error (the rule's second half)

Paired by game. Both versions share every weight and every other input, so only games with a changed starter or chance differ. 2016–22 fitted the weights, for both alike.

|                                             | Games | Changed | v1.1 MAE | v1.5 MAE | Δ MAE (95% interval)         | Δ log loss |
| ------------------------------------------- | ----- | ------- | -------- | -------- | ---------------------------- | ---------- |
| **All leads, without 2025 (decides)**       | 9,558 | 352     | 10.015   | 10.010   | -0.0055 (-0.0159 to +0.0045) | -0.00061   |
| 6 days, without 2025                        | 1,984 | 101     | 10.044   | 10.033   | -0.0103 (-0.0287 to +0.0082) | -0.00095   |
| 4 days, without 2025                        | 2,464 | 132     | 10.060   | 10.052   | -0.0077 (-0.0240 to +0.0092) | -0.00078   |
| 2 days, without 2025                        | 2,555 | 93      | 9.993    | 9.989    | -0.0039 (-0.0146 to +0.0066) | -0.00057   |
| 1 day, without 2025                         | 2,555 | 26      | 9.973    | 9.972    | -0.0014 (-0.0078 to +0.0045) | -0.00022   |
| 2016–22, all leads                          | 6,719 | 170     | 9.995    | 9.983    | -0.0112 (-0.0215 to -0.0005) | -0.00071   |
| 2023–24, all leads                          | 2,001 | 96      | 10.301   | 10.309   | +0.0074 (-0.0142 to +0.0297) | -0.00059   |
| 2025 (seen), all leads                      | 997   | 132     | 10.301   | 10.296   | -0.0050 (-0.0809 to +0.0651) | -0.00022   |
| 2026, all leads                             | 838   | 86      | 9.500    | 9.509    | +0.0091 (-0.0508 to +0.0671) | +0.00017   |
| Changed games only, all leads, without 2025 | 352   | 352     | 11.303   | 11.152   | -0.1506 (-0.4374 to +0.1043) | -0.01656   |

## The chance for a starter who left hurt

Live value: 0.262 (32 of 122 started their team's next game, 2016–25). In the test each season used only earlier ones: 2016: 0.15, 2017: 0.15, 2018: 0.15, 2019: 0.17, 2020: 0.17, 2021: 0.20, 2022: 0.22, 2023: 0.21, 2024: 0.23, 2025: 0.24, 2026: 0.23.

## 2026: calls that changed

| Lead | Week | Team | v1.1              | v1.5            | Started           |
| ---- | ---- | ---- | ----------------- | --------------- | ----------------- |
| 6    | 2    | ATL  | Michael Penix Jr. | Cooper Rush     | Cooper Rush       |
| 6    | 2    | MIN  | Kyler Murray      | Carson Wentz    | Carson Wentz      |
| 6    | 2    | SEA  | Sam Darnold       | Drew Lock       | Drew Lock         |
| 6    | 3    | SEA  | Sam Darnold       | Drew Lock       | Sam Darnold       |
| 6    | 3    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 6    | 3    | MIN  | Kyler Murray      | Carson Wentz    | Kyler Murray      |
| 6    | 3    | CHI  | Caleb Williams    | Tyson Bagent    | Case Keenum       |
| 6    | 4    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 6    | 4    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 6    | 5    | CHI  | Caleb Williams    | Tyson Bagent    | Tyson Bagent      |
| 6    | 6    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 6    | 6    | CHI  | Caleb Williams    | Tyson Bagent    | Caleb Williams    |
| 6    | 6    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 6    | 7    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 6    | 7    | TB   | Baker Mayfield    | Jalon Daniels   | Baker Mayfield    |
| 6    | 8    | BAL  | Lamar Jackson     | Tyler Huntley   | Lamar Jackson     |
| 6    | 10   | CLE  | Deshaun Watson    | Shedeur Sanders | Deshaun Watson    |
| 6    | 10   | SEA  | Sam Darnold       | Drew Lock       | Drew Lock         |
| 6    | 12   | SEA  | Sam Darnold       | Drew Lock       | Sam Darnold       |
| 6    | 13   | CLE  | Deshaun Watson    | Shedeur Sanders | Shedeur Sanders   |
| 6    | 13   | SF   | Brock Purdy       | Mac Jones       | Brock Purdy       |
| 6    | 13   | ARI  | Carson Beck       | Josh Johnson    | Kedon Slovis      |
| 6    | 14   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 6    | 15   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 6    | 15   | ARI  | Carson Beck       | Kedon Slovis    | Kedon Slovis      |
| 6    | 16   | ARI  | Kedon Slovis      | Josh Johnson    | Carson Beck       |
| 6    | 16   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 6    | 16   | JAX  | Trevor Lawrence   | Quinn Ewers     | Trevor Lawrence   |
| 4    | 2    | ATL  | Michael Penix Jr. | Cooper Rush     | Cooper Rush       |
| 4    | 2    | MIN  | Kyler Murray      | Carson Wentz    | Carson Wentz      |
| 4    | 2    | SEA  | Sam Darnold       | Drew Lock       | Drew Lock         |
| 4    | 3    | ATL  | Michael Penix Jr. | Cooper Rush     | Michael Penix Jr. |
| 4    | 3    | SEA  | Sam Darnold       | Drew Lock       | Sam Darnold       |
| 4    | 3    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 4    | 3    | MIN  | Kyler Murray      | Carson Wentz    | Kyler Murray      |
| 4    | 3    | CHI  | Caleb Williams    | Tyson Bagent    | Case Keenum       |
| 4    | 4    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 4    | 4    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 4    | 4    | CHI  | Caleb Williams    | Case Keenum     | Tyson Bagent      |
| 4    | 5    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 4    | 5    | CHI  | Caleb Williams    | Tyson Bagent    | Tyson Bagent      |
| 4    | 5    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 4    | 6    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 4    | 6    | CHI  | Caleb Williams    | Tyson Bagent    | Caleb Williams    |
| 4    | 6    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 4    | 7    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 4    | 7    | TB   | Baker Mayfield    | Jalon Daniels   | Baker Mayfield    |
| 4    | 8    | BAL  | Lamar Jackson     | Tyler Huntley   | Lamar Jackson     |
| 4    | 9    | BAL  | Lamar Jackson     | Tyler Huntley   | Joe Fagnano       |
| 4    | 10   | CLE  | Deshaun Watson    | Shedeur Sanders | Deshaun Watson    |
| 4    | 10   | SEA  | Sam Darnold       | Drew Lock       | Drew Lock         |
| 4    | 12   | SEA  | Sam Darnold       | Drew Lock       | Sam Darnold       |
| 4    | 12   | ARI  | Carson Beck       | Josh Johnson    | Josh Johnson      |
| 4    | 13   | LAC  | Justin Herbert    | DJ Uiagalelei   | Justin Herbert    |
| 4    | 13   | SF   | Brock Purdy       | Mac Jones       | Brock Purdy       |
| 4    | 13   | ARI  | Carson Beck       | Josh Johnson    | Kedon Slovis      |
| 4    | 14   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 4    | 15   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 4    | 15   | ARI  | Carson Beck       | Kedon Slovis    | Kedon Slovis      |
| 4    | 16   | PHI  | Joe Milton III    | Tanner McKee    | Tanner McKee      |
| 4    | 16   | NO   | Tyler Shough      | Spencer Rattler | Spencer Rattler   |
| 4    | 16   | JAX  | Trevor Lawrence   | Quinn Ewers     | Trevor Lawrence   |
| 2    | 2    | ATL  | Michael Penix Jr. | Cooper Rush     | Cooper Rush       |
| 2    | 2    | MIN  | Kyler Murray      | Carson Wentz    | Carson Wentz      |
| 2    | 2    | SEA  | Sam Darnold       | Drew Lock       | Drew Lock         |
| 2    | 3    | ATL  | Michael Penix Jr. | Cooper Rush     | Michael Penix Jr. |
| 2    | 3    | SEA  | Sam Darnold       | Drew Lock       | Sam Darnold       |
| 2    | 3    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 2    | 3    | MIN  | Kyler Murray      | Carson Wentz    | Kyler Murray      |
| 2    | 3    | CHI  | Caleb Williams    | Tyson Bagent    | Case Keenum       |
| 2    | 4    | WAS  | Jayden Daniels    | Marcus Mariota  | Marcus Mariota    |
| 2    | 4    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 2    | 4    | CHI  | Caleb Williams    | Case Keenum     | Tyson Bagent      |
| 2    | 5    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 2    | 5    | CHI  | Caleb Williams    | Tyson Bagent    | Tyson Bagent      |
| 2    | 5    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 2    | 6    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 2    | 6    | CHI  | Caleb Williams    | Tyson Bagent    | Caleb Williams    |
| 2    | 6    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 2    | 10   | CLE  | Deshaun Watson    | Shedeur Sanders | Deshaun Watson    |
| 2    | 16   | PHI  | Joe Milton III    | Tanner McKee    | Tanner McKee      |
| 1    | 6    | BAL  | Lamar Jackson     | Tyler Huntley   | Tyler Huntley     |
| 1    | 6    | CHI  | Caleb Williams    | Tyson Bagent    | Caleb Williams    |
| 1    | 6    | TB   | Baker Mayfield    | Jalon Daniels   | Jalon Daniels     |
| 1    | 9    | BAL  | Lamar Jackson     | Tyler Huntley   | Joe Fagnano       |
| 1    | 10   | CLE  | Deshaun Watson    | Shedeur Sanders | Deshaun Watson    |
| 1    | 16   | ARI  | Carson Beck       | Josh Johnson    | Carson Beck       |
