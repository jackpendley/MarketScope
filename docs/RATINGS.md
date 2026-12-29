# MarketScope Ratings — design (frozen before data)

_Design frozen 2026-10-17 (ADR-028), before any football data was loaded or any parameter fitted. Results sections are added as milestones land; the design sections change only through a new ADR, and the change is recorded in the changelog at the bottom._

MarketScope Ratings is **"KenPom for the NFL"**: opponent-adjusted offensive, defensive and special-teams efficiency, with tempo, luck and strength of schedule, presented the way KenPom presents college basketball. Under the hood it is a dynamic, point-in-time model built on nflverse play-by-play (EPA), with QB, availability, coaching and context layers, evaluated honestly against simple benchmarks and against the betting market.

Ratings are a **model estimate**. They are shown with their measured error and are never a pick or a betting recommendation (CLAUDE.md rules).

## Prior art: how the established models work, and what we take from each

| Model                                                                     | Core design                                                                                                                                                                                                                                | Published parameters / findings                                                                                                                                                                                                                                                                                                                                                               | What MarketScope adopts                                                                                                                                                                           |
| ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **FiveThirtyEight NFL Elo** (2014–23)                                     | Points-based Elo with a margin-of-victory multiplier. QB adjustment: rolling QB value vs the team's baseline. Season reversion and a Vegas win-total blend                                                                                 | HFA 65 Elo points, later lowered and made venue-specific (~48). Bye +25 Elo. Travel-distance term                                                                                                                                                                                                                                                                                             | Elo as a **benchmark**. The QB-swap idea (compare the starter's rolling value with the team's QB baseline). Travel distance as a candidate factor                                                 |
| **ELWAY** (Nate Silver, 2025–26)                                          | Separate offense and defense ratings, not zero-sum. 2026 version uses points per drive from 7 components. QBERT QB model. WAR-based injuries. Coaching effect. Roster-based preseason prior. Full-tiebreaker simulation                    | 1 pt ≈ 21.5 Elo. HFA 1–3.5 pts, +0.75 in playoffs. Bye ≈ +1 pt, +0.3 pt per extra rest day. QB ≈ 30% of player value. **Questionable QB plays ~70%, doubtful ~7%.** Non-QB injuries 0.5–1 pt typical, max ~2. New coach negative for ~10 games. Rookie QBs improve over ~20 starts. Wind lowers totals. Clinched teams rest QBs in Week 18 ~⅔ of the time. Prior = 50/50 last season / roster | Separate offense and defense ratings. **Probabilistic availability by injury status.** Rookie-QB curve. Coaching-change factor. Week-18 rest flag. Its parameters become **our comparison table** |
| **nfelo** (open source, `greerreNFL/nfelo`, config v4.3.1)                | Elo updated from a blend of margin, WEPA (weighted EPA), DVOA and PFF signals. 538-style QB model. **Regression toward the market**, weighted by trailing model-vs-market error                                                            | k ≈ 9.1, between-season reversion ≈ 0.53, margin weight 0.74, WEPA 0.15. Market-regression floor 0.40; ~65% market weight optimal. The model alone loses slightly to the market; model + market beats it on Brier                                                                                                                                                                             | Using **several efficiency signals** (not just score). The **model + market blend as a research study** (the displayed rating stays pure performance)                                             |
| **ESPN FPI**                                                              | Points above average built from opponent-adjusted offense, defense and special-teams EPA per play. Trash time removed. QB adjustment (QBR-like, aging curve, rookies at replacement level). Extreme plays capped. Season simulated 10,000× | Data from 2006. Offense more stable than defense. NFL strength of schedule ≈ 1 win per season                                                                                                                                                                                                                                                                                                 | The rating scale (**points vs average on a neutral field**). Capping extreme plays. Replacement-level rookies. Offense/defense stability asymmetry                                                |
| **DVOA / DAVE** (FTN)                                                     | Each play vs the league baseline for its situation. Opponent-adjusted. DAVE blends the preseason projection early in the season                                                                                                            | —                                                                                                                                                                                                                                                                                                                                                                                             | Opponent adjustment per play. **Prior weight decays as the season accumulates plays** (the DAVE idea). DVOA itself is proprietary, so EPA replaces it                                             |
| **KenPom** (college basketball)                                           | Tempo-free adjusted offensive and defensive efficiency vs average opposition at a neutral site. Adjusted tempo. Pythagorean win% (exponent 10.25). Log5 matchup odds. **Luck** = actual win% − expected win%                               | —                                                                                                                                                                                                                                                                                                                                                                                             | The presentation: adjusted offense, defense and pace with ranks. A **luck** column. Time travel to any past week                                                                                  |
| **Inpredictable GPF**                                                     | **Market-implied ratings**: weighted least squares on point spreads gives Generic Points Favored, split into offense and defense using totals                                                                                              | The market updates team views ~15% after each result. HFA ≈ 2 pts                                                                                                                                                                                                                                                                                                                             | **Market-implied ratings** from the nflverse close (history) and our consensus (2026), compared with MarketScope ratings                                                                          |
| **Glickman & Stern (1998)**, Lopez et al. (2018), Stan re-implementations | **Bayesian state-space**: team strength follows an AR(1) process week to week, with extra season-to-season variance and reversion. Fit on margins, or on betting lines                                                                     | Comparable to betting lines in their era. NFL strength autocorrelation has fallen over time. **Rest study (arXiv 2408.10867): the bye edge was ~2.2 pts before the 2011 CBA and ≈ 0 since**                                                                                                                                                                                                   | **Core architecture**: a state-space / Kalman filter over unit strengths (below). Rest effects are **estimated, not assumed**                                                                     |
| **nflseedR** (nflverse, R)                                                | Season simulation with NFL tiebreakers to depth 3 (through strength of schedule)                                                                                                                                                           | —                                                                                                                                                                                                                                                                                                                                                                                             | The **reference for tiebreaker logic** if we build the simulation (MS-034)                                                                                                                        |

**Takeaways that shape our design:**

- Every strong system uses efficiency rather than results, adjusts for opponent, separates the QB, regresses toward a prior, and carries uncertainty.
- The best accuracy comes from blending with the market. We publish that as research, not in the displayed rating.
- Small effects (rest, travel, coaching) are inconsistent across systems. We estimate them ourselves and keep only those that improve validation.

