# Player value: how it works, what was wrong, and the MS-106 plan

> **Result (ADR-127):** both rules passed and the site switched to MS-106.
>
> - **R1:** team reconstruction Δ MSE −0.0011, not significant.
> - **R4:** All-Pro panel +0.019.
> - **Fixed:** quarterback values are now on the points scale. Role, games and small samples behave as section 2 asks.
> - **Not fixed:** individual linemen and blocking tight ends can't be separated with free data. Cross-validation gives individual linemen the heaviest penalty, and the line's value sits in the team unit.
>
> Full results: `apps/football/reports/ms106-player-value.md`.

This is the plan for MS-106, player value 2.0. The frozen, pre-registered version is
`apps/football/src/marketscope_football/ratings/design_ms106.py`. If the two ever differ, the design file wins.

## 1. Why: Jack's review of `/players` (2026-12-22)

Jack read the board and flagged these, on offense:

| Player or group | Concern                                                                                          |
| --------------- | ------------------------------------------------------------------------------------------------ |
| Jaxson Dart     | 6th among QBs after 2 games this season                                                          |
| Malik Willis    | 7th among QBs                                                                                    |
| Kyren Williams  | 3rd among RBs, though Blake Corum has taken his snaps                                            |
| Backup RBs      | Estime, Gainwell, Ty Johnson, Perine, Ray Davis and Emmett Johnson rank high                     |
| Alec Pierce     | shows 5 games; he played 2 this season                                                           |
| Tight ends      | Darnell Washington is low; McBride and Bowers should lead; Likely is underrated, Kraft overrated |
| Offensive line  | ranks look like team ranks; Trent Williams, Quenton Nelson and Penei Sewell are far down         |

He asked for the same review of the defense.

## 2. What we found (`apps/football/reports/ms106-diagnostics.md`)

The site's number is MS-067b's forecast value (ADR-093):

> points per game = (blend − replacement) × plays per game

Here, blend = w × box-score value + (1 − w) × 2023–25 lineup value, with w = snaps / (snaps + 400). Snaps, games and
plays per game all cover the last 365 days.

Seven defects explain every case Jack raised:

| #   | Defect                                                                                                                      | Who it explains                                                                                                                               |
| --- | --------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | Box-score rates go in raw, whatever the sample. A rate from 76 snaps counts like a season's.                                | Dart (EPA per dropback +0.31 in 2 games), Ray Davis, Ty Johnson (+0.67 receiving EPA per target), Pierce                                      |
| D2  | The blend ignores how much evidence the old value holds, and the 365-day window mixes two seasons.                          | Willis: +0.046 per play from a few hundred backup snaps in 2023–25 still gets 42% weight over 560 below-average snaps this season             |
| D3  | Role is a 365-day average of snaps.                                                                                         | Kyren Williams keeps 2025's role (43 plays a game) while Corum played 74–83% in weeks 12–15. Pierce's 5 games are 3 from 2025 and 2 from 2026 |
| D4  | A single EPA plus-minus can't separate players who are always on the field together. It spreads their shared credit evenly. | Whole lines rank together (Buffalo, Tampa Bay, the Rams). It's also why quarterback values were compressed about 2.8× (ADR-093)               |
| D5  | Blocking, coverage detail and penalties aren't measured. The tight-end model reads receiving only.                          | Washington's box-score value is +0.0004; linemen have only snap share and a team pressure split                                               |
| D6  | Replacement level sits near average, because backups are shrunk toward zero.                                                | Everyone looks "above replacement"                                                                                                            |
| D7  | The board ranks per game when playing, over 365 days.                                                                       | Dart, with 2 games, ranks beside starters with 14                                                                                             |

D4 matters most for linemen, and it cuts both ways:

- the Bills' line shares Josh Allen's value;
- Sewell, playing beside a strong offense, can't be separated from it either.

## 3. What the research says

