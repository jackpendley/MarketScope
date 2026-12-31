# Pinnacle alone, or averaged with the exchanges, on game day (MS-176)

_Generated 2026-12-31 18:02 UTC · commit `c56313e` · reproduce with `marketscope_research.sharp_average`._

Rules: `research/PREREGISTRATION.md`, Addendum BO, question 2. Weeks 1–9 of 2026, 136 games, Pinnacle's main line when Novig and Kalshi are open on it too. The target is the average last price of nine other books, so no candidate is its own target. A miss is in percentage points; "closer" is Pinnacle's squared miss less the other's, above zero when the other is better. 95% intervals resample games. One half-season, so nothing changes from this alone. **Analysis, not betting advice.**

## 3 hours before kickoff

|                                | Lines | Games | Typical miss, Pinnacle | Typical miss, this | How much closer (95%)  |
| ------------------------------ | ----- | ----- | ---------------------- | ------------------ | ---------------------- |
| **Pinnacle, Novig and Kalshi** | 258   | 136   | 0.95                   | 0.87               | +0.13 (+0.06 to +0.21) |
| Moneyline                      | 136   | 136   | 0.92                   | 0.86               | +0.09 (+0.01 to +0.19) |
| Spreads                        | 63    | 63    | 0.91                   | 0.83               | +0.14 (+0.00 to +0.28) |
| Totals                         | 59    | 59    | 1.05                   | 0.94               | +0.22 (+0.05 to +0.40) |
| Novig alone                    | 258   | 136   | 0.95                   | 0.87               | +0.13 (+0.02 to +0.26) |
| Kalshi alone                   | 258   | 136   | 0.95                   | 1.01               | -0.12 (-0.25 to +0.00) |
| Pinnacle and Novig             | 258   | 136   | 0.95                   | 0.86               | +0.16 (+0.10 to +0.22) |
| Pinnacle and Kalshi            | 258   | 136   | 0.95                   | 0.91               | +0.07 (+0.01 to +0.14) |

## Other times

|                | Lines | Games | Typical miss, Pinnacle | Typical miss, this | How much closer (95%)  |
| -------------- | ----- | ----- | ---------------------- | ------------------ | ---------------------- |
| 6 hours before | 266   | 135   | 1.25                   | 1.13               | +0.29 (+0.19 to +0.40) |
| 3 hours before | 258   | 136   | 0.95                   | 0.87               | +0.13 (+0.06 to +0.21) |
| 1 hour before  | 259   | 136   | 0.82                   | 0.70               | +0.19 (+0.12 to +0.26) |

## If a candidate is its own target

Shown only to size the unfairness.

|                                                | Lines | Games | Typical miss, Pinnacle | Typical miss, this | How much closer (95%)  |
| ---------------------------------------------- | ----- | ----- | ---------------------- | ------------------ | ---------------------- |
| Target: Pinnacle's own last price              | 258   | 136   | 1.75                   | 1.68               | +0.26 (+0.10 to +0.41) |
| Target: the three-way average's own last price | 258   | 136   | 1.51                   | 1.40               | +0.30 (+0.18 to +0.44) |

## Against actual results

Log loss, Pinnacle less the average, in thousandths: +0.20 (-0.81 to +1.22) on 257 lines. Above zero favors the average.

## Polymarket, moneylines only (research, never on the site)

|                                  | Lines | Games | Typical miss, Pinnacle | Typical miss, this | How much closer (95%)  |
| -------------------------------- | ----- | ----- | ---------------------- | ------------------ | ---------------------- |
| Polymarket alone                 | 136   | 136   | 0.92                   | 0.88               | +0.07 (-0.11 to +0.30) |
| All four averaged                | 136   | 136   | 0.92                   | 0.85               | +0.12 (+0.01 to +0.23) |
| The three without it, same lines | 136   | 136   | 0.92                   | 0.86               | +0.09 (+0.01 to +0.19) |