---

## North star: "KenPom for the NFL" (the output contract)

The target is a KenPom-style system. The engine below can be modern (a Kalman filter), but **what users see, and how it reads, mirrors KenPom**, mapped from college basketball to the NFL.

### How KenPom's pieces map to the NFL

**Core ratings**

| KenPom                                                                       | MarketScope (NFL)                                                    | Definition                                                                                                                |
| ---------------------------------------------------------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| **AdjO**: points per 100 possessions vs an average D-I defense, neutral site | **AdjO**: points per drive vs an average NFL defense, neutral site   | Built from luck-adjusted, opponent-adjusted EPA, so it is "expected points per drive". The drive is the NFL's possession. |
| **AdjD**                                                                     | **AdjD**: points per drive allowed vs an average offense             | Lower is better, as in KenPom.                                                                                            |
| **AdjT**: possessions per 40 minutes vs an average-tempo opponent            | **AdjPace**: drives per game, and neutral seconds per play           | Opponent-adjusted. Feeds the totals.                                                                                      |
| **AdjEM** = AdjO − AdjD; teams are ranked by it                              | **AdjEM**: net points per game vs an average team on a neutral field | (AdjO − AdjD) × league drives per game + **AdjST**. The table is ranked by AdjEM.                                         |
| _(KenPom has no special teams)_                                              | **AdjST**: special-teams points per game vs average                  | NFL-specific column; heavily shrunk because it is noisy.                                                                  |

**Luck and strength of schedule**

