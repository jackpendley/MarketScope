# MS-158: the market's price of a player, timed

_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms158.py` (0a07bbf) with Amendment A (`design_ms158a.py`) before any move was computed. Code a43cd85. Pinnacle's fair home margin from each snapshot's line and no-vig price (The Odds API paid history, 2020–24, local; no price is shown). Values: MS-106 via MS-114's value history. Model estimates._

## Rules

- **M1:** the open-to-close move against MS-114's news N (value lost since the previous game, home minus away). A market that prices players as our values do has b = −1; the opener is Sunday evening, after the previous game, so news from that game already known then is in the opener.
- **M2:** the move in the last 100 minutes against the surprise the inactive list resolves (inactive minus the final report's P(miss), times value).

| rule | discovery b (2020–22)                | Holm p | confirmation b (2023–24)             | market scale −b | 1 inside? | claim |
| ---- | ------------------------------------ | ------ | ------------------------------------ | --------------- | --------- | ----- |
| M1   | -0.323 (-0.454 to -0.223), 790 games | 0.000  | -0.181 (-0.255 to -0.109), 538 games | 0.18            | no        | yes   |
| M2   | -0.097 (-0.160 to -0.048), 838 games | 0.000  | -0.005 (-0.066 to +0.055), 570 games | 0.01            | no        | no    |

## Where the week's news is priced (reported)

| window                             | slope on N (2020–24)                  | share of open-to-close |
| ---------------------------------- | ------------------------------------- | ---------------------- |
| open → final report                | -0.188 (-0.243 to -0.136), 1216 games | 71%                    |
| final report (−30 min to +3 h)     | -0.016 (-0.027 to -0.004), 1198 games | 6%                     |
| weekend, to 100 min before kickoff | -0.073 (-0.121 to -0.033), 1207 games | 27%                    |
| inactive list, last 100 minutes    | -0.023 (-0.044 to -0.007), 1328 games | 9%                     |

## Robustness (b on the open-to-close move; M2's row on the inactive window)

| variant                                           | b                                     |
| ------------------------------------------------- | ------------------------------------- |
| Pinnacle, 2020–24 pooled                          | -0.267 (-0.337 to -0.202), 1328 games |
| DraftKings, 2020–24 pooled                        | -0.350 (-0.441 to -0.273), 1328 games |
| without QB news                                   | -0.349 (-0.454 to -0.248), 1328 games |
| N capped at ±5                                    | -0.358 (-0.428 to -0.286), 1328 games |
| 2020–21 (10–20 minute snapshots)                  | -0.283 (-0.440 to -0.169), 522 games  |
| 2022–24 (15-minute snapshots)                     | -0.252 (-0.327 to -0.189), 806 games  |
| registered fixed line, games keeping it (labeled) | -0.013 (-0.083 to +0.044), 318 games  |
| inactive list: DraftKings                         | -0.067 (-0.125 to -0.025), 1408 games |

Games with a move: open to close 1408, A 1296, B 1278, C 1287, D 1408; at the fixed opening line 347. A window is missing when the book had no snapshot in the 60 minutes before its boundary or no report time exists.
