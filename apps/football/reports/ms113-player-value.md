# MS-113 player value 3.0: results

_Pre-registered in `ratings/design_ms113.py` (24343a3) before any value was computed; plan in `docs/PLAYER_VALUE.md` §8. Code e859e0e. Values are model estimates in EPA points. Derived from FTN Data via nflverse (2023–25 lineups, CC-BY-SA 4.0) and from NFL Big Data Bowl data (NGS tracking, PFF charting) via Kaggle (non-commercial, ADR-129)._

## Decision

- **R1, team reconstruction (rule Δ ≤ 0):** Δ MSE +0.00002 (season blocks -0.00011 to +0.00018), 3804 team-games 2020–2026. Fails.
- **R4, All-Pro + Pro Bowl panel (rule Δ ≥ 0):** mean percentile 0.814 vs MS-106 0.814, Δ +0.000 (-0.008 to +0.008), 884 player-seasons. Passes.
- **O1, OL stability (rule ≥ MS-106):** year-to-year r 0.28 (individual values) vs 0.33; with the line share 0.28. Fails.
- **O2, held-out charted protection (rule > MS-106):** Spearman +0.127 vs +0.280 (293 lineman-seasons, 2021 and 2023–25, each source's seasons scored by a prior fitted on the other source). Fails.
- **Outcome:** the site keeps MS-106; MS-113 is a published result.

## R1 by season (MS-113 forecast quality vs MS-106's)

| season | games | mse_new | mse_old | delta    | fixed_new | fixed_old |
| ------ | ----- | ------- | ------- | -------- | --------- | --------- |
| 2020   | 538   | 0.03895 | 0.03910 | -0.00015 | 0.04287   | 0.04174   |
| 2021   | 570   | 0.03846 | 0.03862 | -0.00016 | 0.05084   | 0.04880   |
| 2022   | 568   | 0.03065 | 0.03080 | -0.00015 | 0.04370   | 0.04114   |
| 2023   | 570   | 0.03973 | 0.03942 | 0.00031  | 0.05674   | 0.05333   |
| 2024   | 570   | 0.03956 | 0.03945 | 0.00011  | 0.05115   | 0.04857   |
| 2025   | 570   | 0.04396 | 0.04406 | -0.00009 | 0.06231   | 0.05896   |
| 2026   | 418   | 0.02581 | 0.02547 | 0.00035  | 0.04443   | 0.03949   |

### Fitted coefficients (b = 1, c = −1 is the points scale; J3 calibrates 2026 by these)

| season | values | a      | b      | c      |
| ------ | ------ | ------ | ------ | ------ |
| 2020   | q      | -0.081 | +0.848 | -1.275 |
| 2020   | q_old  | -0.071 | +0.823 | -1.273 |
| 2021   | q      | -0.074 | +0.982 | -1.697 |
| 2021   | q_old  | -0.063 | +0.970 | -1.688 |
| 2022   | q      | -0.084 | +1.041 | -1.702 |
| 2022   | q_old  | -0.074 | +1.041 | -1.709 |
| 2023   | q      | -0.081 | +0.996 | -1.720 |
| 2023   | q_old  | -0.071 | +0.999 | -1.717 |
| 2024   | q      | -0.088 | +0.993 | -1.725 |
| 2024   | q_old  | -0.079 | +1.009 | -1.723 |
| 2025   | q      | -0.091 | +1.002 | -1.669 |
| 2025   | q_old  | -0.083 | +1.027 | -1.657 |
| 2026   | q      | -0.086 | +0.952 | -1.859 |
| 2026   | q_old  | -0.077 | +0.971 | -1.849 |

## R3 / O1: year-to-year correlation of season value per play

| group | MS-113 | MS-106 |
| ----- | ------ | ------ |
| QB    | +0.58  | +0.58  |
| RB    | +0.30  | +0.32  |
| WR    | +0.41  | +0.40  |
| TE    | +0.39  | +0.46  |
| OL    | +0.28  | +0.33  |
| DL    | +0.30  | +0.30  |
| LB    | +0.27  | +0.27  |
| DB    | +0.25  | +0.25  |
| K     | –      | –      |
| P     | –      | –      |

## R4 by group (mean percentile by season WAR)

| group | n   | ms113 | ms106 | without_line_share |
| ----- | --- | ----- | ----- | ------------------ |
| DB    | 157 | 0.852 | 0.852 | 0.852              |
| DL    | 121 | 0.820 | 0.821 | 0.820              |
| LB    | 144 | 0.784 | 0.781 | 0.784              |
| OL    | 194 | 0.763 | 0.753 | 0.765              |
| QB    | 60  | 0.855 | 0.859 | 0.855              |
| RB    | 81  | 0.754 | 0.768 | 0.754              |
| TE    | 41  | 0.873 | 0.896 | 0.873              |
| WR    | 86  | 0.906 | 0.904 | 0.906              |

All-Pro only: 0.856 vs 0.858 (472).

## E/F: penalties

Cross-validation on 2016–18 with the directional classes; then F2's empirical-Bayes penalty for OL and TE pass protection where charted data supports it.

| class     | cross-validated | used    |
| --------- | --------------- | ------- |
| PR:off:QB | 300             | 300     |
| PR:off:RB | 300             | 300     |
| PR:off:TE | 1000            | 1000    |
| PR:off:OL | 30000           | 367.225 |
| PR:def:DL | 1000            | 1000    |
| PR:def:LB | 3000            | 3000    |
| PR:def:DB | 30000           | 30000   |
| PR:unit   | 300             | 300     |
| PE:off:QB | 100             | 100     |
| PE:off:RB | 3000            | 3000    |
| PE:off:WR | 10000           | 10000   |
| PE:off:TE | 30000           | 30000   |
| PE:tgt:RB | 300             | 300     |
| PE:tgt:WR | 100             | 100     |
| PE:tgt:TE | 100             | 100     |
| PE:def:LB | 30000           | 30000   |
| PE:def:DB | 3000            | 3000    |
| PE:unit   | 3000            | 3000    |
| RU:off:QB | 30000           | 30000   |
| RU:off:RB | 30000           | 30000   |
| RU:off:WR | 1000            | 1000    |
| RU:off:TE | 3000            | 3000    |
| RU:off:OL | 30000           | 30000   |
| RU:dir:OL | 100             | 100     |
| RU:dir:TE | 30              | 30      |
| RU:car:QB | 30              | 30      |
| RU:car:RB | 300             | 300     |
| RU:car:WR | 30              | 30      |
| RU:car:TE | 100             | 100     |
| RU:def:DL | 3000            | 3000    |
| RU:def:LB | 1000            | 1000    |
| RU:def:DB | 30000           | 30000   |
| RU:unit   | 10000           | 10000   |

F2 (charted pass protection): OL: 293 players, split-half reliability 0.65, tau 0.0226, lambda 367 (applied: True); TE: 0 players, split-half reliability nan, tau 0.0000, lambda nan (applied: False).

Designed runs with a direction: 132342 of 133489.

## G: line units

Line shares (G2): protection 0.696 of charted pressures are charged to linemen; run 0.839 of responsibility weight.

### 2025 line values (points over the season; top 8 and the named lines)

| rank | team | line value | protection unit | run unit | individual linemen |
| ---- | ---- | ---------- | --------------- | -------- | ------------------ |
| 1    | BUF  | +67.1      | +2.6            | +0.4     | +64.9              |
| 2    | LA   | +61.4      | +1.3            | +0.6     | +60.0              |
| 3    | SF   | +47.1      | +2.1            | +0.2     | +45.4              |
| 4    | PIT  | +40.9      | +2.9            | +0.4     | +38.6              |
| 5    | IND  | +39.0      | -0.5            | +0.4     | +39.0              |
| 6    | CHI  | +38.0      | +1.9            | +0.1     | +36.6              |
| 7    | DEN  | +31.3      | -4.0            | -0.0     | +34.1              |
| 8    | JAX  | +26.7      | -1.0            | +0.1     | +27.2              |
| 9    | DET  | +26.5      | +1.0            | -0.3     | +26.0              |
| 15   | PHI  | +17.0      | -1.2            | -0.0     | +17.9              |

## H, I, J

- **H2, TE route rate:** leave-one-out r 0.533 on 45 rookie TE-seasons (BDB 2027 edition, 2023–25).
- **I, special teams:** half-reliability attempts k = K 45, P 59, RET 431; replacement per attempt K -0.036, P -0.042.
- **J1, kappa against the rest of the season (2026):** QB 0.25, RB 0.25, WR 0.25, TE 0.25, OL 0.25, DL 0.25, LB 0.25, DB 0.25.
- **J3, calibration for 2026:** offense × 0.95, defense × 1.86.
- **J5, garbage-time weights:** R1 Δ +0.00001 (-0.00010 to +0.00013) against MS-113 without them: not adopted.
- **J6, charted coverage:** dropped by Amendment A (no remaining source names a coverage matchup).

### J2: pressure flags by season (points = flag × cost, comparable across the seam)

| season | source | flag rate | cost per flag | flag rate x cost | PFR pressure rate |
| ------ | ------ | --------- | ------------- | ---------------- | ----------------- |
| 2016   | NGS    | 0.247     | 0.201         | 0.0495           | –                 |
| 2017   | NGS    | 0.245     | 0.177         | 0.0434           | –                 |
| 2018   | NGS    | 0.312     | 0.262         | 0.0818           | 0.252             |
| 2019   | NGS    | 0.292     | 0.219         | 0.0642           | 0.238             |
| 2020   | NGS    | 0.291     | 0.306         | 0.0890           | 0.237             |
| 2021   | NGS    | 0.285     | 0.249         | 0.0710           | 0.237             |
| 2022   | NGS    | 0.291     | 0.243         | 0.0709           | 0.217             |
| 2023   | FTN    | 0.293     | 0.694         | 0.2032           | 0.216             |
| 2024   | FTN    | 0.310     | 0.616         | 0.1912           | 0.224             |
| 2025   | FTN    | 0.297     | 0.715         | 0.2120           | 0.229             |

### J7 (exploratory): sacks and QB hits by defenders listed at a side, 2025–26

| season | listed               | sacks and hits |
| ------ | -------------------- | -------------- |
| 2025   | not listed at a side | 2440           |
| 2025   | LDE                  | 1191           |
| 2025   | RDE                  | 1061           |
| 2026   | not listed at a side | 2357           |
| 2026   | LDE                  | 779            |
| 2026   | RDE                  | 708            |

## Named players

| player             | group | 2025 WAR | 2025 parts                                                                           | 2026 season WAR | 2026 season rank | current pts/game | current rank |
| ------------------ | ----- | -------- | ------------------------------------------------------------------------------------ | --------------- | ---------------- | ---------------- | ------------ |
| Trent Williams     | OL    | +0.20    | pass protection / pocket +6.5                                                        | +0.08           | 16               | +0.29            | 30           |
| Quenton Nelson     | OL    | +0.45    | pass protection / pocket +8.8; aimed runs (blocking) +6.0                            | +0.07           | 22               | +0.46            | 13           |
| Penei Sewell       | OL    | +0.20    | aimed runs (blocking) +4.8; pass protection / pocket +1.4                            | +0.05           | 36               | +0.26            | 37           |
| O'Cyrus Torrence   | OL    | +0.58    | aimed runs (blocking) +10.8; pass protection / pocket +8.5; penalties +0.5           | +0.15           | 2                | +0.61            | 4            |
| Garett Bolles      | OL    | +0.26    | aimed runs (blocking) +5.5; pass protection / pocket +3.2                            | +0.02           | 73               | +0.03            | 109          |
| Quinn Meinerz      | OL    | +0.38    | pass protection / pocket +11.0; aimed runs (blocking) +1.6                           | +0.09           | 14               | +0.30            | 29           |
| Dion Dawkins       | OL    | +0.02    | –                                                                                    | +0.03           | 54               | -0.01            | 158          |
| Joe Thuney         | OL    | +0.44    | pass protection / pocket +9.9; aimed runs (blocking) +4.5; penalties +0.5            | +0.01           | 89               | +0.46            | 14           |
| Darnell Washington | TE    | +0.42    | aimed runs (blocking) +10.8; receiving (targets) +7.1; pass protection / pocket +1.0 | -0.07           | 51               | +0.51            | 26           |
| Dalton Kincaid     | TE    | +0.62    | receiving (targets) +23.5; aimed runs (blocking) +0.8                                | +0.07           | 11               | +0.70            | 16           |
| Trey McBride       | TE    | +1.82    | receiving (targets) +66.9; aimed runs (blocking) +6.8; pass protection / pocket +1.0 | +0.45           | 1                | +2.48            | 1            |
| Brock Bowers       | TE    | +0.48    | receiving (targets) +23.5; aimed runs (blocking) +1.2; run blocking / run game -1.0  | +0.42           | 2                | +1.56            | 5            |
| Isaiah Likely      | TE    | +0.19    | aimed runs (blocking) +6.7; receiving (targets) +4.1; run blocking / run game +0.7   | +0.28           | 5                | +1.39            | 6            |
| Tucker Kraft       | TE    | +0.57    | receiving (targets) +17.1; aimed runs (blocking) +6.1; run blocking / run game +0.7  | +0.01           | 20               | +0.99            | 9            |
| George Kittle      | TE    | +0.77    | receiving (targets) +29.1; aimed runs (blocking) +2.9; run blocking / run game +1.6  | +0.35           | 3                | +2.47            | 2            |
| Kyren Williams     | RB    | +0.96    | rushing (carries) +18.1; pass protection / pocket +5.6; receiving (targets) +5.2     | +0.13           | 12               | +0.80            | 9            |
| Blake Corum        | RB    | +0.28    | rushing (carries) +11.2; receiving (targets) -0.9                                    | +0.27           | 6                | +0.83            | 8            |
| Puka Nacua         | WR    | +2.74    | receiving (targets) +96.3; rushing (carries) +4.0; run blocking / run game +3.6      | +0.43           | 20               | +4.30            | –            |

## 2025 season WAR leaders (lineups)

- **QB:** Drake Maye 4.62, Josh Allen 4.60, Patrick Mahomes 4.36, Jordan Love 3.87, Baker Mayfield 3.56, Bo Nix 3.47, Caleb Williams 3.01, Dak Prescott 2.89, Justin Herbert 2.83, Trevor Lawrence 2.82
- **RB:** Christian McCaffrey 0.98, Kyren Williams 0.96, Bijan Robinson 0.79, Jonathan Taylor 0.79, De'Von Achane 0.67, Derrick Henry 0.60, Kenneth Walker III 0.53, Jahmyr Gibbs 0.49, James Cook 0.49, D'Andre Swift 0.49
- **WR:** Puka Nacua 2.74, Jaxon Smith-Njigba 2.23, George Pickens 1.70, Ja'Marr Chase 1.42, Amon-Ra St. Brown 1.21, DeVonta Smith 1.18, Stefon Diggs 1.09, Jameson Williams 0.97, Tee Higgins 0.96, Alec Pierce 0.92
- **TE:** Trey McBride 1.82, Colston Loveland 0.97, Dalton Schultz 0.91, George Kittle 0.77, AJ Barner 0.75, Juwan Johnson 0.75, Hunter Henry 0.72, Kyle Pitts 0.68, Dallas Goedert 0.66, Travis Kelce 0.62
- **OL:** Connor McGovern 0.65, O'Cyrus Torrence 0.58, Steve Avila 0.50, Coleman Shelton 0.46, Ezra Cleveland 0.45, Quenton Nelson 0.45, Joe Thuney 0.44, Robert Hainsey 0.40, Quinn Meinerz 0.38, Drew Dalman 0.37
- **DL:** Leonard Williams 0.23, Chris Jones 0.22, George Karlaftis 0.19, Jared Verse 0.18, Mason Graham 0.15, Maxx Crosby 0.15, Danielle Hunter 0.15, Aidan Hutchinson 0.14, Kobie Turner 0.14, Travon Walker 0.13
- **LB:** Demario Davis 0.34, Ernest Jones 0.32, DeMarcus Lawrence 0.31, Roquan Smith 0.30, Zack Baun 0.30, Drake Thomas 0.29, Nate Landman 0.28, Jack Gibbens 0.28, Blake Cashman 0.27, Azeez Al-Shaair 0.26
- **DB:** Kamari Lassiter 0.57, Derek Stingley Jr. 0.56, Calen Bullock 0.50, Cooper DeJean 0.46, Christian Gonzalez 0.44, Jalen Pitre 0.43, Quinyon Mitchell 0.43, Marcus Jones 0.43, Grant Delpit 0.42, Devon Witherspoon 0.38
- **K:** Ka'imi Fairbairn 0.31, Will Reichard 0.30, Brandon Aubrey 0.25, Eddy Pineiro 0.23, Jason Myers 0.22, Nick Folk 0.21, Cameron Dicker 0.20, Cam Little 0.18, Chris Boswell 0.16, Riley Patterson 0.15
- **P:** Austin McNamara 0.32, Logan Cooke 0.25, Michael Dickson 0.24, Tress Way 0.24, Jake Bailey 0.20, Ryan Rehkow 0.19, Corliss Waitman 0.19, Jordan Stout 0.18, Braden Mann 0.18, Daniel Whelan 0.17

## 2026 leaders (season to date, box-score estimate)

- **QB:** Josh Allen 3.53, Brock Purdy 3.44, Dak Prescott 3.36, Joe Burrow 2.42, Jordan Love 2.33, Trevor Lawrence 2.30, Patrick Mahomes 2.13, Jared Goff 1.79, Bryce Young 1.67, Drake Maye 1.65
- **RB:** Chuba Hubbard 0.70, Jahmyr Gibbs 0.62, Christian McCaffrey 0.42, James Cook 0.42, Kenneth Walker III 0.32, Blake Corum 0.27, Bucky Irving 0.24, Bijan Robinson 0.21, Jaylen Warren 0.18, Javonte Williams 0.15
- **WR:** Jaxon Smith-Njigba 1.58, Ja'Marr Chase 1.15, CeeDee Lamb 1.01, Amon-Ra St. Brown 0.97, Chris Olave 0.86, Christian Watson 0.76, Tee Higgins 0.73, Justin Jefferson 0.72, Drake London 0.70, Zay Flowers 0.70
- **TE:** Trey McBride 0.45, Brock Bowers 0.42, George Kittle 0.35, Travis Kelce 0.31, Isaiah Likely 0.28, Harold Fannin Jr. 0.22, Sam LaPorta 0.21, T.J. Hockenson 0.21, Hunter Henry 0.15, Tommy Tremble 0.12
- **OL:** Connor McGovern 0.16, O'Cyrus Torrence 0.15, Kevin Dotson 0.13, Tristan Wirfs 0.11, Darnell Wright 0.11, Tyler Guyton 0.11, Spencer Brown 0.11, Alaric Jackson 0.10, Luke Wattenberg 0.10, Blake Miller 0.10
- **DL:** Will Anderson Jr. 0.11, George Karlaftis 0.10, Quinnen Williams 0.09, Maxx Crosby 0.08, Aidan Hutchinson 0.07, Zach Allen 0.07, Josh Hines-Allen 0.07, Leonard Williams 0.07, Jeffery Simmons 0.06, Travon Walker 0.06
- **LB:** Alex Singleton 0.13, Eric Wilson 0.13, Nick Bolton 0.13, Fred Warner 0.11, Zack Baun 0.11, Sonny Styles 0.11, Nakobe Dean 0.10, Blake Cashman 0.10, Jordyn Brooks 0.10, Drue Tranquill 0.10
- **DB:** Denzel Ward 0.27, Julian Love 0.24, Xavier McKinney 0.19, Devon Witherspoon 0.17, Jalen Ramsey 0.17, Tre'von Moehrig 0.17, Zyon McCollum 0.16, Grant Delpit 0.16, Trent McDuffie 0.16, Nick Emmanwori 0.15
- **K:** Ka'imi Fairbairn 0.26, Evan McPherson 0.25, Cam Little 0.24, Tyler Bass 0.20, Will Reichard 0.18, Spencer Shrader 0.18, Chase McLaughlin 0.16, Matt Gay 0.16, Jake Elliott 0.14, Joey Slye 0.14
- **P:** Michael Dickson 0.21, Corey Bojorquez 0.18, Braden Mann 0.18, Tory Taylor 0.15, Cameron Johnston 0.14, Tress Way 0.13, Logan Cooke 0.12, Jeremy Crawshaw 0.12, Corliss Waitman 0.12, Sam Martin 0.11

## Implementation notes

- Field goals use MS-066's make-by-distance logistic (points over expected, 3 × (made − p)); extra points use made minus the season's rate. The design's wording was 'EPA minus expected EPA'; this is the same idea on the points scale MS-066 already validated.
- K and P current value is the season's shrunk points per game above replacement (the design defines no forecast for them).
- 2026 box-score value intervals use each group's 2025 SD of (lineup value − box-score value), scaled by plays.
- R1 is unchanged by J3: R1 refits its own coefficients, so calibration only affects published current values.
