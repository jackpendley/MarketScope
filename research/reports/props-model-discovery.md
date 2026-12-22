# A player-projection model against prop prices: discovery (MS-105)

_Generated 2026-12-22 12:20 UTC · commit `4e8d4ae` · reproduce with `marketscope_research.run_props_model --phase discovery`._

Pre-registered in `research/PREREGISTRATION.md`, Addendum AG, before any code was written. The models were frozen first (`reports/props-model-fit.md`). Intervals: 95%, 5,000 game bootstrap resamples, seed 2026; Holm across the three tests. **Analysis, not betting advice.**

**Sample:** 136 games. 2,877 props at 24 hours (of 3,752 with a market price) and 3,028 at 1 hour (of 4,052) belong to a player who played and had enough recent opportunities to project.

| Test                                                   | Result (95%)                       | Verdict                                         |
| ------------------------------------------------------ | ---------------------------------- | ----------------------------------------------- |
| AG-1: does the price move toward the model? (slope)    | +0.018 (+0.009 to +0.028)          | **passes discovery**                            |
| AG-2: does the model add to the market on results? (b) | +0.238 (+0.050 to +0.438)          | **passes discovery**                            |
| AG-3: value at the close of what it would bet          | -3.81% (-4.08 to -3.55), 1877 bets | **fails discovery** (the interval lies below 0) |

## AG-1: price movement

| Props                                | With a close | Slope (95%)               |
| ------------------------------------ | ------------ | ------------------------- |
| **All (registered)**                 | 2384         | +0.018 (+0.009 to +0.028) |
| Passing yards                        | 113          | +0.038 (-0.051 to +0.117) |
| Receiving yards                      | 821          | +0.013 (+0.005 to +0.023) |
| Receptions                           | 1134         | +0.021 (+0.006 to +0.038) |
| Rushing yards                        | 316          | +0.015 (-0.003 to +0.033) |
| Teammate share absent of 10% or more | 328          | +0.037 (+0.007 to +0.071) |

- **Is that slope real, or shared noise? (added after registration)** The registered slope can lean upward by itself: a 24-hour price that is off by chance looks far from the model and then corrects. Measuring the gap from retail prices and the move from sharp prices removes most of that: +0.012 (+0.001 to +0.024) over 1,953 props.

## AG-2: results

| Props                 | Count | b (95%)                   | Log loss: market | Model alone | Weighted average alone |
| --------------------- | ----- | ------------------------- | ---------------- | ----------- | ---------------------- |
| **All (registered)**  | 3028  | +0.238 (+0.050 to +0.438) | 0.6904           | 0.7028      | 0.7204                 |
| Passing yards         | 191   | –                         | 0.6926           | 0.7364      | 0.7291                 |
| Receiving yards       | 1162  | +0.298 (+0.019 to +0.603) | 0.6951           | 0.7023      | 0.7133                 |
| Receptions            | 1252  | +0.413 (+0.145 to +0.685) | 0.6854           | 0.6923      | 0.7107                 |
| Rushing yards         | 423   | -0.062 (-0.506 to +0.360) | 0.6915           | 0.7203      | 0.7651                 |
| Sharp price available | 2454  | +0.325 (+0.115 to +0.541) | 0.6905           | 0.6975      | 0.7148                 |

- **Blend of the two,** weighted on earlier weeks only (2,418 props): log loss 0.6889 against the market's 0.6905.

Projected chance of going over against what happened, in fifths of the model's probability:

| Props | Model | Market | Went over |
| ----- | ----- | ------ | --------- |
| 606   | 30.1% | 47.3%  | 42.1%     |
| 605   | 38.7% | 48.9%  | 45.3%     |
| 606   | 44.1% | 49.5%  | 46.2%     |
| 605   | 49.5% | 50.1%  | 50.1%     |
| 606   | 58.8% | 50.9%  | 52.3%     |

## AG-3: value at the close

| Bets                                 | Count | Value at the close (95%) | Actual results, never a claim |
| ------------------------------------ | ----- | ------------------------ | ----------------------------- |
| **All (registered)**                 | 1877  | -3.81% (-4.08 to -3.55)  | +3.52% (-2.13 to +9.18)       |
| Passing yards                        | 89    | -5.12% (-6.41 to -3.89)  | -23.57% (-43.18 to -4.54)     |
| Receiving yards                      | 685   | -4.97% (-5.20 to -4.73)  | +4.44% (-2.85 to +11.83)      |
| Receptions                           | 832   | -2.86% (-3.31 to -2.41)  | +5.70% (-1.90 to +13.17)      |
| Rushing yards                        | 271   | -4.41% (-4.86 to -3.98)  | +3.38% (-8.83 to +15.67)      |
| Over                                 | 395   | -3.99% (-4.61 to -3.35)  | +3.54% (-8.04 to +15.12)      |
| Under                                | 1482  | -3.77% (-4.05 to -3.47)  | +3.51% (-3.23 to +10.03)      |
| Teammate share absent of 10% or more | 235   | -3.04% (-3.91 to -2.10)  | -4.01% (-17.19 to +9.68)      |
| Minimum value 3%                     | 2057  | -3.84% (-4.11 to -3.59)  | +3.41% (-1.87 to +8.60)       |
| Minimum value 10%                    | 1429  | -3.68% (-3.97 to -3.39)  | +3.16% (-3.20 to +9.59)       |

- **What the model thought they were worth:** 19.4% on average, against -4.3% at the market's own probability at that moment.
- **Left out of the test:** 16% of bets, with no market price at that line at the close.

## Betting the blend instead (exploratory, added after registration)

The model's disagreement counts for only about 24% of its size (b above), which is why betting it at face value loses. These bets use the blended probability at 1 hour, at the best counted price, each week with a weight fitted on earlier weeks. Three thresholds were tried, so read the best one with care. Addendum AH registers 2% for week 10 onward.

| Minimum value                  | Bets | Unders | Value the blend expected | Profit per unit (95%)    |
| ------------------------------ | ---- | ------ | ------------------------ | ------------------------ |
| 0%                             | 1092 | 93%    | +2.8%                    | +3.32% (-3.72 to +10.22) |
| 2% (registered in Addendum AH) | 558  | 94%    | +4.6%                    | +7.16% (-1.15 to +15.78) |
| 4%                             | 282  | 94%    | +6.3%                    | +9.16% (-4.74 to +22.30) |

## What this can't see

Whether these prices could really be bet (Addendum AF decides that), prop limits, news after the final injury report, and players on injured reserve, who don't appear on that report. Props on players who didn't play are void and left out.

_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
