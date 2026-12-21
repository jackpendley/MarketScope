# MS-064: long absences and returns

_Generated 2026-12-20 21:37 UTC · code `828d6d4`. Design pre-registered in `ratings/design_ms064.py` (merged as 5dadd88 before any feature was computed). Model estimates, not betting advice._

## Result

**Passes the rule** (2023–24, paired against ratings-v1.1: Δ margin MAE ≤ 0 and Δ log loss ≤ 0). Memory-matched availability with half-life 2 games: Δ margin MAE -0.056 (-0.114 to +0.001), Δ log loss -0.0021 (-0.0054 to +0.0010), 570 games.

Passing makes it a candidate for a future pre-registered version, never a change to ratings-v1.1; its honest test is the live forward test.

## Part A: memory-matched availability

Each non-QB player who has played for the team this season counts b × (p − a): b his role when active (mean snap share over his last three games played), p his probability of missing (v1.1's), a the share of the team's rating already learned from games he missed (half-life h games). It replaces v1.1's four availability features; everything else is v1.1's.

In-sample (2016–22) margin MAE by half-life (v1.1: 9.9667):

| Half-life (games) | In-sample MAE | avail_mem_ol   | avail_mem_skill | avail_mem_front7 | avail_mem_db   |
| ----------------- | ------------- | -------------- | --------------- | ---------------- | -------------- |
| 2 ←               | 9.9679        | -0.33 (t -1.0) | -0.56 (t -1.2)  | -0.94 (t -2.5)   | -0.34 (t -1.0) |
| 4                 | 9.9731        | -0.32 (t -1.0) | -0.66 (t -1.5)  | -0.94 (t -2.5)   | -0.30 (t -0.9) |
| 6                 | 9.9757        | -0.32 (t -1.0) | -0.68 (t -1.6)  | -0.88 (t -2.5)   | -0.27 (t -0.8) |
| 8                 | 9.9765        | -0.32 (t -1.0) | -0.68 (t -1.6)  | -0.82 (t -2.4)   | -0.25 (t -0.8) |
| 12                | 9.9761        | -0.33 (t -1.1) | -0.68 (t -1.7)  | -0.73 (t -2.2)   | -0.23 (t -0.7) |
| 16                | 9.9756        | -0.33 (t -1.1) | -0.67 (t -1.7)  | -0.67 (t -2.1)   | -0.22 (t -0.7) |
| ∞                 | 9.9735        | -0.34 (t -1.3) | -0.61 (t -1.7)  | -0.45 (t -1.6)   | -0.18 (t -0.7) |

| Comparison with ratings-v1.1                   | Games | Δ margin MAE              | Δ log loss                   |
| ---------------------------------------------- | ----- | ------------------------- | ---------------------------- |
| **2023–24 (the rule)**                         | 570   | -0.056 (-0.114 to +0.001) | -0.0021 (-0.0054 to +0.0010) |
| 2023–24, without the return credit             | 570   | -0.032 (-0.057 to -0.005) | -0.0017 (-0.0031 to -0.0002) |
| 2023–24, games with a long absence or a return | 395   | -0.078 (-0.154 to +0.004) | -0.0033 (-0.0077 to +0.0013) |
| 2025 (seen; labeled, not a test)               | 285   | +0.007 (-0.070 to +0.086) | +0.0015 (-0.0030 to +0.0060) |
| 2025, games with a long absence or a return    | 198   | -0.001 (-0.103 to +0.104) | +0.0022 (-0.0040 to +0.0085) |
| 2026 to date (retrospective)                   | 211   | +0.050 (-0.021 to +0.124) | +0.0027 (-0.0012 to +0.0066) |
| 2026, games with a long absence or a return    | 120   | +0.089 (-0.025 to +0.206) | +0.0050 (-0.0015 to +0.0113) |

A long absence: a regular starter (≥ 50% of snaps when playing) out 4+ straight team games; a return: back (expected to play) after missing 3+.

## Part B: ratings-v1.1's errors by absence length (2016–24, descriptive)

Residual = actual margin minus v1.1's margin from the team's side (negative: the model was too kind to the team). Weighted by the starters' roles; 95% bootstrap over team-games. 2016–22 is in-sample for v1.1. The return rows condition on the player actually playing (hindsight), so they describe, they don't test.

| Team-games with a regular starter (non-QB, ≥ 50% of snaps when playing) … | Team-games | v1.1 residual (pts, team's side) |
| ------------------------------------------------------------------------- | ---------- | -------------------------------- |
| out, first game out                                                       | 2467       | -0.03 (-0.65 to +0.57)           |
| out, 1–2 missed before                                                    | 2642       | -0.37 (-0.96 to +0.21)           |
| out, 3–5 missed before                                                    | 2148       | -0.37 (-0.99 to +0.26)           |
| out, 6+ missed before                                                     | 1930       | -0.19 (-0.93 to +0.53)           |
| back after missing 3+ (first game)                                        | 1281       | +0.54 (-0.22 to +1.31)           |
| back after missing 3+ (second game)                                       | 963        | +0.10 (-0.75 to +0.96)           |
| none of these (all regular starters playing; reference)                   | 437        | +0.14 (-1.00 to +1.33)           |

## Part C: how often players on injured reserve play the next game

Weekly rosters (nflverse) and snap counts. A player-week on IR whose team plays the next game; played = any snap. Not a forecast for any player: the view shows these as "of players in his situation".

| Era               | On IR, at the next game … | Designated to return | Player-weeks | Played the next game | 95% CI         |
| ----------------- | ------------------------- | -------------------- | ------------ | -------------------- | -------------- |
| 2020–21 (3 games) | not yet eligible          | no                   | 2020         | 1.0%                 | 0.6% to 1.5%   |
| 2020–21 (3 games) | not yet eligible          | yes                  | 49           | 24.5%                | 14.6% to 38.1% |
| 2020–21 (3 games) | first eligible game       | no                   | 882          | 11.9%                | 9.9% to 14.2%  |
| 2020–21 (3 games) | first eligible game       | yes                  | 20           | 25.0%                | 11.2% to 46.9% |
| 2020–21 (3 games) | 1–2 games past            | no                   | 1161         | 3.8%                 | 2.8% to 5.0%   |
| 2020–21 (3 games) | 1–2 games past            | yes                  | 166          | 41.0%                | 33.8% to 48.6% |
| 2020–21 (3 games) | 3+ games past             | no                   | 2471         | 0.8%                 | 0.5% to 1.2%   |
| 2020–21 (3 games) | 3+ games past             | yes                  | 156          | 32.7%                | 25.8% to 40.4% |
| 2022 on (4 games) | not yet eligible          | no                   | 6620         | 0.1%                 | 0.1% to 0.2%   |
| 2022 on (4 games) | not yet eligible          | yes                  | 405          | 0.5%                 | 0.1% to 1.8%   |
| 2022 on (4 games) | first eligible game       | no                   | 1893         | 10.8%                | 9.5% to 12.3%  |
| 2022 on (4 games) | first eligible game       | yes                  | 138          | 13.0%                | 8.4% to 19.7%  |
| 2022 on (4 games) | 1–2 games past            | no                   | 2697         | 2.8%                 | 2.2% to 3.5%   |
| 2022 on (4 games) | 1–2 games past            | yes                  | 468          | 29.9%                | 25.9% to 34.2% |
| 2022 on (4 games) | 3+ games past             | no                   | 7494         | 0.6%                 | 0.4% to 0.8%   |
| 2022 on (4 games) | 3+ games past             | yes                  | 758          | 19.4%                | 16.7% to 22.4% |

Regular starters only (≥ 50% of snaps before the stint), 2022 on:

| At the next game …  | Designated | Player-weeks | Played the next game | 95% CI         |
| ------------------- | ---------- | ------------ | -------------------- | -------------- |
| not yet eligible    | no         | 2170         | 0.2%                 | 0.1% to 0.5%   |
| not yet eligible    | yes        | 72           | 0.0%                 | 0.0% to 5.1%   |
| first eligible game | no         | 608          | 13.7%                | 11.1% to 16.6% |
| first eligible game | yes        | 24           | 20.8%                | 9.2% to 40.5%  |
| 1–2 games past      | no         | 799          | 4.3%                 | 3.1% to 5.9%   |
| 1–2 games past      | yes        | 127          | 38.6%                | 30.6% to 47.3% |
| 3+ games past       | no         | 1640         | 1.1%                 | 0.7% to 1.7%   |
| 3+ games past       | yes        | 178          | 32.6%                | 26.1% to 39.8% |

nflverse publishes reserve-list codes from 2020 (4% of reserve rows before), so the eight-week designations of 2016–19 can't be separated. A player must be designated to return before he can be activated; the weekly files sometimes skip the designation when it and the activation fall in the same week.

## Exploratory (added after the design; claims nothing)

The half-life was chosen in-sample; here every half-life is scored on 2023–24, and the chosen one season by season (2025 is seen, 2026 retrospective).

| Half-life (games) | 2023–24 Δ margin MAE      | Δ log loss                   |
| ----------------- | ------------------------- | ---------------------------- |
| 2                 | -0.056 (-0.114 to +0.001) | -0.0021 (-0.0054 to +0.0010) |
| 4                 | -0.075 (-0.132 to -0.018) | -0.0034 (-0.0068 to -0.0002) |
| 6                 | -0.078 (-0.134 to -0.020) | -0.0037 (-0.0071 to -0.0004) |
| 8                 | -0.076 (-0.133 to -0.017) | -0.0037 (-0.0071 to -0.0004) |
| 12                | -0.070 (-0.127 to -0.010) | -0.0036 (-0.0068 to -0.0002) |
| 16                | -0.065 (-0.122 to -0.004) | -0.0034 (-0.0067 to -0.0000) |
| ∞                 | -0.042 (-0.100 to +0.019) | -0.0023 (-0.0055 to +0.0011) |

| Season               | Games | Δ margin MAE (with credit) | Δ margin MAE (no credit)  |
| -------------------- | ----- | -------------------------- | ------------------------- |
| 2023                 | 285   | -0.040 (-0.116 to +0.036)  | -0.042 (-0.075 to -0.010) |
| 2024                 | 285   | -0.072 (-0.158 to +0.014)  | -0.021 (-0.061 to +0.019) |
| 2025 (seen)          | 285   | +0.007 (-0.070 to +0.086)  | +0.001 (-0.036 to +0.036) |
| 2026 (retrospective) | 211   | +0.050 (-0.021 to +0.124)  | -0.013 (-0.058 to +0.031) |
