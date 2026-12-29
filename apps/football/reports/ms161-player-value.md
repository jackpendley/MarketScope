# MS-161: player value with corrected shrinkage and every public Next Gen Stats field

_Pre-registered in `ratings/design_ms161.py` (4cab476) before any corrected value was computed; code 3edd30e, committed before any score was read. Seasons 2016–26. Model estimates._

## Decision

**The site keeps MS-106.** Neither the corrected version nor the extended one predicts games better, and both rules were fixed in advance.

- **A, published:** MS-106 exactly. The rerun matches its saved values to the last digit.
- **B, corrected:** three errors in how MS-106 handled its box-score inputs (below), repaired.
- **C, extended:** B plus nine more Next Gen Stats fields and route-based rates.

| Test                                                  | No player values | A       | B       | C       |
| ----------------------------------------------------- | ---------------- | ------- | ------- | ------- |
| R1, team offense error (lower is better)              | 0.04173          | 0.03713 | 0.03722 | 0.03728 |
| R1b, the same from this season's stats only, week 10+ | 0.04268          | 0.03701 | 0.03727 | 0.03731 |
| R4, All-Pro and Pro Bowl percentile (higher)          | –                | 0.8143  | 0.8178  | 0.8196  |

| Comparison  | R1 error (95% range)            | R1b error (95% range)           | R4 percentile (95% range)    |
| ----------- | ------------------------------- | ------------------------------- | ---------------------------- |
| B against A | +0.00009 (+0.00002 to +0.00015) | +0.00026 (+0.00001 to +0.00043) | +0.0035 (+0.0003 to +0.0071) |
| C against B | +0.00006 (−0.00002 to +0.00015) | +0.00004 (−0.00010 to +0.00016) | +0.0019 (+0.0006 to +0.0033) |
| C against A | +0.00015 (+0.00006 to +0.00026) | –                               | +0.0054 (+0.0020 to +0.0092) |

- **B fails** because its R1 range lies wholly above zero. **C fails** because both its errors are larger than A's.
- **The differences are small.** Player values remove 0.0046 of R1's error; B gives back 2% of that and C 3%.
- **The extended version does recognize good players better.** The new fields help most for running backs (+0.012 over B) and tight ends (+0.008). So Next Gen Stats describe who is good, but they don't improve what the values say about a team's next game.

## The three errors in MS-106

1. **Seasons without data were counted as zeros.** Pro Football Reference's advanced stats and Next Gen's rushing yards over expected start in 2018, but the constants that pull small samples toward average were estimated on 2016–18. The averages came out at about a third of the truth (quarterback pressure rate 0.084 against 0.231), and the pull was far too weak (17 dropbacks against about 235).
2. **Time to throw and aggressiveness were never used.** Their denominator pointed at rushing attempts. MS-106's report says this was fixed; it wasn't.
3. **The charting stats (created receptions, sacks that were the quarterback's fault) were dropped** for lacking 2016–18 data.

## Where the harm comes from (exploratory, after the scores)

- **It is almost all at quarterback.** Changing only quarterbacks reproduces nearly the whole loss (R1 +0.00008 of +0.00009).
- **It comes from re-estimating every constant each year** (+0.00006, range above zero) and from the two quarterback style stats (+0.00003, not significant). Repairing error 1 alone is neutral (+0.00001, −0.00004 to +0.00005).
- **For wide receivers the new fields fit better and predict slightly worse:** the fit to receiving value rises from 0.665 to 0.682, and the team error by 0.00006.

## What repairing error 1 alone would change on the site

Rank changes in 2026 among players with at least 200 plays:

| Group | Typical move | Largest move |
| ----- | ------------ | ------------ |
| QB    | 2            | 10           |
| RB    | 0            | 5            |
| WR    | 1            | 10           |
| TE    | 0            | 6            |
| OL    | 1            | 7            |
| DL    | 2            | 16           |
| LB    | 3            | 19           |
| DB    | 9            | 116          |

Defensive backs are the ones affected: the correlation between old and new values is 0.947. This is worth registering as its own version for the 2027 rebuild, since it is neutral for prediction and wrong for no good reason today.

## Routes, rebuilt from free data

Checked before the design was fixed, against charted roles from 2021 weeks 1–8 (NFL Big Data Bowl 2023 edition, PFF charting):

| Position | On the field for a dropback and ran a route | Spread between players |
| -------- | ------------------------------------------- | ---------------------- |
| WR       | 99.8%                                       | 0.4 points             |
| TE       | 86.6%                                       | 8.9 points             |
| RB       | 81.6%                                       | 8.8 points             |

- **Finished seasons (2016–25):** lineups for every dropback times those rates. A tight end or back who blocks more than usual gets too many routes, so his yards per route are too low.
- **The season in progress:** lineups aren't published yet, so on-field dropbacks come from snap counts. Tested on 2019–25 with earlier seasons only, the typical error is 4% (WR), 7% (TE) and 6–8% (RB); one player in ten is off by 13%, 18% and 20%. Yards per route from the estimate correlate 0.97–0.99 with yards per route from the lineups.

## Limits

- R1 measures offense only, so it says little about defensive fields.
- Pro Bowl voting leans toward good teams and famous players.
- Next Gen Stats publishes no pressure probability, get-off or coverage separation by defender. Those exist only in small Big Data Bowl samples.
- MS-113, MS-114, MS-156 and MS-158 used MS-106's values and keep their published results.

## Credits

nflverse (CC-BY 4.0); NFL Next Gen Stats and Pro Football Reference via nflverse; FTN Data via nflverse (CC-BY-SA 4.0); NFL Big Data Bowl (NGS tracking, PFF charting) via Kaggle (non-commercial).
