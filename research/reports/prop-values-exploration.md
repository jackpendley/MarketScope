# Do the new player values improve prop projections? (exploratory, MS-111)

_2026-12-22. Exploratory: not registered, no claim. Football results only; no prop price was read. 2025 was left out._

**Short answer:** recent snap counts help; player quality adds nothing reliable beyond them.

## What was compared

MS-105's projection models (Addendum AG), with their frozen settings, refitted with extra inputs. Each season 2022–24 is predicted from earlier seasons only. Every input uses only earlier games: MS-106's stored value for a player-game leaves that game out, and expected snaps come from earlier games that season (2-game half-life). Values start in 2019; earlier training rows have them blank.

Change in Poisson deviance (lower is better), with 95% intervals from resampling games:

| Added input                                       | Receptions             | Receiving yards        | Rushing yards          | Passing yards          |
| ------------------------------------------------- | ---------------------- | ---------------------- | ---------------------- | ---------------------- |
| Player's value per play                           | +0.05 (−0.11 to +0.22) | −0.02 (−0.14 to +0.10) | +0.27 (−0.25 to +0.80) | −0.44 (−1.95 to +1.02) |
| **Expected snaps**                                | −1.41 (−1.87 to −0.93) | −1.05 (−1.47 to −0.63) | −1.18 (−1.72 to −0.64) | −2.12 (−3.57 to −0.65) |
| Expected starting quarterback's value             | +0.05 (−0.04 to +0.14) | +0.10 (+0.01 to +0.19) | +0.15 (−0.11 to +0.41) | −1.10 (−2.26 to −0.02) |
| Value of absent teammates and opposing defenders  | +0.08 (−0.01 to +0.16) | +0.08 (−0.01 to +0.17) | +0.02 (−0.23 to +0.29) | −0.11 (−0.58 to +0.35) |
| Value of the opposing defense's available players | +0.05 (−0.06 to +0.17) | +0.04 (−0.05 to +0.13) | +0.19 (−0.17 to +0.54) | −0.02 (−0.48 to +0.42) |
| All of them, plus the offensive line's value      | −1.46 (−1.95 to −0.94) | −1.16 (−1.57 to −0.77) | −0.94 (−1.64 to −0.26) | −3.54 (−5.53 to −1.60) |

Figures are percentages of the current model's deviance. Player-games: 9,980 for each receiving stat, 3,783 rushing, 1,768 passing.

## What it means

- **Expected snaps** improve all four stats, in every one of the three seasons. They need only snap counts, not player values.
- **Quality** is mostly in the model already, through each player's own production and the betting line.
- **Passing yards** gain a little from quarterback value, but the interval nearly touches zero and most of it comes from 2024.
- **A better projection is not an edge.** Prices may already reflect snap counts. That takes a new projection version, registered before any prop price from week 10 onward is read, and a test on those prices.

## Limits

Seven input sets were tried on four stats, so the weaker results should not be trusted. The settings were tuned on 2022–24 for the current inputs. MS-106's quality rates and penalties were set with data through 2025, a mild look ahead that favors the values, and they still add nothing.

_Player stats, snaps and injuries: nflverse (CC-BY 4.0) and PFR via nflverse. Player values derive from FTN Data via nflverse (CC-BY-SA 4.0)._
