# Moving Pinnacle's chance to a fantasy app's line (MS-183, part 1)

_Generated 2027-01-02 14:03 UTC · commit `5c91c7d` · reproduce with `marketscope_research.run_fantasy_lines --fit`._

Rules: `research/PREREGISTRATION.md`, Addendum BS and its Amendment A. Chosen on 2023, checked on 2024; no 2025 or 2026 price is read. **Development, no claim. Analysis, not betting advice.**

## The shape chosen on 2023

Log loss at Pinnacle's own earlier lines that differ from its last; lower is better.

| Stat            | Lines | Moved lines | Normal | Count  | Chosen |
| --------------- | ----- | ----------- | ------ | ------ | ------ |
| attempts        | 534   | 683         | 0.6839 | 0.6826 | count  |
| completions     | 501   | 479         | 0.6771 | 0.6786 | normal |
| passing_tds     | 551   | 87          | 0.5837 | 0.5958 | normal |
| passing_yards   | 551   | 2,244       | 0.6889 | 0.6894 | normal |
| receiving_yards | 3,361 | 8,434       | 0.6917 | 0.6928 | normal |
| receptions      | 2,928 | 862         | 0.6813 | 0.6837 | normal |
| rushing_yards   | 1,499 | 3,835       | 0.6921 | 0.6969 | normal |

## Are the moved chances honest on 2024?

Pinnacle's own moved lines, for the side it makes likelier.

| Stat            | Moved lines | Chance given | Won   |
| --------------- | ----------- | ------------ | ----- |
| attempts        | 698         | 53.3%        | 55.9% |
| completions     | 494         | 54.6%        | 57.9% |
| passing_tds     | 27          | 68.4%        | 25.9% |
| passing_yards   | 1,732       | 52.0%        | 50.8% |
| receiving_yards | 6,741       | 52.5%        | 50.8% |
| receptions      | 988         | 60.4%        | 64.4% |
| rushing_yards   | 2,851       | 53.0%        | 52.2% |

## The apps' lines on 2024

| Picks                       | Count | Decided | Chance given | Won (95%)            | Chance at Pinnacle's last look |
| --------------------------- | ----- | ------- | ------------ | -------------------- | ------------------------------ |
| **PrizePicks, 55% or more** | 229   | 225     | 56.0%        | 56.9% (50.9 to 62.8) | 54.7% (54.3 to 55.1)           |
| **Underdog, 55% or more**   | 189   | 183     | 55.9%        | 54.6% (47.8 to 61.5) | 54.5% (53.9 to 55.0)           |
| Both, attempts              | 20    | 20      | 55.6%        | 50.0% (26.3 to 73.9) | 54.6% (53.3 to 55.6)           |
| Both, completions           | 38    | 38      | 55.9%        | 52.6% (36.1 to 70.0) | 55.3% (54.7 to 56.0)           |
| Both, passing_tds           | 3     | 3       | 55.5%        | –                    | –                              |
| Both, passing_yards         | 19    | 19      | 55.8%        | 63.2% (36.8 to 88.2) | 53.0% (51.4 to 54.6)           |
| Both, receiving_yards       | 135   | 134     | 55.9%        | 58.2% (48.4 to 68.0) | 54.7% (54.1 to 55.2)           |
| Both, receptions            | 77    | 69      | 56.1%        | 52.2% (39.4 to 64.6) | 54.8% (53.9 to 55.6)           |
| Both, rushing_yards         | 126   | 125     | 56.1%        | 55.2% (46.3 to 64.5) | 54.4% (53.6 to 55.1)           |

Dropped: none. A stat is dropped only if its 2024 picks won less than half **and** its moved chances are off by more than 3 points. Pinnacle hardly priced rush attempts in these seasons, so they have no shape and count only where the app's line is Pinnacle's own.

_Results: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._
