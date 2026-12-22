# System factory: first registered run (MS-109)

_Generated 2026-12-22 14:53 UTC · commit `e0f398d` · reproduce with `marketscope_research.systems.run`._

**3,651,898 rules generated; 36,390 are distinct and have enough games.** Rules: `research/PREREGISTRATION.md`, Addendum AJ. A system that validates is a candidate for paper trading, not a claim. **Analysis, not betting advice.**

## The funnel

| Slate   | Games | Generated | Systems | t of 2+: real, luck (95% of worlds below) | Best t: real, luck (95%) | Passed | Expected by luck | After merging | Validated |
| ------- | ----- | --------- | ------- | ----------------------------------------- | ------------------------ | ------ | ---------------- | ------------- | --------- |
| prices  | 224   | 3,621,520 | 29,435  | 15, 581 (997)                             | 3.1, 3.9                 | 0      | –                | 0             | 0         |
| openers | 2209  | 19,466    | 3,750   | 3, 77 (143)                               | 2.5, 4.1                 | 0      | –                | 0             | 0         |
| closing | 5947  | 10,912    | 3,205   | 4, 68 (120)                               | 2.5, 4.1                 | 0      | –                | 0             | 0         |

Merging and validation only happen to systems that pass. `closing` is the control group.

## Did the best early systems keep working?

| Slate   | Average system | Top 1%, early | The same systems, later | Spread of true edges |
| ------- | -------------- | ------------- | ----------------------- | -------------------- |
| prices  | -4.3%          | +0.7%         | -1.4%                   | +0.1%                |
| openers | -4.4%          | +1.3%         | -2.3%                   | +0.2%                |
| closing | -4.5%          | +10.9%        | -2.3%                   | +0.0%                |

## By family

| Slate   | Family    | Systems | Passed | After merging | Validated | Best shrunk estimate |
| ------- | --------- | ------- | ------ | ------------- | --------- | -------------------- |
| prices  | model     | 5,198   | 0      | 0             | 0         | -0.1%                |
| prices  | movement  | 11,478  | 0      | 0             | 0         | +0.5%                |
| prices  | price     | 6,080   | 0      | 0             | 0         | +0.8%                |
| prices  | situation | 6,679   | 0      | 0             | 0         | -1.6%                |
| openers | model     | 1,628   | 0      | 0             | 0         | -1.7%                |
| openers | situation | 2,122   | 0      | 0             | 0         | -1.8%                |
| closing | situation | 3,205   | 0      | 0             | 0         | -2.6%                |

## prices: strongest after merging

None passed the early period.

## openers: strongest after merging

None passed the early period.

## closing: strongest after merging

None passed the early period.
