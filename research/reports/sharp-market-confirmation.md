# Sharp-market study S1–S5: confirmation (MS-043)

_Generated 2026-12-18 19:42 UTC · commit `2a45a21` · reproduce with `research/src/marketscope_research/run_sharp_market.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum C, committed before this code as `dd570b1`). Data: `line_moves` (minute-level main lines, ADR-052). CLV is in points against Pinnacle's line at kickoff. 95% intervals resample games (5,000 draws, seed 2026). Timing describes which book changed its number first, not who bet. Hypothetical results are analysis, not betting advice.

**Sample:** regular-season games kicking off 2026-10-21 to 2026-12-15: 115 final games, 115 with a Pinnacle spread history, 115 with a usable close.

## S1: who moves first? (primary: Pinnacle vs retail)

Matched identical spread changes (same a → b within 60 minutes). Gate: 200 Pinnacle–retail pairs (met).

| Reference book | Pairs with retail | Same-second ties | Share where the reference moved first |
| -------------- | ----------------- | ---------------- | ------------------------------------- |
| Pinnacle       | 580               | 2                | 0.741 (0.691 to 0.788)                |
| Circa          | 404               | 1                | 0.564 (0.512 to 0.615)                |
| Bookmaker.eu   | 375               | 3                | 0.659 (0.589 to 0.726)                |

**Primary result:** **Pinnacle leads retail** (confirmation).

Exploratory, Pinnacle's share by time to kickoff: > 48 h 78.9%, 6–48 h 75.8%, < 6 h 63.6%; by size: 0.5 pt 73.9%, ≥ 1 pt 88.9%.

Exploratory, how retail books follow a Pinnacle change (books that were at Pinnacle's old number):

| Retail book | Pinnacle changes | ≤ 5 min | ≤ 15 min | ≤ 60 min | Never before kickoff | Median when followed |
| ----------- | ---------------- | ------- | -------- | -------- | -------------------- | -------------------- |
| DraftKings  | 583              | 10.1%   | 14.2%    | 16.8%    | 64.0%                | 84 min               |
| FanDuel     | 552              | 3.4%    | 4.7%     | 6.2%     | 81.3%                | 280 min              |
| Caesars     | 615              | 16.9%   | 22.1%    | 27.0%    | 42.6%                | 103 min              |
| Hard Rock   | 623              | 9.8%    | 15.7%    | 25.4%    | 21.0%                | 243 min              |

## S2: stale retail lines (primary: CLV of taking the old number)

Events: a retail book still posting Pinnacle's old number 60 seconds after Pinnacle moved, on the side Pinnacle moved toward, at −125 or better. 2299 events in 114 games. Gate: 100 events in 30 games (met).

Mean CLV: +0.47 (+0.38 to +0.57) points. **Primary result:** **stale retail lines carry positive CLV** (confirmation).

Exploratory:

- Decision 5 minutes after Pinnacle's move: 2186 events, mean CLV +0.45 (+0.36 to +0.55).
- Moves crossing or landing on 3 or 7: 371 events, mean CLV +0.16 (-0.05 to +0.35); others +0.53 (+0.43 to +0.65).
- Totals, same rule: 2100 events, mean CLV +0.67 (+0.53 to +0.82).
- **Hypothetical** cover rate of the S2 bets against actual results: 48.0% of 2269 decided bets (pushes excluded), versus a break-even of 52.8% at the posted prices. One season's results are noisy; CLV is the yardstick.

| Retail book | Events | Mean CLV (points) | Median time the old number stayed up |
| ----------- | ------ | ----------------- | ------------------------------------ |
| DraftKings  | 559    | +0.51             | 57 min                               |
| FanDuel     | 545    | +0.42             | 333 min                              |
| Hard Rock   | 621    | +0.47             | 133 min                              |
| Caesars     | 574    | +0.50             | 170 min                              |

### S2 robustness (added after seeing the primary result; not pre-registered)

By construction the old number starts better than Pinnacle's new one, so S2's CLV splits into that head start plus Pinnacle's own move from its new number to the close (negative when it moves back). Points-based CLV also ignores what the retail book charged for the old number.

- Head start over Pinnacle's new number: +0.51 (+0.50 to +0.52) points; Pinnacle's continuation from its new number to the close: -0.04 (-0.13 to +0.06) points.

| Retail price on the side taken | Events | Mean CLV (points)      | Hypothetical cover rate | Break-even at those prices |
| ------------------------------ | ------ | ---------------------- | ----------------------- | -------------------------- |
| −110 or better                 | 1130   | +0.51 (+0.38 to +0.65) | 44.8%                   | 52.0%                      |
| −111 to −125                   | 1169   | +0.44 (+0.34 to +0.55) | 51.2%                   | 53.6%                      |

### S2b: standard prices only (Addendum D; registered after discovery, tested on confirmation)

Events at −110 or better: 1130. Mean CLV +0.51 (+0.38 to +0.65) points; mean hypothetical (cover − break-even) per decided bet -0.072 (-0.143 to -0.002). **Primary (confirmation):** **standard-price stale lines carry positive CLV** (confirmation)

## S3: steam (primary: does Pinnacle keep moving to the close?)

Steam: 3 of the 7 books move the spread the same way within 10 minutes. 790 episodes; 570 with Pinnacle on the board at the decision time and a usable close. Gate: 50 (met).

Continuation from 60 s after the third move to the close: +0.17 (+0.08 to +0.27) points in the steam direction. **Primary result:** **steam continues to the close** (confirmation).

Exploratory:

- CLV at the best line among retail books that had not moved (−125 or better): +0.60 (+0.49 to +0.72) points (565 episodes).
- A reference book among the first three movers in 75.8% of episodes.
- Totals: 753 episodes, continuation +0.32 (+0.18 to +0.47).

## S4 and S5: limits and key numbers (exploratory, descriptive)

Pinnacle spread changes: 1362. Reversed by the close (the closing line back at or beyond the old number):

| Pinnacle changes              | Count | Reversed by the close |
| ----------------------------- | ----- | --------------------- |
| Limit above the game's median | 566   | 42.8%                 |
| Limit at or below the median  | 796   | 39.9%                 |
| Crossing or landing on 3 or 7 | 161   | 48.4%                 |
| Other changes                 | 1201  | 40.1%                 |

Retail follow-through on key-number moves (S5): within 60 minutes 23.4% versus 18.4% for other moves.

## What this can't see

Who bet or why; Circa's limits (not reported); exchange order books; moves more than 14 days before kickoff. Points-based CLV ignores price beyond the −125 bound. One season of history.

## Addendum V sensitivities (confirmation)

The registered game-bootstrap results above decide. Beside them: an interval from resampling weeks (shared weekly shocks) and the frozen-first subset, the cases decided after the addendum that fixed the rule landed on `main`. Retrospective reconstructions from provider history, not real-time observations.

**S1 Pinnacle lead share**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.741 (+0.691 to +0.788) | 580  | 104      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.741 (+0.686 to +0.786) | 580  | 8        | 0.000       |
| Frozen first: decided after 2026-10-20 03:26 UTC (Addendum C) | +0.740 (+0.687 to +0.788) | 565  | 102      | 0.000       |

**S2 stale-retail CLV (points)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.474 (+0.382 to +0.572) | 2299 | 114      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.474 (+0.356 to +0.604) | 2299 | 8        | 0.000       |
| Frozen first: decided after 2026-10-20 03:26 UTC (Addendum C) | +0.471 (+0.379 to +0.570) | 2257 | 114      | 0.000       |

**S2b CLV at −110 or better (points)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.510 (+0.378 to +0.652) | 1130 | 102      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.510 (+0.350 to +0.675) | 1130 | 8        | 0.000       |
| Frozen first: decided after 2026-10-20 03:26 UTC (Addendum D) | +0.510 (+0.378 to +0.654) | 1103 | 102      | 0.000       |

**S3 steam continuation (points)**

| Interval                                                      | Estimate (95% CI)         | Rows | Clusters | Two-sided p |
| ------------------------------------------------------------- | ------------------------- | ---- | -------- | ----------- |
| Games resampled (registered; decides)                         | +0.168 (+0.076 to +0.273) | 570  | 112      | 0.000       |
| Weeks resampled (shared weekly shocks)                        | +0.168 (+0.077 to +0.273) | 570  | 8        | 0.000       |
| Frozen first: decided after 2026-10-20 03:26 UTC (Addendum C) | +0.160 (+0.067 to +0.264) | 553  | 111      | 0.000       |
