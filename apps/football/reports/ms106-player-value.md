# MS-106 player value 2.0: results

_Pre-registered in `ratings/design_ms106.py` (f2a34e4) before any value was computed; plan in `docs/PLAYER_VALUE.md`. Code c30154c (the run cited its pre-rebase twin f9c644a; identical MS-106 code). Values are model estimates in EPA points; derived from FTN Data via nflverse (2023–25 lineups), CC-BY-SA 4.0._

## Decision

- **R1, team reconstruction (rule: Δ ≤ 0):** pooled Δ MSE -0.00109 (season blocks -0.00356 to +0.00076), 3804 team-games 2020–2026. Passes.
- **R4, All-Pro panel (rule: Δ ≥ 0):** mean percentile 0.858 vs 0.839, Δ +0.019 (-0.001 to +0.037), 472 All-Pro player-seasons. Passes.
- **Outcome:** the site switches to MS-106 (MS-107).

## R1: team reconstruction, out of sample

Each team-game's offensive EPA per play from the snap-weighted sum of its players' forecast quality (and the opposing defense's), fitted on earlier seasons. `fixed` uses a = training mean, b = 1, c = −1 (no fitting). `null` is the training mean alone.

| season | games | mse_new | mse_old | mse_null | delta    | fixed_new | fixed_old |
| ------ | ----- | ------- | ------- | -------- | -------- | --------- | --------- |
| 2020   | 538   | 0.03910 | 0.03989 | 0.04483  | -0.00079 | 0.04174   | 0.04078   |
| 2021   | 570   | 0.03862 | 0.04603 | 0.04502  | -0.00741 | 0.04880   | 0.04222   |
| 2022   | 568   | 0.03080 | 0.03186 | 0.03409  | -0.00106 | 0.04114   | 0.03195   |
| 2023   | 570   | 0.03942 | 0.03928 | 0.04399  | 0.00014  | 0.05333   | 0.04042   |
| 2024   | 570   | 0.03945 | 0.04041 | 0.04460  | -0.00096 | 0.04857   | 0.04117   |
| 2025   | 570   | 0.04406 | 0.04149 | 0.04798  | 0.00257  | 0.05896   | 0.04292   |
| 2026   | 418   | 0.02547 | 0.02525 | 0.02813  | 0.00022  | 0.03949   | 0.02560   |

### R2: fitted coefficients (b = 1 and c = −1 would mean values are on the points scale)

| season | values | a      | b      | c      |
| ------ | ------ | ------ | ------ | ------ |
| 2020   | q      | -0.071 | +0.823 | -1.273 |
| 2020   | q_old  | +0.008 | +1.238 | -2.146 |
| 2021   | q      | -0.063 | +0.970 | -1.688 |
| 2021   | q_old  | +0.028 | +1.592 | -2.785 |
| 2022   | q      | -0.074 | +1.041 | -1.709 |
| 2022   | q_old  | +0.004 | +1.310 | -1.518 |
| 2023   | q      | -0.071 | +0.999 | -1.717 |
| 2023   | q_old  | -0.003 | +1.308 | -1.333 |
| 2024   | q      | -0.079 | +1.009 | -1.723 |
| 2024   | q_old  | -0.013 | +1.464 | -1.363 |
| 2025   | q      | -0.083 | +1.027 | -1.657 |
| 2025   | q_old  | -0.017 | +1.583 | -1.280 |
| 2026   | q      | -0.077 | +0.971 | -1.849 |
| 2026   | q_old  | -0.015 | +1.656 | -1.482 |

## R3: year-to-year correlation of season value per play (players with 200+ plays both seasons)

| group | MS-106 | MS-067b |
| ----- | ------ | ------- |
| QB    | +0.58  | +0.20   |
| RB    | +0.32  | +0.20   |
| WR    | +0.40  | +0.21   |
| TE    | +0.46  | +0.18   |
| OL    | +0.33  | +0.53   |
| DL    | +0.30  | +0.18   |
| LB    | +0.27  | +0.14   |
| DB    | +0.25  | +0.16   |

## R4: All-Pro panel, mean percentile by season WAR within position

| group | n   | new  | old  |
| ----- | --- | ---- | ---- |
| DB    | 91  | 0.89 | 0.85 |
| DL    | 58  | 0.82 | 0.88 |
| LB    | 95  | 0.80 | 0.76 |
| OL    | 105 | 0.81 | 0.79 |
| QB    | 21  | 0.94 | 0.96 |
| RB    | 29  | 0.87 | 0.81 |
| TE    | 19  | 0.99 | 0.90 |
| WR    | 54  | 0.96 | 0.95 |

## A: penalties chosen by cross-validation on 2016–18

Unit lambda 1e9 means cross-validation removed the team-season columns.

| class     | lambda |
| --------- | ------ |
| PR:off:QB | 300    |
| PR:off:RB | 300    |
| PR:off:TE | 1000   |
| PR:off:OL | 30000  |
| PR:def:DL | 1000   |
| PR:def:LB | 3000   |
| PR:def:DB | 30000  |
| PR:unit   | 300    |
| PE:off:QB | 100    |
| PE:off:RB | 3000   |
| PE:off:WR | 10000  |
| PE:off:TE | 30000  |
| PE:tgt:RB | 300    |
| PE:tgt:WR | 100    |
| PE:tgt:TE | 100    |
| PE:def:LB | 30000  |
| PE:def:DB | 3000   |
| PE:unit   | 3000   |
| RU:off:QB | 30000  |
| RU:off:RB | 30000  |
| RU:off:WR | 1000   |
| RU:off:TE | 3000   |
| RU:off:OL | 10000  |
| RU:car:QB | 30     |
| RU:car:RB | 300    |
| RU:car:WR | 30     |
| RU:car:TE | 100    |
| RU:def:DL | 3000   |
| RU:def:LB | 1000   |
| RU:def:DB | 30000  |
| RU:unit   | 10000  |

## B2: shrinkage constants (split-half, 2016–18)

A rate on k exposures is half signal, half position mean.

| group | feature                 | pooled rate | k (half-reliability) |
| ----- | ----------------------- | ----------- | -------------------- |
| QB    | epa_per_db              | 0.0405      | 290                  |
| QB    | cpoe                    | 0.2152      | 227                  |
| QB    | sack_rate               | 0.0627      | 312                  |
| QB    | pressure_rate           | 0.0835      | 17                   |
| QB    | pressure_to_sack        | 0.2647      | 340                  |
| QB    | bad_throw_rate          | 0.0530      | 21                   |
| QB    | rush_epa_per_snap       | 0.0021      | 2886                 |
| RB    | rush_epa_per_carry      | -0.0578     | 332                  |
| RB    | ryoe_per_att            | 0.0724      | 2667                 |
| RB    | yac_per_carry           | 2.1011      | 258                  |
| RB    | broken_tackles          | 0.0246      | 40                   |
| RB    | carries_per_snap        | 0.2968      | 23                   |
| RB    | targets_per_pass_snap   | 0.1533      | 63                   |
| RB    | rec_epa_per_target      | 0.0356      | 448                  |
| RB    | drops_per_target        | 0.0196      | 31                   |
| WR    | targets_per_pass_snap   | 0.1902      | 241                  |
| WR    | air_yards_per_pass_snap | 2.1075      | 225                  |
| WR    | rec_epa_per_target      | 0.1744      | 373                  |
| WR    | rec_epa_per_pass_snap   | 0.0332      | 3125                 |
| WR    | separation              | 2.6950      | 47                   |
| WR    | yac_oe                  | 0.2823      | 139                  |
| WR    | drops_per_target        | 0.0149      | 49                   |
| WR    | broken_tackles          | 0.0165      | 65                   |
| WR    | rush_epa_per_snap       | 0.0004      | 421                  |
| TE    | targets_per_pass_snap   | 0.1348      | 46                   |
| TE    | air_yards_per_pass_snap | 1.0369      | 62                   |
| TE    | rec_epa_per_target      | 0.1671      | 277                  |
| TE    | rec_epa_per_pass_snap   | 0.0225      | 1344                 |
| TE    | separation              | 2.9747      | 516                  |
| TE    | yac_oe                  | 0.1387      | 90                   |
| TE    | drops_per_target        | 0.0146      | 39                   |
| TE    | broken_tackles          | 0.0175      | 45                   |
| TE    | rush_epa_per_snap       | 0.0001      | 947                  |
| TE    | run_snap_share          | 0.3895      | 443                  |
| OL    | pass_pro                | 0.9650      | 0                    |
| OL    | team_ybc                | 2.3720      | 759                  |
| OL    | team_pressure_rate      | 0.2402      | 612                  |
| OL    | snap_rate               | 0.7262      | 50                   |
| OL    | penalty_epa             | -0.0038     | 6636                 |
| DL    | pressures               | 0.0146      | 57                   |
| DL    | hurries                 | 0.0069      | 126                  |
| DL    | qb_hits                 | 0.0250      | 292                  |
| DL    | sacks                   | 0.0099      | 516                  |
| DL    | tfl                     | 0.0239      | 733                  |
| DL    | tackles                 | 0.0558      | 320                  |
| DL    | missed_tackle_rate      | 0.1187      | 400                  |
| DL    | penalty_epa             | -0.0024     | 12353                |
| LB    | pressures               | 0.0090      | 91                   |
| LB    | hurries                 | 0.0042      | 155                  |
| LB    | qb_hits                 | 0.0156      | 253                  |
| LB    | sacks                   | 0.0067      | 883                  |
| LB    | tfl                     | 0.0211      | 621                  |
| LB    | tackles                 | 0.0996      | 158                  |
| LB    | missed_tackle_rate      | 0.1067      | 1183                 |
| LB    | targets_allowed         | 0.0263      | 35                   |
| LB    | yards_allowed           | 0.1834      | 90                   |
| LB    | blitz_rate              | 0.0275      | 61                   |
| DB    | targets_allowed         | 0.0423      | 30                   |
| DB    | yards_allowed           | 0.3295      | 96                   |
| DB    | air_yards_allowed       | 0.2092      | 130                  |
| DB    | yac_allowed             | 0.1203      | 171                  |
| DB    | rating_allowed          | 87.3280     | 370                  |
| DB    | tackles                 | 0.0758      | 373                  |
| DB    | missed_tackle_rate      | 0.1125      | 188                  |
| DB    | blitz_rate              | 0.0075      | 65                   |
| DB    | penalty_epa             | -0.0041     | 3456                 |

Dropped (no data in 2016–18 or reliability ≤ 0): QB:time_to_throw, QB:aggressiveness, QB:qb_fault_sacks, QB:penalty_epa, RB:yac_oe, RB:penalty_epa, WR:created_per_target, WR:penalty_epa, TE:created_per_target, TE:penalty_epa, LB:penalty_epa, LB:rating_allowed, DB:ints, DB:passes_defended.

## C: replacement, kappa and role

Replacement per play (season value / forecast): QB -0.0142 / +0.0103, RB -0.0012 / +0.0012, WR +0.0080 / +0.0126, TE +0.0010 / +0.0013, OL -0.0001 / -0.0000, DL -0.0002 / -0.0002, LB -0.0003 / +0.0004, DB -0.0009 / -0.0000.

Kappa (weight on the window value) for 2026: QB 0.25, RB 0.25, WR 0.25, TE 0.25, OL 0.25, DL 0.25, LB 0.25, DB 0.25.

R5, expected plays next game, mean absolute error on 2016–18 by half-life (games): 1: 10.79, 2: 10.73, 3: 10.78, 5: 10.87, 100: 11.09. Chosen: 2.

## R6: the players Jack named (2026, through the latest game)

Old rank: the site's MS-067b board. Season: 2026 to date, box-score estimate (no 2026 lineups yet). Current: forecast quality above replacement × expected plays next game; ranked among players who played in one of their team's last 3 games.

| player             | group | old rank | 2026 games | 2026 plays | season WAR | season rank | quality /100 | expected plays | current pts/game | current rank | 2026 components (season points)                                                |
| ------------------ | ----- | -------- | ---------- | ---------- | ---------- | ----------- | ------------ | -------------- | ---------------- | ------------ | ------------------------------------------------------------------------------ |
| Jaxson Dart        | QB    | 6        | 2          | 76         | +0.16      | –           | +8.23        | 33             | +2.35            | –            | passing / routes +3.0; rushing (carries) +1.5                                  |
| Malik Willis       | QB    | 7        | 9          | 521        | +0.63      | 25          | +4.06        | 55             | +1.65            | 17           | passing / routes +12.7; rushing (carries) +4.2; pass protection / pocket -2.0  |
| Kyren Williams     | RB    | 3        | 14         | 605        | +0.14      | 12          | +2.70        | 36             | +0.93            | 10           | rushing (carries) +3.9; pass protection / pocket +0.5                          |
| Blake Corum        | RB    | 24       | 14         | 408        | +0.31      | 6           | +2.66        | 39             | +1.00            | 8            | rushing (carries) +9.4; pass protection / pocket +0.7                          |
| Emmett Johnson     | RB    | 4        | 13         | 345        | +0.12      | 16          | +0.91        | 31             | +0.25            | 26           | receiving (targets) +1.6; rushing (carries) +1.1; passing / routes +0.9        |
| Kenneth Walker III | RB    | 5        | 10         | 476        | +0.35      | 5           | +3.20        | 48             | +1.47            | 5            | rushing (carries) +8.7; passing / routes +1.2; pass protection / pocket +1.0   |
| Audric Estime      | RB    | 6        | 7          | 190        | +0.01      | –           | +1.09        | 26             | +0.25            | 25           | –                                                                              |
| Kenny Gainwell     | RB    | 7        | 11         | 266        | +0.05      | 33          | +0.33        | 23             | +0.05            | –            | rushing (carries) +1.0                                                         |
| Ty Johnson         | RB    | 8        | 12         | 208        | +0.10      | 18          | +2.14        | 18             | +0.37            | 19           | receiving (targets) +2.2; passing / routes +1.0                                |
| Samaje Perine      | RB    | 12       | 14         | 326        | +0.04      | 34          | +0.28        | 23             | +0.04            | 57           | passing / routes +0.6                                                          |
| Ray Davis          | RB    | 13       | 14         | 111        | -0.00      | –           | +0.96        | 6              | +0.05            | 53           | –                                                                              |
| Alec Pierce        | WR    | 22       | 2          | 49         | +0.03      | –           | +4.87        | 23             | +0.84            | –            | receiving (targets) +1.2                                                       |
| Darnell Washington | TE    | 29       | 14         | 576        | +0.08      | 34          | +1.04        | 41             | +0.37            | 30           | receiving (targets) +3.3                                                       |
| Dalton Kincaid     | TE    | 4        | 13         | 515        | +0.21      | 11          | +2.53        | 36             | +0.87            | 14           | receiving (targets) +7.6                                                       |
| Trey McBride       | TE    | 5        | 14         | 837        | +0.65      | 1           | +4.40        | 58             | +2.47            | 1            | receiving (targets) +22.9; run blocking / run game +0.8                        |
| Brock Bowers       | TE    | 6        | 10         | 499        | +0.55      | 2           | +4.13        | 45             | +1.80            | 4            | receiving (targets) +20.1; pass protection / pocket -0.6                       |
| Isaiah Likely      | TE    | 8        | 14         | 728        | +0.47      | 4           | +2.66        | 51             | +1.30            | 7            | receiving (targets) +16.6; run blocking / run game +0.7                        |
| Tucker Kraft       | TE    | 7        | 13         | 657        | +0.18      | 15          | +2.51        | 42             | +1.00            | 12           | receiving (targets) +6.8                                                       |
| Trent Williams     | OL    | 12       | 14         | 836        | +0.02      | 11          | +0.13        | 63             | +0.09            | 13           | run blocking / run game +0.8                                                   |
| Quenton Nelson     | OL    | 44       | 11         | 697        | +0.01      | 47          | +0.06        | 59             | +0.04            | 48           | –                                                                              |
| Penei Sewell       | OL    | 50       | 12         | 739        | +0.02      | 23          | +0.14        | 48             | +0.07            | 20           | –                                                                              |
| O'Cyrus Torrence   | OL    | 1        | 14         | 938        | +0.04      | 2           | +0.20        | 65             | +0.13            | 3            | run blocking / run game +0.9                                                   |
| Patrick Mahomes    | QB    | 5        | 13         | 820        | +2.17      | 7           | +13.15       | 64             | +7.70            | 3            | passing / routes +57.7; rushing (carries) +6.0; pass protection / pocket +0.9  |
| Josh Allen         | QB    | 2        | 14         | 931        | +3.62      | 1           | +15.03       | 65             | +9.06            | 1            | passing / routes +93.6; rushing (carries) +19.2; pass protection / pocket +1.2 |

## 2026 leaders

**QB.** Season WAR: Josh Allen 3.62, Brock Purdy 3.49, Dak Prescott 3.41, Joe Burrow 2.43, Jordan Love 2.36, Trevor Lawrence 2.33, Patrick Mahomes 2.17, Jared Goff 1.84, Bryce Young 1.67, Drake Maye 1.66.  
Current points per game: Josh Allen +9.06, Brock Purdy +7.82, Patrick Mahomes +7.70, Dak Prescott +5.96, Jordan Love +5.43, Baker Mayfield +5.36, Joe Burrow +4.43, Trevor Lawrence +4.14, Jayden Daniels +3.38, Justin Herbert +3.33.

**RB.** Season WAR: Chuba Hubbard 0.77, Jahmyr Gibbs 0.68, James Cook 0.48, Christian McCaffrey 0.45, Kenneth Walker III 0.35, Blake Corum 0.31, Bucky Irving 0.26, Bijan Robinson 0.23, Jaylen Warren 0.19, Javonte Williams 0.18.  
Current points per game: Jahmyr Gibbs +1.87, Christian McCaffrey +1.63, Chuba Hubbard +1.58, James Cook +1.47, Kenneth Walker III +1.47, Derrick Henry +1.33, Jonathan Taylor +1.04, Blake Corum +1.00, Bijan Robinson +0.94, Kyren Williams +0.93.

**WR.** Season WAR: Jaxon Smith-Njigba 1.60, Ja'Marr Chase 1.15, CeeDee Lamb 1.01, Amon-Ra St. Brown 0.98, Chris Olave 0.87, Christian Watson 0.76, Tee Higgins 0.74, Justin Jefferson 0.72, Drake London 0.70, Zay Flowers 0.70.  
Current points per game: Ja'Marr Chase +3.58, Jaxon Smith-Njigba +3.40, Amon-Ra St. Brown +2.77, CeeDee Lamb +2.72, Tee Higgins +2.62, Nico Collins +2.46, Justin Jefferson +2.21, DeVonta Smith +2.08, George Pickens +2.06, Chris Olave +2.00.

**TE.** Season WAR: Trey McBride 0.65, Brock Bowers 0.55, George Kittle 0.51, Isaiah Likely 0.47, Travis Kelce 0.47, Harold Fannin Jr. 0.44, Sam LaPorta 0.40, T.J. Hockenson 0.34, Hunter Henry 0.29, Tommy Tremble 0.28.  
Current points per game: Trey McBride +2.47, George Kittle +2.46, Sam LaPorta +1.99, Brock Bowers +1.80, Travis Kelce +1.76, T.J. Hockenson +1.39, Isaiah Likely +1.30, Dalton Schultz +1.14, Harold Fannin Jr. +1.13, Hunter Henry +1.07.

**OL.** Season WAR: Connor McGovern 0.04, O'Cyrus Torrence 0.04, Jake Brendel 0.03, Joe Thuney 0.03, Spencer Brown 0.03, Alaric Jackson 0.03, Kevin Dotson 0.03, Jonah Jackson 0.03, Darnell Wright 0.03, Garrett Bradbury 0.02.  
Current points per game: Joe Thuney +0.14, Connor McGovern +0.13, O'Cyrus Torrence +0.13, Kevin Zeitler +0.13, Tyler Linderbaum +0.11, Spencer Brown +0.10, Kevin Dotson +0.10, Jake Brendel +0.10, Steve Avila +0.09, Alaric Jackson +0.09.

**DL.** Season WAR: Will Anderson Jr. 0.11, George Karlaftis 0.10, Quinnen Williams 0.10, Maxx Crosby 0.08, Aidan Hutchinson 0.07, Zach Allen 0.07, Josh Hines-Allen 0.07, Leonard Williams 0.07, Jeffery Simmons 0.07, Travon Walker 0.06.  
Current points per game: Chris Jones +0.47, George Karlaftis +0.43, Quinnen Williams +0.35, Will Anderson Jr. +0.34, Ed Oliver +0.34, Calais Campbell +0.33, Zach Allen +0.29, Montez Sweat +0.28, Leonard Williams +0.27, Nick Bosa +0.27.

**LB.** Season WAR: Alex Singleton 0.13, Eric Wilson 0.13, Nick Bolton 0.13, Fred Warner 0.11, Sonny Styles 0.11, Zack Baun 0.11, Blake Cashman 0.10, Nakobe Dean 0.10, Arvell Reese 0.10, Frankie Luvu 0.10.  
Current points per game: Nick Bolton +0.50, Blake Cashman +0.49, Roquan Smith +0.46, Eric Wilson +0.41, Ernest Jones +0.40, DeMarcus Lawrence +0.37, Greg Rousseau +0.35, Andrew Van Ginkel +0.33, Khalil Mack +0.32, Fred Warner +0.32.

**DB.** Season WAR: Denzel Ward 0.28, Julian Love 0.24, Xavier McKinney 0.19, Devon Witherspoon 0.17, Jalen Ramsey 0.17, Tre'von Moehrig 0.17, Zyon McCollum 0.16, Grant Delpit 0.16, Trent McDuffie 0.16, Byron Murphy 0.15.  
Current points per game: Kyle Hamilton +1.08, Christian Benford +0.77, Julian Love +0.73, Denzel Ward +0.73, Grant Delpit +0.72, Byron Murphy +0.72, Quinyon Mitchell +0.69, Derek Stingley Jr. +0.62, Jalen Pitre +0.58, Carlton Davis III +0.56.

## 2025 season WAR leaders (lineups)

- **QB:** Josh Allen 4.81, Drake Maye 4.61, Patrick Mahomes 4.50, Jordan Love 3.99, Bo Nix 3.63, Baker Mayfield 3.61, Matthew Stafford 3.07, Caleb Williams 3.06
- **RB:** Christian McCaffrey 1.14, Kyren Williams 1.10, Jonathan Taylor 0.97, Bijan Robinson 0.79, James Cook 0.71, Derrick Henry 0.70, De'Von Achane 0.69, Kenneth Walker III 0.61
- **WR:** Puka Nacua 2.78, Jaxon Smith-Njigba 2.27, George Pickens 1.71, Ja'Marr Chase 1.41, Amon-Ra St. Brown 1.23, DeVonta Smith 1.19, Stefon Diggs 1.08, Jameson Williams 1.00
- **TE:** Trey McBride 1.87, Dalton Schultz 1.07, George Kittle 0.86, Colston Loveland 0.86, Juwan Johnson 0.76, Hunter Henry 0.73, Dallas Goedert 0.73, Travis Kelce 0.71
- **OL:** O'Cyrus Torrence 0.07, David Edwards 0.06, Coleman Shelton 0.06, Steve Avila 0.06, Joe Thuney 0.06, Connor McGovern 0.06, Ronnie Stanley 0.06, Alaric Jackson 0.05
- **DL:** Leonard Williams 0.23, Chris Jones 0.22, George Karlaftis 0.19, Jared Verse 0.18, Danielle Hunter 0.16, Mason Graham 0.15, Aidan Hutchinson 0.15, Jalen Redmond 0.14
- **LB:** Demario Davis 0.34, Ernest Jones 0.32, DeMarcus Lawrence 0.31, Drake Thomas 0.30, Roquan Smith 0.29, Zack Baun 0.29, Blake Cashman 0.28, Azeez Al-Shaair 0.28
- **DB:** Kamari Lassiter 0.57, Derek Stingley Jr. 0.56, Calen Bullock 0.50, Cooper DeJean 0.46, Christian Gonzalez 0.44, Jalen Pitre 0.43, Quinyon Mitchell 0.43, Grant Delpit 0.42

## Deviations

- The QB time-to-throw and aggressiveness features use `ngs_pass_att` as their denominator (the design wrote `ngs_att`, which MS-067's frame already uses for rushing attempts). Same quantity, renamed.
- `drops` is PFR's count from 2018 and FTN's before (PFR starts in 2018).
- Box-score models for season values of 2016–18 are fitted on 2018–19 (the design's 'seasons before the one predicted' is empty for them); these seasons enter only R3 and R4.
