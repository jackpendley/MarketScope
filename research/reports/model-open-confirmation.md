# Does the market move toward the model? confirmation (MS-057)

_Generated 2026-12-18 19:38 UTC · commit `6fe75ac` · reproduce with `research/src/marketscope_research/run_model_open.py --phase confirmation`._

Design pre-registered in `research/PREREGISTRATION.md` (Addendum O, committed before this code). Decision time 6 days before kickoff; the model line is ratings-only (AdjEM gap plus 1.6 home advantage) from the latest snapshot usable then. Game bootstrap (5,000, seed 2026). **Analysis, not betting advice.**

**Sample:** 79 games. Mean |disagreement| 2.12 points; mean |move to the close| 1.08 points; lines unchanged from 6 days out: 19%.

## Primary: slope of Pinnacle's move to the close on the model's disagreement

Slope: +0.122 (-0.003 to +0.229) points of move per point of disagreement. **Primary result:** not distinguishable: no claim.

## Addendum V: is it the model, or the early line?

y and x share Pinnacle's line at d, so noise in that line alone makes the slope positive. The baseline is the market's own view before d: team ratings fitted to Pinnacle's closing lines of games already final. The joint regression is the Addendum V secondary.

- Games: 79 in 8 weeks; 79 with a baseline (week 1 has none).
- Joint regression, model coefficient: +0.107 (-0.067 to +0.268; 79 clusters); baseline coefficient: +0.020 (-0.110 to +0.156; 79 clusters). Not established beyond the market's own earlier closes: the model coefficient's interval includes 0 or it does not beat the permutation null.
- Addendum W null, the model coefficient with model lines shuffled within weeks (1,000 permutations): 97.5th percentile +0.009; the observed coefficient exceeds it.
- Baseline alone: +0.088 (-0.016 to +0.178; 79 clusters).
- Model lines shuffled within each week (1,000 permutations): mean slope -0.003, 95% of permutations -0.029 to +0.024.
- Frozen first (decisions after Addendum O was committed): +0.146 (+0.012 to +0.260; 69 clusters) over 69 games.
- Week-block bootstrap of the primary slope: +0.122 (+0.027 to +0.261; 8 clusters).

## Secondary: the model's side at Pinnacle's line 6 days out (|disagreement| ≥ 1.5)

44 positions. Mean value at Pinnacle's no-vig close: -0.1% (-3.2 to +3.0). Secondary: not distinguishable: no claim.

Engine v3 (Addendum T secondary; MS-059 line conversion, logit scale): -0.1% (-3.2 to +2.9).

## Exploratory: value by size of the disagreement (added after the first run)

| Disagreement size (points) | Positions | Value at Pinnacle's close |
| -------------------------- | --------- | ------------------------- |
| 1.5–2.5                    | 19        | -2.6% (-7.0 to +1.2)      |
| 2.5–3.5                    | 8         | +2.2% (-5.4 to +10.7)     |
| 3.5–+                      | 17        | +1.6% (-4.2 to +7.1)      |

## What this can't see

Injury and QB news (the model line here is ratings-only); openers more than 14 days out; earlier seasons (no early lines before 2026 without paid history).
