# Early totals on 2026, with exact times (MS-108)

_Generated 2026-12-22 14:18 UTC · commit `568c081` · reproduce with `marketscope_research.run_early_totals`._

Pre-registered in `research/PREREGISTRATION.md`, Addendum AI, before any 2026 result for this rule was computed. Values are per unit at the real price, against Pinnacle's no-vig closing total. Intervals: 5,000 game bootstrap resamples, seed 2026. **Analysis, not betting advice.**

**Sample:** 224 final games. Move model: -0.379 +0.153 × (model total − line), fitted on 2209 games of 2017–24.

| Test             | Bets | Value at the close (95%) | p     | Verdict                           |
| ---------------- | ---- | ------------------------ | ----- | --------------------------------- |
| AI-1, the opener | 58   | +0.49% (-3.57 to +4.58)  | 0.811 | inconclusive (58 bets, 60 needed) |
| AI-2, Tuesday    | 59   | -3.49% (-5.43 to -1.51)  | 0.000 | inconclusive (59 bets, 60 needed) |

## AI-1, the opener

| Bets                                  | Count | Value at the close      | Points gained | Actual result              |
| ------------------------------------- | ----- | ----------------------- | ------------- | -------------------------- |
| All bets (registered)                 | 58    | +0.49% (-3.57 to +4.58) | +0.78         | -4.60% (-27.77 to +18.69)  |
| Predicted move 1.0 or more            | 1     | –                       | +1.50         | –                          |
| Every game, any size                  | 223   | -0.67% (-2.67 to +1.35) | +0.65         | -0.24% (-12.26 to +12.26)  |
| Overs                                 | 1     | –                       | +1.00         | –                          |
| Unders                                | 57    | +0.50% (-3.63 to +4.76) | +0.78         | -2.92% (-26.78 to +23.38)  |
| Same number still there 6 hours later | 42    | +0.10% (-4.27 to +4.79) | +0.80         | -0.47% (-28.51 to +30.23)  |
| DraftKings                            | 12    | -0.28% (-8.48 to +8.21) | +0.58         | -36.36% (-84.09 to +11.36) |
| FanDuel                               | 37    | +0.48% (-4.87 to +6.29) | +0.72         | -1.79% (-32.60 to +29.33)  |
| Caesars                               | 9     | +1.60% (-3.33 to +6.96) | +1.33         | +26.21% (-36.72 to +88.43) |

- **Model total shuffled within each week (1000 draws):** -1.02% on average, 95% of draws -4.27 to +2.26.
- **Decision time:** median 12.0 days before kickoff; ratings missing 0.99 of the earlier weeks on average.

## AI-2, Tuesday

| Bets                                  | Count | Value at the close      | Points gained | Actual result                 |
| ------------------------------------- | ----- | ----------------------- | ------------- | ----------------------------- |
| All bets (registered)                 | 59    | -3.49% (-5.43 to -1.51) | +0.21         | -11.34% (-35.33 to +12.66)    |
| Predicted move 1.0 or more            | 4     | -4.65% (-8.58 to -0.73) | +0.12         | -100.00% (-100.00 to -100.00) |
| Every game, any size                  | 223   | -3.85% (-5.07 to -2.64) | +0.12         | -4.85% (-17.15 to +8.00)      |
| Overs                                 | 7     | -1.65% (-7.46 to +4.04) | +0.57         | +7.20% (-72.61 to +62.68)     |
| Unders                                | 52    | -3.74% (-5.78 to -1.56) | +0.16         | -13.84% (-39.38 to +12.04)    |
| Same number still there 6 hours later | 52    | -2.76% (-4.79 to -0.64) | +0.34         | -21.39% (-45.25 to +4.72)     |
| DraftKings                            | 15    | -3.43% (-7.16 to +0.24) | +0.23         | +1.05% (-49.41 to +51.00)     |
| FanDuel                               | 9     | -5.05% (-8.70 to -1.40) | +0.17         | -36.62% (-100.00 to +26.77)   |
| Hard Rock                             | 19    | -0.95% (-4.27 to +3.09) | +0.55         | -9.55% (-49.97 to +31.08)     |
| Caesars                               | 16    | -5.69% (-9.51 to -1.58) | -0.19         | -10.87% (-57.88 to +36.06)    |

- **Model total shuffled within each week (1000 draws):** -2.74% on average, 95% of draws -5.03 to -0.49.
- **Decision time:** median 5.1 days before kickoff; ratings missing 0.00 of the earlier weeks on average.

## What this can't see

Bet limits on early totals, and whether the feed's prices could be bet. Weeks after 15.
