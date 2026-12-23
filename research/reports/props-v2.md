# Player props, version 2: 2023–24 (MS-120)

_Generated 2026-12-23 03:34 UTC · commit `25e42a1` · reproduce with `marketscope_research.run_props_v2`._

Registered in `research/PREREGISTRATION.md`, Addendum AL, before any of these prices was compared with a projection or a result. Intervals: 95%, resampling games. **Analysis, not betting advice.**

| Test                                                    | Result (95%)              | Bets or props | Verdict          |
| ------------------------------------------------------- | ------------------------- | ------------- | ---------------- |
| AL-1: profit from betting the blend of model and market | +0.4% (-2.7 to +3.7)      | 4876          | **inconclusive** |
| AL-2: weight the model earns beside the market          | +0.022 (-0.073 to +0.122) | 13426         | **fails**        |
| AL-3: profit from prices 2% better than Pinnacle's      | +2.1% (+0.2 to +4.1)      | 7519          | **fails**        |

Of 16,007 props with a market price 1.5 hours before kickoff, 13,426 belong to a player who played and had enough recent opportunities to project.

## AL-1: betting the blend

| Bets                 | Count | Unders | Value expected | Profit per unit (95%)  | Value at Pinnacle's last price, never a claim |
| -------------------- | ----- | ------ | -------------- | ---------------------- | --------------------------------------------- |
| **All (registered)** | 4876  | 91%    | +5.9%          | +0.4% (-2.7 to +3.7)   | -1.5% (-1.7 to -1.3)                          |
| 2023                 | 2534  | 90%    | +6.1%          | +0.5% (-3.9 to +5.0)   | -1.2% (-1.5 to -1.0)                          |
| 2024                 | 2342  | 92%    | +5.8%          | +0.3% (-4.2 to +5.0)   | -1.9% (-2.1 to -1.6)                          |
| Passing yards        | 253   | 91%    | +5.7%          | -3.5% (-15.4 to +8.5)  | -2.5% (-4.1 to -1.0)                          |
| Receiving yards      | 1603  | 91%    | +5.6%          | -1.1% (-5.9 to +3.6)   | -2.0% (-2.4 to -1.7)                          |
| Receptions           | 2316  | 91%    | +6.1%          | +1.9% (-2.2 to +5.9)   | -1.2% (-1.5 to -1.0)                          |
| Rushing yards        | 704   | 87%    | +6.1%          | +0.2% (-6.8 to +7.0)   | -2.2% (-2.8 to -1.7)                          |
| Overs                | 451   | 0%     | +4.7%          | -9.4% (-19.0 to +0.4)  | -0.1% (-0.8 to +0.6)                          |
| Unders               | 4425  | 100%   | +6.1%          | +1.4% (-2.0 to +4.8)   | -1.7% (-1.9 to -1.5)                          |
| BetMGM               | 1090  | 91%    | +5.9%          | +7.9% (+1.8 to +13.9)  | -1.4% (-1.8 to -1.0)                          |
| BetRivers            | 911   | 91%    | +6.1%          | -4.8% (-11.6 to +1.9)  | -1.0% (-1.4 to -0.6)                          |
| DraftKings           | 842   | 93%    | +5.9%          | -3.8% (-11.0 to +3.3)  | -2.3% (-2.8 to -1.9)                          |
| theScore/ESPN Bet    | 352   | 91%    | +6.0%          | +0.6% (-10.1 to +11.0) | -0.9% (-1.6 to -0.3)                          |
| FanDuel              | 768   | 88%    | +5.4%          | +1.5% (-5.5 to +8.5)   | -1.7% (-2.1 to -1.2)                          |
| Hard Rock            | 169   | 85%    | +6.6%          | +5.2% (-10.0 to +21.2) | +0.1% (-1.0 to +1.3)                          |
| Caesars              | 744   | 92%    | +6.1%          | -1.8% (-8.9 to +5.4)   | -2.2% (-2.6 to -1.7)                          |

### Beside it (never claimed)

