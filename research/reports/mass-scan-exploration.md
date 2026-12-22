# Mass scan: 76,889 simple systems against luck (exploratory)

_2026-12-22. **Exploratory, not registered:** nothing here is a claim. Analysis, not betting advice._

Each scan takes a list of yes/no conditions, tests every combination of one, two or three of them on each side, and
compares the earlier period with a later one. Many systems overlap. "Luck" is the same scan on made-up worlds with no
edge: coin flips, games shuffled within their season, or results drawn from the market's own probabilities.

| Scan                                                              | Systems | Early → later period | Strong early (z > 3): real, luck | Good in both (z > 1.96): real, luck | Later period, top systems: real, luck |
| ----------------------------------------------------------------- | ------- | -------------------- | -------------------------------- | ----------------------------------- | ------------------------------------- |
| Spreads and totals at the closing line, −110                      | 59,818  | 2003–13 → 2014–24    | 38, 21                           | 1, 4                                | −6.9%, −3.5%                          |
| Spreads and totals at the opening line, −110, valued at the close | 5,052   | 2017–20 → 2021–24    | 18, 0                            | 22, 0                               | −1.2%, −1.9%                          |
| 2026 retail prices at 14 times, valued at the close               | 7,843   | weeks 1–9 → 10–15    | 81, 70                           | 21, 16                              | −0.2%, +0.4%                          |
| 2026 player props, actual results                                 | 4,176   | weeks 1–5 → 6–9      | 3, 5                             | 2, 1                                | +2.3%, −3.5%                          |

Top systems are the best 1,000 of the early period in the first two scans and the best 500 in the others.

## What it shows

- **Closing lines:** situational systems (rest, streaks, divisions, weather months, prime time) do no better than coin
  flips. The best 1,000 of 2003–13 lost 6.9% afterward.
- **Opening lines:** real structure, but not profit at −110. From 2017 to 2024 any opening under was worth −0.8% at the close and any
  opening over −8.1%: totals drifted down. The strongest systems are unders the ratings agree with on high totals.
- **2026 prices:** what passes is mostly one idea, a retail price already better than Pinnacle's. It was worth +2.3% in
  weeks 1–9 and +0.4% in weeks 10–15.
  **Correction (2026-12-22):** the "luck" column for this scan is the wrong comparison for asking whether an edge
  exists. That world assumes Pinnacle's current price is exactly right, so a price better than Pinnacle's still earns a
  true profit in it. Matching it means these prices were worth about what Pinnacle said, not that they were worth
  nothing. MS-109's engine tests against a world where every system's average is zero.
- **Props:** the frozen player projection is in nearly every system that held up. At a price within 2% of fair and the
  projection at least 3 points above the market, results were +12.1% (+2.0% to +22.1%) over 624 positions; the 95th
  percentile of 200 lucky worlds is +7.6%. When the projection did not agree, the same prices returned −11.0%.

## Why the props result is not a claim

- The rule was picked after seeing all nine weeks, and each prop can count twice (24 hours and 1 hour out).
- Against the closing prop price the same positions are worth 0.0% (−0.4% to +0.5%). Either the market never learns
  what the projection knows, or the results are luck. Only more games can tell. Addendum AH tests a related rule on
  week 10 onward, once, after the season.

The scripts were one-off and are not committed. The numbers will be recomputed by the tested engine if it is built.