| KenPom                                                             | MarketScope (NFL)                         | Definition                                                                                                                                                                                                                                   |
| ------------------------------------------------------------------ | ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Luck**: actual win% − win% expected from game-by-game efficiency | **Luck**: actual wins − **expected wins** | Expected wins = Σ over games of P(win \| that game's opponent-adjusted efficiency margin). The logistic fit is done on 2016–22. Also shown: **Pythagorean wins** (points-based, NFL exponent ≈ 2.37, refit).                                 |
|                                                                    | **Luck decomposition** (team page)        | Separates the luck into: one-score game record vs expected, fumble-recovery luck, opponent and own FG/XP luck, interception luck (INTs vs expected from passes defensed/thrown), and return-TD luck. KenPom shows one number; we show _why_. |
| **SOS AdjEM**: average AdjEM of opponents                          | **SOS** (games played)                    | Average _current_ AdjEM of opponents faced, adjusted for venue.                                                                                                                                                                              |
| **Opp O / Opp D**                                                  | **Opp AdjO / Opp AdjD**                   | Average current AdjO and AdjD of opponents faced.                                                                                                                                                                                            |
| **NCSOS** (non-conference SOS)                                     | **Non-division SOS**                      | The NFL analog.                                                                                                                                                                                                                              |
|                                                                    | **Remaining SOS**                         | Average AdjEM of opponents still to play (KenPom shows this implicitly through projected records).                                                                                                                                           |
|                                                                    | **Strength of opponent, per game**        | Opponent's AdjEM and rank _at the time of the game_ and _now_, shown in each game log row.                                                                                                                                                   |

**Four Factors, Pythag and preseason**

| KenPom                                                                      | MarketScope (NFL)                                                          | Definition                                                                                                                                                                                                                                                                     |
| --------------------------------------------------------------------------- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Four Factors** (eFG%, TO%, OR%, FT rate), offense and defense, with ranks | **"Five Factors" of football** (Connelly), offense and defense, with ranks | Efficiency (success rate), explosiveness (EPA per successful play), field position (average starting yard line), finishing drives (points per trip inside the 40), and turnovers (margin and luck-adjusted). Also pass/rush EPA splits, early-down EPA, PROE, sack rate, CPOE. |
| **Pythag / log5**: win probability vs an average team                       | **Win% vs average**, and model win probability for any pairing             | Computed from the key-number-aware margin distribution.                                                                                                                                                                                                                        |
| Preseason ratings that fade as games accumulate                             | Preseason prior that fades as data arrives                                 | The Kalman season-boundary reversion. The prior's weight decays automatically. The team page shows "% of rating from prior".                                                                                                                                                   |
| Diminishing returns for blowouts                                            | Win-probability-leverage weighting, plus a cap on extreme plays            |                                                                                                                                                                                                                                                                                |
| Slight recency weighting                                                    | Week-to-week process noise                                                 | Learned, not hand-set.                                                                                                                                                                                                                                                         |
| Per-team home-court advantage                                               | Venue-specific HFA, shrunk toward the league HFA                           | Kept only if it earns its place.                                                                                                                                                                                                                                               |

**Predictions and the time machine**

| KenPom                                                                                | MarketScope (NFL)        | Definition                                                                                                                                                                                                                                                                                                             |
| ------------------------------------------------------------------------------------- | ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **FanMatch**: predicted score, win probability and "thrill score" for each game       | **Weekly Matchups page** | Predicted score for **each team**, from AdjO/AdjD/AdjPace/HFA, so the margin and total come out of one structure, exactly as KenPom does. Also win probability, a **game-quality score** (average AdjEM of the two teams), an **excitement score** (expected closeness × quality), and the market consensus beside it. |
| Team schedule page with win probabilities for future games and a **projected record** | **Team page**            | Results with game grades. Future games with win probability. Projected record as a distribution.                                                                                                                                                                                                                       |
| Archive: ratings as of any date                                                       | Week selector            | Filtered (point-in-time) snapshots for every week since 2016.                                                                                                                                                                                                                                                          |

### Classic KenPom math as an explicit benchmark

`kenpom_classic.py` implements the original iterative adjustment, AdjO_game = RawO × (league average / Opp AdjD), iterated to convergence with recency weights.

- It runs alongside the Kalman engine, so RATINGS.md can show the two produce near-identical rankings.
- It also shows where the Kalman engine improves on the classic method: uncertainty, point-in-time behavior and prior fading.
- This makes the method easy to explain to someone who knows KenPom.

---

## Factor catalog (every candidate, its point-in-time source, and its status)

**How a factor earns its place:**

- **v1:** in the base model.
- **Test:** added through an ablation on 2023–24 validation. It is kept only if it improves margin MAE or log loss beyond noise (game-clustered CI).
- **Display:** shown in the UI but not modeled.
- **Research:** a study, not a model input.

This rule is what stops ~2,800 training games from being overfit by 40 factors.

| Group                                                                   | Factor                                                                                                                                                                                                 | Source (point-in-time)                       | Status                                                      |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------- | ----------------------------------------------------------- |
| **Unit strength**                                                       | Pass and rush offense/defense, luck-adjusted, WP-weighted EPA/play                                                                                                                                     | play-by-play, games final before t           | v1                                                          |
|                                                                         | Success rate, early-down EPA (more stable than 3rd down / red zone)                                                                                                                                    | play-by-play                                 | v1, as extra observation channels                           |
|                                                                         | Explosive-play rate, sack rate (pressure, partly QB-independent)                                                                                                                                       | play-by-play                                 | test                                                        |
|                                                                         | Special teams: FG/XP vs expected, punt and kick net EPA, return EPA                                                                                                                                    | play-by-play                                 | v1, heavily shrunk                                          |
|                                                                         | Turnovers: interceptions shrunk toward expected; fumble recoveries set to expected                                                                                                                     | play-by-play                                 | v1 (luck adjustment)                                        |
|                                                                         | Penalties and discipline, starting field position                                                                                                                                                      | play-by-play                                 | test                                                        |
| **QB**                                                                  | Starter value: EPA/dropback + CPOE composite (the most predictive public QB metric), shrunk toward an experience prior                                                                                 | play-by-play                                 | v1                                                          |
|                                                                         | Expected starter at t: last starter unless Out/Doubtful, then next on the depth chart (v1.1: also reserve lists, departures and the timestamped depth chart; starters from play-by-play)               | injury reports, depth charts, weekly rosters | v1, corrected in v1.1                                       |
|                                                                         | **P(plays \| status)**, estimated from history (injury status joined to snaps > 0) by position. ELWAY reference: Q ≈ 70%, D ≈ 7%                                                                       | injuries + snaps                             | v1                                                          |
|                                                                         | Rookie / early-career improvement curve (~20 starts)                                                                                                                                                   | play-by-play                                 | test                                                        |
| **Availability**                                                        | Snap-share-weighted absences by group (OL, WR/TE, RB, front 7, secondary) × learned positional value; expected value over P(plays)                                                                     | injuries + snaps                             | v1                                                          |
|                                                                         | Non-linear OL / secondary cluster injuries (≥ 2 starters out in one group)                                                                                                                             | same                                         | test                                                        |
|                                                                         | Players returning from IR / reserve                                                                                                                                                                    | weekly rosters                               | test                                                        |
| **Context**                                                             | Home-field advantage by season (declined after 2020)                                                                                                                                                   | schedule                                     | v1                                                          |
|                                                                         | Venue-specific HFA (Denver altitude, dome, crowd), shrunk toward league HFA                                                                                                                            | schedule + stadiums                          | test                                                        |
|                                                                         | Rest difference, bye, mini-bye, Thursday short week (bye edge ≈ 0 after 2011)                                                                                                                          | schedule                                     | test                                                        |
|                                                                         | Travel distance, time-zone shift, body clock (West team at 1pm ET; night games)                                                                                                                        | stadium coordinates                          | test                                                        |
|                                                                         | Neutral / international site                                                                                                                                                                           | schedule                                     | v1                                                          |
|                                                                         | Division game (familiarity → smaller margins?)                                                                                                                                                         | schedule                                     | test                                                        |
|                                                                         | Back-to-back road games; "lookahead/letdown" spots                                                                                                                                                     | schedule                                     | research (expected null)                                    |
| **Environment**                                                         | Forecast wind > 15 mph, precipitation, temperature; dome team in cold                                                                                                                                  | Open-Meteo forecasts issued before t         | v1 for totals, test for margin                              |
|                                                                         | Roof (retractable = unknown pre-game), surface (turf/grass)                                                                                                                                            | stadium                                      | test                                                        |
| **Coaching / scheme**                                                   | New head coach (first ~10 games), in-season coach change                                                                                                                                               | nflverse coach fields in schedules           | test                                                        |
|                                                                         | **Who calls the plays.** Offensive and defensive play-callers, HC/OC/DC by season, plus mid-season changes                                                                                             | Curated `nfl_coaching_staff` (below)         | v1 for the prior and process noise; test as a direct factor |
|                                                                         | **Play-caller continuity → carryover.** Offensive carryover between seasons depends on the same offensive play-caller _and_ the same QB. Defensive carryover depends on the same defensive play-caller | coaching staff + QB state                    | v1 (conditions ρ_s; effect sizes estimated)                 |
|                                                                         | **Mid-season play-calling change → faster adaptation.** Extra Kalman process noise for that unit in the week of the change                                                                             | coaching staff, effective week               | v1                                                          |
|                                                                         | **Play-caller scheme fingerprint.** PROE, neutral pace, shotgun and no-huddle rates, 4th-down aggressiveness, early-down pass rate. These follow the coach to new teams                                | play-by-play × coaching staff                | v1 for totals and pace priors; research for margin          |
|                                                                         | Pass rate over expected, neutral pace (feed totals and variance)                                                                                                                                       | play-by-play                                 | v1 for totals                                               |
|                                                                         | 4th-down aggressiveness (go rate vs recommendation)                                                                                                                                                    | play-by-play                                 | test (totals / variance)                                    |
| **Season state**                                                        | Week 18: clinched or eliminated teams resting starters                                                                                                                                                 | standings at t                               | test, with an explicit flag                                 |
|                                                                         | Playoffs (HFA + 0.75 per ELWAY)                                                                                                                                                                        | schedule                                     | test                                                        |
| **Officiating**                                                         | Referee crew penalty and total tendencies                                                                                                                                                              | officials (2015+)                            | research                                                    |
| **Market** (research and market ML only, never in the displayed rating) | Market-implied ratings, line movement, Pinnacle − board, divergence                                                                                                                                    | odds observations, nflverse close            | research / Phase 10                                         |
| **Variance**                                                            | Team-specific margin variance (high-variance teams help underdogs)                                                                                                                                     | play-by-play                                 | research                                                    |

---

## Model architecture — MarketScope Ratings v1

**1. Measurement layer (one row per game per team).**

- For each game and unit, compute observation channels: luck-adjusted, WP-weighted, extreme-play-capped EPA/play; success rate; early-down EPA.
- Pass and rush are measured separately. Each channel carries its play count, which sets its observation noise.

**2. State layer: a dynamic opponent-adjusted Kalman filter (Glickman–Stern style).**

- The latent state per unit is a vector of 32 offense + 32 defense strengths.
- Each game observes y = off_A − def_B + hfa_season + ε, with noise variance proportional to 1/plays. **Opponent adjustment happens inside the filter**, because every observation links two teams.
- **Week-to-week evolution:** state = ρ_w·state + process noise q_unit.
- **Season boundary:** state = ρ_s·state + larger noise q_season. This reversion is the prior, and its weight decays automatically as data arrives (the DAVE behavior).
  - ρ_s depends on continuity: same offensive play-caller and same QB for offense; same defensive play-caller for defense.
  - A play-caller change mid-season adds a one-time process-noise bump to that unit, so the rating adapts faster.
- Per-unit parameters (ρ_s, q_unit, q_season, the channel weights) are fit by **maximum likelihood on 2016–2022**. This gives the stability asymmetry (offense > defense > special teams) as a _finding_ rather than an assumption.
- **Filtered vs smoothed:**
  - _filtered_ estimates use data up to t: point-in-time, used for every prediction
  - _smoothed_ estimates (RTS) use the whole season: hindsight, used only for retrospective "true strength" charts
  - This is a clean, explainable leakage lesson.
- **Uncertainty:** the filter's covariance gives ± ranges for every rating at every week.
- Implemented directly in numpy, which is small and explainable. A Stan version is optional research.
- **Benchmark ablation:** ridge regression with an exponential half-life, in place of the filter.

**3. QB and availability layer.**

- Separate QB state: rolling, shrunk EPA+CPOE composite per QB.
- The team's pass-offense strength is decomposed into a QB part and a rest-of-offense part.
- Game adjustment = E[QB value | P(plays)] − the team's baseline QB value, plus the expected-value availability sum over position groups. Positional values are learned on 2016–22.

**4. Game layer.**

- Home margin = β·(unit matchups: pass offense vs pass defense, rush vs rush, special teams vs special teams) + HFA + QB/availability + every _test_ factor that earned its place.
- Regularized linear, so contributions are additive and **every prediction can be explained as a waterfall**, e.g. "ratings +2.0, HFA +1.4, QB out −1.8 …".
- **Total** = offense/defense points + pace + PROE + weather + roof.
- **Probabilities:**
  - an empirical key-number-aware margin distribution conditional on the expected margin (fit on 1999–2015, outside every evaluation season) → win probability, P(margin > −line), and P(total > line)
  - ties around 0.5%

**5. Rating scale.** Ratings are published in the KenPom contract above: AdjO and AdjD in points per drive, AdjPace, AdjST, and AdjEM in points per game. Each comes with ± SE and a rank.

- Luck and SOS are computed from the same snapshots.
- Neither feeds the predictions. Luck is descriptive, because the ratings already ignore win/loss outcomes. SOS is already handled by the opponent adjustment.

**6. Market-implied ratings (Inpredictable style).**

- A weekly weighted least-squares fit of spreads (and totals, for the offense/defense split) on team indicators + HFA.
- Inputs: the nflverse close for history, our consensus snapshots for 2026, giving a time series of the market's view of each team.

**Validation protocol (frozen in `docs/RATINGS.md` before any tuning):**

- Walk-forward, week by week.
- Season roles:
  - 2016–2022: fitting and tuning
  - 2023–24: validation and factor selection
  - **2025: untouched test, evaluated once, logged in `model_runs`**
  - **2026: live forward test** with immutable pre-kickoff `model_predictions`
- Metrics, each with a game-clustered bootstrap CI:
  - margin and total MAE/RMSE
  - Brier and log loss for win probability vs no-vig market probabilities
  - reliability curves
- Benchmarks: naive HFA, SRS, Elo (538-style), market-implied ratings, the nflverse close, and our last-pregame consensus.
- Optional extra benchmark: 538's published `nfl-elo` CSVs (CC-BY) for 2016–22.
- **Parameter comparison table:** our fitted HFA, rest/bye, travel, reversion, QB share, P(plays | Q/D), coaching effect and wind effect, next to the published 538, ELWAY, nfelo and Inpredictable values. This is a headline result.
- **Expected outcome, stated up front:** the model beats SRS and Elo and loses to the close. The interesting findings are which components matter, where performance and price disagree, and whether those disagreements carry information.

### Factor selection (pre-registered 2026-10-18, before any candidate was fitted)

The rule and candidate list are in `apps/football/src/marketscope_football/ratings/selection_design.py`. Each candidate is added on its own to the MS-031 model's game layer. It is kept only if both:

1. its 2016–22 coefficient has the expected sign with |t| ≥ 2, and
2. on 2023–24, paired against the MS-031 model, Δ margin MAE ≤ 0 and Δ log loss ≤ 0.

**Candidates:**

- rest difference
- bye week
- travel distance
- time-zone shift
- body clock
- altitude
- division game (smaller home edge)
- playoffs (larger home edge)
- new head coach (first 10 games)
- new offensive play-caller (first 4 games)

The RB absence value stays only if it passes the same rule. Margin weather is not testable (forecasts start in 2024).

Kept factors are refitted jointly, and that model is frozen as `ratings-v1`. Its 2023–24 score is optimistic by construction, so the one-time 2025 test is the honest estimate.

## References

- nflverse / nflreadpy data and licenses: https://nflreadpy.nflverse.com/ (CC-BY 4.0; FTN data CC-BY-SA 4.0)
- Open-Meteo Previous Runs / Historical Forecast APIs: https://open-meteo.com/en/docs/historical-forecast-api (CC-BY 4.0)
- ELWAY methodology: https://www.natesilver.net/p/how-our-elway-forecasts-work-methodology
- FiveThirtyEight NFL Elo: https://fivethirtyeight.com/methodology/how-our-nfl-predictions-work and https://github.com/fivethirtyeight/nfl-elo-game
- nfelo: https://github.com/greerreNFL/nfelo and https://nfeloapp.com/analysis/using-market-regression-to-improve-prediction-accuracy-in-the-nfl
- ESPN FPI: https://africa.espn.com/nfl/story/_/id/13539941/how-espn-nfl-football-power-index-was-developed-implemented
- KenPom: https://kenpom.com/blog/ratings-explanation/ and https://kenpom.com/blog/ratings-glossary/
- Inpredictable: https://inpredictable.com/p/methodology.html
- State-space team strength: Glickman & Stern (1998, JASA); Lopez, Matthews & Baumer (2018), https://arxiv.org/abs/1701.05976
- Rest differential: https://arxiv.org/abs/2408.10867
- nflseedR (tiebreakers): https://cloud.r-project.org/web/packages/nflseedR/index.html

---

## Results

_Each milestone appends its tables here: benchmarks (MS-029), Kalman parameters and ablations (MS-030), QB and availability (MS-031), factor selection, 2025 test, parameter comparison (MS-032)._

### Benchmarks (MS-029)

Walk-forward on the 2023–24 validation seasons (570 games, regular season and playoffs). 95% bootstrap CIs resample games. Full report: `apps/football/reports/benchmarks.md` (ADR-033).

| Model                                          | Margin MAE | Δ MAE vs close (paired 95% CI) | Brier  | Log loss |
| ---------------------------------------------- | ---------- | ------------------------------ | ------ | -------- |
| naive home field                               | 11.16      | +1.32 (+0.91 to +1.71)         | 0.2481 | 0.6893   |
| Elo (538, published constants)                 | 10.33      | +0.49 (+0.23 to +0.75)         | 0.2230 | 0.6371   |
| SRS (ridge; half-life 126 d, λ 4)              | 10.37      | +0.53 (+0.29 to +0.77)         | 0.2246 | 0.6404   |
| market-implied ratings (half-life 56 d, λ 0.5) | 10.37      | +0.52 (+0.29 to +0.77)         | 0.2231 | 0.6376   |
| nflverse close                                 | 9.84       | –                              | 0.2098 | 0.6081   |

- All five land in the ranges expected before the run (Elo/SRS 10–11, close 9.5–10).
- Ratings fitted to past closing lines are no better than results-based SRS at predicting margins. Most of the close's edge comes from information arriving in the week of the game, not from a better summary of the past.
- Ablations: classic current-season-only SRS is 0.32 worse (CI +0.15 to +0.50), mostly early in the season. Elo's margin-of-victory multiplier helps (+0.17 without it, CI just touching 0). 538's later home-field value (48) is indistinguishable from 65.
- Win probability for margin-based benchmarks: Φ(margin / 11.90), with σ fit on 1999–2015 closing lines.

### Kalman unit ratings (MS-030)

Walk-forward on 2023–24 (570 games), parameters fitted on 2016–22 only (ADR-034). Full report: `apps/football/reports/kalman-ratings.md`.

| Model                        | Margin MAE | Δ vs Elo (paired 95% CI) | Δ vs SRS               | Brier  | Log loss |
| ---------------------------- | ---------- | ------------------------ | ---------------------- | ------ | -------- |
| MarketScope Ratings (Kalman) | 10.33      | +0.00 (−0.20 to +0.21)   | −0.04 (−0.21 to +0.14) | 0.2244 | 0.6411   |
| Elo (538)                    | 10.33      | –                        |                        | 0.2230 | 0.6371   |
| SRS (ridge)                  | 10.37      |                          | –                      | 0.2246 | 0.6404   |
| nflverse close               | 9.84       | −0.49                    | −0.53                  | 0.2098 | 0.6081   |

- **Bar not met.** Unit ratings alone tie Elo and SRS. They win early in the season (weeks 1–4: −0.31 vs SRS, CI −0.61 to −0.00) and are level after.
- **The filter beats a half-life ridge** on the same EPA (+0.17 for the ridge, CI +0.01 to +0.32).
- **Not distinguishable from zero on validation:** the luck, cap and WP-weighting adjustments, each extra channel, and play-caller continuity (likelihood-ratio p = 0.66 in-sample).
- **Stability:** offense carries over more than defense (pass ρ 0.72 vs 0.40), consistent with FPI's offense/defense asymmetry. Within a season, weekly drift is about ⅙ of the spread between teams.

### KenPom contract (MS-030b)

Report: `apps/football/reports/ratings-contract.md` (ADR-035). Stored weekly in `rating_snapshots` from 2016.

- **Luck (2016–22 fits):**
  - Expected wins: logit = 0.60 × home + 0.29 × net adjusted EPA per game.
  - Pythagorean exponent 2.79.
  - League luck sums to 0 in every snapshot.
  - Home teams outscore their scrimmage efficiency by about 1.4 points; that is kept as a home term, not luck.
- **Classic KenPom vs Kalman (Spearman):** about 0.6 at week 4, 0.79–0.90 at week 9, 0.85–0.94 at the end of the regular season.
- **Totals (2023–24):** MAE 10.22: −0.36 vs naive (CI −0.64 to −0.10), +0.26 vs the close (CI +0.04 to +0.48).
- **Model home advantage:** 1.6 points.

### QB layer (MS-031a)

ADR-036. Validation 2023–24 (570 games), run once:

|                                      | Δ margin MAE vs model with QB layer | Δ Brier |
| ------------------------------------ | ----------------------------------- | ------- |
| without the QB layer                 | −0.00 (−0.09 to +0.09)              | +0.0008 |
| actual starter in hindsight (oracle) | −0.08 (−0.20 to +0.02)              | −0.0021 |

- **QB-change games** (87, where a team's expected starter changed or might not play): the QB layer is 0.19 better (CI −0.53 to +0.16). The effect is concentrated where it should be, but there are too few games to show it.
- **Expected starter accuracy:** 92.3% (2016–22), 91.0% (2023–24), 93.1% (2025–26), vs about 88% for "last game's starter".
- **Fitted values:**
  - P(starter plays | Questionable) = 0.64
  - replacement level −0.106 EPA/dropback vs league
  - QB rating half-life 730 days, prior 250 dropbacks
  - game-layer weight 0.51 for the expected starter, 0.89 for the actual starter: the uncertainty about who starts halves the usable signal

### Non-QB availability and the combined model (MS-031b)

ADR-037. Validation 2023–24 (570 games), run once:

| Model                                           | Margin MAE | Δ vs Elo (paired 95% CI) | Δ vs SRS               |
| ----------------------------------------------- | ---------- | ------------------------ | ---------------------- |
| MarketScope Ratings (units + QB + availability) | 10.25      | −0.08 (−0.31 to +0.15)   | −0.12 (−0.31 to +0.08) |
| unit ratings only (MS-030)                      | 10.33      | +0.00                    | −0.04                  |

- **The availability layer** is worth 0.08 (CI −0.00 to +0.17), and the QB layer 0.19 in QB-change games. Neither is yet beyond noise on two seasons.
- **Positional values (points per missing full-time starter):** OL 0.72, WR/TE 0.84, front seven 0.55, secondary 0.57 (ELWAY: 0.5–1 typical). RB 2.41 is noisy (rare absences).
- **The close is still 0.41 ahead** (9.84).

### Factor selection and probabilities (MS-032a)

ADR-038; report `apps/football/reports/factor-selection.md`.

- **None of the ten candidates passed the pre-registered rule.** Rest, bye, travel, time zones, body clock, altitude, division game, playoffs, new head coach and new play-caller were all tested. Only the new-head-coach effect (−1.4 points, t −2.2) passed the in-sample test, and it did not improve 2023–24.
- **The RB absence value was dropped** (t −1.8).
- **ratings-v1 = unit ratings + QB layer + four absence groups.**
- **Key-number margin distribution:** 3 is 2.9× and 7 is 2.0× as likely as a smooth curve implies; ties 0.04×. It was adopted for win probability (log loss 0.6352 vs 0.6362).
- **The model has no information against the close.** Its probability of covering the closing line scores worse than a coin flip (log loss 0.715 vs 0.693).

### ratings-v1 and the 2025 test (MS-032b)

`ratings-v1` was frozen (params sha256 `c2f6ed74…`, ADR-039) before the one-time test on the untouched 2025 season (285 games). Report: `apps/football/reports/test-2025.md`.

| Model                  | Margin MAE | Δ vs ratings-v1 (paired 95% CI)   |
| ---------------------- | ---------- | --------------------------------- |
| **ratings-v1**         | **10.06**  | –                                 |
| Elo (538)              | 10.19      | ratings-v1 −0.13 (−0.42 to +0.17) |
| SRS (ridge)            | 10.19      | ratings-v1 −0.13 (−0.39 to +0.14) |
| market-implied ratings | 10.30      | ratings-v1 −0.24 (−0.57 to +0.08) |
| nflverse close         | 9.67       | ratings-v1 +0.39 (+0.07 to +0.70) |

- **The pre-stated expectation held:** "the model beats SRS and Elo and loses to the close." It beats them in direction on 2023–24 and 2025, but never beyond noise, and it loses to the close clearly.
- **No information against the market:** its probability of covering the closing line scores worse than a coin flip on 2025 too (0.714 vs 0.693).
- **The live 2026 forward test** (`model_predictions`, append-only, before kickoff) began 2026-10-18.

### Season simulation (MS-034)

Rest-of-season odds from simulated seasons (ADR-042; report `apps/football/reports/season-sim.md`). Each simulated season draws the teams' true strengths once from the filter posterior (correlated across a team's games) plus a weekly drift, plays the remaining schedule from the key-number distribution (game noise 12.64 points: the fitted 13.05 with the average rating-error variance, 10.55 pts², taken out), applies the NFL tiebreakers through strength of schedule, and plays the bracket.

- **Tiebreakers:** reproduce every 2016–24 playoff field and Wild Card matchup from the real results.
- **Backtest 2016–24** (2,000 seasons per projection, weeks 0–17; nothing tuned on it; 2025 untouched):

| Brier (weeks 1+, undecided seasons) | ratings-v1 minus home-field coin flips (95% CI, resampling seasons) |
| ----------------------------------- | ------------------------------------------------------------------- |
| Playoffs                            | −0.0077 (−0.0133 to −0.0029)                                        |
| Division                            | −0.0176 (−0.0233 to −0.0126)                                        |
| #1 seed                             | −0.0054 (−0.0088 to −0.0014)                                        |
| Conference                          | −0.0047 (−0.0083 to −0.0008)                                        |
| Super Bowl                          | −0.0005 (−0.0024 to +0.0010)                                        |
| Wins MAE                            | −0.22 wins (−0.27 to −0.16)                                         |

- **Calibrated:** teams given 70–80% made the playoffs 69% of the time; 90–100%, 97%.
- **Rating uncertainty barely matters** for these scores (playoffs −0.0005 vs simulating with point ratings): the season's own randomness dominates. It is kept because it is the model's honest predictive distribution and it widens the win distributions.
- **Super Bowl odds** are indistinguishable from the coin-flip baseline: single-elimination luck swamps a few points of strength.

### Ratings vs the market (MS-035, research)

Pre-registered studies (`research/PREREGISTRATION.md`, report `research/reports/football-studies-v1.md`), 2016–24:

- **R4, is performance priced?** ATS residual per point of gap between the rating margin and the close: +0.12 (−0.05 to +0.29), positive in 6 of 9 seasons but negative on 2023–24 (−0.11). Claim not met: the ratings carry no information beyond the close. Exploratory: in 2026 the consensus moved toward the ratings between 6 days out and the close (+0.10 per point of gap, 77 games).
- **R5, luck:** the market does not overrate lucky teams (−0.02 ATS points per win of luck, −0.50 to +0.47), and luck does not persist (+0.08 per win, interval includes 0).
- **R2h, injuries priced? (2016–24, 2,367 games, `research/reports/r2h-injuries-priced.md`):** the ATS residual per point of ratings-v1's availability adjustment (QB plus non-QB, from final reports) is +0.11 (−0.27 to +0.50), so no claim. By kickoff the close carries the injury information the model uses.
- **R2w, injury news during the week (2026 weeks 1–6, 77 games, `research/reports/r2w-injury-moves.md`):** the consensus moved +0.40 points toward the opponent per newly-out starter between 6 days out and the close (+0.14 to +0.73, 80 events). This is a claim, and the first one met in MS-035.
  - Non-QB starters alone: +0.30 (+0.12 to +0.51), a check added after the result.
  - Only 5 QB events, short of the 10 a QB claim needs.
  - With R2h: the market absorbs absences during the week and has priced them by kickoff.
- **R6, model + market blend (2023–24, 570 games, `research/reports/r6-model-market-blend.md`):** blending ratings-v1's win probability into the no-vig close made it worse. The blend's weight is refitted each week on the previous four weeks, with the model weight capped at 0.60. Δ Brier vs the close is +0.0026 (+0.0006 to +0.0047). The weight was 0 in 30 of 44 weeks (mean 0.16). A fixed 35% model weight (nfelo) was also worse: +0.0027. nfelo's published gain does not replicate for this model, which is 0.012 Brier behind the close on its own.
- **R7, play-caller continuity (2016–24, 256 team-season pairs, `research/reports/r7-play-caller.md`):** observed offensive points per drive carries over at 0.45 overall.
  - **The play-caller:** holding QB continuity fixed, keeping him adds +0.02 (−0.23 to +0.25), so no claim (re-run after the ADR-045 coaching corrections; unchanged).
  - **The QB:** keeping the main QB adds +0.33 (+0.04 to +0.60).
  - **Defense:** no play-caller continuity effect.
  - **Scheme:** across 20 movers, neither PROE nor pace clearly follows the play-caller.
  - **What this means for the model:** ratings-v1 makes its between-season reversion depend on play-caller continuity (points per drive 0.64 same vs 0.46 changed, fitted 2016–22). R7 suggests that difference mostly reflects QB changes, which tend to come with play-caller changes. Keying reversion on QB continuity is a candidate for a future model version, with its own validation; ratings-v1 stays frozen.

### ratings-v2: QB-keyed offensive reversion (MS-039), not adopted

R7 suggested that offensive carryover between seasons follows QB continuity, not play-caller continuity. ratings-v2 tested keying the filter's offensive reversion on a QB change, defined point in time: the team's expected week-1 starter differs from its main QB of the previous regular season. That happened at 34% of 2016–22 team-season boundaries. The design and adoption rule were pre-registered in `ratings/design_v2.py` before any fit; the report is `apps/football/reports/ratings-v2.md`.

| Model                                                 | 2016–22 unit log likelihood | 2023–24 Δ margin MAE vs v1 | Δ log loss                   |
| ----------------------------------------------------- | --------------------------- | -------------------------- | ---------------------------- |
| play-caller (v1 structure, refitted on the same data) | 38.6                        | –                          | –                            |
| QB (chosen variant)                                   | 38.4                        | −0.005 (−0.035 to +0.026)  | −0.0004 (−0.0023 to +0.0014) |
| QB or play-caller                                     | 37.3                        | –                          | –                            |

- **Verdict:** not adopted. The likelihood rule failed, by 0.2. The 2023–24 point estimates leaned slightly better but were well inside noise.
- **The finding:** which continuity signal keys the reversion barely matters. Every variant is within about 1 log-likelihood unit, which matches MS-030's test of play-caller continuity (p = 0.66).
- **The surprise:** the fitted carryover is higher, not lower, when the QB changes (points per drive 0.67 vs 0.51). The game layer's QB term already adjusts the estimate for the new QB, so the filter's rating of the rest of the offense shouldn't also be discounted. R7 measured raw offense, before any QB adjustment, so the two results are consistent.
- **ratings-v1 stays the only version.**

### ratings-v1.1: who plays, corrected (MS-060), adopted

The Matchups page named the wrong starting QB in several 2026 games (Penix on injured reserve, Winston after McCarthy took over, Lawrence after he was ruled out). The audit (`apps/football/reports/starter-audit.md`) found three defects in ratings-v1's inputs:

- **Rule R5 reads only the injury report**, so starters on a reserve list or released kept being named.
- **R5's "previous starter" is nflverse's schedule QB field**, a projection that isn't always corrected after the game: wrong in 6.5% of 2024 team-games.
- **Non-QB absences missed departed players.**

ratings-v1.1 fixes the inputs and nothing else. It uses play-by-play starters and rule R6: reserve lists, departures, and from 2025 the timestamped depth chart's QB1 if he practiced. It also counts departed players as absent. It was refit with ratings-v1's procedure on 2016–22. The design and non-inferiority rule were pre-registered in `ratings/design_v1_1.py`; the report is `apps/football/reports/ratings-v1.1.md` (ADR-077).

|                   | Starters named, 2016–22 | 2023–24 Δ margin MAE vs v1 | Δ log loss                   | Games where the QBs differ (44), Δ MAE |
| ----------------- | ----------------------- | -------------------------- | ---------------------------- | -------------------------------------- |
| ratings-v1 (R5)   | 92.5%                   | –                          | –                            | –                                      |
| ratings-v1.1 (R6) | 93.5%                   | −0.031 (−0.081 to +0.017)  | −0.0013 (−0.0038 to +0.0012) | −0.50 (−1.05 to +0.03)                 |

- **Verdict:** adopted (non-inferiority: Δ MAE ≤ +0.02 and Δ log loss ≤ +0.001).
- **Attribution:** against ratings-v1's own inputs refitted on today's data, the corrected inputs alone are worth Δ MAE −0.035 (−0.083 to +0.008). The smaller pass and rush weights come from data corrected after v1 froze (ADR-045), not from the starters. The QB weight rises from 0.48 to 0.54, toward the hindsight oracle's.
- **Seen and retrospective seasons:** 2025 Δ MAE −0.010 (a labeled re-run; 2025 stays v1's one-time test); 2026 to date −0.016. Season simulation 2016–24: playoff Brier −0.0006 (−0.0011 to −0.0001), wins MAE −0.003.
- **Live:** both versions write estimates. ratings-v1's forward test continues unchanged; the site shows v1.1, and past games keep v1's estimates, labeled.

### ratings-v1.5: who starts, days ahead (MS-166), adopted and shown

v1.1's starter rule was chosen on final reports, but the site shows estimates all week. ratings-v1.5 keeps v1.1's parameters and ratings and changes only the starter rule (R7): a quarterback who was inactive and hurt needs evidence of a return, ESPN's Out and injured reserve count, a starter who left hurt gets a measured chance (26%, 32 of 122), and the replacement is the healthy backup who started last. Pre-registered in `ratings/design_v1_5.py`; report `apps/football/reports/ratings-v1.5.md` (ADR-174).

- **Starters, 2016–26:** 33, 38 and 29 fewer misses at 6, 4 and 2 days before kickoff (of 454, 549 and 514); no difference at 1 day.
- **Margin error:** −0.0055 (−0.0159 to +0.0045): not worse, and no proven gain.
- **Not tested:** ESPN's part, whose history starts on 2026-12-20.

### The champion lens (MS-077), descriptive

Pre-registered as Addendum AB (ADR-099; report `apps/football/reports/champion-lens.md`). It uses ratings-v1.1 on 2003–25, with 2003–15 from the archive replayed with frozen parameters (ADR-097).

| Champion's rank (23 seasons)   | #1  | Top 3 | Top 5 |
| ------------------------------ | --- | ----- | ----- |
| Ratings, end of regular season | 2   | 9     | 15    |
| Elo, end of regular season     | 5   | 11    | 18    |
| Ratings, after the Super Bowl  | 8   | 14    | 20    |
| Elo, after the Super Bowl      | 17  | 21    | 23    |

- **Before the playoffs,** the ratings rank the champion about as well as Elo, SRS or point differential (all within noise). The simulation gave the eventual champion 13.5% on average, against 8.0% for a uniform guess.
- **After the Super Bowl,** results-based tables rank the champion #1 far more often because they count the playoff wins. That is KenPom's pattern too. Efficiency ratings deliberately don't.
- **Every playoff game (265):** ratings, Elo, SRS and market-implied ratings are within noise of each other, and the close is best, as in the regular season.

### Parameter comparison (fitted values vs published models)

| Parameter                                | MarketScope (fitted 2016–22)               | Published                                                               |
| ---------------------------------------- | ------------------------------------------ | ----------------------------------------------------------------------- |
| Home-field advantage (points)            | 1.6                                        | 538: 65 Elo (≈ 2.6 pts), later ≈ 48 Elo; ELWAY 1–3.5; Inpredictable ≈ 2 |
| Extra home edge in the playoffs          | +1.2 (t 0.9; not kept)                     | ELWAY +0.75                                                             |
| Bye week                                 | -0.2 (t -0.3; not kept)                    | 538 +25 Elo (≈ 1 pt); ELWAY ≈ +1; arXiv 2408.10867 ≈ 0 since 2011       |
| Each extra day of rest                   | +0.02 (t 0.2; not kept)                    | ELWAY +0.3                                                              |
| Travel (per 1000 km)                     | -0.09 (t -0.3; not kept)                   | 538: travel-distance term                                               |
| New head coach (first 10 games)          | -1.4 (t -2.2; not kept)                    | ELWAY: negative for ≈ 10 games                                          |
| Rating kept between seasons              | pass off 0.72 / def 0.40; rush 0.58 / 0.58 | 538 keeps ⅔; nfelo reversion ≈ 0.53                                     |
| P(QB plays \| Questionable)              | 0.64                                       | ELWAY ≈ 0.70                                                            |
| P(plays \| Doubtful), all positions      | 0.01                                       | ELWAY ≈ 0.07 (QBs)                                                      |
| Best starting QB vs replacement (points) | 4.5                                        | ELWAY: QB ≈ 30% of a team's player value                                |
| Missing starter, non-QB (points)         | OL 0.73, WR/TE 0.90, front 7 0.59, DB 0.58 | ELWAY 0.5–1 typical, max ≈ 2                                            |
| Pythagorean exponent                     | 2.79                                       | classic NFL 2.37                                                        |
| Margin of exactly 3 vs a smooth curve    | 2.9×                                       | (key number)                                                            |
| Model + market blend                     | worse than the close (R6: Δ Brier +0.0026) | nfelo: ≈ 65% market weight optimal                                      |

## Changelog

- 2026-10-17: design frozen (ADR-028).
- 2026-10-18: evaluation harness and benchmark results (MS-029, ADR-033). No design change.
- 2026-10-18: Kalman unit ratings (MS-030, ADR-034). Deviations, all decided on 2016–22 before validation:
  - one filter per channel (no cross-channel covariance)
  - points per drive added as a channel
  - game-layer weights by OLS rather than inside the likelihood
  - QB continuity deferred to MS-031
  - filter burn-in from 2012
- 2026-10-18: KenPom contract outputs (MS-030b, ADR-035). Additions to the design: a pace filter (32 units + mean) for AdjPace and totals; expected wins from per-game net adjusted EPA with a home term.
- 2026-10-18: QB layer (MS-031a, ADR-036). QB continuity at the season boundary is handled by the QB feature's baseline rather than by conditioning ρ_s.
- 2026-10-18: non-QB availability (MS-031b, ADR-037).
- 2026-10-18: factor-selection rule pre-registered (MS-032), committed before any candidate was fitted.
- 2026-10-18: factor selection run (no candidate kept; RB absence dropped) and the margin distribution adopted (ADR-038).
- 2026-10-18: ratings-v1 frozen, 2025 test run once, live forward test started (ADR-039).
- 2026-10-18: season simulation added (MS-034, ADR-042). No change to the frozen rating parameters.
- 2026-12-18: ratings-v1.1 (MS-060, ADR-077). Corrected who plays: starters from play-by-play, rule R6 (reserve lists, departures, timestamped depth charts), departed players counted as absent. Pre-registered, adopted on non-inferiority, live beside the frozen ratings-v1.
- 2026-12-21: ratings archive 2003–15 (MS-076c, ADR-097) and the champion lens (MS-077, ADR-099). No parameter changes.
- 2026-12-29: ratings-v1.5 (MS-166, ADR-174). v1.1 with starter rule R7; no parameter changes. Shown from its first complete run.