| Bets                                        | Count | Unders | Value expected | Profit per unit (95%) | Value at Pinnacle's last price, never a claim |
| ------------------------------------------- | ----- | ------ | -------------- | --------------------- | --------------------------------------------- |
| At least 0%                                 | 7216  | 87%    | +4.3%          | +0.1% (-2.4 to +2.6)  | -2.0% (-2.1 to -1.8)                          |
| At least 4%                                 | 3094  | 93%    | +7.6%          | -0.9% (-4.8 to +3.1)  | -1.1% (-1.3 to -0.8)                          |
| Without expected snaps (version 1's inputs) | 5079  | 92%    | +6.0%          | +0.1% (-3.1 to +3.1)  | -1.7% (-1.9 to -1.5)                          |
| 24 hours before kickoff                     | 3710  | 92%    | +5.6%          | -0.0% (-3.4 to +3.3)  | -1.8% (-2.1 to -1.5)                          |

## AL-2: does the model know something?

| Props                | Count | Weight (95%)              | Log loss: market | Model alone | Blend  |
| -------------------- | ----- | ------------------------- | ---------------- | ----------- | ------ |
| **All (registered)** | 13426 | +0.022 (-0.073 to +0.122) | 0.6894           | 0.7112      | 0.6900 |
| 2023                 | 6616  | +0.009 (-0.125 to +0.149) | 0.6901           | 0.7144      | 0.6913 |
| 2024                 | 6810  | +0.039 (-0.102 to +0.177) | 0.6887           | 0.7082      | 0.6887 |
| Passing yards        | 916   | -0.018 (-0.316 to +0.294) | 0.6913           | 0.7173      | 0.6943 |
| Receiving yards      | 5244  | +0.007 (-0.133 to +0.149) | 0.6926           | 0.7139      | 0.6935 |
| Receptions           | 5309  | +0.023 (-0.114 to +0.166) | 0.6846           | 0.7054      | 0.6851 |
| Rushing yards        | 1957  | +0.038 (-0.140 to +0.211) | 0.6926           | 0.7173      | 0.6918 |

Chance of going over against what happened, in fifths of the model's probability:

| Props | Model | Market | Went over |
| ----- | ----- | ------ | --------- |
| 2686  | 31.2% | 47.6%  | 45.2%     |
| 2685  | 40.2% | 49.0%  | 47.4%     |
| 2685  | 45.4% | 50.1%  | 48.8%     |
| 2685  | 50.5% | 50.6%  | 50.4%     |
| 2685  | 59.5% | 51.9%  | 49.7%     |

## AL-3: prices better than Pinnacle's

| Bets                 | Count | Unders | Value expected | Profit per unit (95%)  | Value at Pinnacle's last price, never a claim |
| -------------------- | ----- | ------ | -------------- | ---------------------- | --------------------------------------------- |
| **All (registered)** | 7519  | 52%    | +3.8%          | +2.1% (+0.2 to +4.1)   | +1.7% (+1.6 to +1.8)                          |
| 2023                 | 4640  | 53%    | +3.9%          | +2.5% (+0.1 to +4.9)   | +1.8% (+1.6 to +1.9)                          |
| 2024                 | 2879  | 50%    | +3.7%          | +1.5% (-1.9 to +4.9)   | +1.6% (+1.4 to +1.8)                          |
| Passing attempts     | 420   | 39%    | +3.9%          | +10.6% (+1.7 to +19.1) | +1.4% (+1.0 to +1.9)                          |
| Rushing attempts     | 1     | 0%     | +4.0%          | –                      | –                                             |
| Completions          | 525   | 50%    | +3.7%          | +6.6% (-1.1 to +14.2)  | +1.3% (+0.9 to +1.8)                          |
| Passing touchdowns   | 525   | 46%    | +3.8%          | +1.7% (-6.4 to +10.0)  | +1.4% (+1.1 to +1.8)                          |
| Passing yards        | 301   | 69%    | +3.7%          | +5.9% (-4.1 to +16.1)  | +2.8% (+1.9 to +3.6)                          |
| Receiving yards      | 1713  | 55%    | +3.8%          | +2.6% (-1.5 to +6.7)   | +2.0% (+1.8 to +2.3)                          |
| Receptions           | 3070  | 53%    | +3.9%          | +0.8% (-2.4 to +4.0)   | +1.6% (+1.4 to +1.8)                          |
| Rushing yards        | 964   | 50%    | +3.7%          | -1.3% (-6.7 to +4.5)   | +2.2% (+1.8 to +2.5)                          |
| Overs                | 3599  | 0%     | +3.9%          | +0.7% (-2.9 to +4.4)   | +1.8% (+1.5 to +2.0)                          |
| Unders               | 3920  | 100%   | +3.8%          | +3.4% (-0.0 to +6.7)   | +1.7% (+1.4 to +1.9)                          |
| BetMGM               | 1387  | 58%    | +3.9%          | +1.4% (-3.7 to +6.6)   | +2.5% (+2.2 to +2.9)                          |
| BetRivers            | 1910  | 50%    | +4.0%          | -3.2% (-7.7 to +1.2)   | +1.8% (+1.5 to +2.0)                          |
| DraftKings           | 1077  | 65%    | +3.8%          | +5.4% (-0.5 to +11.3)  | +1.5% (+1.1 to +1.8)                          |
| theScore/ESPN Bet    | 492   | 53%    | +3.8%          | +3.0% (-5.3 to +11.0)  | +3.1% (+2.6 to +3.7)                          |
| FanDuel              | 1773  | 39%    | +3.6%          | +5.0% (+0.5 to +9.5)   | +0.8% (+0.5 to +1.1)                          |
| Hard Rock            | 217   | 47%    | +4.1%          | +9.5% (-3.5 to +21.9)  | +3.3% (+2.3 to +4.4)                          |
| Caesars              | 663   | 62%    | +3.7%          | +3.1% (-4.1 to +10.5)  | +1.6% (+1.2 to +2.1)                          |

### Beside it (never claimed)

| Bets                         | Count | Unders | Value expected | Profit per unit (95%) | Value at Pinnacle's last price, never a claim |
| ---------------------------- | ----- | ------ | -------------- | --------------------- | --------------------------------------------- |
| At least 1%                  | 9730  | 52%    | +3.1%          | +1.3% (-0.4 to +3.0)  | +1.2% (+1.0 to +1.3)                          |
| At least 3%                  | 5407  | 51%    | +4.6%          | +2.8% (+0.3 to +5.2)  | +2.3% (+2.1 to +2.5)                          |
| First seen 0.25 hours before | 1392  | 58%    | +3.9%          | +2.7% (-2.3 to +7.6)  | +3.9% (+3.8 to +4.0)                          |
| First seen 1.5 hours before  | 1261  | 51%    | +3.8%          | -0.1% (-5.6 to +5.4)  | +1.7% (+1.4 to +2.0)                          |
| First seen 6 hours before    | 925   | 48%    | +3.8%          | +6.3% (+0.2 to +12.4) | +1.4% (+1.0 to +1.8)                          |
| First seen 12 hours before   | 1264  | 49%    | +3.8%          | +3.7% (-1.6 to +9.1)  | +1.4% (+1.0 to +1.8)                          |
| First seen 24 hours before   | 1328  | 51%    | +3.8%          | +1.9% (-3.5 to +7.4)  | +0.3% (-0.1 to +0.8)                          |
| First seen 48 hours before   | 1349  | 53%    | +3.9%          | -0.5% (-5.6 to +4.8)  | -0.1% (-0.6 to +0.4)                          |

## The projection

Error on 2023–24 with and without expected snaps. Settings were chosen on 2020–22.

| Stat            | Player-games | Mean error | Without expected snaps | Change in deviance | Leaves / smallest leaf / trees | Kernel width |
| --------------- | ------------ | ---------- | ---------------------- | ------------------ | ------------------------------ | ------------ |
| Receptions      | 6624         | 1.58       | 1.59                   | -1.7%              | 7 / 200 / 150                  | 0.1          |
| Receiving yards | 6624         | 21.14      | 21.27                  | -1.0%              | 15 / 200 / 150                 | 0.05         |
| Rushing yards   | 2543         | 22.15      | 22.42                  | -2.2%              | 7 / 200 / 150                  | 0.1          |
| Passing yards   | 1201         | 64.66      | 67.53                  | -9.5%              | 15 / 50 / 75                   | 0.05         |

## What this can't see

Prop limits, whether a price could be bet, and news after the final injury report.

_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
