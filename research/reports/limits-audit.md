# Why no system beats luck: the limits, measured (exploratory, Phase 24)

_2026-12-22. Exploratory: not registered, no claim. Prices are 2026 weeks 1–9 only (136 games), from the free history feed. Value means expected profit per unit at Pinnacle's no-vig close. Analysis, not betting advice._

**Correction (2026-12-22, later the same day):** the free feed used here is often late (82% of its DraftKings quotes match our own snapshots). On six years of paid prices the good-price idea failed its registered check: −0.43% (−0.82 to −0.05) on 2023–24 (`good-prices-check.md`). Don't rely on sections 3 and 4.

**Short answer:** the factory looked at the wrong moments with too little data. It checked prices at eight fixed times, which catches 9% of the good ones, and it had one season of prices.

A **good price** here is at least 1% (and at most 10%) better than Pinnacle's no-vig price at that moment, at DraftKings, FanDuel, Caesars or Hard Rock, spreads and totals, in the last seven days.

## 1. The cost of a bet

| Prices               | Average value | Quotes that beat the close |
| -------------------- | ------------- | -------------------------- |
| One book             | −4.6 to −4.8% | 7–23%                      |
| The best of the four | −3.1 to −3.5% | 13–27%                     |

The range is over seven times before kickoff and both markets. Early prices vary most, so they hold more value and more risk.

## 2. How small an edge we could see

A typical system in the 2026 slate has a standard error of 0.64% over its early period. With the bar near t = 3.5, it needs a true edge of about 2.8% to be found four times in five. Five more seasons to build and check on bring that to about 1.1%.

## 3. Looking at the wrong moments, too slowly

- Good prices appear about 12 times per game, but only 9% are standing at any of the factory's eight fixed times.
- Half are gone within about 7 minutes. Checking every 6 hours sees 18% of them; every 5 minutes, 67%.

| Still there after | Good prices | Value at the close (95%) |
| ----------------- | ----------- | ------------------------ |
| 0 minutes         | 1,794       | +2.7% (+1.4 to +3.9)     |
| 5 minutes         | 908         | +3.1% (+1.3 to +5.1)     |
| 15 minutes        | 752         | +3.0% (+1.2 to +5.3)     |
| 60 minutes        | 551         | +2.9% (+0.3 to +5.5)     |

Counting each game, market and side once, 23 a week last at least 5 minutes, worth +3.1% (+2.3 to +4.0), and the average was positive in all nine weeks.

## 4. Are those prices real?

- **Agreement:** our own snapshots of weeks 6–9 showed the same line and price for 78% of the feed's good prices (54 quotes). An earlier check found 1 of 6 (MS-094), on more books and a far smaller sample.
- **Prices we saw ourselves:** 14 in 14 games, worth +4.2% (+0.1 to +8.6) at the close. At any price at or above Pinnacle's fair value, 43 were worth +0.3% (−1.7 to +2.4).

## 5. Our signals add little on main lines

A boosted-tree model and a ridge regression used 17 signals (moves, limits, quote age, sharp disagreement, ratings) to predict how the price would change by the close, trained on earlier weeks only. Their predictions correlated 0.08 and 0.06 with the actual change. Picking prices by Pinnacle's current number alone did at least as well: +4.2% against +3.1% and +2.9% at a 1% cutoff, on 48 to 68 prices.

## Why this is not a claim

- It was found by looking, on games already read by earlier studies.
- Similar prices at the factory's fixed times were worth +0.4% in weeks 10–15 (`mass-scan-exploration.md`).
- Values away from Pinnacle's own number rest on a table of half-point values. MS-054 B passed on converted lines and failed on exact ones, so the registered test scores exact lines first.
- Value at the close is not profit, and books limit accounts that bet this way.

The scripts are one-off and not committed. Addendum AK registers the test on seasons nobody here has read.