- **nflWAR** (Yurko, Ventura and Horowitz, [JQAS 2019](https://arxiv.org/abs/1802.00998)):
  - it credits plays to the players involved: passer, targeted receiver, rusher;
  - it adds a team-side-gap effect for blocking on runs and the opposing defense;
  - shrinkage differs by position group (multilevel models);
  - replacement comes from roster depth.

  It covers skill players only.

- **Hierarchical Bayesian plus-minus** (Sabin, ESPN, [JQAS 2021](https://ideas.repec.org/a/bpj/jqsprt/v17y2021i4p313-364n4.html)): position-specific penalties beat one penalty for everyone out of sample. The prior matters most for linemen, who have no box-score stats.
- **Box-score priors** (basketball's xRAPM and BPM; [APBRmetrics](https://apbr.org/metrics/viewtopic.php?t=9844)): fit a box-score model to plus-minus, then use it as each player's prior.
- **Individual line data that's free:**
  - [ESPN's pass-block and pass-rush win rates](https://www.espn.com/nfl/story/_/id/49672562/nfl-new-pass-block-push-rush-win-rates-formula-takeaways-analytics) publish only top-10 lists.
  - [SIS DataHub](https://www.sportsinfosolutions.com/football/) blown blocks are view-only, with downloads in the paid tier.
  - PFF is paywalled. We never work around paywalls.

  So individual line value has to come from four free signals:
  - on-field lineups with the play's pressure flag (`was_pressure`, in nflverse participation 2016–25);
  - who played when starters were out;
  - penalties charged to the player (`penalty_player_id` in play-by-play);
  - market and role priors: contract, draft position, career snaps.

**What's free and used:**

- **Play-by-play:** EPA, play detail, penalty players and run gaps.
- **Participation 2016–25:** all 22 players, plus pressure, time to throw and pass rushers.
- **PFR advanced stats by week (2018+):**
  - pressures, hurries, hits and blitzes;
  - yards before and after contact, and broken tackles;
  - drops and bad throws;
  - coverage targets, yards, air yards, yards after catch and passer rating allowed.
- **Next Gen Stats by week:**
  - passing: time to throw, aggressiveness and CPOE;
  - receiving: separation and yards after catch over expected;
  - rushing: rush yards over expected.
- **FTN charting (2022+):** drops, created receptions and QB-fault sacks.
- **Other sources:** PFR snap counts, OverTheCap contracts and draft picks.

**Not available:** 2026 lineups (participation is published after the season). This season's values lean on box-score data and last season's lineups.

## 4. The method

### 4.1 Components instead of one number

Three plus-minus models run on every play from 2016–25. Each model gives every player a coefficient per role and has
its own penalty per position:

| Model                          | Plays                             | Who has columns                                                | What it measures                                  |
| ------------------------------ | --------------------------------- | -------------------------------------------------------------- | ------------------------------------------------- |
| **PR** pressure                | dropbacks                         | QB, RB, TE, OL; every defender                                 | pass protection and pass rush                     |
| **PE** passing beyond pressure | dropbacks                         | QB, receivers on the field, the targeted receiver; LBs and DBs | passing, receiving, coverage                      |
| **RU** designed runs           | runs                              | all 22, plus the ball carrier                                  | rushing, run blocking (OL, TE, WR), run defense   |
| **PEN** penalties              | penalties that wiped out the play | the player charged                                             | discipline (holding, false starts, DPI, offsides) |

Two rules stop linemen absorbing other players' value:

- **Structural zeros.** On pass plays, linemen act only through pressure. They have no column in PE, so they can't share the quarterback's passing value.
- **Unit columns.** Each team-season gets an offense column and a defense column, for scheme and coaching. Cross-validation decides how much they absorb.

Pressure coefficients convert to points with the measured cost of a pressure: EPA on pressured dropbacks minus EPA on clean ones. Penalties are counted, not fitted: each one costs its play's EPA.

The penalties for every role and position are chosen once, by cross-validation on 2016–18. That's before every test season, and it avoids MS-067b's unstable one-season choices.

### 4.2 A box-score model per position, with sample-size shrinkage

Each component's plus-minus is predicted from box-score stats, and that prediction becomes the player's prior.

**New:**

- **Shrinkage:** every rate is shrunk toward its position mean by its own measured reliability (split-half, odd against even weeks). A rate on 76 snaps barely moves from the mean; one on 600 snaps mostly stands.
- **Role and market features:** draft position, contract cap share, age, career snaps and last season's snap share. A backup with a hot small sample is pulled toward what backups usually are, not toward starters.
- **Richer stats** per position (the full list is `FEATURES` in the design):

| Position | Stats                                                                                                                                                                                |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| QB       | EPA per dropback, CPOE, pressure and sack rates, bad throws, time to throw, aggressiveness, QB-fault sacks, rushing, penalties                                                       |
| RB       | rushing EPA, rush yards over expected, yards after contact, broken tackles, targets per pass snap, receiving EPA, drops                                                              |
| WR/TE    | targets and air yards per pass snap, EPA per target, separation, YAC over expected, drops, broken tackles, created receptions; TEs add their share of run-play snaps (blocking role) |
| OL       | pass-protection plus-minus (MS-066), the team's yards before contact and pressure rate while he played, snap rate, penalties                                                         |
| DL/LB    | pressures, hurries, hits, sacks per pass-rush snap, tackles for loss, missed tackles; LBs add coverage                                                                               |
| DB       | targets, yards, air yards, YAC and passer rating allowed, interceptions, passes defended, tackles, blitzes, penalties                                                                |

### 4.3 Three views of a player

1. **Season value: what he did.**
   - Points above replacement over the season, and WAR (÷ 35.3 points per win). Missed games add nothing.
   - 2016–25 uses that season's lineups.
   - 2026 to date is the box-score model, labeled as such.
2. **Forecast quality: what to expect per play.** A precision-weighted update:

   > quality = (κ × window plays × window value + this season's plays × this season's box-score value) / (κ × window plays + this season's plays)

   κ, the weight on past seasons, is chosen per position from earlier seasons only. A player with a thin record starts from the role-and-market prior.

3. **Current value: what he's worth next game.**
   - It's quality above replacement × expected snaps.
   - Expected snaps are a recent-games average, with the half-life chosen on 2016–18.
   - So Corum's last four games count far more than Kyren Williams's 2025.

**Replacement** comes from the backups who actually filled in when a regular missed, pooled over 2016–25.

## 5. How we'll know it's better (pre-registered)

| Test                       | What                                                                                                                                                                                                                                               | Rule                 |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------- |
| **R1** team reconstruction | For every team-game 2020–2026, add up each player's forecast quality × his snap share. Does it predict the offense's EPA per play, out of sample (rolling origin)? Compared with the current values, paired by game, with a season-block interval. | **must be no worse** |
| **R2** scale               | The fitted slope: 1 means values are really in points.                                                                                                                                                                                             | reported             |
| **R3** stability           | Year-to-year correlation by position.                                                                                                                                                                                                              | reported             |
| **R4** All-Pro panel       | AP All-Pro first and second teams 2016–25 (473 selections, transcribed beforehand; never a model input). Their mean percentile by season WAR at their position, compared with today's values.                                                      | **must be no worse** |
| **R5** role                | Error of expected snaps next game, by half-life and against today's 365-day average.                                                                                                                                                               | reported             |
| **R6** Jack's list         | The named players before and after, with their components.                                                                                                                                                                                         | reported             |

**Decision:**

- **Both rules pass:** the site switches to MS-106.
- **Either rule fails:** the result is published, the site keeps today's values, and only the display fixes that don't depend on the model ship. Those are this season's games and snaps, ranking the season by total value, and role from recent games.

## 6. Rollout, one PR each

1. **Pre-registration:** this plan, the design file, the diagnostics and the All-Pro panel. Rebase-merged before any value is computed.
2. **Code and tests:**
   - data loaders, registered in `data_licenses.py`;
   - the component models with per-class penalties;
   - shrinkage, the box-score models and the three views;
   - the validation runner.

   Unit tests on synthetic data cover: planted effects recovered, structural zeros respected, shrinkage constants recovered, and no test season leaking into its own fit.

3. **Run and report:**
   - `reports/ms106-player-value.md` and ADR-127;
   - the trials registry and ledger;
   - a merge commit with the run records.
4. **Site** (if the rules pass):
   - a migration adding components, quality and role to `nfl_player_values`;
   - the board's season, current and quality views;
   - components on player pages;
   - team pages, and the injuries view's "worth X points when he plays";
   - the daily ingest;
   - e2e tests.
5. **Docs:** ROADMAP, PROJECT_STATUS, CLAUDE.md commands, DATA_SOURCES.

## 7. Limits, stated up front

- **Individual linemen stay the hardest call.**
  - Without tracking or charting, a lineman is separated from his linemates only when one of them misses snaps, through penalties, and through the priors.
  - Units (whole lines) are measured well. Individuals less so, and the site should say so.
- **2026 has no lineups yet.** This season's values are box-score estimates until nflverse publishes participation.
- **Running back value is small and noisy everywhere.** Public research agrees, and we expect running backs' values to stay small.
- **The ratings model is untouched.** Using these values in a ratings version needs its own pre-registration. ratings-v1.4's player term made estimates worse (ADR-105).

## 8. MS-113: linemen, blockers and the other limits (pre-registered 2026-12-22)

The frozen version is `apps/football/src/marketscope_football/ratings/design_ms113.py`; if the two differ, the design file wins.

### 8.1 The exact limitation

A plus-minus model learns a player's effect only from the plays his team runs without him.

| Regular starters (≥60% of team plays, 2020–25) | Median on-field share | Team plays without him per season |
| ---------------------------------------------- | --------------------- | --------------------------------- |
| Offensive line                                 | 91%                   | **100**                           |
| Quarterback                                    | 92%                   | 90                                |
| Wide receiver                                  | 76%                   | 261                               |
| Tight end                                      | 72%                   | 305                               |
| Running back                                   | 66%                   | 354                               |
| DB / LB / DL                                   | 83% / 79% / 69%       | 188 / 223 / 330                   |

- **Why 100 plays isn't enough.** EPA per play has a standard deviation of 1.38, so 100 plays leave a standard error near 0.14 EPA per play. A real individual lineman effect is likely 0.01–0.03.
- **Why quarterbacks escape it.** They have rich individual box scores. Linemen have none, because no public source charges a pressure or a run result to a blocker.
- **Blocking tight ends.** They rotate enough to be measured. The problem is that public lineups don't say whether a tight end ran a route or blocked.

### 8.2 What MS-113 adds

1. **Run direction.** The depth chart gives every lineman's slot (LT/LG/C/RG/RT), and play-by-play gives each run's direction. A run aimed at left tackle is charged mostly to the LT and LG, and a run off the right end to the RT and the tight ends. This separates the left tackle from the right tackle inside one line, with about 150–250 aimed runs per lineman per season instead of about 100 plays without him.
2. **Charted pass protection (Big Data Bowl, ADR-129).** PFF-charted pressures allowed per blocker on 17 weeks of 2021–22 serve two purposes:
   - they show how much linemen truly differ, which sets how much the model should shrink them;
   - they train a prior from public stats (penalties, the line's pressure rate with and without him, draft position, contract), applied to every season.
3. **Line units, then individuals.** The team's protection and run-blocking unit values are kept and published. Each lineman gets his individual estimate plus a snap-weighted share of his line's value, so the linemen of a team add up to the line.
4. **Tight ends: route or block.** The Big Data Bowl's route flags train a route-rate model from public stats. Each tight end's value is split into receiving and blocking.
5. **Special teams.** Kickers, punters and returners get a value, and K and P join the board.
6. **The other limits:**
   - κ is chosen against the rest of the season, which removes MS-106's circularity;
   - forecasts are calibrated to the points scale from earlier seasons (defense was compressed about 1.7×);
   - values come with intervals and rank ranges;
   - a garbage-time variant is tested;
   - a charted coverage prior is added for defensive backs.

### 8.3 How we'll know

- **Rules against MS-106:**
  - team reconstruction (R1) must not get worse;
  - the All-Pro + Pro Bowl panel percentile (R4) must not fall.
- **The line changes ship only if:**
  - linemen's year-to-year stability is at least MS-106's (O1);
  - linemen's pass-protection values track the charted pressures of a Big Data Bowl season they weren't fitted on better than MS-106's do (O2).
- **If the line changes fail,** team line values are still published, and individual linemen stay as in MS-106.

### 8.4 Amendment A: the 2022 charted data was withdrawn (2026-12-22)

Kaggle withdrew the 2024 and 2025 Big Data Bowl editions' data, so the 2022 charted weeks above no longer exist. `ratings/design_ms113a.py` was fixed before any Big Data Bowl row was read. It replaces them with the 2027 edition: Next Gen Stats charting on every snap of the 2023–25 rookie classes, 2023–25 seasons.

- **Pass protection** learns from 2021 (PFF, every player, 8 weeks) and 2023–25 (NGS, rookies only, full seasons).
- **O2** checks each source's seasons against a prior fitted on the other source.
- **The tight-end route model** learns from rookie tight ends 2023–25, which include Darnell Washington, Sam LaPorta, Dalton Kincaid and Brock Bowers.
- **The charted coverage prior is dropped,** because neither source names a coverage matchup.

### 8.5 Amendment B: tight-end routes over on-field dropbacks (2026-12-22)

The 2027 edition has a row for a tight end only when he ran a route, so counting his rows gave every tight end a route rate of 1.0. The first run stopped there, before any value was fitted. `ratings/design_ms113b.py` divides his route rows by his dropbacks on the field from the lineups. On cohort tight ends that ratio runs from 0.55 to 0.97.

### 8.6 Result (ADR-130)

MS-113 fails, and the site keeps MS-106.

| Rule                                | MS-113   | MS-106 | Verdict       |
| ----------------------------------- | -------- | ------ | ------------- |
| Team reconstruction, Δ MSE          | +0.00002 | –      | fails (a tie) |
| All-Pro + Pro Bowl panel            | 0.814    | 0.814  | passes        |
| Linemen's year-to-year stability    | 0.28     | 0.33   | fails         |
| Tracking held-out charted pressures | 0.13     | 0.28   | fails         |

- **Linemen genuinely differ in pass protection.** Their charted pressure rates have a split-half reliability of 0.65.
- **Play data can't tell which lineman the difference belongs to.** Giving linemen more room made their values noisier, not more accurate.
- **The exact limitation is identification.** It isn't how much the model shrinks linemen.

Report: `apps/football/reports/ms113-player-value.md`.

## 9. MS-161: repaired inputs and every public Next Gen field (ADR-169)

- **Three input errors were found in MS-106:** averages for Pro Football Reference stats and rushing yards over expected were estimated partly on seasons without data (about a third of the true rate, with too little pull toward average); quarterback time to throw and aggressiveness were never used, although the report says so; FTN charting stats were dropped.
- **Repairing them (B) or also adding nine Next Gen fields and routes (C) fails the pre-registered rule:** team-offense error rises by 0.00009 and 0.00015. **The site keeps MS-106.**
- **C ranks All-Pros and Pro Bowlers slightly higher** (0.820 against 0.814). The new fields help most for running backs and tight ends.
- **Next step, if Jack wants it:** repair only the first error as its own registered version at the 2027 rebuild. It is neutral for prediction and mostly moves defensive backs.

Report: `apps/football/reports/ms161-player-value.md`.
