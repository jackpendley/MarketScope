# Does our touchdown model add to Pinnacle's price? 2023–24 (MS-139)

_Generated 2026-12-23 14:22 UTC · commit `d114ca7` · reproduce with `marketscope_research.run_scoring_model`._

Registered in `research/PREREGISTRATION.md`, Addendum AT, before the model was compared with a price. Each season is scored by a blend fitted on the other. Below zero means better. Intervals: 95%, resampling games. **Analysis, not betting advice.**

| Test          | Player-games | Change in log loss from adding the model | Weight on the model (2024, 2023) | Result           |
| ------------- | ------------ | ---------------------------------------- | -------------------------------- | ---------------- |
| AT-1: Anytime | 9,106        | -0.00002 (-0.00030 to +0.00026)          | +0.17, +0.05                     | **doesn't pass** |
| AT-2: First   | 9,106        | +0.00022 (-0.00003 to +0.00046)          | +0.26, -0.15                     | **doesn't pass** |

## Beside it (never claimed)

| Change in log loss                      | Anytime                         | First                           |
| --------------------------------------- | ------------------------------- | ------------------------------- |
| The model alone, against Pinnacle alone | +0.00938 (+0.00651 to +0.01226) | +0.00311 (+0.00179 to +0.00448) |
| Adding the model, QB                    | -0.00027 (-0.00124 to +0.00071) | +0.00066 (-0.00037 to +0.00178) |
| Adding the model, RB                    | -0.00004 (-0.00068 to +0.00061) | +0.00049 (-0.00007 to +0.00106) |
| Adding the model, WR                    | +0.00017 (-0.00021 to +0.00056) | +0.00008 (-0.00020 to +0.00038) |
| Adding the model, TE                    | -0.00029 (-0.00086 to +0.00031) | -0.00009 (-0.00052 to +0.00035) |

The first-touchdown rule's bets, split by whether the model also finds the price good:

| Bets             | Count | Profit per unit (95%)   |
| ---------------- | ----- | ----------------------- |
| The model agrees | 358   | +52.5% (+6.6 to +101.7) |
| It doesn't       | 1024  | +0.3% (-19.5 to +21.0)  |

## The model against results, 2022–24

Anytime:

| Model says | It happened | Player-games |
| ---------- | ----------- | ------------ |
| 3.1%       | 2.5%        | 2,534        |
| 6.0%       | 5.5%        | 2,534        |
| 8.5%       | 7.7%        | 2,533        |
| 11.2%      | 9.8%        | 2,534        |
| 14.8%      | 13.9%       | 2,534        |
| 19.8%      | 20.2%       | 2,533        |
| 27.0%      | 29.0%       | 2,534        |
| 40.6%      | 42.7%       | 2,534        |

First:

| Model says | It happened | Player-games |
| ---------- | ----------- | ------------ |
| 0.6%       | 0.4%        | 2,534        |
| 1.2%       | 1.1%        | 2,534        |
| 1.7%       | 1.5%        | 2,533        |
| 2.3%       | 1.7%        | 2,534        |
| 3.2%       | 3.2%        | 2,534        |
| 4.4%       | 4.4%        | 2,533        |
| 6.3%       | 6.5%        | 2,534        |
| 10.4%      | 12.2%       | 2,534        |

_Plays, player stats and closing lines: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
