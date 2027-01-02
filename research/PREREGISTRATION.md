# MS-035 research studies: pre-registration (2026-10-18)

Committed before any study code was written or any outcome computed. Before writing this, only data
counts were looked at: 79 final 2026 games with odds history from at least 6 days out; 534 final
games (2024–26) with a 1-day forecast and an nflverse closing total; nflverse closes for 267–285
games per season 2016–25; one live injury snapshot (2026-10-18). Known going in: the full ratings-v1
model's probability of covering the closing line scored worse than a coin flip on 2023–24 and 2025
(MS-032a/b), so R4 is expected to be null.

**Common rules.**

- Every study reads the database only (`data.py` opens a read-only session).
- **Seasons:** 2016–24 for anything using MarketScope Ratings. 2025 is the untouched test season of
  ratings-v1 and is not used in any rating-based analysis. Studies that use no model output (R1, R3)
  may use 2025–26.
- **Point in time:** ratings come from the snapshot after the previous week (week 1 uses the
  preseason snapshot, week 0). Forecasts must have been issued before kickoff. Odds snapshots are
  pregame.
- **Inference:** 95% bootstrap intervals with 5,000 resamples of **games** (seed 2026), plus HC1
  standard errors for regressions. A claim needs its interval to exclude zero in the stated
  direction. Everything else is reported as "not distinguishable from zero", and nulls are
  published.
- **Gates:** a study whose sample fails its gate is reported as inconclusive, with its counts.
- **Multiple comparisons:** each study has one primary hypothesis (marked **primary**). Secondary
  results are labeled exploratory. No correction is applied; the number of tests is visible.
- **Orientation:** margins are home minus away. close margin = −(nflverse home closing spread).
  consensus margin = −(board consensus home spread). ATS residual = actual margin − close margin.

## R1: market accuracy over time (2026 odds)

- **Question:** how much more accurate is the consensus close to kickoff than a week out? Is any
  book's closing line more accurate than the consensus?
- **Games:** final 2026 regular-season games linked to an odds event, with pregame home spreads from
  one source (live collection or the OddsPapi backfill).
- **Consensus:** board consensus (median of current board books, at least 3) per snapshot
  (`consensus.py`). Leads: **6 days** and **3 days** (snapshot nearest kickoff − lead within
  ±12 h), **1 day** (±6 h), and the **close** (last pregame snapshot within 6 h of kickoff). A game
  needs all four.
- **Metric:** MAE of the consensus margin vs the actual margin.
- **Primary:** MAE(6 days) − MAE(close), paired by game. Claim "the consensus became more
  accurate" if its interval lies above 0. Also reported: 3 days − close, 1 day − close, and the
  nflverse close on the same games (a labeled benchmark).
- **Books (exploratory):** each board book's home spread in the close snapshot, MAE vs result,
  paired against the consensus on the games it quoted (at least 40 games). Expected: no book
  distinguishable from the consensus.
- **Gate:** at least 60 games with all four leads.

## R2: injury-news event study (2026 live, deferred)

- **Event:** a player newly listed **Out** in a live injury snapshot (the previous live snapshot did
  not list him Out) at least 24 h before kickoff, who is the team's expected starting QB or averaged
  at least 50% of offensive or defensive snaps over the team's previous 3 games.
- **Outcome:** board consensus margin change from the last snapshot before the injury snapshot's
  `first_seen_at` to (a) the first snapshot at least 6 h later and (b) the close. Oriented so
  positive = toward the injured team's opponent.
- **Baseline:** the same-window consensus change in games without such an event.
- **Primary:** mean oriented move for QB events vs the baseline; non-QB events reported separately.
- **Gate:** at least 30 events (at least 10 QB events for the QB claim). Run once the live injury
  history allows; until then, inconclusive.

## R3: weather and totals (2024–26)

- **Games:** final games with an Open-Meteo forecast at **1-day lead** for the kickoff hour
  (outdoor and open-roof venues only; domes and retractable roofs excluded by design) and an
  nflverse closing total.
- **Primary (pricing):** OLS of the total residual (actual total − closing total) on forecast wind
  (mph). "Wind is under-priced" if the slope's interval lies below 0; "over-priced" if above 0.
  Also mean residual by wind bucket (< 10, 10–15, ≥ 15 mph).
- **Exploratory (market response):** OLS of the closing total on forecast wind with season fixed
  effects (how far the market moves totals per mph). Precipitation is reported descriptively.
- **Exploratory (movement, 2026 odds):** games whose forecast crossed 15 mph between the 3-day and
  1-day leads vs all others; board totals consensus change from 3 days out to the close. Gate: at
  least 15 crossing games.
- **Gate (primary):** at least 200 games and at least 30 games with wind ≥ 15 mph.

## R4: is performance priced? (2016–24)

- **Games:** regular-season games with an nflverse close and a result.
- **Rating margin:** home AdjEM − away AdjEM (ratings-v1 snapshot after the previous week) + 1.6
  points at non-neutral sites (the ratings-v1 home advantage, RATINGS.md). gap = rating margin −
  close margin.
- **Primary:** OLS of the ATS residual on the gap. Slope > 0 means the ratings carry information
  beyond the close. Claim "performance is not fully priced" if the slope's interval lies above 0
  **and** the slope is positive in at least 6 of 9 seasons. Also reported: 2023–24 alone
  (out-of-sample for the fitted rating parameters).
- **Exploratory (closing move, 2026 odds):** OLS of the consensus move (close − 6 days, margin
  orientation) on the gap at 6 days (rating margin − 6-day consensus margin). Slope > 0 means the
  market moves toward the ratings. Gate: at least 60 games. 2026 uses ratings-v1 live snapshots
  (point in time), not the 2025 test season.

## R5: luck regression (2016–24)

- **Games:** regular-season games from week 5 on, with an nflverse close and a result.
- **Luck difference:** home luck − away luck (wins minus expected wins, snapshot after the previous
  week).
- **Primary (market):** OLS of the ATS residual on the luck difference. Claim "the market overrates
  lucky teams" if the slope (points per win of luck) has an interval below 0.
- **Exploratory (ratings):** OLS of the rating residual (actual − rating margin) on the luck
  difference. Expected ≈ 0, because the ratings ignore wins and losses.
- **Exploratory (persistence, team-seasons):** luck after week 9 vs luck gained from week 10 to the
  end of the regular season. "Luck persists" if the slope's interval lies above 0 (bootstrap over
  team-seasons).

## R6: model + market blend (2023–24, deferred)

- **Blend:** p = w · p_model + (1 − w) · p_close (no-vig), with w set each week from the trailing
  four weeks' relative Brier (nfelo style; the market weight never below 0.40).
- **Primary:** Brier(blend) − Brier(close) on 2023–24 walk-forward predictions. Claim "the blend
  beats the close" if the interval lies below 0. Research only: never in the displayed rating.

## R7: play-caller impact (2016–24, deferred)

- **Carryover:** team-season pairs; OLS of next season's end-of-season offensive points-per-drive
  unit on this season's, with interactions for same offensive play-caller and same starting QB.
  **Primary:** the same-play-caller interaction, holding the QB fixed. Claim a continuity effect
  if its interval excludes 0 (bootstrap over team-season pairs).
- **Scheme (exploratory):** whether a play-caller's pass rate over expected and neutral pace follow
  him to a new team (his previous team's values vs the new team's prior values). Coach and roster
  effects are confounded; reported as descriptive.

## Addendum A (2026-10-18): R6 and R7 operational rules

Committed before any R6 or R7 code was written or any outcome computed. These rules fix details the
entries above leave open, and change one thing (the R7 measure, explained below). Looked at before
writing this:

- **Coverage counts:** 2,367 regular-season games 2016–24, all with both starting QBs and 2,366 with
  closing moneylines. 4,734 team-games with drive counts. Play-callers for all 288 team-seasons.
- **Gate re-check:** R2 has one day of live injury snapshots, and R3 has 29 windy games of the 30
  required. Both stay inconclusive.
- **Already known about R6:** on 2023–24 the model alone is less accurate than the close.
  benchmarks.md and factor-selection.md report its Brier and log loss against the close. The blend
  has never been computed.
- **Already known about R7:** the fitted ratings-v1 reversion between seasons is higher when the
  offensive play-caller stays than when he changes: points per drive 0.64 vs 0.46, pass offense
  0.72 vs 0.58 (params.json, fitted 2016–22).

### R6: model + market blend

- **Predictions:**
  - Frozen ratings-v1 (the params hash is checked).
  - Run walk-forward through the eval harness for 2022–24. The runner stops after 2024, so it never
    sees 2025.
  - 2022 is used only to fill the trailing window for early 2023. Scored: every 2023–24 game
    (regular season and playoffs, as in the benchmark table) with a no-vig closing moneyline.
  - **Deviation from the common rules:** R6 reads through the football eval harness, not the
    database. The walk-forward predictions exist only there. The closing moneylines are the same
    nflverse values that `nfl_games` holds.
- **Market probability:** p_close is the no-vig home probability from the nflverse closing
  moneylines. y = 1 for a home win, 0 for a loss, 0.5 for a tie.
- **Weight rule:**
  - Set w for each week slot (season, week) from the games of the previous four slots, taken in
    kickoff order across season boundaries.
  - w is the weight that would have minimized the blend's Brier on those games:
    w = Σ(p_close − y)(p_close − p_model) / Σ(p_model − p_close)²,
    clipped to [0, 0.60] (market weight at least 0.40). w = 0 if the denominator is 0.
  - The slot being predicted never enters its own weight.
- **Primary:** mean over the scored games of (p_blend − y)² − (p_close − y)². Game bootstrap with
  5,000 resamples (seed 2026). Claim "the blend beats the close" if the interval lies below 0.
- **Exploratory:**
  - a fixed w = 0.35 (nfelo's ≈ 65% market weight)
  - the model alone vs the close
  - log loss for all three
  - the path of w by week

### R7: play-caller impact

- **Pairs:** team-seasons (s, s + 1) for s = 2016–23, so s + 1 ≤ 2024. Regular season only.
- **Measure (changed from "end-of-season offensive points-per-drive unit"):** the team's observed
  offensive points per drive for the season (Σ drive points / Σ drives), centered on that season's
  league mean.
  - **Why the change:** the filtered ratings cannot be used. The Kalman filter already reverts a
    rating less between seasons when the play-caller stays (the ρ values above). So next season's
    filtered rating partly carries this season's rating through a continuity-dependent prior, and a
    continuity effect would appear by construction. The observed season figure has no prior in it.
  - **Still not adjusted:** opponents and luck. Both add noise, not bias, with respect to
    continuity.
- **Same play-caller:** the offensive play-caller at the team's last regular-season week of s is
  also the play-caller at week 1 of s + 1 (from `nfl_coaching_staff`; the same definition the
  engine uses).
- **Same QB:**
  - The QB with the most regular-season starts in s also has the most in s + 1.
  - Starts come from `nfl_games` starting QB ids.
  - Ties go to the QB who started later in the season.
- **Model:** y(s+1) = a + b·x(s) + c·C + d·Q + e·x(s)·C + f·x(s)·Q, where C means same play-caller
  and Q means same QB.
- **Primary:** e, the extra carryover when the play-caller stays, holding the QB interaction fixed.
  Claim a continuity effect if its interval (bootstrap over team-season pairs, 5,000, seed 2026)
  excludes 0. Positive means more carryover when the play-caller stays.
- **Gate:** at least 40 pairs with a changed play-caller and at least 40 with a changed QB.
- **Exploratory:**
  - Carryover slopes in the four caller × QB groups (descriptive).
  - The same model for defense: points per drive allowed, and same defensive play-caller, with no
    QB term.
- **Scheme (exploratory):**
  - Movers are play-callers who were the primary offensive caller at team A in s and at a different
    team B in s + 1.
  - For pass rate over expected (PROE) and neutral seconds per play, regress team B's value in
    s + 1 on the caller's team-A value in s and on team B's own value in s. Both are team-season
    means, weighted by plays.
  - A coefficient on the caller's old value that is above 0 means the trait follows the coach.
  - Coach and roster effects are confounded, so this is descriptive.

## Addendum B (2026-10-19): historical injury studies R2h and R2w

Committed before any R2h or R2w code was written or any outcome computed. The live R2 above is
unchanged; it still waits for its gate. These two studies answer the same question with historical
data, which has no record of when a status was first published. Looked at before writing this:

- **Counts for R2w, weeks 2–6 of 2026:** 97 players on a final report as Out who had averaged at
  least 50% of snaps and played the team's previous game. They cover 67 team-games; 6 are QBs.
- **Already known:**
  - R4: rating gaps carry no information beyond the close.
  - MS-031: the QB and availability layers improve the model's margin error.
  - Line moves after the report have never been computed.
- **Coaching data:** these studies come after the MS-035c coaching corrections (ADR-045).

### R2h: are final-report absences priced in the close? (2016–24)

- **Predictions:**
  - Frozen ratings-v1, walk-forward through the football eval harness, scored on 2016–24 regular
    seasons. The runner never sees 2025.
  - This is the same stated exception as R6: the predictions exist only in the harness.
- **Availability adjustment A** (points, home-oriented): the game layer's QB term plus its non-QB
  availability terms (weight × feature) for each game.
  - It is computed from the final weekly injury report and reserve lists. Both are published before
    kickoff, so the close had the same information.
- **Primary:** OLS of the ATS residual (actual margin − close margin) on A. Game bootstrap with
  5,000 resamples (seed 2026).
  - "Absences are under-priced" if the slope's interval lies above 0.
  - "Over-priced" if it lies below 0.
- **Exploratory:**
  - The QB part and the non-QB part as separate regressors.
  - Games with |A| ≥ 2: mean ATS residual in the direction of A.
- **Gate:** at least 1,000 games with A ≠ 0.

### R2w: does the market move on absences during the week? (2026, weeks 1–6)

- **Games:** final 2026 regular-season games with a board consensus 6 days out and at the close.
  These use R1's rules and sources (live collection or the OddsPapi backfill).
- **Event:** a player listed Out on his team's final injury report for the game who:
  - averaged at least 50% of offensive or defensive snaps over his snap rows in the team's previous
    three game weeks, and
  - played (snaps > 0) in the team's previous game, so the absence is news since that game.
  - QB events are those with position QB.
- **Primary:**
  - Game-level OLS of the consensus margin move on N.
  - The move is close − 6 days, home-oriented, in points.
  - N is the away team's event count minus the home team's.
  - Game bootstrap with 5,000 resamples (seed 2026). "The market moves on newly confirmed absences
    during the week" if the slope (points per event) lies above 0.
- **What it can't see:** information already priced 6 days out, such as injuries obvious on the
  previous Sunday.
- **Exploratory:** QB events described separately; a QB claim needs at least 10 QB events.
- **Gate:** at least 30 events in qualifying games.

## Addendum C (2026-10-19): MS-043 sharp-market study S1–S5 (ADR-051, ADR-052)

Committed before any S1–S5 code was written or any outcome computed. Phase 12 asks which market
moves look like sharp action, measured by **closing-line value (CLV)** rather than win/loss.
Looked at before writing this:

- **Counts only:** `line_moves` holds 92 finished 2026 games, kickoffs 2026-09-10 to 2026-10-19 (weeks 1–6), 132,952 rows. Per book: DraftKings 57.8k (24.8k suspensions), Caesars 38.4k, Pinnacle 15.1k, Bookmaker.eu 9.6k, FanDuel 5.0k, Hard Rock 4.0k, Circa 3.0k.
- **Seen while building MS-042:** row counts per game and book, the snapshot cross-check (99.99%
  agreement), and the synthetic demo panel. No real game's lead-lag, steam or CLV has been computed
  or viewed, and no real game's line-move panel has been opened.

**Common rules for S1–S5.**

- **Data:** `line_moves` only (minute-level main lines, ADR-052), read-only. Regular-season 2026
  games with at least one Pinnacle spread row in the 14 days before kickoff.
- **Books:** reference = Pinnacle, Circa, Bookmaker.eu. Retail = DraftKings, FanDuel, Caesars
  (`williamhill_us`), Hard Rock (`hardrockbet`).
- **Point in time:** a decision at time d uses only rows with `changed_at ≤ d`. A book's line at d is
  its latest row at or before d; a row without prices means it is off the board (never "still
  offering the old number").
- **The close:** Pinnacle's line in effect at kickoff (its latest available row before kickoff). A
  game whose Pinnacle spread was off the board for the final 30 minutes is excluded from CLV
  analyses.
- **CLV in points** (spreads and totals), from the bettor's side: home spread bet at line L against
  Pinnacle's closing home line C scores L − C; away = C − L; over = C − L; under = L − C. Positive
  means the bettor got a better number than the close. Price is not converted; S2 and S3 bound it
  instead (below). Half-points differ in value around 3 and 7, so results crossing a key number are
  also reported separately (exploratory).
- **Discovery and confirmation.** Discovery = games kicking off before 2026-10-21 (weeks 1–6, what
  is stored now). **Confirmation = games kicking off from 2026-10-21 to 2026-12-16 (weeks 7–14)**,
  re-run with the same committed code after those games are final and imported. A result counts as established only if its discovery claim holds and the
  confirmation estimate has the same sign with its interval excluding zero. Discovery-only results
  are labeled "discovery".
- **Inference:** 95% bootstrap intervals, 5,000 resamples of **games** (seed 2026), as in MS-035.
  Each study has one **primary** hypothesis; everything else is exploratory. No correction; the count
  of tests is visible. Nulls are published.
- **Language (ADR-051):** results describe timing and CLV. "A reference book moved first" is
  allowed; "sharp money" as a claim about who bet is not. Hypothetical results are labeled.

### S1: who moves first? (lead-lag)

- **Episode:** a spread line change by any book from a to b. Its **pair partners** are the other
  books that make the same change (a → b, same direction) within 60 minutes after it.
- **Pairwise lead:** for each (reference book R, retail book K) pair, count episodes where R moved
  first and K followed within 60 minutes, and episodes where K moved first and R followed.
- **Matching:** each change is matched to at most one change by the other book: the same a → b, the
  nearest in time within 60 minutes (ties go to the earlier one). Changes in the same second count
  for neither book and are reported as a count.
- **Primary:** the share of matched Pinnacle–retail pairs in which Pinnacle moved first, pooled over
  the four retail books (the bootstrap resamples games and recomputes the pooled share). "Pinnacle
  leads retail" if its interval lies above 0.5.
- **Exploratory:** the same share for Circa and Bookmaker.eu; each retail book's median follow time
  after a Pinnacle move (moves not followed by kickoff are censored); by time to kickoff (> 48 h,
  6–48 h, < 6 h) and by size (0.5 vs ≥ 1 point).
- **Gate:** at least 200 Pinnacle–retail pairs.

### S2: stale retail lines (the profitability question)

- **Event:** Pinnacle changes its home spread from a to b. At **d = the Pinnacle change + 60
  seconds**, a retail book is still posting a for the side Pinnacle moved toward (home if b < a, away
  if b > a) at a price of −125 or better. One event per (Pinnacle change, retail book).
- **Precisely:** "still posting a" means the retail book's home line at d equals a and it is on the
  board; "−125 or better" applies to the price of the side bet (−125, −110, +100 and so on qualify;
  −130 does not). Pinnacle changes less than 60 seconds before kickoff are excluded.
- **Hypothetical bet:** that side at that retail book, line a, at time d.
- **Primary:** mean CLV in points of the events. "Stale retail lines carry positive CLV" if its
  interval lies above 0.
- **Exploratory:** how long the stale number stayed available (until the book moved or went off);
  the same with d = change + 5 minutes; by book; moves crossing 3 or 7; totals with the same rule
  (over if Pinnacle raised the total); a hypothetical cover rate against the actual result,
  labeled hypothetical, with the break-even rate at the posted price.
- **Gate:** at least 100 events in at least 30 games.

### S3: steam

- **Definition (fixed here):** at least 3 of the 7 books move their home spread in the same
  direction within 10 minutes, each book counted once. The episode's time is when the third book
  moved; its direction is the side the books moved toward (home if the home line fell, away if it
  rose). Episodes in the same game and direction less than 60 minutes apart are merged (the first
  one stands).
- **Primary (continuation, no execution assumed):** how far Pinnacle's line moves further in the
  steam direction between d = episode time + 60 s and the close, in points (toward home: Pinnacle's
  home line at d minus its closing home line; toward away: the reverse). Episodes where Pinnacle is
  off the board at d are excluded. "Steam continues to the close" if the mean lies above 0.
- **Exploratory:** CLV of betting the steam side at d at the best line among retail books that had
  not yet moved, price −125 or better; whether a reference book was among the first three; totals.
- **Gate:** at least 50 episodes.

### S4: limits (exploratory only)

- Pinnacle spread changes split by whether the reported limit at the new line was above Pinnacle's
  median limit for that game. Outcome: reversal by the close (the closing line back at or beyond a).
  Descriptive; no claim.

### S5: key numbers (exploratory only)

- Pinnacle spread changes that cross or land on 3 or 7 versus others. Outcomes: reversal by the
  close, and how quickly retail books follow (S1's measure). Descriptive; no claim.

**What this can't see.** Who bet or why; Circa limits (not reported); exchange order books (not
stored); moves more than 14 days before kickoff. Points-based CLV ignores price differences beyond
the −125 bound. One season of history (OddsPapi starts in January 2026), so confirmation is forward
only.

## Addendum D (2026-10-19): S2 price split, registered after discovery for confirmation only

Committed after the S1–S5 discovery run (`research/reports/sharp-market-discovery.md`) and before any
week 7–14 game was imported, so it can only be tested on the confirmation sample. The discovery
numbers that motivated it are post hoc and are reported as such.

- **Why:** S2's points CLV is mostly the half-point head start of the old number (+0.54) less
  Pinnacle's partial reversal (−0.10), and points CLV ignores the price paid. In discovery, events at
  standard prices looked better than juiced ones (hypothetical cover 57.9% vs a 52.0% break-even, 628
  bets; 50.5% vs 53.6% for −111 to −125, 822 bets).
- **S2b (confirmation, weeks 7–14):** S2 events whose retail price on the side taken is −110 or
  better. **Primary:** mean CLV in points, game bootstrap (5,000, seed 2026); claim if the interval
  lies above 0. **Secondary:** the mean of (hypothetical cover − break-even at the posted price) per
  decided bet, pushes excluded; claim only if its interval lies above 0. One season of results is
  noisy, so a null here is the expected outcome even if the price split is real.
- **Unchanged:** every Addendum C rule, including the definition of S2 events and the close.

## Addendum E (2026-10-20): MS-044 system backtester, Wong teasers (ADR-051)

Committed before any backtest code was written or any teaser outcome computed. Looked at before
writing this: counts only. Games at the nflverse close inside the Wong ranges, per season 2016–25:
66, 68, 64, 42, 61, 64, 68, 80, 75, 99 (687 in all; 561 with a closing total of 49 or less); 34 so
far in 2026. Known going in, from public sources (not our data):

- **Prices:** two-team, six-point teaser prices in legal US books are reported between −120 and −135
  (bet365 and DraftKings −120, Caesars and Hard Rock −125, BetMGM −130, FanDuel −134; DraftKings
  reportedly −135 in 2025), and books reportedly shade lines away from the Wong ranges.
- **Jack's price:** −125 at Caesars, the best of the books he uses, so −125 is the primary price.

**Definitions.**

- **Leg:** a team whose nflverse closing spread is −7.5 to −8.5 (teased to −1.5 to −2.5) or +1.5 to
  +2.5 (teased to +7.5 to +8.5). At most one leg per game. Teased line = closing line + 6, from the
  team's side. A leg wins if team margin + teased line > 0, pushes if it equals 0.
- **Games:** all final games with an nflverse close (regular season and playoffs).
- **Variants (fixed here; no others are tested):** V0 every leg; V1 closing total ≤ 49; V2 closing
  total ≤ 49 and road teams only (neutral-site designated road teams count as road).
- **Prices:** −110, −120, −125, −130, −135, −140 for a two-team teaser. Break-even leg win rate
  = √(1 / decimal price): 72.4%, 73.9%, 74.5%, 75.2%, 75.8%, 76.4%.
- **Pushes:** the leg win rate counts a push as a loss (the common teaser rule). Teaser results are
  reported under two conventions: push loses the teaser; push voids it (stake returned).
- **Pairing (teaser ROI):** chronological: within each season-week, legs sorted by kickoff (then
  team) are paired 1–2, 3–4, …, an odd last leg is dropped; all-pairs: every pair of legs in the same
  season-week, averaged. One unit staked per teaser.

**Hypotheses.**

- **Primary (V0, 2016–25):** leg win rate with a 95% game bootstrap interval (5,000 resamples, seed
  2026). "Wong legs beat the −125 break-even" if the interval lies above 74.5%. The other prices are
  compared with the same interval, descriptively.
- **Secondary:** V1 and V2 the same way; 2016–23 versus 2024–25 as a stability check (no parameter
  is fitted, so neither is a training set); favorites versus underdogs.
- **Teaser ROI (descriptive, hypothetical):** per variant and price, chronological and all-pairs,
  with season tables, maximum drawdown and an equity curve. Interval for chronological ROI from
  resampling season-weeks.
- **2026 to date (Jack's question, hypothetical):** the same rules on 2026 games, both at the nflverse
  close and at **Caesars' own closing line** (the `williamhill_us` line in `line_moves` at kickoff,
  where that book is the one Jack uses). About 30 legs: reported as a record and ROI at −125 with no
  claim.

**What this can't see.** Prices available before the close (lines move into and out of the ranges
during the week); books' actual teaser rules beyond the two push conventions; limits or account
restrictions on teaser players.

## Addendum F (2026-10-20): MS-045a system catalog F1–F10 (ADR-051)

Committed before any F-system code was written or any outcome computed. Looked at before writing
this: counts only, 2016–25 final games with an nflverse close. Home underdogs 1,014; division games
977; underdogs of 7 or more 793; primetime (7 pm ET or later) 578; closing totals of 50 or more 405;
teams off a bye facing a team that was not 296; road teams on a short week 168; road teams with a
body-clock kickoff of 10:30 or earlier 261. Known going in: these are well-known public systems, and
public markets tend to price well-known edges away, so nulls are the expected result.

**Common rules.**

- **Games:** 2016–25 final games (regular season and playoffs) with an nflverse closing spread and
  total. Situational fields come from `nfl_games` and `nfl_game_context`, which are known before
  kickoff (rest, bye, short week, body-clock kickoff hour, division). Observed weather is never used.
- **Grading:** against the nflverse close at −110 (break-even 52.38%). A side wins if team margin +
  closing line > 0; a total wins on the stated side of the closing total. Pushes are excluded from
  win rates and return 0 units.
- **Primary, each system:** win rate on 2016–25 with a one-sided exact binomial test against 52.38%.
  **Holm–Bonferroni across F1–F10 at a family-wise 0.05** (valid however the systems overlap). A
  system is **supported** only if it passes Holm **and** its 2024–25 win rate is above 52.38%.
  Everything else is reported as no claim. 95% intervals and return at −110 are descriptive.
- **Forward:** every F-system and both Wong variants are tracked in the paper portfolio (MS-045b)
  regardless of the backtest verdict, so the forward record is not selected on past results.

**Systems.** One position per game per system.

- **F1 home underdogs:** home team closing at +0.5 or more, neutral sites excluded. Take the home team.
- **F2 divisional underdogs:** the underdog in a division game (closing spread not 0).
- **F3 big underdogs:** the underdog when the closing spread is 7 or more.
- **F4 rest edge:** a team coming off a bye playing a team that is not. Take the rested team.
- **F5 short-week road teams:** the road team is on a short week. Take the home team.
- **F6 early body clock:** the road team's body-clock kickoff hour is 10:30 or earlier (for example a
  Pacific team at 1 pm ET). Take the home team.
- **F7 divisional unders:** the under in division games.
- **F8 primetime unders:** the under when kickoff is 7 pm ET or later.
- **F9 high-total unders:** the under when the closing total is 50 or more.
- **F10 ML (walk-forward logistic regression):** predicts whether the home team covers the closing
  spread from: closing home spread, closing total, division game, neutral site, both teams' rest
  days, bye flags and short-week flags, road team's travel (km), time-zone shift and body-clock
  kickoff hour, altitude change. Standardized features, L2 penalty with C = 1.0 (fixed, not tuned).
  For each season s from 2018 to 2025 the model is fitted on all seasons from 2016 to s − 1 and
  predicts season s. Positions: the side whose predicted cover probability is 0.55 or more. Its
  primary uses 2018–25.

**What this can't see.** Prices other than −110; lines before the close; public betting percentages.

## Addendum G (2026-10-20): MS-046 machine learning on minute-level market state (ADR-051, ADR-052)

Committed before any MS-046 code was written or any target computed. Looked at before writing this:
the MS-043 discovery report (Pinnacle led retail in 0.741 of matched changes; stale retail numbers
+0.44 points of CLV, mostly the half-point head start; steam continuation +0.17 points) and one
descriptive count: of 1,473 stale-number cases, 79% were still posted 30 minutes later and 48% six
hours later, with mean CLV unchanged (+0.39 to +0.41). No model, feature or target below has been
computed.

**Units and timing.**

- Games: 2026 regular-season games with a Pinnacle spread history and a usable close (Addendum C
  rules). Market: spreads.
- Decision times d = kickoff − h for h ∈ {48, 24, 6, 1} hours. A unit needs Pinnacle on the board at
  d. Every feature uses only `line_moves` rows with changed_at ≤ d (Addendum C's point-in-time rule).
- **Discovery:** games kicking off before 2026-10-21 (weeks 1–6). **Confirmation:** weeks 7–14 (to
  2026-12-16), scored once with models frozen on discovery data.

**Features at d** (home orientation): Pinnacle's line; Pinnacle's price imbalance (home minus away,
on the continuous cents scale); log Pinnacle limit and its change over the previous 6 h; Pinnacle
line changes in the previous 6 h and 24 h, and their net direction; mean, highest and lowest retail
line minus Pinnacle's; Circa's and Bookmaker.eu's line minus Pinnacle's (0 if absent, plus presence
flags); signed steam episodes (Addendum C definition) in the previous 24 h; Pinnacle suspensions in
the previous 24 h; hours to kickoff; a key-number flag (|Pinnacle line| ∈ {2.5, 3, 3.5, 6.5, 7, 7.5}).
G2 adds, per retail book and side: the book's line minus Pinnacle's (from the side), the book's price
on that side, minutes since the book last changed its line, whether the book still shows Pinnacle's
previous number, and the book's identity.

**Models and selection (fixed here).** Ridge-penalized linear models (C = 1, standardized) and
gradient-boosted trees (scikit-learn HistGradientBoosting, max_depth 3, learning_rate 0.05,
max_iter 200, random_state 2026). In discovery, each is evaluated walk-forward by week (train on all
weeks before w, predict week w, for w = 3 to 6). The one with the better pooled walk-forward loss is
chosen, refitted on weeks 1–6 and frozen for confirmation.

**G1: Pinnacle's direction.** Target: the sign of Pinnacle's closing home line minus its line at d
(toward home, no change, toward away). Baseline: class frequencies by horizon from the training
weeks. **Primary:** pooled multinomial log loss of the chosen model minus the baseline's, game
bootstrap (5,000, seed 2026). Discovery claim if the interval lies below 0 on the walk-forward
weeks; established only if it also lies below 0 on confirmation.

**G2: price-aware value of retail numbers.** Units: (game, d, retail book, side) with the book on the
board at d. Target: the expected profit per unit of taking that side at the book's line and price at
d, using Pinnacle's no-vig closing probability converted to the book's line with an empirical
margin distribution:

- Home-margin frequencies from 2016–25 regular-season games, bucketed by nflverse closing spread
  (|spread| ≤ 2.5, 3–4, 4.5–7, > 7). For a closing home line C and line L: the cover probability at L
  is the bucket's cover probability at L, shifted so that at C it equals Pinnacle's no-vig
  probability (pushes kept at the bucket's frequency). Expected profit = P(win) × payout − P(loss).

The model predicts this value; positions are units with a predicted value above 0. **Primary:** the
mean realized value of the selected positions, game bootstrap; discovery claim if the interval lies
above 0 on the walk-forward weeks. **Comparison (secondary):** the same for the rule "the book's line
is better than Pinnacle's for the side at −125 or better" (no model), to show what the model adds.

**What this can't see.** Who bet; injuries before 2026-10-18 at decision time (point-in-time
reports start then, so they are left out); exchange order books; moves more than 14 days out. Value
is measured against Pinnacle's close (CLV), not results.

## Addendum H (2026-10-20): price-aware value of stale numbers, for confirmation only

Committed after the MS-046 discovery run and before any week 7–14 game was played. MS-046 re-scored
the MS-043 S2 cases with Addendum G's price-aware value (expected profit per unit at Pinnacle's
no-vig close): −2.0% (−2.7 to −1.3) for all 1,473 cases, −0.6% (−1.5 to +0.3) for the 641 at −110 or
better. Those numbers motivated this addendum and are not evidence for it.

- **S2c (confirmation, weeks 7–14):** S2 events (Addendum C definition) at −110 or better. **Primary:**
  mean price-aware value per unit, game bootstrap (5,000, seed 2026); claim if the interval lies above 0. **Secondary:** the same for all S2 events.
- **Unchanged:** Addenda C, D and G, including the S2 event definition, the close, and the margin
  model.

## Addendum I (2026-10-21): MS-047 injury-report windows and the line

Committed before any MS-047 code was written or any outcome computed. Looked at before writing this:
R2w (+0.40 points of consensus move per newly-out starter, 6 days out to the close, weeks 2–6); MS-043
and MS-046 discovery reports (stale retail numbers −2.0% price-aware value overall); counts of injury
rows by week (point-in-time snapshots exist only from 2026-10-18, so they are not used here).

**The report window.** Clubs file game-status designations (Out, Doubtful, Questionable) by 4 pm ET
on the day before a Thursday game and two days before any other game (Friday for Sunday, Saturday for
Monday, Thursday for Saturday). For each game, R = 4 pm ET on that day, and the window is
[R − 4 h, R + 2 h]: teams usually file after practice, and books react afterward.

**Events (R2w's definition, unchanged).** A player listed Out on his team's final report who
averaged at least 50% of offensive or defensive snaps over the previous three game weeks and played
the team's previous game. Per game, N = away events − home events (positive: news against the road
team). Week 1 has no previous game and is excluded.

**Games.** 2026 regular-season games with Pinnacle on the board at both window edges (`line_moves`).
**Discovery:** weeks 2–6 (kickoff before 2026-10-21). **Confirmation:** weeks 7–14 (to 2026-12-16),
with the same code.

**I1 (primary): does Pinnacle price the news inside the window?** Game-level OLS of Pinnacle's move
across the window (margin orientation, points: line at R − 4 h minus line at R + 2 h) on N. Game
bootstrap (5,000, seed 2026). Claim if the slope's interval lies above 0. Exploratory: the share of
each game's full move (6 days out to the close) that happens inside the window, for games with
N ≠ 0.

**I2 (primary): are retail books slower on injury news?** S2 events (Addendum C: a retail book still
posting Pinnacle's old number 60 s after Pinnacle moved, side Pinnacle moved toward, −125 or better)
whose Pinnacle change falls inside the window of a game with N ≠ 0, in the direction of the news
(toward home if N > 0, toward away if N < 0). Outcome: Addendum G's price-aware value per unit.
**Primary:** mean value of these news-window cases, game bootstrap; claim if the interval lies above 0. **Secondary:** the difference from all other S2 cases (game bootstrap of the difference in
means); claim if it lies above 0. Exploratory: how long the old number stayed up, news-window versus
other cases.

**Gates.** I1: at least 30 events in qualifying games. I2: at least 50 news-window cases.

**What this can't see.** The minute a designation became public (only the deadline is known); news
from practice reports earlier in the week; Questionable and Doubtful designations (only Out counts).

## Addendum J (2026-10-21): MS-050 openers and totals, price-aware

Committed before any MS-050 code was written or any outcome computed. Looked at before writing this:
MS-043 (S2 totals cases +0.55 points of CLV, exploratory), MS-046 (spread value model; stale retail
spread numbers −2.0% price-aware) and MS-047. No opener or price-aware totals value has been computed.

**Common rules.** `line_moves`, point-in-time (Addendum C). Value = expected profit per unit at
Pinnacle's no-vig close (Addendum G). Discovery weeks 1–6, confirmation weeks 7–14 with the same code.
Game bootstrap (5,000, seed 2026). Retail books as in Addendum C. Price bound −125.

**Totals value model.** Total-points frequencies from 2016–25 regular-season games, bucketed by the
nflverse closing total (≤ 40.5, 41–44.5, 45–48.5, ≥ 49). For a Pinnacle closing total C and a line L:
the bucket's over probability at L, shifted so that at C it equals Pinnacle's no-vig over
probability (pushes kept at the bucket's frequency), exactly as Addendum G does for spreads.

**J1 (primary): openers.** For each game and retail book, the book's first available spread row in
`line_moves` (time t0). A position is taken on each side whose opening line is better than
Pinnacle's line at t0 for that side, at −125 or better, with Pinnacle on the board at t0. Outcome:
spread value. Claim if the mean value's interval lies above 0. Exploratory: by book; by hours
between t0 and kickoff.

**J2 (primary): stale totals.** S2's rule applied to totals (Addendum C: a retail book still
posting Pinnacle's old total 60 s after Pinnacle moved it, on the side Pinnacle moved toward, over if
the total rose, at −125 or better). Outcome: totals value. Claim if the interval lies above 0.
Exploratory: at −110 or better versus −111 to −125.

**J3 (secondary): totals at fixed horizons.** At 48, 24, 6 and 1 hours before kickoff, each retail
book's total that is better than Pinnacle's for the over or the under, at −125 or better. Mean
totals value, game bootstrap; claim if above 0.

**What this can't see.** Openers more than 14 days before kickoff appear as the line in effect 14
days out (the store's window); exchange totals; who bet.

## Addendum K (2026-10-21): MS-051 exchanges, price-aware with fees

Committed before any exchange import or MS-051 study code, and before any exchange outcome was
computed. Looked at before writing this: one game's raw exchange history (Bears @ Packers): entries
carry a top-of-book price and a `limit` (the size available at that price); reduced to main-line
changes it is about 4,200 rows per game for Kalshi, Novig and ProphetX together; the median spread
overround is about 1% (retail books about 4.5%). Everything in Addenda C, G and J stays as written.

**Data.** Novig (`novig`), ProphetX (`prophetx`) and Kalshi (`kalshi`) spreads and totals, imported
into `line_moves` with the same rules as the books (main line closest to even, 1 s settle, 60 s
suspensions, 14-day window). The size at the top of book is stored with each row but a change in
size alone does not create a row. Moneylines are left out to save storage.

**Fees (per unit staked), fixed here.** Novig: none on pregame trades. ProphetX: 2% of net winnings
(sensitivity: 1%). Kalshi: taker fee 0.07 × p × (1 − p) per $1 contract, where p = 1 / decimal price;
cost per contract p + fee, profit per contract 1 − p − fee. Values are expected profit per unit
staked at Pinnacle's no-vig close (Addendum G for spreads, Addendum J for totals), after fees.

**K1 (primary): stale exchange prices.** Addendum C's S2 rule with an exchange as the lagging book:
60 seconds after Pinnacle changes its line, the exchange still offers Pinnacle's old line on the side
Pinnacle moved toward, at −125 or better, with at least 100 (in the provider's units) available at
the top of book. Spreads and totals pooled. Claim if the mean value's interval lies above 0.
Exploratory: by exchange; spreads versus totals; with a 1,000 size floor.

**K2 (secondary): exchange prices at fixed horizons.** At 48, 24, 6 and 1 hours before kickoff,
each exchange side whose line is better than Pinnacle's for that side (spreads and totals), at −125
or better, size at least 100. Claim if the mean value's interval lies above 0.

**Samples.** Discovery weeks 1–6; confirmation weeks 7–14 with the same code; game bootstrap
(5,000, seed 2026).

**What this can't see.** Depth beyond the top of book; whether an order would have been filled
before the price changed; exchange account limits; fees on Kalshi rounded to cents (the exact
formula is used).

## Addendum L (2026-10-21): Novig stale prices, for confirmation only

Committed after the MS-051 discovery run (`research/reports/exchanges-discovery.md`) and before any
week 7–14 game was played. In discovery, stale exchange prices were −1.2% (−1.6 to −0.8) after fees
overall, but Novig, which charges no pregame fee, was +0.4% (−0.2 to +0.9) over 635 cases. That
breakdown was exploratory, so it motivates this addendum and is not evidence for it.

- **K1n (confirmation, weeks 7–14):** Addendum K's K1 cases at Novig only (size ≥ 100, −125 or better,
  spreads and totals pooled). **Primary:** mean value per unit at Pinnacle's no-vig close, game
  bootstrap (5,000, seed 2026); claim if the interval lies above 0. **Secondary:** the same with a size
  floor of 1,000.
- **Unchanged:** every Addendum K rule.

## Addendum M (2026-10-21): MS-053 fair-value engine v2, model selection

Committed before any MS-053 code was written. Nothing below has been fitted or scored. This is a
model-building step, not a claim about value; it fixes how the engine is chosen so later studies
can't tune it on their own outcomes.

**Margin model.** The quantity is P(favorite margin = k | |closing spread|, closing total), with the
home team as favorite at a pick'em. Data: nflverse closes and results, regular season and playoffs.

- **Baseline (A):** today's spread-bucket tables (Addendum G).
- **Candidate (B):** kernel-weighted empirical frequencies. Weights exp(−½((Δs/h_s)² + (ΔT/h_T)²))
  over games, with Δs the spread difference and ΔT the total difference. Mixed with 2% of model (A)'s
  distribution, so no value seen in training has zero probability.
  - Bandwidths are chosen from h_s ∈ {0.5, 1, 1.5, 2} and h_T ∈ {2, 4, 6, 1000 (total ignored)}.
  - The criterion is leave-one-season-out log loss on 2016–22.
- **Validation, once, on 2023–25** with models fitted on 2016–22: the mean log loss of the exact
  favorite margin, game bootstrap (5,000, seed 2026). **(B) is adopted if its log loss is lower than
  (A)'s with the interval of the difference below 0.** Otherwise (A) stays and the engine keeps the
  spread buckets.
- **Reported alongside:** calibration of cover probabilities at the half-points around 3 and 7, and
  how well the moneyline implied by the spread (P(margin > 0), ties excluded) matches the nflverse
  closing moneylines (mean absolute probability difference).

**Total-points model.** The same protocol for P(total points = k | closing total, |closing spread|),
with model (A) being today's total buckets (Addendum J).

**Devig method.** Multiplicative, power and Shin, chosen on nflverse closing moneylines: log loss of
P(home win) on 2016–22, ties excluded. Confirmed on 2023–25, where it must not be worse than
multiplicative by more than its interval.

**Sharp consensus (fixed here, not fitted).** The equal-weight mean of the devigged probabilities of
the sharp sources on the board at the time: Pinnacle, Circa, Bookmaker.eu and Novig (Novig devigged
too). Each source is converted to the common line with the adopted margin or total model. There are
too few 2026 games to fit weights, so none are fitted.

## Addendum N (2026-10-21): MS-055a model-priced teaser legs ("Wong 2.0")

Committed before any MS-055 code was written or any outcome computed. Known going in: Wong's fixed
ranges won 75.7% (72.5–78.9%) of legs over 2016–25 (ADR-054); the fair-value engine v2 was selected
on 2016–22 and validated on 2023–25 (ADR-062).

- **Legs.** Every team in every game, teased 6 points. Its fair win probability is the engine's
  margin distribution, fitted only on seasons before the game's season (frozen bandwidths), calibrated
  so the favorite's no-push cover probability at the nflverse closing spread is 0.5 (the close is
  the market's median), and evaluated at the teased line. A push counts as a loss.
- **Selection.** Legs whose fair win probability is at least the −125 break-even (74.54%); at most one
  leg per game (the higher probability).
- **Primary (2023–25, out of sample for both the model and its bandwidths):** the selected legs' win
  rate, game bootstrap (5,000, seed 2026). Claim if the interval's lower bound is above 74.54%.
- **Secondary:** the same for 2018–25 (the bandwidths were chosen on 2016–22, so 2018–22 is only
  partly out of sample); chronological teasers at −125 and −120 (push loses); a comparison with Wong
  V0 legs over the same seasons.
- **Power:** about 150–250 selected legs over 2023–25 gives an interval of roughly ±6 points of win
  rate, so only an advantage of about 6 points over break-even could be claimed.
- **Forward:** a paper strategy `wong-model` is added to the portfolio regardless of the result.

## Addendum O (2026-10-21): MS-057 does the market move toward the model from early in the week?

Committed before any MS-057 code was written or any outcome computed. Known going in: rating gaps add
nothing beyond the close (R4); 52% of Pinnacle lines do not change from the decision time to the close
at short horizons (MS-046).

- **Games.** 2026 regular season. Decision time d = kickoff − 6 days, with Pinnacle on the board at d
  and a usable close (Addendum C). **Discovery:** weeks 1–6; **confirmation:** weeks 7–14.
- **Model line.** The ratings-only home spread at d: −(AdjEM home − AdjEM away + 1.6 home advantage),
  from the latest rating snapshot usable at d (`ml/football_features.rating_margin`), preseason
  snapshot in week 1. No injury or QB information.
- **Primary.** OLS of Pinnacle's move to the close (closing home line − line at d) on the model's
  disagreement at d (model home spread − Pinnacle line at d). Game bootstrap; claim if the slope's
  interval lies above 0 (the market moves toward the model).
- **Secondary.** Taking the side the model prefers at Pinnacle's line at d when |disagreement| ≥ 1.5
  points: mean price-aware value at Pinnacle's no-vig close (engine v2). Claim if above 0.
- **Power:** about 90 discovery games; with disagreements of a few points and moves of about a point,
  only a slope of roughly 0.1 or more can be told from zero.
- **Paid-data gate.** A positive slope that is not significant on one season is the case for buying
  2020–25 history (Phase 13 gate).

## Addendum P (2026-10-22): MS-054 cross-market value on main markets

Committed before any MS-054 code was written or any outcome computed. Known going in: retail numbers
that merely beat Pinnacle's line are worth −2.0% (MS-046); the engine v2 and the Shin devig are frozen
(ADR-062); the market moves toward the ratings early in the week (MS-057, unrelated to this test).

**Data and timing.** The research lake (MS-052): every book's full ladders, pregame. Decision times
d = kickoff − h for h ∈ {48, 24, 6, 1}. A book's line at d is its main line by the `line_moves` rule
(`lake/mainline.pick_main`) from its entries at or before d. Retail books: DraftKings, FanDuel,
Caesars, Hard Rock. Sharp sources: Pinnacle, Circa, Bookmaker.eu, Novig. Discovery weeks 1–6,
confirmation weeks 7–14; game bootstrap (5,000, seed 2026). Prices −200 to +200 only (avoid extreme
moneylines).

**Sharp-consensus fair probability** (Addendum M): for a side and line, each sharp source on the board
devigs its own main line (Shin) and converts the probability to the requested line with the engine's
margin (spreads, moneylines) or total distribution, calibrated at the source's line; the consensus is
the equal-weight mean. Value of a position = P(win) × payout − P(loss) under that probability
(moneyline ties excluded).

**A (primary): moneyline versus the book's own spread.** At each d, for each retail book with a main
spread and a moneyline on the board: the moneyline probability implied by the book's own spread
(engine margin distribution calibrated to the book's devigged spread price at its line, P(margin > 0),
ties excluded). A side is a candidate when the book's moneyline price is worth more than 0 under that
probability. Outcome: value at the sharp-consensus close. Claim if the mean's interval lies above 0.

**B (primary): same-line value against the sharp consensus.** At each d, every retail main-line side
(spreads, totals, moneylines) whose price is worth more than 0 under the consensus fair probability
at d for that exact line. Outcome: value at the sharp-consensus close. Claim if the mean's interval
lies above 0. Exploratory: by market, by book, by horizon.

**Power.** Value at the close has a per-position spread of roughly 3–5%. With several hundred
candidates over about 90 games, a mean of about 1% per unit is the smallest detectable.

**What this can't see.** Alternate ladders (MS-055b); limits at retail books; whether the price would
have been accepted at that size.

## Addendum Q (2026-10-22): MS-055b alternate ladders

Committed before any MS-055b code was written or any outcome computed. Same data, timing, sharp
consensus, engine and samples as Addendum P (MS-054), which has not yet been run.

- **Positions.** At d = kickoff − h, h ∈ {48, 24, 6, 1}: every retail alternate spread and total (any
  line other than that book's main line) with both sides active at d and a price between −300 and
  +300. A side is a candidate when its price is worth more than 0 under the sharp-consensus fair
  probability at d for that exact line.
- **Primary.** Mean value of the candidates at the sharp-consensus close; game bootstrap (5,000, seed
  2026). Claim if the interval lies above 0.
- **Exploratory.** Alternates that cross or land on 3 or 7 relative to the book's main line (spreads)
  versus others; by distance from the main line; by book; totals versus spreads.
- **Power.** Alternates are numerous (dozens per book and game), but they are strongly correlated
  within a game; the game bootstrap accounts for that. The smallest detectable mean is about 1% per
  unit.
- **What this can't see.** Retail limits on alternates (usually lower than on main lines).

## Addendum R (2026-10-22): corrections to MS-054 and MS-055b before confirmation

Written after the registered discovery runs (commit `0c1cd71`; `reports/cross-market-discovery.md`,
`reports/alt-ladders-discovery.md`) and before any confirmation game (weeks 7–14, kickoff from
2026-10-21) has been played. Post-hoc checks found two measurement problems. The discovery numbers
already seen cannot support any claim; this addendum fixes the rules confirmation will use.

1. **Ghost markets.** The feed sometimes leaves a sportsbook market marked active long after the book
   stopped updating it. Example: a Caesars −10 spread last updated on 1 September and still "active"
   at kickoff on 18 October, when Caesars' real line was −7. The main-line rule picks such a market
   whenever it is priced closer to even than the real line. **Coherence rule** (no outcomes involved):
   at time t, rank a sportsbook's active markets of one type by their latest entry, freshest first.
   Keep a market only if its no-vig probability is monotone with every market already kept: for
   spreads, P(home covers) is non-decreasing in the home handicap; for totals, P(over) is
   non-increasing in the total; ties are allowed. Exchanges (Novig, ProphetX, Kalshi) are exempt,
   because their resting orders could be traded. The rule applies to main-line picking and to
   alternate candidates for every sportsbook. `line_moves` keeps the old rule until the collector
   adopts this one (MS-058).
2. **Engine tails.** The engine converts a source's probability to another line by adding the
   main-line calibration shift unchanged at every line, which misprices lines far from the main
   line. Against the sharp books' own prices at the same line, MS-055b's discovery candidates were
   worth −3.6%, not the engine's +4.5%. **Direct value:** value under the equal-weight mean of the
   Shin-devigged prices of Pinnacle, Circa and Bookmaker.eu at exactly that line at the
   sharp-consensus close. Half-point lines only, so pushes need no model.

**Confirmation (weeks 7–14).**

- **MS-054 B and MS-055b.** Positions are selected as in Addenda P and Q, with the coherence rule.
  A claim requires both of these intervals to lie above 0 (game bootstrap, 5,000 draws, seed 2026):
  - the engine-scored mean;
  - the direct-scored mean, over positions that have a direct price.
- **MS-054 A** is unchanged apart from the coherence rule.
- The reports also show the as-registered results (no coherence rule) for comparison.
- **Secondary, confirmation-only:** retail alternates within 1 point of the book's main line (direct
  value; discovery, post hoc: +2.0%).
- **Power:** in discovery, 54 of 131 B positions over 34 of 93 games had a direct price. Weeks 7–14
  hold about 120 games, so about 70 direct positions. A mean of about 2% per unit is the smallest
  detectable.
- **Phase 12 confirmations** run on `line_moves` as it stands at confirmation. If MS-058 has
  re-derived it with the coherence rule by then, the reports say so.

## Addendum S (2026-10-22): MS-054 B confirmation requires an independently seen price

Written after Addendum R and its corrected discovery run (commit `0f5b772`), and before the first
confirmation kickoff (2026-10-23 00:15 UTC). The corrected run showed that the coherence rule misses
ghosts priced almost level with the real line. Caesars' dead −10 (−115/−115, last updated on
1 September) sits at 50.0% beside the real −7 at 50.2%. That is monotone, so the rule kept it, and
it stayed among the B positions at all four horizons. A minimum-slope version was tried and rejected
without using any outcome: Hard Rock prices adjacent lines in equal pairs and real ladders flatten in
the tails, so it would drop genuine markets. A feed-independent check replaces it.

- **Corroborated price.** A B position at DraftKings, FanDuel or Hard Rock counts as corroborated
  when our own collector (The Odds API, `odds_observations.source = 'the-odds-api'`, four snapshots a
  day) observed the same event, book, market, selection, point and American price at a snapshot inside
  the interval the lake price was in effect. That interval runs from the later of the two sides'
  latest entries to the next entry on either side, or to kickoff. Caesars cannot be corroborated (it
  is paid-plan-only on The Odds API) and is excluded from the primary.
- **Primary for MS-054 B (replaces Addendum R's B primary).** Corroborated B positions, coherence rule
  applied. A claim requires the engine-scored mean and the direct-scored mean (over corroborated
  positions with a direct price) both to have intervals above 0 (game bootstrap, 5,000 draws, seed
  2026). All other B variants are reported as secondary.
- **MS-054 A and MS-055b** are unchanged from Addendum R. The collector stores main lines only, so
  alternates cannot be corroborated.
- **Power, stated honestly.** Discovery cannot measure the corroborated share, because the collector
  only started on 2026-10-16. If about 70% of the roughly 100 DraftKings, FanDuel and Hard Rock
  positions in weeks 7–14 are corroborated, about half of those have a direct price: roughly 35
  positions over 25 games. Only a mean of about 3% or more per unit is detectable. An inconclusive
  result is "no claim".
- **If B holds or is inconclusive but positive:** The Odds API's historical snapshots (retail books
  plus Pinnacle, 2020–25) would test it over about 1,400 games with independently observed prices.
  That joins MS-057 as the second reason for the paid-data decision.

## Addendum T (2026-10-22): MS-059 fair-value engine v3, line conversion fitted to sharp ladders

Committed before any MS-059 code was written and before the first confirmation kickoff
(2026-10-23 00:15 UTC). Nothing below has been fitted or scored. Before writing this, only data
counts were looked at: the lake holds 93 games (48 in weeks 1–3, 45 in weeks 4–6), and the sharp
books list about 15 spread and 19 total lines a game (Pinnacle), 14 and 16 (Bookmaker.eu, 63 games)
and 4 and 5 (Circa). Known going in: engine v2 moves a probability to another line by adding the
main-line calibration shift unchanged at every line, and it disagreed with the sharp books' own
alternate prices on MS-055b's candidates (+4.5% engine-scored against −3.6% direct, Addendum R).

This is a model-building step, not a claim about value. The target is the sharp books' own prices,
so it uses no game outcomes.

**Observations.**

- **Books:** Pinnacle, Circa and Bookmaker.eu.
- **Times:** at d = kickoff − h for h ∈ {48, 24, 6, 1}, and at the close (kickoff − 1 µs).
- **Main line:** the book's main line under the MS-058 rule (`mainline.pick_main` after
  `mainline.without_ghosts`), devigged with Shin: p_main = P(home covers) for spreads, P(over) for
  totals, no-push for an integer line.
- **Alternates:** every other spread or total market of the same book that survives the coherence
  rule (`mainline.coherent`, Addendum R) at d. It must also meet all of these:
  - both sides are active;
  - it is a half-point line;
  - it is within 10 points of the main line;
  - its Shin no-vig probability p* of side 1 lies in [0.10, 0.90].
- **Moneylines:** the book's own moneyline (Shin, ties excluded) is a third target, predicted from
  the same book's main spread.

**What is predicted.** Each candidate converts p_main into a probability q at the alternate's line, or
into P(home wins) for a moneyline, using the frozen engine v2 distributions:

- the margin pmf `engine.margin_pmf` for spreads and moneylines;
- the total-points pmf `engine.total_pmf` for totals, with the same book's main spread at d as its
  spread input (Pinnacle's if the book has none, else 0).

Let m(L) be the uncalibrated model's no-push probability of side 1 at line L.

**Candidates.**

- **V2 (baseline):** today's additive shift, `market_ml.side_probabilities` and
  `openers_totals.total_side_probabilities`.
- **L (logit shift):** q(L) = σ(logit m(L) + δ), with δ chosen so q(main) = p_main.
- **M (location shift):** the pmf moved by a continuous μ, as the mixture (1 − f)·pmf shifted by ⌊μ⌋ plus
  f·pmf shifted by ⌈μ⌉, with f = μ − ⌊μ⌋. μ is solved so the no-push probability at the main line
  equals p_main, and q is read off the shifted pmf.
- **S (logit scale):** q(L) = σ(β·logit m(L) + δ_β), with δ_β calibrated as in L. A single β per market
  type (spreads, totals) is chosen from {0.70, 0.72, …, 1.30} by the lowest mean loss on the selection
  games. Moneylines use the spreads β.

For an integer target line, L and S keep the uncalibrated pmf's push probability, as V2 does.

**Loss.** The binary Kullback–Leibler divergence KL(p* ‖ q) in nats, averaged over observations. Each
game's observations are resampled together: a game bootstrap with 5,000 draws, seed 2026. The mean
absolute probability error is reported alongside.

**Selection (weeks 1–3, kickoffs before 2026-10-01, 48 games).** For each target (spreads, totals,
moneylines), the candidate with the lowest mean KL among V2, L, M and S(β̂) is chosen.

**Adoption (weeks 4–6, kickoffs from 2026-10-01 to 2026-10-20, 45 games).** For each target, the
chosen candidate is adopted as engine v3 if both of these hold:

- its mean KL is lower than V2's;
- the interval of the difference (chosen − V2) lies below 0.

Otherwise V2 stays for that target. If V2 is the chosen candidate, nothing changes. Choices and β are
frozen in `fair_value_params.json` under `conversion`.

**Reported, not decisive.** Each target's results are broken down:

- by distance from the main line (0.5–1, 1.5–3, more than 3 points);
- for spread alternates that span 3 or 7 against the rest;
- by book;
- by time.

When weeks 7–14 are in the lake, the runner re-scores them as a stability check. A v3 that is worse
than V2 there, with the interval above 0, is flagged in the reports, but the adoption is not
reversed.

**Use in registered studies (fixed now, before any confirmation outcome).**

- **Registered primaries are unchanged.** MS-054 A and B, MS-055b and MS-057's secondary keep
  engine v2, as registered.
- **v3 secondaries.** Their confirmation reports add a secondary, scored with v3 conversion for
  every target where v3 was adopted. Positions are selected and scored with v3, both at decision
  time and at the close.
- **Studies registered from now on** (MS-056 onward) use v3 for line conversion by default, and their
  pre-registrations say so.

**Power.** About 45 games validate each target, and observations within a game are strongly
correlated. A candidate's error is mostly systematic (the shape of the conversion), not noise, so
between-game variation dominates. With 45 game clusters, the interval should resolve a mean KL
difference of roughly 15% of V2's level. That figure is an informed guess; nothing has been computed.

**What this can't see.** Sharp alternates carry more margin than main lines, so Shin's fair price at an
alternate is itself approximate. The books may share one pricing model, so agreement with them is
agreement with the market's ladder, not with outcomes.

## Addendum U (2026-10-22): MS-056 information timing, weather-forecast revisions

Committed before any MS-056 code was written or any outcome computed, and before the first kickoff of
week 7 (2026-10-23 00:15 UTC). Before writing this, only availability was checked: Open-Meteo's
Single Runs API serves archived runs of ECMWF IFS HRES, GFS and HRRR at 00, 06, 12 and 18 UTC for
every 2026 game, from 2 April 2026. No forecast was related to any line or result. Known going in:
injury-report windows showed no value (MS-047); Phase 12 found nothing that beats the close.

**The question.** When a new weather-model run materially changes the wind forecast for a game, do the
totals markets lag a forecast that is already public? If they do, taking the forecast's side at the
moment it became available is worth something at the sharp close.

**Scope.** Weather only. The injury half of MS-056 is not registered here. No free source gives
injury and news items with minute-level publication times:

- nflverse's injury reports are snapshotted twice a day, already used in MS-047;
- ESPN's JSON endpoints are undocumented and their terms are unclear.

A timestamped news feed is a paid-data case.

**Games.** 2026 regular season at outdoor and retractable-roof venues (`apps/football/data/venues.csv`),
excluding international games without venue coordinates.

- **Discovery:** weeks 1–6 (kickoffs before 2026-10-21).
- **Confirmation:** weeks 7–18 (kickoffs from 2026-10-21 through week 18, whose Sunday is 2027-01-10), under the new default.

**Forecasts.**

- **Model:** ECMWF IFS HRES (`ecmwf_ifs`), from the Single Runs API.
- **Game-window wind w(r):** the mean of `wind_speed_10m` (mph) over the kickoff hour and the 3
  hours after it, at the venue's coordinates, from run r.
- **Availability:** a(r) = r + 6 hours. That is conservative: Open-Meteo states 4–6 hours for global
  models.
- **Revision:** Δw(r) = w(r) − w(r − 6 h).
- **Event:** a run with all of these:
  - |Δw| ≥ 4 mph;
  - max(w(r), w(r − 6 h)) ≥ 12 mph;
  - a(r) between kickoff − 72 h and kickoff − 1 h.

  Every qualifying run of a game is an event.

**Markets.** The research lake. Main lines under the MS-058 rule (`mainline.without_ghosts`, then
`pick_main`), which the earlier lake studies did not use. The sharp-consensus fair probability is the
one in Addendum P: Pinnacle, Circa, Bookmaker.eu and Novig, Shin devig. It uses engine v3's totals
conversion (ADR-066).

**Primary.**

- **Positions:** at each event, at d = a(r) + 10 minutes, take the forecast's side of each book's
  main total. That is the under when Δw > 0, the over when Δw < 0. The books are Pinnacle,
  DraftKings, FanDuel, Caesars and Hard Rock, with prices from −200 to +200.
- **Outcome:** mean value per unit at the sharp-consensus close (kickoff − 1 µs), game bootstrap
  (5,000 draws, seed 2026). Claim if the interval lies above 0.

**Secondary.**

- **Placebo:** the same positions at a(r) − 3 hours, before the run existed. Value there as well
  would mean the drift is not caused by the run becoming available.
- **Reaction:** OLS of Pinnacle's main-total change from a(r) to a(r) + 6 h on Δw, over every run
  with a(r) in the 72 h window (not only events), game bootstrap. A negative slope means the market
  follows the forecast within 6 hours. Also reported: the same change to the close.
- **By book:** the primary split by book, plus Pinnacle against the retail books.

**Exploratory.**

- GFS and HRRR as the event source (HRRR within 48 h);
- precipitation revisions (≥ 0.1 in over the window);
- the time from a(r) to Pinnacle's first total change, against the same measure at random times.

**Power, stated honestly.** About 60% of games are outdoors. An event within 72 h may occur in roughly
10–25% of those, so discovery has perhaps 6–14 games with events, and is very likely inconclusive.
Weeks 7–18 have about 190 games and windier weather: perhaps 25–45 games. Value at the close
varies by about 3% per unit, and positions within a game are correlated. So only a mean of about
2% per unit or more is detectable at confirmation. An inconclusive result is "no claim".

**What this can't see.**

- forecasts the market saw before Open-Meteo's archive did (private or faster sources);
- runs other than 00, 06, 12 and 18 UTC;
- whether a retail price would have been accepted at size;
- stadium-specific wind effects (the forecast is for the location, not inside the bowl).

## Addendum V (2026-10-22): evaluation boundaries, MS-057 baselines and the confirmation family

Written after every discovery run and before any confirmation run (the runbook starts after
2026-12-16). It adds sensitivity analyses and one MS-057 secondary. **No registered primary, sample
or decision rule changes.** Prompted by an external review and our own audit (ADR-067 onward).

**1. Rules frozen after some confirmation decisions.** Confirmation samples are selected by kickoff
(from 2026-10-21). Some decisions come earlier: 6 days before kickoff for MS-057, 48 hours for MS-054
and MS-055b, 72 hours for MS-056. So a few week-7 decisions were made before the rule that scores
them was committed. Part of a label could have been visible too: a line's move up to the freeze.

- **Freeze time** = the commit time on `main` of the addendum that fixed the study's confirmation
  rule. That is conservative, because it is later than the commit's authoring time. In UTC:
  - C and D: 2026-10-20 03:26;
  - G and H: 2026-10-21 02:36;
  - I: 2026-10-21 03:00;
  - J: 2026-10-21 03:09;
  - K and L: 2026-10-21 04:16;
  - O: 2026-10-21 23:47;
  - P, Q, R and S: 2026-10-22 17:07;
  - U: 2026-10-22 19:31.
- **Each confirmation report adds the "frozen-first" subset:** positions, or games for game-level
  regressions, whose decision time is after the freeze. The registered result, on all of the
  sample, still decides. The subset is a sensitivity, labeled as such.
- **Label.** All of these analyses are retrospective reconstructions from provider history. "Frozen
  first" means only that the rule existed before the decision. It does not mean anything was
  observed or acted on in real time.

**2. MS-057: the early line appears on both sides of the regression.** The primary regresses
y = close − L on x = model − L, where L is Pinnacle's line at d. If L contains noise that later
reverses, then y and x share −L. The slope is then positive even for a model with no information:
the market moves toward _any_ reasonable estimate, not specifically toward ours. The discovery slope
(+0.116) therefore cannot by itself show that the ratings add information. On the same frame, the
confirmation report adds:

- **Market baseline B.** Team ratings implied by Pinnacle's closing home spreads of 2026 games that
  were final before d. It is a ridge least-squares fit of home line = −(r_home − r_away + h), with
  the home advantage h estimated, λ = 1 (in units of one game), refitted for each d. Neutral sites
  have h = 0. B is missing when either team has no earlier closing line.
- **Joint regression (new secondary, confirmation decides):** OLS of y on (model − L) and (B − L),
  game bootstrap (5,000, seed 2026).
  - "The ratings add information beyond the market's own earlier closes" is claimed only if the
    model coefficient's interval lies above 0.
  - If the registered primary holds but this does not, the report says: "the market moves toward
    the model, but no more than toward its own earlier lines".
- **Descriptive only:**
  - the slope of y on (B − L) alone;
  - the primary slope with the model line permuted across games within a week (1,000
    permutations, seed 2026; mean and 2.5–97.5% range), which shows the size of the shared-line
    effect.
- **Language.** Predicting where a line moves is not the same as earning at an available price.
  The MS-057 value secondary (Addendum O) is the only price-aware MS-057 test.

**3. Shared weekly shocks.** Every confirmation primary also reports an interval from resampling
weeks (5,000 draws, seed 2026) beside the registered game bootstrap, plus the numbers of unique games
and weeks. This is a sensitivity only; the game bootstrap decides.

**4. The confirmation family.** These are the confirmation primaries. Each keeps its own claim rule.

| Study   | Primary                                                                      | Addendum |
| ------- | ---------------------------------------------------------------------------- | -------- |
| MS-043  | S1 lead share; S2 stale-retail CLV; S3 continuation; S4 and S5 as registered | C        |
| MS-043  | S2b CLV at −110 or better                                                    | D        |
| MS-043  | S2c price-aware value                                                        | H        |
| MS-046  | G1 log-loss difference; G2 value of predicted-positive positions             | G        |
| MS-047  | I1 news priced inside the window; I2 retail lag value                        | I        |
| MS-050  | J1 openers; J2 stale totals                                                  | J        |
| MS-051  | K1 stale exchange prices                                                     | K        |
| MS-051  | K1n Novig                                                                    | L        |
| MS-057  | slope of the move to the close on the disagreement                           | O        |
| MS-054  | A moneyline versus own spread                                                | P (R)    |
| MS-054  | B corroborated, engine and direct                                            | S        |
| MS-055b | alternates, engine and direct                                                | Q (R)    |
| MS-056  | wind-revision positions                                                      | U        |

- **Holm sensitivity.** Across this family, at a family-wise 5%, using two-sided bootstrap
  p-values: p = 2 × min(share of draws ≤ 0, share ≥ 0), or the registered test's p-value where one
  exists. A primary that needs two intervals (B, alternates) uses the larger of its two p-values.
- The summary report states which registered claims survive Holm. Everything not in the table is
  secondary or exploratory, and is labeled that way.

**5. Reporting distinctions** (all confirmation reports and `/research`):

- "No claim" means the interval includes 0. It is not evidence of no effect. Where the interval is
  narrow, the report also states the largest effect it rules out.
- Value is labeled by how it was priced:
  - model-priced (engine at the consensus close);
  - direct (the sharp books' own price at the same line);
  - corroborated (a price our own collector also observed);
  - realized (paper results, hypothetical).
- A quote in a provider's historical feed is not proof that the price was available to us. Price
  ordering in a feed says nothing about who bet.

## Addendum W (2026-10-22): correction to Addendum V's MS-057 criterion, before its first run

Committed before any Addendum V analysis has been run on real data. A planted-data test of the code
showed that Addendum V's joint regression is not enough by itself. When the market baseline B is
noisy, x = model − L still carries the part of the early line's noise that B misses. A model with no
information then gets a small positive coefficient, and its interval can exclude 0. In the test, 400
games gave a coefficient of +0.006 (+0.001 to +0.012) for a model that was pure noise.

- **Corrected rule.** "The ratings add information beyond the market's own earlier closes" is
  claimed only if both of these hold:
  - the joint regression's model coefficient has its interval above 0 (Addendum V);
  - that coefficient exceeds the 97.5th percentile of the same coefficient with model lines
    shuffled across games within each week (1,000 permutations, seed 2026).
- Shuffling keeps each week's spread of model lines and the shared early line, but removes any link
  between the model and the game. So the permutation distribution measures exactly the bias the test
  exposed.
- Everything else in Addendum V is unchanged.

## Addendum X (2026-12-21): MS-068 model edge, line movement and systems, 2016–2026

Committed before any MS-068 code that touches outcomes was written and before any edge, move, cover or
return was computed. Only data coverage was checked: Sportsbook Reviews' archive (open and close, 2016–21)
matches all 1,622 games, and its close is within 0.5 points of nflverse's for 90–96% of games (67% in 2021),
with the same favorite in 99%+. Scoring follows the evaluation protocol fixed earlier the same day
(`apps/football/.../ratings/evaluation_protocol.py`): rolling origin, test seasons 2019–2026, season-block
bootstrap for claims, Holm within each family, 2025 and 2026 labeled and also reported without them.

Known going in:

- the model's P(cover the close) is worse than a coin flip (ADR-038);
- market ML found no exploitable value (MS-046);
- MS-057's slope (the market moving toward the ratings from 6 days out) was +0.116 in discovery and +0.122
  (−0.003 to +0.229) in confirmation, on 2026 only, and taking the model's side early was −1.0% and −0.1%.

Jack's question: when the model disagrees with the line by several points (Lions +4.5, model Lions by
0.7), is that value, and can the size of the disagreement size a bet?

**Lines.**

- **Close:** nflverse's close for every game (as a home margin).
- **Open:** Sportsbook Reviews' "Open" for 2016–21 (local, research only), and for 2026 Pinnacle's line at
  kickoff − 6 days from `line_moves` (MS-057's decision time).
- **2022–25** have no free openers. Open-based tests use 2019–21 and 2026; close-based tests use 2019–26.
- Prices are −110 on both sides when the source has none.

**Model margins** (out of sample: each test season's layer is fitted only on earlier seasons):

- **Open-time margin:** ratings only (unit channels, special teams, home), OLS on 2016…s−1 of the
  walk-forward rating features. No QB or injury input: the week's news isn't known at the opener.
- **Close-time margin:** ratings-v1.2's full layer (QB, inactives, availability, pairing), OLS on 2016…s−1
  of v1.2's recorded features. Its inputs are the final report and the inactive lists, known by kickoff.
- **Edge** = model margin − market home margin. Positive favors the home side. The bet side is the
  edge's sign.

**E1, edge against the close** (2019–26, about 2,200 games; Jack's example at the close):

- **Primary:** logistic slope of "home covers the close" on the close-time edge (pushes excluded). Claim if
  the season-block interval is above 0.
- **Family E1-k:** cover rate and return at −110 betting the edge's side when |edge| ≥ k,
  k ∈ {1, 2, 3, 4, 5}. Claim per k if the season-block interval of the return is above 0, after Holm.

**E2, edge at the opener** (2019–21 and 2026; the realistic form of the Lions example: the number is bet
when it is posted):

- **Primary:** OLS slope of the move (close − open) on the open-time edge, MS-057's test on four seasons.
  Claim if the season-block interval is above 0.
- **Family E2-k,** k ∈ {1, 2, 3, 4, 5}, betting the edge's side at the opener:
  - mean CLV in points (close − open in the bet's favor);
  - cover rate and return at −110 at the opening number.

  Claim per k on the return (season-block, Holm). CLV is reported, but CLV is not profit.

**E3, sizing** (descriptive; no claim):

- **Calibration:** P(cover at the opener | edge) by logistic regression, rolling origin.
- **Stakes compared:** flat 1 unit; proportional to |edge| (1 unit per 3 points, capped at 2); quarter-Kelly
  from the calibrated probability at −110, capped at 2% of the bankroll, never negative.
- **Reported per rule:** return, maximum drawdown and log growth.
- Edge is called a confidence score only if E2's slope, or the calibration slope on the same seasons,
  excludes 0.

**D3, line-movement model** (2019–21 and 2026):

- **Target:** the move, close − open (home margin points).
- **Features known at the opener:**
  - open-time edge, open spread and open total;
  - distance to 3 and 7;
  - home favorite, division game, rest difference, primetime, week;
  - each team's last result against the close (margin − closing margin of its previous game).
- **Models:** ridge regression and gradient boosting (scikit-learn, fixed hyperparameters: ridge α = 10;
  HistGradientBoosting with depth 3, 200 iterations, learning rate 0.05), rolling origin.
- **Baselines:** no move; the same models without the model-edge feature.
- **Primary:** mean CLV of betting the predicted move's side at the opener when |predicted move| ≥ m,
  m ∈ {0.5, 1, 1.5}, boosting model. Claim if the season-block interval is above 0, after Holm over m.
- **Secondary (reported):** move MAE against both baselines, directional accuracy on |move| ≥ 0.5, cover rate
  and return at the opener.

**D4, systems catalog** (each a fixed rule; return at −110 and CLV; Holm across the eight; season-block
intervals; seasons as stated):

1. Open-time edge ≥ 3 whose side crosses 3 or 7 between the opener and the model margin (2019–21, 2026).
2. Home underdog at the close with close-time edge ≥ 3 for it (2019–26).
3. Divisional underdog with close-time edge ≥ 3 (2019–26).
4. The line moved ≥ 1 point against the model from open to close, and the close-time edge is still ≥ 3:
   bet at the close (2019–21, 2026).
5. Total: v1.2's expected total − the opening total ≥ 3, side over or under (2019–21, 2026; Sportsbook
   Reviews' total open).
6. Primetime underdog with close-time edge ≥ 2 (2019–26).
7. A favorite of 7+ at the close with close-time edge ≥ 3 against it (2019–26).
8. Open-time edge ≥ 3 for the side the line then moved toward by ≥ 1 point, bet at the opener
   (2019–21, 2026). This is a hindsight upper bound, labeled as such and never a system.

**Forward (D5, after the report).** Every rule with a claim, and E2-3 regardless, is added to the paper
portfolio as a hypothetical strategy with price-aware CLV. Nothing here is advice. Positive discovery that
is underpowered on 2022–25 is the case for buying The Odds API's 2020–25 history (Jack's gate).

## Addendum Y (2026-12-21): MS-073 favorite–longshot bias at the NFL close, 2016–2026

Committed before any MS-073 code was written and before any price was joined to a result. Only prices were
read:

- **Coverage:** nflverse closing moneylines exist for every final game 2016–2026 except one 2017 game and
  the 2026 games not yet final.
- **Margin:** the two prices add to 102.3–104.7% for 98% of games (median 102.9%). One 2020 close adds to
  less than 100%: it has no margin to remove and is excluded.
- **Spread of devigged probabilities:** the logit of the home side's Shin probability has an SD of 0.87.
- **Lake:** ten venues have moneylines for 209 games of 2026.
- **Power:** the figures below were computed from those prices alone, with results simulated from the
  prices themselves.

Known going in:

- the fair-value engine chose Shin over multiplicative and power devig on 2026 sharp prices (MS-053);
- by construction, Shin and power move margin off the favorite and onto the longshot (`test_fair_value`).

Nothing here has looked at whether favorites actually win more often than their prices say.

The question, from the two quant notes behind Phase 17 (ADR-090): do NFL closing moneylines overprice
longshots and underprice favorites? If so, where does the margin sit, and is the bias large enough to
survive the price?

**Data.**

- **Games:** every final NFL game (regular season and playoffs) with both nflverse closing moneylines and a
  margin (implied probabilities adding to more than 1). Ties are excluded.
- **Fair probability:** p, the home side's Shin probability from the two closing prices (`quant.devig`,
  the engine's method). The outcome is the home team winning.
- **Discovery: 2016–22** (1,904 games).
- **Confirmation: 2023–26** (1,078 games final today; at confirmation, every game final before that run).
- **Order of runs:**
  - Discovery runs first and its report is committed.
  - Confirmation then runs the same code, unchanged.
  - The runner refuses results from 2023 on in the discovery phase.

**Intervals.**

- **Seven or more seasons:** a season-block bootstrap (the evaluation protocol; 2,000 resamples, seed 2026).
- **Fewer than seven seasons:** a bootstrap of whole season-weeks.

  With four seasons, a season-block bootstrap has only 35 distinct resamples, and its percentile interval
  stops being a 95% interval. Games in one week share weather, news and market conditions, so the week is
  the cluster.

- **Labels:** 2025 and 2026 are labeled, and confirmation is also reported without 2026, which is
  incomplete.

**Y1, calibration slope (primary).**

- **Model:** a logistic regression of home win on logit(p), with an intercept.
- **Reading the slope b:**
  - b > 1 is the favorite–longshot bias: favorites win more often than their price says, longshots less.
  - b < 1 is the reverse.
  - The intercept measures any home bias left after devig.
- **Discovery:** claim if the season-block 95% interval of b excludes 1. The direction is reported.
- **Confirmation:** met if the week-block 95% interval of b on 2023–26 excludes 1 in the discovered
  direction. It is a family of one, so Holm leaves it unchanged.

**Y2, where the margin sits** (descriptive, no claim):

- mean log loss and Brier score of the multiplicative, power and Shin probabilities, with intervals for
  the differences;
- the calibration slope of each method.

**Y3, calibration by price** (descriptive): the favorite's win rate minus its Shin probability, with
intervals, in favorite-probability bands 50–60%, 60–70%, 70–80% and 80%+.

**Y4, is the bias a strategy?** (descriptive, at the nflverse closing price; a close is not a price
anyone could be sure to take):

- return per unit backing every side with Shin p ≥ 0.70;
- return per unit backing every side with Shin p ≤ 0.30;
- each beside the return a fair price would give (−1.8% and −6.6% in discovery: Shin's margin split).

**Y5, venues in 2026** (descriptive):

- **Price used:** each lake venue's last active moneyline before kickoff, on the games every venue priced:
  Pinnacle, Circa, Caesars, DraftKings, FanDuel, Hard Rock, Bookmaker, Kalshi, Novig and ProphetX.
- **Devig:** Shin where the two prices carry a margin; otherwise multiplicative normalization (exchange
  prices can add to 100% or less).
- **Measures:** Y1's slope and Y3's bands per venue, with week-block intervals.
- **Home and away:** taken from the lake's existing mapping (MS-054's), checked against the nflverse close.
- **Polymarket** joins after MS-075 if Jack approves its terms.

**Power.**

- **Y1:**
  - **Discovery:** the slope's standard error from the prices is about 0.065, so the minimum effect
    detectable at 80% power is about 0.18. That is a slope of 1.18 (favorites priced at 70% winning about
    73%) or 0.82. The season-block interval is wider than this.
  - **Confirmation:** SE 0.086, minimum detectable effect about 0.24.
  - **What this means:** a real but smaller bias will probably be missed, so a result without a claim will
    be reported as "not detected at this power", not as "no bias".
- **Y2:** if Shin's probabilities were exactly right, its log loss would beat multiplicative's by about
  0.0001 per game in discovery, against a standard error of 0.0003. That is why Y2 makes no claim.
- **Y4:** detectable returns are about 5.5 points (favorites) and 19 points (longshots) in discovery. A
  plausible bias cannot clear the margin by that much at this sample size, so Y4 is descriptive.
- **Y5:** about 200 games per venue gives a slope SE near 0.17. It is descriptive only.

**Registry.** Y1 is the only claim rule (`trials_registry.json`, ADR-094). Y2–Y5 are reported with
intervals and make no claim. Nothing here is advice or a strategy. A confirmed Y1 is a statement about how
closing prices are calibrated, and the fair-value engine's Shin choice would be re-checked against it.

## Addendum Z (2026-12-21): MS-074 locks, middles and best-price hold, 2026 (descriptive)

Committed before any MS-074 code was written. No candidate has been joined to a result or to a closing
price. Only prices at decision times were read:

- **Middle candidates:** 3,677 pair-horizons across 205 games. 2,636 are 0.5-point gaps and 855 are
  1-point gaps. Their break-even landing rate has a median of 6.9%.
- **Locks:** 18, all moneylines.
- **Median best-price hold:** 1.9% on moneylines, 2.9% on spreads, 3.4% on totals.
- **Engine-selected middles:** the frozen engine (v3) selects 11 middle pairs in 5 games. Only 1 has both
  legs at books our collector also records.

Known going in:

- **Retail prices against the sharp books:** MS-054 found retail prices above the sharp consensus at +2.2%
  in discovery, but the result did not hold on prices our collector also saw (Addendum S). Dead markets
  listed as live manufacture apparent value (MS-058).
- **Value of a middle:** a middle is worth exactly the sum of its two positions. It changes the variance,
  not the cost.

The question, from the two quant notes behind Phase 17 (ADR-090): how often do NFL books leave
cross-book locks and middles open, how large and how lasting are they, and how much margin is left once
the best price is taken on each side?

**Data.**

- **Source:** the research lake, 2026 regular-season games final at the run.
- **Decision times:** d = kickoff − h for h ∈ {48, 24, 6, 1}.
- **Line at d:** each book's main line under the dead-market rules (`mainline.pick_main`, coherent).
- **Books:**
  - hold and locks: the retail books (DraftKings, FanDuel, Caesars, Hard Rock) plus Pinnacle, Circa and
    Bookmaker;
  - middle legs: the retail books only, as in MS-054.
  - Exchanges are left out: their fees and matching make "price" a different thing (MS-051).

**Z1, best-price hold.**

- For each game, market, d and exact line quoted by at least two books: the sum of 1/best decimal price
  on each side, minus 1. That is the margin left after taking the best price on each side
  (`compareIdenticalMarketPrices`' rule: same event, market, selection and point).
- Reported against each book's own median margin, by market, horizon and number of books.

**Z2, locks** (best-price hold below 0):

- **Count and size:** the return locked, 1/sum − 1.
- **Which books.**
- **How long both prices stood together:** from the later of the two prices' change times until either
  changed, or kickoff.
- **Corroboration:** whether our collector's snapshots show both prices within that span (Addendum S's
  test, for DraftKings, FanDuel and Hard Rock).
- A lock is not called an arbitrage. Limits, fills and delays decide whether it could be taken.

**Z3, middles.**

- **Candidate:** two retail books at the same d, side 1 at book A and side 2 at book B, such that both can
  win. Totals: over a at A, under b at B, with b > a. Spreads: home +x at A, away −y at B, with x > y.
- **Filters:**
  - both lines within 3 points of Pinnacle's main line at d (larger gaps are dead markets that survived the
    rules);
  - both prices from −200 to +200;
  - each pair counted once, at its earliest d.
- **Described:**
  - counts, gaps, and whether the gap spans 3, 7 (spreads) or 41–47 (totals);
  - the pair's break-even landing rate (`quant.middle_break_even`);
  - how long the pair stood.
- **After the descriptive tables, scored once:**
  - the realized landing rate and return per pair against the mean break-even, by gap and key number;
  - the value per pair against the sharp books' own prices at both exact lines at the close (both legs on
    half-point lines; Addendum R's direct scoring);
  - the engine-selected pairs, listed one by one.

**Why there is no claim rule.** The registered selection (the engine's value of the pair above 0 at d)
finds 11 pairs in 5 games across 14 weeks, and 1 with both legs corroborable. No test on that sample could
detect an effect of plausible size: a pair's value spreads 3–5% per unit, and five games are five
clusters. Counting every candidate instead would test the margin itself, whose sign is known.
Addendum Z therefore registers no claim. The trials ledger lists it as not a test, with this reason.
Every number is reported with a game-clustered 95% interval (2,000 resamples, seed 2026) and labeled
descriptive.

**Weeks.** The first run covers games final in the lake at that time. A second run after week 18 updates
the tables. Neither run can turn into a claim.

**Product.** If the hold figures are stable across the two runs, game pages may show "best-price hold" as
a descriptive number next to the existing books. It is never labeled arbitrage and never called a
recommendation.

## Standing rule (2026-12-21): a power statement in every new addendum (MS-070, ADR-092)

From now on every addendum states, before any data is touched:

- **the effect worth finding** for each primary, in its own units, with a one-line reason (a price's
  margin, a published estimate, or the smallest effect that would change a decision);
- **its noise:** the standard deviation per position or per game, from a prior study or a stated
  assumption;
- **the sample it needs:** `quant.trades_needed(effect, sd)` for a one-sided 1% test, or the
  equivalent for a slope; with clustered data, in clusters;
- **whether the planned window can reach it.** If it cannot, the addendum says so and the primary is
  registered as descriptive (no claim possible), or the window is extended before any data is seen.

The `/research` cards show every primary's minimum detectable effect, read from its interval, so a
result that could never have been detected is visible as such. Addenda A–X predate this rule and are
not amended.

Every new addendum also adds its claim rules to `research/trials_registry.json` in the same commit,
before any data is touched (MS-071, ADR-094). The ledger on `/research` counts them.

## Addendum AA (2026-12-21): MS-068 confirmation on 2022–25 openers from free sources

Committed before any 2022–25 edge, move, cover, return or CLV was computed, and before any opener from the new
sources was compared with a model margin or an outcome. Jack chose free sources first over The Odds API (about $59).

What was checked, lines and coverage only (aggregates; raw data local and never committed):

- **AusSportsBetting `nfl.xlsx`** (downloaded by Jack, research only). Open, min, max and close for every game since 2012. Sources per its notes: Pinnacle 2014 to February 2018, bet365 September 2018 to February 2025, betr from
  September 2025. All 2,970 games 2016–26 match nflverse.
  - Its close agrees with nflverse's within 0.5 points for 85–98% of games in 2016–24, but only 57% in 2025 and
    55% in 2026 (betr).
  - Its 2026 opener sits about 2 points from Pinnacle's line at every lead time from 1 to 8 days.
  - Against Sportsbook Reviews' opener (2016–21): within 0.5 points for 46–75% of games. Open-to-close distance
    1.1–1.4 points against Sportsbook Reviews' 1.3–2.2, so the two "opens" are taken at different times.
- **ESPN's per-game odds** (one throttled pull approved by Jack): each book's open and close from November 2023
  (ESPN BET through 2025, DraftKings in 2026, several books in late 2023), none before.
- **Pinnacle at kickoff − 6 days** (MS-068's 2026 opener): 0.78 points from the close on average.
- **Model margins** (MS-068's export, unchanged): open-time and close-time margins exist for every 2022–25 game.

**Openers for 2022–25.**

- **A source-season is eligible** if its close agrees with nflverse's within 0.5 points for at least 85% of games
  and it has an opener for at least 90% of games. This is decided on lines only, before any analysis.
- **Primary:** AusSportsBetting for 2022, 2023 and 2024 (bet365). For 2025, ESPN BET's open if eligible, else 2025
  is left out.
- **Sensitivity (reported):** ESPN BET's open in place of AusSportsBetting wherever both exist (November 2023 on),
  and AusSportsBetting's 2025 (betr) whether eligible or not.
- **Prices:** −110 on both sides, as Addendum X. AusSportsBetting's own opening prices are reported as a sensitivity.

**Bridge (reported, not a test).** E2, E2-5 and D3 re-estimated on 2019–21 with AusSportsBetting's opener in place of
Sportsbook Reviews'. It shows how much the result depends on which "open" is used, since the confirmation's openers
come from a different source than the discovery's.

**The confirmation family** (pooled 2022–25 under the primary openers; the code and parameters of Addendum X,
unchanged):

- **AA-E2:** OLS slope of the move (nflverse close − open) on the open-time edge. Confirmed if the 95% interval is
  above 0.
- **AA-E2-5:** return at −110 betting the open-time edge's side at the opener when |edge| ≥ 5. Confirmed if the
  interval is above 0.
- **AA-D3-m,** m ∈ {0.5, 1.0, 1.5}: mean CLV (points) of betting the boosting model's predicted move side at the
  opener when |predicted move| ≥ m. Confirmed if the interval is above 0.
  - Each test season s is fitted on every earlier season with an eligible opener: Sportsbook Reviews 2016–21, then
    the primary sources.
  - Features and fixed hyperparameters as Addendum X.

**Intervals and multiplicity.**

- **Bootstrap:** clustered by season-week, 2,000 resamples, seed 2026. Four seasons are too few clusters for a
  season-block interval to carry a claim (ADR-089), so the season-block interval is reported beside it.
- **Holm** across the five at α = 0.05. A Holm-surviving interval in the registered direction is "met". Anything
  else is "not met"; a null is underpowered, not a refutation.
- **Power, stated in advance:** E2-5 expects about 60 bets (about 15 a season). The smallest return it can confirm
  is about +25%.

**Reported (no claim):**

- each season separately;
- all opener seasons pooled (2019–25 and 2026);
- the sensitivity sources;
- E1 at the close for 2022–25, as in Addendum X.

**After the run:**

- The trials registry's `confirmation` field for E2, E2-5 and D3-* is set from this addendum.
- The forward paper test continues either way.
- If the result is unclear or the sources disagree, The Odds API's Pinnacle openers are the next step (Jack's gate).

## Addendum AB (2026-12-21): MS-077 do the ratings find the champion? 2003–2025 (descriptive)

Jack's request (2026-12-21): on KenPom's archive the champion is highlighted, and the final #1 is almost always the
champion. Test thoroughly how well MarketScope Ratings identify the Super Bowl winner. Jack's decision: the champion
is an **evaluation lens only**. Nothing here changes a rating. A pattern found here can become a candidate factor
only through its own pre-registration and the factor rule on all games (rule 8).

**Committed before** any champion rank, playoff-game prediction or bracket probability was computed for 2003–15.
The 2003–15 archive exists (ADR-097 amendment; seam and completeness checked, nothing else looked at).

**Already known before this addendum** (seen while planning, ratings-v1, local data):

- The 2016–25 champions' AdjEM ranks: #1 after the Super Bowl in 4 of 10 seasons, top 5 in 9 of 10. At the end of
  the regular season: top 6 in 10 of 10, #1 once.
- MS-034: Super Bowl odds are indistinguishable from home-field coin flips over 2016–24 weeks 1+.

**Data.**

- ratings-v1.1 (the displayed version): the 2003–15 archive and the stored 2016–25 snapshots. ratings-v1 is
  reported as a sensitivity.
- Champions and playoff games come from `nfl_games` (nflverse).
- 2026 is appended when its Super Bowl is final, with this addendum's code unchanged.
- **Eras, always reported separately:**
  - A, 2003–15: outside the parameters' 2016–22 fit window;
  - B, 2016–22: the fit window, labeled in-sample for parameters;
  - C, 2023–25: validation and test. 2025 is labeled, and every pooled result is also given without it, as the
    evaluation protocol (a9d5b45) requires.

**D1, the champion's rank by checkpoint.** Checkpoints are the snapshot after:

- week 0 (preseason);
- week 9;
- the last regular-season week;
- the conference round (before the Super Bowl);
- the Super Bowl (final).

The final checkpoint includes the playoff games, so it is labeled hindsight. The end of the regular season is the
honest predictive checkpoint. Reported per season and summarized as share at #1, share in the top 3 and top 5
(Wilson intervals) and median rank, plus the runner-up's rank.

**D2, the same lens on benchmarks**, at the end of the regular season and after the Super Bowl:

- win percentage (ties broken by point differential);
- point differential per game;
- SRS (ridge) and Elo (538-style), point-in-time as in the evaluation harness;
- classic KenPom (`kenpom_classic.py`);
- market-implied ratings from past closing spreads (a benchmark only, rule 7).

Smoothed (hindsight) ratings were planned but are not implemented, so they are left out rather than built for this
study.

**D3, every playoff game, 2003–25** (Wild Card through Super Bowl, about 265 games). Each model predicts every game
from its last state before the game:

- **ratings:** AdjEM home minus AdjEM away from the snapshot after the previous week, plus ratings-v1.1's home
  advantage (none at a neutral site). Win probability comes from the frozen key-number margin distribution, which
  was fit on 1999–2015 and overlaps era A (a caveat).
- **benchmarks:** Elo, SRS, market-implied ratings and the nflverse close (`NflverseClose`), from the harness
  unchanged.

Metrics:

- winner picked, margin MAE, log loss and Brier;
- differences paired against the ratings, with a season-block bootstrap (seasons resampled, 2,000, seed 2026) and
  the game bootstrap beside it;
- the same metrics on the same seasons' regular-season games, to show whether playoff games differ.

**D4, the champion's probability before the playoffs.**

- The MS-034 season simulation (ratings-v1.1 simulation parameters, 10,000 seasons, seed 2026), run from the
  snapshot after the last regular-season week, gives each team's probability of winning the Super Bowl.
- **Check:** the simulated playoff field equals the real one. Seasons where it doesn't are reported and left out of
  D4.
- **Reported:**
  - log loss of the champion's probability against a uniform pick among the playoff field (1/12 to 2019, 1/14
    from 2020);
  - the champion's rank by probability;
  - the probability of reaching the Super Bowl, scored the same way;
  - calibration in bins of P(champion).

**D5, diagnostics (exploratory, labeled).** For each champion outside the top 3 at the end of the regular season:

- a starting-QB change during the season (play-by-play starters);
- AdjEM change over the last six regular-season weeks;
- special teams' share of AdjEM;
- weeks 17/18 with rested starters, where snaps exist (2012+).

These are a list, not tests.

**Power** (standing rule).

- **Effect worth finding:** the ratings' all-games edge over Elo, −0.13 margin MAE in the 2025 test and −0.08 on
  2023–24. A smaller playoff edge would change nothing.
- **Noise:** the paired absolute-error difference has a per-game SD of about 2.5 points. This comes from the 2025
  interval (−0.42 to +0.17 over 285 games).
- **Sample needed:** `quant.trades_needed(0.13, 2.5)` ≈ 2,000 games (≈ 5,300 at 0.08). The window has about 265
  playoff games, so the minimum detectable difference is about 0.43 points.
- **Champions:** with 23, a difference between two models' share at #1 would need to be about 40 points to show.
- **So MS-077 is registered as descriptive: no claim is possible.** Every number is reported with its interval, and
  a null is underpowered, not a refutation.

**Interpretation, fixed in advance.**

- KenPom's record is quoted for context only. A 68-team single-elimination tournament with six wins counted in the
  final table is not an NFL bracket of 12–14.
- "#1 after the Super Bowl" is described, never scored as skill.
- No rating, weight or parameter changes as a result of this study.

**Outputs.**

- `apps/football/reports/champion-lens.md` and a `/research` card (evidence level: descriptive).
- The runner is read-only: `marketscope_football.ratings.champion_study`.

## Addendum AC (2026-12-21): MS-094 crossed prices and Pinnacle leans at every Arizona book, 2026

Committed before any MS-094 code was written. **The added books' prices are unread**: only row and game
counts have been looked at (209 games; Desert Diamond missing from 63, BetMGM from 2). Known going in:

- **MS-054 B** (four retail books): prices above the sharp consensus scored +3.8% with the engine but −2.4%
  (−6.3% to +4.1%) against the sharp books' own prices. Dead markets listed as live made much of the
  apparent value (MS-058). Its confirmation used weeks 7–14 of the same four books.
- **S2 and S3** (MS-043): retail books lag Pinnacle's moves, and Pinnacle keeps moving the same way. Taking
  the old number was still worth about −2% after the price (MS-046).
- **MS-074:** the best price on each side still leaves a margin of 1.9% to 3.4%.
- Pinnacle, Circa and Bookmaker prices for weeks 1–14 have been read by earlier studies. This is not a fresh
  look at them; the added books and the later weeks are what is new.

The questions come from OddsJam's "crossed +EV" method and from a tip account that sells "Pinnacle leans"
(both described in the Phase 19 plan).

**Data.** The research lake, core and `arizona` add-on, 2026. Discovery: weeks 1–9. Confirmation: week 10
through the playoffs, run once after the last game. Our own collector's snapshots corroborate.

**Books a bettor could use.** DraftKings, FanDuel, BetMGM, Caesars, Hard Rock, bet365, Fanatics, theScore,
BetRivers, Bally Bet, Desert Diamond, Betfred. BetRivers, Bally Bet and Desert Diamond appear to share a
supplier and count as one opinion. Kalshi and ProphetX are reported beside the primaries, after fees
(Addendum K), and are not part of them: the lake keeps no order size for exchanges, so a good price there
could be for a few dollars. Novig (blocked in Arizona) and Polymarket (ADR-102) are left out.

**Fair price.** At a time t and an exact line: the mean Shin no-vig probability of Pinnacle, Circa and
Bookmaker over those quoting both sides of that exact line at t. No engine conversion anywhere. On whole
numbers the probability is of winning given no push, so every value is per unit decided:
value = p × decimal odds − 1.

**When a price counts.** All of these, at every book:

1. It is the book's main line after the dead-market rule (`mainline.without_ghosts`; moneylines have one
   market), and spreads and totals are within 3 points of Pinnacle's main line.
2. The market has changed within 24 hours of the book's latest change in any main market of that game.
3. American odds from −200 to +200.
4. Its value at the decision time is at most 10%. Anything larger is treated as an error, counted, and left
   out: books void obvious mistakes.
5. The same line and price still stand 5 minutes later. That is the time given to place the bet.

**AC-1 (primary): crossed prices.** At d = kickoff − 48, 24, 6 and 1 hours, for each game, market and side,
take the price with the highest value among the books above. It is a position if that value is at least 1%.
Each game, market and side counts once, at its earliest d. Outcome: value at the close, using the fair price
at the same exact line just before kickoff. A position whose line no sharp book quotes at the close is
counted and left out.

**AC-2 (primary): Pinnacle lean.** A lean is a rise of at least 1.5 percentage points within 60 minutes in
Pinnacle's no-vig probability of one side at one exact line (the main line when it ends), with a stake limit
no lower than an hour before, from 48 hours to 10 minutes before kickoff. The first lean per game and market
counts. Position: the best-valued price on that side, at any counted line, 5 minutes after the lean. No minimum
value is required, because the claim is about following the lean. Rule 5 then allows a further 5 minutes.
Outcome as in AC-1.

**Claims.**

- **Discovery** passes if the mean value's 95% interval lies above 0 (game bootstrap, 5,000 draws, seed 2026).
  A discovery pass is not a claim that the rule works. It earns a live paper strategy at evidence level 2.
- **Confirmation** is scored for both rules whatever discovery shows. A claim needs both the interval above 0
  over all confirmation games and a positive mean over the games that kicked off after this addendum was
  merged.
- Both rules join the confirmation family (Holm).

**Reported beside them, never claimed:** thresholds of 0%, 2% and 3%; by market, horizon and book; the
added books alone; Kalshi and ProphetX included; positions our collector also saw; actual results; how long each price stood.

**Power (standing rule).**

- **Effect worth finding:** 1% per unit. Below that, limits and missed prices would eat it.
- **Noise:** measured on the four already-studied books in 45 of the 135 games of weeks 1–9, printing spreads
  and counts only. The change in value from decision to close has a standard deviation of 2.3% per position at
  the 1% threshold and 3.1% to 3.9% over all prices.
- **Needed:** `trades_needed(0.01, 0.023)` = 29 independent positions for AC-1, and `trades_needed(0.01, 0.04)`
  = 87 for AC-2.
- **Expected:** those four books alone gave 22 AC-1 positions in 15 of the 45 games, so about 65 in weeks 1–9
  and more with twelve books. S3 found several Pinnacle moves per game, so AC-2 should pass 87. Both can
  reach a claim. If either has fewer positions than it needs, it is reported as inconclusive.

**Descriptive only, no claim possible:**

- **AC-D1, the published soccer rule** (Kaunitz et al., 2017), unchanged: at 6 and 1 hours, bet the best
  moneyline when its decimal odds exceed 1 / (1 / mean odds − 0.05), with at least four independent books.
  Rule 4
  doesn't apply to it, because it looks for exactly such outliers. In an even NFL game that needs a price about
  10% above the average, so few or none are expected.
- **AC-D2, Wong teasers by price.** No feed carries teaser prices. The leg win rate and its interval are
  compared with the break-even at −110, −120, −125, −130 and −135.
- **AC-D3, best-price hold and middles** with the added books: Addendum Z's tables again.

**What this can't see.** Stake limits, refused bets and accounts being limited. Whether a book's own feed was
slower than its app.

## Addendum AD (2026-12-21): MS-094 crossed prices on our own snapshots, forward only

Committed before any live Pinnacle quote was stored: this addendum merges together with the change that starts
collecting them (ADR-120). AC-1 met its rule on the history feed at +3.28% (+2.39% to +4.22%), but only 1 of 6
checkable prices also appears in our own snapshots. If the rest are feed errors, the value isn't real. This test
uses prices we collected ourselves at the decision, for both the book and the fair price.

**Data.** Our collector's snapshots from the first one that includes Pinnacle, about four a day. The close comes
from the research lake, as in Addendum AC.

**Books.** DraftKings, FanDuel, BetMGM, Hard Rock, theScore, BetRivers, Bally Bet: every sportsbook in our live
feed. Kalshi and ProphetX are reported beside them, after fees.

**AD-1 (primary).** At each snapshot from 7 days to 10 minutes before kickoff, for each game, market and side,
take the price with the highest value against Pinnacle's Shin no-vig probability **at the same exact line in the
same snapshot**. It is a position if all of these hold:

1. The value is at least 1% and at most 10%. Larger ones are counted as errors and left out.
2. American odds are from −200 to +200.
3. The book's quote was updated within 24 hours of the snapshot, and Pinnacle's within 60 minutes.

Each game, market and side counts once, at its first qualifying snapshot. Whole-number lines are valued per unit
decided. No engine conversion.

**Outcome.** Value at the close: the mean Shin no-vig probability of Pinnacle, Circa and Bookmaker at the same
exact line just before kickoff. A line none of them quotes at the close is counted and left out.

**Claim.** The mean value's 95% interval lies above 0 (game bootstrap, 5,000 draws, seed 2026) with at least 29
positions. It is scored once, after the last game of the 2026 season. AC-1's confirmation stays as registered.
Both join the confirmation family (Holm).

**Power (standing rule).** The effect worth finding is 1% per unit. AC-1's positions moved by 3.9% per position
from decision to close, more than the 2.3% assumed there. At 3.9%, a 1% effect needs about 120 positions, and the
29 above can detect about 2%. AC-1 found 48 positions at these seven books in 136 games, some of them likely
errors. About 61 games remain, so expect roughly 20, or more because there are more snapshots than AC-1's four
times. **This season alone will probably be too short.** If it has fewer than 29 positions, it is reported as
inconclusive and the same rule continues through the 2027 season, scored once more at its end.

**Reported beside it, never claimed:** thresholds of 0%, 2% and 3%; by book, market and days to kickoff; the
exchanges; whether the price still stood in the next snapshot; actual results; the same positions looked up in
the history feed, which measures how often that feed is wrong.

**What this can't see.** Prices between snapshots, stake limits, refused bets, and whether the price in the app
matched the feed.

## Addendum AE (2026-12-21): MS-096 player props on free history, 2026

Committed before any MS-096 code was written. OddsPapi's free history turns out to hold player props for
finished games, so props can be tested before paying for a feed. **What has been seen:** two week-7 games'
responses, cached since October, were used to count markets, player IDs and entries per book. One touchdown
price and no yardage or reception price was printed. No result has been compared with any price. The other
games' prop prices have not been downloaded.

**Data.** Full price histories for 2026 finished games: Pinnacle, Circa and Bookmaker (sharp); DraftKings,
FanDuel, BetMGM, Caesars, Hard Rock, bet365, Fanatics, theScore and BetRivers (retail). Bally Bet and Desert
Diamond share BetRivers' supplier, and sources disagree on whether Betfred still operates in Arizona, so all
three are left out. Exchanges are left out: the history has no order sizes.
Discovery: weeks 1–9 (135 games). Confirmation: week 10 through the playoffs, downloaded and run once after
the last game.

**Markets.** Over/under on receptions, receiving yards, rushing yards and passing yards, overtime included.
Touchdown scorer markets are left out: most books post only the "yes" side, so there is no no-vig price.

**Fair price.** At time t, for a player, stat and exact line: the mean Shin no-vig probability over the sharp
books quoting both sides, both active. No conversion between lines. All lines end in .5, so nothing pushes.

**When a retail price counts.** All of these:

1. The book quotes both sides of that exact line, both active, and its own margin there is 0% to 15%. A market
   left up by mistake usually breaks this.
2. American odds from −200 to +200.
3. Its value (p × decimal odds − 1) is at most 10%. Larger ones are treated as errors, counted and left out.
4. The same price still stands 5 minutes later.

**AE-1 (primary): crossed prop prices.** At kickoff − 24, 6 and 1 hours, for each game, player, stat and
side, take the counted retail price with the highest value. It is a position if that value is at least 2%
(props carry a wider margin than main lines, so the fair price is less certain). Each counts once, at its
earliest time. Outcome: value at the close, using the fair price at the same line just before kickoff.
Positions whose line no sharp book quotes at the close are counted and left out. Because prop lines move
often, that share may be large: if it exceeds 40%, the result is reported as inconclusive whatever its value.

**AE-2 (primary): unders at the best price.** One hour before kickoff, for each game, player and stat: a
book's main line is the counted line whose two prices are closest to each other, and the test line is the main
line most retail books share (ties: the one with the smaller price gap). Bet one unit on the under at the best
counted price at that line, with at least three retail books there. Main lines are chosen by rule 1 alone;
the price bet must also pass rules 2 and 4, and rule 3 where a sharp book quotes the line. Outcome: profit per unit from the real
result. The over at the same line is reported beside it.

**Grading.** nflverse weekly player stats, matched on team and normalized name. A player with snaps but no
stat line has zero. A player with no snaps is void, as books void him. Unmatched players are counted and left
out; AE-1 doesn't need names.

**Claims.** Discovery passes if the mean's 95% interval lies above 0 (game bootstrap, 5,000 draws, seed 2026).
A pass is not a claim that the rule works, and it earns no stake. **MS-094 found that most crossed main-line
prices in this feed could not be confirmed in our own snapshots, and we have no prop snapshots of our own to
check against.** An AE-1 pass therefore means "worth paying for a live feed to check", nothing more.
Confirmation needs the interval above 0 and joins the confirmation family (Holm).

**Reported beside them, never claimed:** thresholds of 1%, 3% and 5%; by stat, book, side and time; AE-1's
real results; how long each price had stood and went on standing; the best-price margin; coverage by book.

**Power (standing rule).**

- **AE-1.** Effect worth finding: 2% per unit. The spread of the change in value isn't known for props. At 5%,
  twice the main-line figure, `trades_needed(0.02, 0.05)` = 34 positions. Fewer than that is inconclusive.
- **AE-2.** One bet's profit has a standard deviation near 0.95. Around 3,000 bets are expected (about 25 per
  game), and `trades_needed(0.04, 0.95)` = 3,062, so it can only find an edge of about 4% or more. A smaller
  one would look like nothing. Bets on one game move together, which the game bootstrap allows for.

**Not registered here:** overs on receivers after a teammate is ruled out. It needs the time each absence
became known, and our injury reports carry that only from week 6.

**What this can't see.** Prop limits are low and winning prop bettors are limited quickly. Both make any
measured edge smaller in practice.

## Addendum AF (2026-12-21): MS-096 are the prop prices in the history feed real?

Committed before any prop snapshot of ours was stored. AE-1 met its rule on OddsPapi's history alone, and we
had nothing of our own to check that history against. This is a check of the data, not a test of a strategy.

**Snapshots.** From now on the collector stores one response per game with receptions props, from the live
feed (The Odds API), within 9 hours of kickoff: DraftKings, FanDuel, BetMGM, theScore, BetRivers, Bally Bet and
Hard Rock, with Pinnacle, Kalshi and ProphetX where they quote. Nothing is stored as an odds observation.

**Exception to Addendum AE.** AE says the confirmation weeks are downloaded once, after the last game. The games
with a snapshot may be downloaded earlier, for this check only. It prints match rates and counts. It computes no
value at the close, profit or player result, so the confirmation stays unread.

**The comparison,** run once at least 30 games have a snapshot and are final. For each book in both feeds,
player, exact line and side in a snapshot: does the history show that price as active at any time within 5 minutes
of our response? Reported by book, for two sets:

1. **Every price** in our snapshots at a line the history also has.
2. **Crossed prices:** those the history shows as AE-1 positions at our response time (at least 2% value).
   For these the question is reversed: does our snapshot show the history's price?

**How it will be read.** AE-1 is treated as unusable if fewer than 80% of set 2 match, whatever its value, and as
undecided with fewer than 30 prices in set 2.

## Addendum AG (2026-12-22): MS-105 a player-projection model against prop prices, 2026

Committed before any MS-105 code was written. The question: does a machine-learning projection built only from
football data know something the prop market doesn't?

**What has been seen.** Addendum AE's report on weeks 1–9: crossed prices, unders and their results, all in
aggregate. The best price on each side still leaves a 5% margin there, and overs lost more than unders. No
projection has been compared with any price or with any 2026 prop. Weeks 10 onward have not been downloaded.

**Why props, not spreads.** Six earlier tests of models against spreads and totals (F10, MS-035, MS-036, MS-046,
MS-057, MS-068) found nothing against the closing line. One season also has about 25 times as many props as games,
so a prop test can see smaller effects.

**The projection.** One model each for receptions, receiving yards, rushing yards and passing yards.

- **Trained on** regular-season and playoff player-games of 2016–2025 (nflverse), for players who averaged at
  least 2 targets, 4 carries or 15 pass attempts over their last five games. 2026 is never trained on.
- **Features, all known a day before kickoff:** the player's exponentially weighted opportunities, share of team
  opportunities, production and efficiency, at half-lives of 3 and 10 games; games of history; position; the team's
  pass attempts and carries; what the opponent allows to that position; home, indoor and week; the point spread and
  total; and the share of the team's recent targets or carries that belongs to teammates listed Out or Doubtful on
  the final injury report.
- **Spread and total:** the nflverse close in training; Pinnacle's main line 24 hours before kickoff in 2026.
- **Model:** gradient-boosted trees for the mean (Poisson loss). Settings come from a small grid scored on
  2022–2024, rolling one season at a time; 2025 is a check before any price is read.
- **Probability of going over a line:** the share of past player-games with a similar projected mean that went over
  it (out-of-season projections only, weighted by closeness).

**The props.** Addendum AE's data, books and quote rules. At 24 hours and at 1 hour before kickoff, each player
and stat is tested at one line: the main line most retail books share (AE-2's rule). The market's probability is
the sharp books' no-vig price at that line, or the average no-vig price of at least three retail books where no
sharp book quotes it.

**Three primary tests** on weeks 1–9 (Holm across them):

- **AG-1, does the price move toward the model?** The change in the market's probability at the same line from
  24 hours before to just before kickoff, regressed on model minus market at 24 hours. Passes if the slope's
  interval lies above 0. (On spreads this held: MS-068, confirmed on 2022–24.)
- **AG-2, does the model know something about results?** Over or under, on the market's log odds at 1 hour (fixed
  weight 1) plus b × (model log odds − market log odds), with one intercept. Passes if b's interval lies above 0.
- **AG-3, is it worth money?** At 24 hours, bet each side whose value at the model's probability, at the best
  counted retail price, is at least 5%. Outcome: value at the close against the market's probability just before
  kickoff. Passes if the mean's interval lies above 0.

Intervals: 95%, game bootstrap, 5,000 draws, seed 2026. A pass at discovery is a lead, not a claim, and earns no
stake. Confirmation runs once, on week 10 through the playoffs, after the last game, with everything frozen,
and joins the confirmation family.

**Reported beside them, never claimed:** by stat and side; AG-3's actual results and at 3% and 10%; the model's
error against a plain weighted average on 2025; calibration; which features matter; only players with an absent
teammate; an average of model and market weighted by AG-2's b, fitted on earlier weeks only.

**Power.** About 3,400 graded props are expected.

- AG-2: if model and market log odds differ by 0.4 on average, b's standard error is about 0.09, so it can find
  b of about 0.25.
- AG-3: with AE-1's noise of 4.5% per position, a 1% effect needs about 160 positions.
- AG-1's noise isn't known. Its interval is reported either way.

**What this can't see.** Whether the history feed's prices could really be bet (Addendum AF decides that), prop
limits, late news after the final injury report, and depth-chart changes that never appear on it.

## Addendum AH (2026-12-22): MS-105 betting the blend of model and market, from week 10

Committed after Addendum AG's discovery on weeks 1–9 and before any prop price from week 10 onward was
downloaded.

**What was seen.** The projection adds to the market's price (AG-2: b = +0.24), but betting its own probability
loses, because it overstates how much it knows. An exploratory table then used the blend: the market's log odds
plus b times the model's disagreement, each week with weights from earlier weeks. At a minimum value of 2%, about
560 bets in weeks 3–9 returned about +7% (interval from about −1% to +16%). Three thresholds were tried, and
nearly all bets were unders.

**AH-1, the one test.** One hour before kickoff, at AE-2's test line, bet each side worth at least 2% at the
blended probability and the best counted retail price. The projections are AG's frozen models; the blend's two
weights are frozen from all of weeks 1–9 (`props_blend_ms105.json`). Outcome: actual profit per unit. Claimed
if its 95% game-bootstrap interval lies above 0. It runs once with AG's confirmation, after the last game, and joins
the confirmation family.

**Why actual results, not value at the close.** The claim is that the market's own price is wrong, so that
price can't be the judge.

**Power.** Week 10 through the playoffs should give about as many bets as discovery, so only an edge near 8% or
more could be confirmed this season. "No claim" would not mean there is no edge. The same frozen rule can continue in 2027.

**What this can't see.** As in AG: whether the prices could really be bet, and at what stake.

## Addendum AI (2026-12-22): MS-106 early totals, tested on 2026 with exact times

Committed before any 2026 result, line move or value was computed for this rule. The only 2026 facts read are
posting times: DraftKings, FanDuel and Caesars post a game's total before both teams' previous games are final in
at least 99% of games, Pinnacle in about 10%.

**What was seen (2017–24, exploratory).** A ridge regression of the total's move (close − open) on the gap (model
total − opening total) was fitted on earlier seasons and scored on 2019–24. With ratings that include the previous
week, bets at a predicted move of 0.5 or more were worth +4.5% at the close (AusSportsBetting openers) and +2.4%
(Sportsbook Reviews to 2021). The opener may predate that week, so ratings one week old were tried: +4.3% (+3.1 to
+5.7) and +1.8% (+0.7 to +2.9). The market's own features alone gave +2.7% and +0.6%. About a dozen variants were
looked at. The model total uses only the pace and points-per-drive ratings: with every quarterback and availability
input removed it is identical in 2,761 games.

**The model, frozen.** Ratings-v1.2's filters, their pace × points-per-drive total, rescaled by least squares on
2016–25. The move model is ridge (penalty 10, standardized) on one feature, the gap from one-week-old ratings to
AusSportsBetting's opening total, fitted on 2017–24.

**Two decision times, 2026 games that are final (weeks 1–15).** Ratings use only games whose week was complete.

- **AI-1 (primary), the opener.** The first moment DraftKings or FanDuel has a two-sided total within 14 days of
  kickoff. Ratings: weeks complete by then.
- **AI-2 (primary), Tuesday.** 15:00 UTC on the last Tuesday before kickoff. Ratings then include the previous week,
  and so may the line.

**The bet.** Predicted move of at least 0.5 in size, on that side. Among DraftKings, FanDuel, Caesars and Hard Rock,
the best number for the side at that moment (ties: the better price), at −125 or better. One unit.

**Outcome.** Expected profit per unit at Pinnacle's no-vig closing total (Addendum J's totals value), at the real
price. Claim if the 95% interval (game bootstrap, 5,000 draws, seed 2026) lies above 0, after Holm across the two.

**Reported beside them, never claimed:** a cutoff of 1.0; every game regardless of size; the same bets with the model
total shuffled within each week (1,000 times); points of closing-line value; results; overs and unders; by book; the
bet repeated at the same number 6 hours later.

**Power.** One bet's value has a standard deviation near 13%. Finding +3.5% needs about 110 bets, and 85–125 are
expected. With fewer than 60 bets the test is inconclusive.

**How it will be read.** If both fail, early totals aren't bettable at these books this season and get no live system
beyond a paper record. If one passes, the live paper system uses that decision time.

**After the run (2026-12-22).** Numbering only: another branch took MS-106 for player values, so this study is MS-108
in the code, report and ledger. The rules above are unchanged. Each test ran once and neither made a claim: AI-1
+0.49% (−3.57% to +4.58%) on 58 bets and AI-2 −3.49% (−5.43% to −1.51%) on 59. Both are one or two bets short of the
60 required, so both are formally inconclusive.

## Addendum AJ (2026-12-22): MS-109 the system factory

Committed before the engine was run. It registers how hundreds of thousands of systems are generated, compared with
luck, validated and promoted. **A system that passes is a candidate for paper trading, not a claim.** A claim needs its
own registration and new games.

**What was seen.** An exploratory scan of 76,889 systems (`reports/mass-scan-exploration.md`) read all the seasons and
2026 weeks used below, so the validation periods are not untouched. That scan valued four retail books' 2026 prices at
Pinnacle's close through week 15, including prices better than Pinnacle's: +2.3% in weeks 1–9, +0.4% in weeks 10–15.
Those games overlap the pending AC-1 confirmation. AC-1's rule was already frozen and does not change, but its result
is no longer wholly unknown, and its report must say so. Only games after this addendum are new to everything here.

**A system** is a market, a price source, a time before kickoff and one to three conditions, at most one from each
group (side, role, key number, value, line movement, model and so on). It takes a side at most once per game. Its ID is
a hash of that definition. Prices worse than −125, and prices worth more than 10% against Pinnacle at the same moment,
are left out.

| Slate               | Prices                                                                                                        | Judged by                        | Early period | Later period | Fewest games |
| ------------------- | ------------------------------------------------------------------------------------------------------------- | -------------------------------- | ------------ | ------------ | ------------ |
| `prices`            | 2026, DraftKings, FanDuel, Caesars, Hard Rock or the best of them, at 168, 120, 72, 48, 24, 12, 6 and 1 hours | value at Pinnacle's no-vig close | weeks 1–9    | week 10 on   | 30, 20       |
| `openers`           | AusSportsBetting openers at −110                                                                              | value at its close               | 2017–20      | 2021–24      | 60, 60       |
| `closing` (control) | nflverse closes at −110                                                                                       | results                          | 2003–13      | 2014–24      | 100, 100     |

Model conditions use the stored ratings-v1.2 snapshot usable at the decision time (a week's ratings count sixteen hours
after its last kickoff). For `openers`, whose posting times are unknown, they use ratings two weeks behind. No condition
uses player values. The 2025 season is not read. Weather, player-prop and player-value systems come later, each under
its own addendum. Prop weeks 10 on stay unread until AE, AG and AH are confirmed.

**Steps, in order.**

1. **Luck.** t is the mean over its standard error, by game. In each of 200 worlds every game's deviation from the
   system's own mean is multiplied by a random ±1, the same sign for every system in that game. Every system's true
   mean is then zero while their overlap is kept.
2. **Pass early.** The lowest t at which the average number of systems passing in the luck worlds is at most 10% of the
   real number (at least 1.5). If no such t exists, none pass.
3. **Merge.** From the strongest down, drop a system that shares more than half of its bets (Jaccard) with one kept.
4. **Validate.** On the later period, Benjamini–Hochberg at 10% over the merged systems, one-sided p from 2,000 luck
   worlds.
5. **Shrink.** Every displayed estimate is pulled toward its slate's trend (its value against Pinnacle at the decision,
   or its side's average), by how noisy it is.
6. **Promote** at most 10 at a time, by shrunk estimate, never from `closing`. Each gets its own registration first.

If `closing` passes anything at step 4, the engine is suspect and nothing is promoted until that is explained.

## Addendum AK (2026-12-22): MS-116 good prices, 2020–2025, on paid history nobody here has read

Committed before any paid price was bought and before the study's code was written.

**What was seen.** An exploratory audit of 2026 weeks 1–9 (`reports/limits-audit.md`) suggested the rule: retail prices
at least 1% better than Pinnacle's no-vig price, still standing 15 minutes later, were worth +3.0% at the close over
178 positions. AC-1 found a similar +3.3%. At fixed times such prices were worth only +0.4% in weeks 10–15. The
2020–25 seasons' price movements are unread. Their openers, closes and results have been used by earlier studies,
2025's results only by the ratings' and projections' one-time checks.

**The 2025 seal.** No study may load a 2025 price from the paid history until one registration lists every finalist of
MS-116 and MS-118 to MS-121 (MS-122). Row counts, book coverage and gaps may be reported for it; prices, values and
results may not. The loader enforces this.

**Data.** The Odds API history (ADR-133): main spreads, totals and moneylines every 15 minutes, and Pinnacle's
alternate lines from 15 minutes before kickoff for 2023 on. Before any test, a pilot compares one 2026 week with the
free feed. If fewer than 90% of DraftKings and FanDuel quotes agree on line and price at the same moment, nothing is
tested until the difference is explained.

**Fair price.** Pinnacle's no-vig probability (Shin) at its main line. A retail line that differs from Pinnacle's is
converted with the share of games landing on each margin or total, by size of line, from nflverse closes of 2003 up to
the season before. Moneylines need no conversion.

**A good price** at a snapshot t, for one game, market and side:

1. DraftKings, FanDuel, Caesars, BetMGM, BetRivers, Hard Rock, theScore/ESPN Bet, PointsBet or Barstool offers it.
   The reference books (Pinnacle, Circa, BetOnline, LowVig) don't count.
2. It is worth at least 1% and at most 10% at the fair price. Larger values are counted as errors and left out.
3. American odds are from −200 to +200, and spreads and totals are within 3 points of Pinnacle's line.
4. Both quotes were updated within 20 minutes of the snapshot.
5. t is from 7 days to 1 hour before kickoff.

**A position.** The first time a book's price is good at one snapshot and the same line and price are still there, and
still good, at the next (at most 20 minutes later). It is taken at that second snapshot, so it uses nothing later. If
several books qualify, the best-valued one is taken. Each game, market and side counts once.

**Value at the close.**

- **Exact:** Pinnacle's no-vig price at the position's own line, 15 minutes before kickoff, from its main and alternate
  lines. Available for 2023 on. Moneylines are always exact.
- **Converted:** the same from Pinnacle's last main line before kickoff, using the conversion above. Every season.

**AK-1 (primary): the rule.**

- **Build, 2020–22:** the mean converted value's 95% interval lies above 0. If it doesn't, the rule fails here.
- **Check, 2023–24:** the mean **exact** value's 95% interval lies above 0 **and** the mean converted value over the
  same seasons is above 0. Both are required. Positions with no exact price are counted and reported.

**AK-2 (primary): a model that picks among them.** A gradient-boosted regression predicts a position's converted value
from: value and line gap now, market, side, book, days to kickoff, how long the price has stood, each quote's age,
Pinnacle's moves over 1, 6 and 24 hours, how many other books share the price, and the gap to the other reference books.
It is trained on earlier seasons only, with the size of the trees chosen by leaving one training season out. It keeps
positions predicted at 1% or more. **It passes** if, on 2023–24, the kept positions' mean exact value beats that of all
AK-1 positions with a 95% interval above 0, and it keeps at least a third of them. Otherwise the plain rule is used.

**Statistics.** Game bootstrap, 5,000 draws, seed 2026. Holm across AK-1 and AK-2. Passing makes a rule a finalist for
the sealed 2025 test. It is not a claim, and nothing is staked on it.

**Power (standing rule).** The effect worth finding is 1%. In the audit a position's value had an effective standard
deviation of 6.2%, so 1% needs about 300 positions. It found about 20 a week, so each season should supply about 350.
If the check has fewer than 300 exact positions, a failure is reported as inconclusive.

**Reported beside them, never claimed:** by season, book, market, days to kickoff and size of line gap; thresholds of
0%, 2% and 3%; prices on Pinnacle's own number alone; without the longest-standing tenth; Circa and BetOnline as the
fair price; actual results (their noise hides anything under about 7%); positions a week per book.

**What this can't see.** Prices that last less than 15 minutes, whether the feed was behind the app, stake limits,
refused bets, and books limiting accounts. MS-117 measures the first two going forward.

### Amendment 1 (2026-12-22, before any 2020–2025 price was compared with anything)

**The pilot missed its bar.** 85.1% of 15,196 DraftKings and FanDuel quotes in 2026 week 5 had the same line and price in
both feeds; 90% was required. The rule is that nothing is tested until the difference is explained.

**The explanation: the free feed is late.** The paid history was compared with a third source, our own live snapshots from
weeks 6 to 9, at 40 moments (1,200 credits). These are the same provider, so this shows the history is a faithful record of
what was live, not that the provider is never behind an app.

- The paid history matches 99.3% of 12,530 of our own quotes on line and price.
- The free feed matches 82% of DraftKings' and 93% of FanDuel's in the same snapshots.
- In the pilot week, 525 of 564 disagreements over a line ended with the free feed moving to the paid one, and 31 the other way.

**The change.** The pilot also passes if the paid history matches at least 95% of our own snapshots. The bar was set after
seeing 99.3%. Nothing else about AK-1 or AK-2 changes.

**What it means for the audit that suggested the rule.** Its prices came from the late feed, so some "good" ones were
already gone. In the pilot week the paid feed also showed only 60% of the free feed's good quotes as good (67 quotes, 7
distinct prices). The audit's +3.0% and +3.1% shouldn't be relied on.

## Addendum AL (2026-12-22): MS-120 player props version 2, on paid 2023–24 prices

Committed before any 2023–25 prop price was compared with a projection or a result.

**What has been seen.** On 2026 weeks 1–9 (Addenda AE, AG): the model adds to the market (b = +0.24), and an exploratory
blend of the two returned +7.2% per bet (−1.2% to +15.8%, 558 bets). Retail prices 2% better than the sharp books' were
worth +2.87% at the close but returned −4.7% (−13.0% to +4.0%). Those prices came from a free feed since shown to be often
late (Addendum AK, Amendment 1). On football results of 2022–24, without prices, expected snaps cut the projection error by
1–2% (`reports/prop-values-exploration.md`), so the choice of that input has seen these seasons' results. Of the paid prop
prices, only counts have been looked at: books, times, and how many props each one quotes.

**Data.** The Odds API history (ADR-133): prop prices at 48, 24, 12, 6, 1.5 and 0.25 hours before kickoff. Retail books:
DraftKings, FanDuel, BetMGM, BetRivers, Caesars, Hard Rock and theScore/ESPN Bet. The sharp book is Pinnacle. A quote
counts if both sides are posted, it was updated within 20 minutes of the snapshot and its margin is 15% or less. A
price counts from −200 to +200. A price worth more than 10% at the market's probability is treated as an error and left out.
A player who took no offensive snap is a void bet and is left out. **2025 stays sealed** for MS-122.

**The projection, version 2.** Addendum AG's model and inputs for receptions, receiving, rushing and passing yards, plus one
input: expected snaps, the weighted average of the player's offensive snaps in his earlier games that season (2-game
half-life; blank in his first).

- **Settings** (trees and kernel width) are chosen from AG's grid on 2020–22, rolling, never on 2023 or 2024.
- **Each test season** is projected by a model fitted on the seasons before it, and so is the library that turns a
  projection into a chance.
- **Spread and total** in the test seasons are Pinnacle's main lines 24 hours before kickoff, from the same history.

**The market's probability** at 1.5 hours is Pinnacle's no-vig price (Shin) at the test line, or the average no-vig price of
at least three retail books where Pinnacle has none. The test line is the one most retail books share (AE-2's rule).

**Three primary tests** on 2023–24, Holm across them:

- **AL-1, betting the blend.** The market's log odds plus a + b × (model log odds − market log odds), with a and b frozen
  from 2026 weeks 1–9 (−0.036 and +0.238, `props_blend_ms105.json`), so nothing about the blend is fitted here. At 1.5 hours,
  bet each side worth at least 2% at the best retail price on the test line. Outcome: actual profit per unit. **Passes** if
  the mean's interval lies above 0.
- **AL-2, does the model know something?** b, refitted on 2023–24 as in AG-2. **Passes** if its interval lies above 0.
- **AL-3, prices better than Pinnacle's.** A retail price worth at least 2% at Pinnacle's no-vig price on the same line. The
  first of the six times it happens counts, once per player, stat and side, at the best such price. Stats: AL-1's four, and
  rushing attempts, passing attempts, completions and passing touchdowns. Outcome: actual profit per unit. **Passes** if the
  mean's interval lies above 0.

**Three outcomes, not two.** For AL-1 and AL-3, an interval that contains 0 is reported as **a failure** if it lies below
+3%, and as **inconclusive** if it reaches +3% or more. An interval below 0 is a failure.

**Why actual results.** Prop closing prices may be no sharper than the price being tested. Value at Pinnacle's last price is
reported beside, never claimed.

**Statistics.** Game bootstrap, 5,000 draws, seed 2026, 95% intervals. A pass makes a rule a finalist for the sealed 2025
test. It is not a claim and earns no stake.

**Power.** About 2,900 bets are expected for AL-1 (558 came from about 105 games) and 2,000 for AL-3. With a standard
deviation near 1.0 per bet, that finds edges near 5.5% and 6.5%. A true 2–3% edge would most likely be inconclusive.

**Reported beside them, never claimed:** by season, stat, side and book; AL-1 at 0% and 4%, without expected snaps (AG's
inputs), and at 24 hours; the projection's error with and without expected snaps; calibration; AL-3 at 1% and 3%, and by how
long before kickoff; value at Pinnacle's last price.

**Not changed.** Addenda AE, AG and AH still run once on 2026 week 10 onward, after the last game, with version 1.

**What this can't see.** Prop limits, whether a price could be bet, news after the final injury report, and players on
injured reserve, who don't appear on that report.

## Addendum AM (2026-12-22): MS-119 early lines, our ratings and the best price together, 2021–2024

Committed before any paid price was compared with these estimates and before the study's code was written.

**What was seen.** Lines move toward our ratings after opening: +0.23 points per point of disagreement on 2022–24
openers with no exact time (Addendum AA, met), but betting the opener at −110 didn't clear the book's cut. Early totals
on Tuesday lost on 2026 (Addendum AI, −3.5%, 59 bets, inconclusive by its own gate). AK-1 has scored 2020–24 prices
against Pinnacle, without our ratings. Results and closes of these seasons are known. New here: exact times, real prices at every book,
and ratings that include Sunday's games.

**The estimates.** Ratings-v1.2's filters as they stood at the decision time, from games already finished
(`ratings/export_early.py`). Margin: least squares on the rating features and home field. Total: least squares on pace
times points per drive. Weights are fitted on 2016 to the season before. No injuries. **The quarterback term is left
out:** assuming the starter of the last game changed the 2020–24 error by 0.002 points (Monday 10.156 with it, 10.154
without), which was checked before reading any price. It is reported beside the primary.

**Decision time.** Monday 12:00 UTC of the game's week (Tuesday to Monday night is one week). Prices come from the
last snapshot at or before it, at most 30 minutes old. A game with no usable price then is skipped and counted.

**The line at that moment, L.** Pinnacle's main line and no-vig probability (Shin). Without Pinnacle: the median main
line of at least three US books, and the mean no-vig probability of the books on it.

**The blend.** On earlier paid seasons (2020 to the season before), least squares of (closing line − L) on (our line − L), with an
intercept. The close is Pinnacle's last main line before kickoff. The predicted move changes the no-vig probability at
L by move × 0.3989 ÷ s, where s is the standard deviation of results around the closing line in earlier seasons.

**The bet.** For each game and market, the side and book with the highest expected value at the blended probability,
converted to the book's line as in Addendum AK. Bet if it is worth at least 1% and at most 10%, at −200 to +200, within
3 points of L, from a quote updated within 20 minutes. Books: AK's US list. One bet per game and market.

**Tests, seasons 2021–24.** Value per unit at Pinnacle's last main line before kickoff, converted as in Addendum AK.

- **AM-1, spreads,** and **AM-2, totals.** Each passes if its 95% interval lies above 0, Holm across the two, **and** its mean
  actual profit is above 0.
- With fewer than 100 bets, a test that doesn't pass is inconclusive.

**Reported beside them, never claimed:** the slope by season; the same rule with no ratings (best price alone); with
our lines shuffled among a season's games (200 times); Tuesday 15:00 UTC; with the quarterback term; at 0%, 2% and 3%; by season, book and side.

## Addendum AN (2026-12-22): MS-121 slow books after injury news, 2020–2024

Committed with Addendum AM, before any price was compared with an injury report's time.

**What was seen.** On 2026, 33 retail prices that lagged Pinnacle after injury news were worth +5.1% (−0.1 to +9.8),
under its gate of 50. MS-114: the line moves about a third of a point per point of our player value after the open. AK-1 has
scored 2020–24 prices without looking at news. Event counts were read: 273 on injury reports and 118 at the inactives.

**News.** A player who played in his team's previous game that season and is worth at least 0.5 points a game (the
point-in-time value history, `ratings/value_history.py`), and is newly missing:

- **Report:** listed Out or Doubtful. Time T is the report's `date_modified` in nflverse. It is the record's last edit,
  so T can be later than the news, never earlier than the listing we use.
- **Inactives:** listed Questionable and then didn't play. T is 90 minutes before kickoff, when inactive lists are due.

A team's news at the same T counts once. If both teams have news within an hour of each other, the side is the one
favored by the difference in value, and a difference under 0.5 is dropped. **The side is always the opponent of the
team that lost value.**

**AN-1, slow books.** From T to 6 hours later (and to 15 minutes before kickoff), the first good price on that side as
Addendum AK defines one: at least 1% better than Pinnacle's no-vig price, still there at the next snapshot. The
definition's limit of one hour before kickoff becomes 15 minutes. Spreads and moneylines, each once per event.

**AN-2, reacting at once.** At the first snapshot at or after T (within 20 minutes), the best US price on that side's spread, whatever its value.

**Scoring.** Value at Pinnacle's last main line before kickoff, converted as in Addendum AK. Each passes if its 95% interval lies
above 0, Holm across the two, **and** its mean actual profit is above 0. With fewer than 100 bets, a test that doesn't
pass is inconclusive.

**Reported beside them, never claimed:** reports and inactives apart; players worth 1 and 2 points; quarterbacks and the rest; by season and
book; AN-1 at Pinnacle's exact price where there is one; and how far Pinnacle and the US books have moved 15, 30, 60,
180 and 360 minutes after T.

**Both addenda.** Game bootstrap, 5,000 draws, seed 2026. 2025 stays sealed. A pass makes a finalist for MS-122, not a
claim. **What they can't see:** limits, refused bets, and news that broke on social media before a report.

## Addendum AO (2026-12-22): MS-127 smaller markets priced better than Pinnacle, 2023–2024

Committed before any price in these markets was compared with a result, a fair price or a later price. Only row counts and
book coverage were read.

**What was seen.** The same rule on eight player stats returned +2.1% (+0.2 to +4.1) in 2023–24 (AL-3), short of its
three-test bar. An exploratory cut to Jack's five registered books gave +4.0% (+1.8 to +6.2). On game spreads, totals and moneylines
it failed (AK-1). These markets were bought at the same time and never tested.

**Five groups:** longest reception; anytime touchdown; team totals; first half (spread, total and moneyline); alternate game
lines (spreads and totals).

**The rule.** Books: DraftKings, FanDuel, BetMGM, Caesars, Hard Rock. A price at least 2% and at most 10% better than
Pinnacle's no-vig price (Shin) in the same snapshot, for the same market, player or team, and exact line. Both quotes updated within 20
minutes. Pinnacle must post both sides with a margin of 0 to 15%. American odds from −200 to +200, or to +400 for touchdowns.
Looks: 48, 24, 12, 6, 1.5 and 0.25 hours before kickoff for the two player markets, and 24, 6 and 0.25 hours for the others.
The first time only, at the best such price, once per game, market, side, and player or team. Alternate lines count once per game,
market and side, however many lines qualify.

**Results** come from nflverse play-by-play and scores. A touchdown counts if the player scored it (passing doesn't count).
A player with no offensive snap is void. A tied first half returns a moneyline stake. An exact landing on the line is a push.

**AO-1 (primary, one test).** Actual profit per unit over all five groups, 2023–24. It passes if the 95% interval lies above 0. If the
interval holds 0 and reaches +3%, it is inconclusive.

**Which groups go on.** A group goes to the final test on unseen seasons (MS-132) if it has at least 100 bets, a positive mean
value at Pinnacle's last look in 2023 and in 2024 separately (bets taken before that look, same line still posted), and a positive
actual profit over both. This is a filter, not a claim.

**Reported beside them, never claimed:** each group by season, side and book; at 1% and 3%; all seven US books; without the
last look.

**Statistics.** Game bootstrap, 5,000 draws, seed 2026. 2025 and 2026 are sealed.

**What this can't see.** Stake limits, which are low in these markets; refused bets; and a price that was gone minutes later.

## Addendum AP (2026-12-22): MS-128 how the one props rule for the final test is chosen, 2023–2024

Committed before any hourly price was compared with a result or a later price. This is development on opened seasons. **It makes no
claim.** It ends with one frozen rule, which MS-132 tests once on sealed 2025 and 2026.

**What was seen.** On 2023–24 at six looks: the plain rule on Jack's five books, +4.0% (+1.8 to +6.2) over 6,177 bets; every best-priced over,
−6.7%, and under, −1.4%; Pinnacle's rushing-yards overs too high by about 3 points in both seasons; agreement among US books adds nothing.

**The plain rule.** AL-3's rule on DraftKings, FanDuel, BetMGM, Caesars and Hard Rock: the first look at which a price is 2% to 10% better than
Pinnacle's no-vig price for the same player, stat and exact line, once per game, player, stat and side. Eight stats, −200 to +200, quotes
updated within 20 minutes, two-sided at Pinnacle and at the book.

**Step 1: which looks.** Six (48, 24, 12, 6, 1.5 and 0.25 hours) or those plus every hour from 23 to 1. The hourly version is used if the
bets it adds (player, stat and side the six looks never bet) have a positive mean value at Pinnacle's last price in 2023 and in 2024.
If Pinnacle's last line differs, its price is moved to the bet's line with the other season's distribution of result ÷ line.

**Step 2: the plain rule or a model.** Each candidate is fitted on one season and scored on the other, both ways.

- **C1, corrected price:** Pinnacle's chance of the over is shifted by one amount per stat, fitted on results with a ridge penalty.
  A stat is shifted only if both halves of the training season (odd and even weeks) agree on the direction.
- **C2, ridge model of results:** C1 plus the inputs below.
- **C3, boosted trees:** predicts the move from Pinnacle's price now to its last price, added to C1.
- **Inputs, all known at the look:** size of the gap, book, stat, side, hours left, Pinnacle's chance, how long the book's price has
  stood, Pinnacle's last move in this prop and in the same team's other props, the distance to the next-best price and to the other US books' average, moves in the
  game spread and total, the player's expected snaps, his team's missing targets and carries (from 24 hours out, once the final
  report is known), and our projection.
- Each candidate bets the first look at which its score passes a cutoff. The cutoff gives the plain rule's number of bets on the training season.

**The choice.** A candidate replaces the plain rule only if its held-out profit per bet is higher in both seasons and in at least 90% of paired
game resamples. If several qualify, the lowest-numbered one is used. Otherwise the plain rule goes forward.

**Step 3: a short list.** The same rule with a higher cutoff that averages 15 bets a week on 2023–24, and at most two per game. It is the
second test in MS-132's order.

**Reported beside them, never claimed:** what closes the gaps (the book or Pinnacle moving), the bias by stat and season, and each candidate at
each season. Intervals: game bootstrap, 5,000 draws, seed 2026.

## Addendum AQ (2026-12-23): MS-134 first touchdown and 2+ touchdown prices, 2023–2024

Committed before any of these prices was compared with a result. Jack asked whether these markets can be beaten. This is development on opened
seasons. **It makes no claim.**

**What was seen first.** Which books quote these markets, their margins, and how far prices sit from Pinnacle's in six games of 2024. In those
six games the best of Jack's five prices looked like +9%, −19% or −41% depending only on how Pinnacle's margin was removed. AO-1 had already
used anytime-touchdown results for 2023–24 (+3.1%, −4.9 to +11.3).

**Why profit can't decide this.** At average odds near 9 to 1, 1,000 bets leave about ±20% of uncertainty. So the questions are asked in order,
and the second counts only if the first is answered.

**1. Is the fair price right?** Three estimates, each fitted on one season and scored on the other, both ways, at the last look (15 minutes):

- **Anytime:** Pinnacle's 1/price for "yes", less a share _w_ of its margin. _w_ is fitted by maximum likelihood (0 to 1; AO-1 assumed 0.5).
- **First, direct:** the same, with its own _w_, on Pinnacle's first-touchdown price.
- **First, from anytime:** a player's scoring rate is λ = −ln(1 − anytime chance). The game's rate Λ is Pinnacle's total times touchdowns per
  total point in the training season. His chance of being first is c × λ/Λ × (1 − e^−Λ), with _c_ fitted.
- **2+, from anytime:** m × (1 − e^−λ(1 + λ)), with _m_ fitted. Fitted on 2023 results only, because its prices exist only in 2024.
- The better first-touchdown estimate is the one with the lower held-out log loss on players that have both. An estimate is **usable** if
  touchdowns ÷ expected touchdowns, held out, has a 95% range that includes 1 and lies within 0.85 to 1.15.

**2. Do Jack's books pay more than that?** The first look (24, 6, 1.5 or 0.25 hours) at which the best of DraftKings, FanDuel, BetMGM, Caesars
and Hard Rock is worth 5% to 30% at the held-out estimate, decimal prices up to 26, once per game and player. A bet is void without an offensive snap.
Reported: value at the last look's estimate for earlier bets, and profit.

**Goes on** to MS-132's list, after the tests already there, only if its estimate is usable, it has 100 bets, its value at the last look is positive in
each season scored, and its profit is positive.

**Beside them, never claimed:** least values of 2% and 10%; each book; price bands; the average cost of betting every listed player at the best
price; anytime bets at AO-1's rule with the fitted _w_. Intervals: game bootstrap, 5,000 draws, seed 2026.

## Addendum AR (2026-12-23): MS-135 the final test, replacing MS-132's design in ADR-139 and ADR-141

Committed before any 2025 price, or any 2026 prop or touchdown price from the paid history, was compared with a result or a later price. Jack approved the change on 2026-12-23.
**It runs once, after the last 2026 regular-season game.** Seasons: 2025, playoffs included, and 2026 through week 18.

**Why it changes.** A review rebuilt the props result with separate code and got the same 6,168 bets. It also found that a test on profit alone would pass
about 3 times in 10 at a true 2% edge. Pinnacle's last price measures the same bets with about a tenth of the noise.

**What was seen first, all on 2023–24.** By the look a bet is made at, value at Pinnacle's last price: 48 hours −0.1%, 24 hours −0.1%, 12 hours +0.9%, 6 hours +1.3%, 1.5 hours
+1.5%. The rule below: 5,056 bets, +4.9% (+2.4 to +7.4) profit, +1.0% (+0.8 to +1.3) at the last price. So the looks were chosen after seeing 2023–24, and only 2025–26 can confirm them.

**Two tests, each at 2.5% (97.5% intervals), so that together they keep the usual 5%.** Intervals resample games, 5,000 draws, seed 2026.

**AR-1, player props.** The best price on DraftKings, FanDuel, BetMGM, Caesars and Hard Rock that is 2% to 10% better than Pinnacle's no-vig price for the same player, stat and exact line, at the
first of four looks (12, 6, 1.5 and 0.25 hours) that has one. Once per game, player, stat and side. Eight stats, −200 to +200, quotes updated within 20 minutes, both sides posted. A price
over 10% is skipped and the next best is used, as the live list does; the 2023–24 study dropped those bets. **Passes if both hold:**

1. Mean value at Pinnacle's last price (0.25 hours) has a lower limit above **+0.5%**, over bets made at the three earlier looks. If the bet's exact line is gone, Pinnacle's evenest line is
   moved to it with the 2023–24 distribution of result ÷ line.
2. Mean actual profit over all bets is above zero.

**AR-2, first touchdowns.** The rule in `touchdown_rule.json`, unchanged. The judge is Pinnacle's own first-touchdown price at the last look, which doesn't choose the bets. It has a weakness: on 2023–24 those
bets are worth +11.4% if 39% of its margin sits on "yes", the share fitted there, and +1.1% if half does. So the price is checked against results in the same games: value = mean(chance × price) × (first touchdowns ÷
expected first touchdowns, over every player Pinnacle lists) − 1, with both parts resampled together. The share stays at 0.39. **Passes if both hold:**

1. That value has a lower limit above zero, over bets on players Pinnacle lists at the last look.
2. Mean actual profit over all the rule's bets is above zero.

**After AR-1 passes, in this order, each at 5% and only if the one before it passed:** the short list (a gap of 5.54% or better, at most two a game, value above +0.5%); anytime touchdowns (Addendum AO's rule, value above zero);
the combined game-line model, if it was registered by then; slow books after injury news (AN-1).

**Names.** Text in parentheses, such as a team tag, is removed. Before any result is joined, the names on the rule's bets are compared with 2025–26 rosters, names only, and aliases may be added. A name with no snap or
stat line all season is **unmatched**, not void. If more than 1% of a test's bets are unmatched, it stops until the names are fixed.

**Said in the report, whatever happens:** 2025, 2026 weeks 1–9 and 2026 from week 10 separately, because the free feed already scored a similar idea on 2026 weeks 1–9 (+2.9% at the close, −4.7% actual); playoffs;
the original six looks, for comparison; the second-best price; voids and unmatched names; bets by book. A miss is "not proven". A pass shows that the prices were good, not that they can be bet in size.

**If data is missing:** a season's looks that can't be bought before the paid plan ends are left out and counted. The test isn't delayed or repeated.

## Addendum AS (2026-12-23): MS-138 Monday totals with a better total, 2021–2024, and its place in the final test

Committed before the new estimate was compared with any paid price. It replaces MS-129's combined game-line model: Monday spreads carry no information of ours (AM-1), so totals are the only game line left to combine.

**What was seen.** AM-2 used our plain total on these seasons: 290 bets, +1.3% (+0.0 to +2.4) at Pinnacle's close, +0.5% actual. A reviewer then tried better totals on 2020–24 results and free Tuesday lines, using each game's
actual roof. Average error fell from 10.60 to 10.54 with roof and quarterback and to 10.47 with past closing totals; the last was the only gain outside its 95% interval. **So 2021–24 can choose a rule and can't confirm one.**

**The estimate, as of Monday 12:00 UTC.** Least squares on earlier seasons from 2016, no intercept shrinkage. Candidates, each adding one term to the one before:

- T0: pace times points per drive (AM-2's total).
- T1: the roof. A fixed dome is 1 and an open stadium 0. A retractable roof is the share of its games played closed in earlier seasons, because Monday doesn't know the roof decision.
- T2: both quarterbacks' value above their teams' usual quarterback, assuming last week's starters.
- T3: the teams' past closing totals: a rating per team and a league level, updated by each game that has kicked off. Its three variances are chosen on 2013–19 closing totals.

**The choice** is the lowest average error against actual totals on 2020–24, with no price read. T3 is market-informed, so it stays in research and never becomes the site's total.

**The rule.** Addendum AM's totals rule with that estimate: the same Monday snapshot, reference line, blend, 1% to 10% value, −200 to +200, within 3 points, one bet per game. One change: only the five books Jack uses
(DraftKings, FanDuel, BetMGM, Caesars, Hard Rock).

**One run on 2021–24, a rehearsal and never a claim.** If its mean value at Pinnacle's close is **+1.0% or more**, the rule is frozen, with the blend fitted on 2020–24, and takes the game-line place in Addendum AR's order.
Below that, a two-season test has little chance of an answer, so totals leave the final test and MS-138 closes.

**AS-1, in the final test:** the frozen rule on 2025 and 2026 through week 18. The estimate's weights are refitted each season on earlier seasons. Passes if mean value at Pinnacle's close has a lower 95% limit above zero
and mean actual profit is above zero.

**Reported beside it, never claimed:** T0 to T3 under the same rule; all US books; Tuesday 15:00 UTC; the best price with no estimate of ours; our totals dealt to the wrong games 200 times; by season, side and book.

## Addendum AT (2026-12-23): MS-139 does our touchdown model know anything Pinnacle's price doesn't? 2023–2024

Committed before any estimate of this model was compared with a price. The first-touchdown rule in the final test (AR-2) is frozen and can't change, whatever this finds.

**What was seen.** A reviewer built a prototype on 2016–24 results: better than past touchdowns alone, well calibrated, no prices read. The structure below copies it, so its accuracy on 2020–24 results isn't new evidence.
Pinnacle's anytime price, with a fitted share of its margin removed, is already calibrated on 2023–24 (ADR-143).

**The model,** walking forward by season, for quarterbacks, backs, receivers and tight ends with an offensive snap and at least three earlier games since 2016:

1. **Team touchdowns.** Expected offensive touchdowns from the team's implied points (closing total and spread), Poisson regression on earlier seasons. The count is binomial with 10 tries, because real counts vary less than Poisson.
2. **Each player's share.** Gradient boosting (Poisson loss) on averages over his earlier games, half-lives of 3 and 8: expected touchdowns from where his carries and targets came (rates from 2016–19), touchdowns, shares of the
   team's targets, carries and expected touchdowns, carries inside the 5, end-zone targets, games, position and the team's expected touchdowns. Shares are scaled to add up to 0.985 of the team, and vary by game around that (Dirichlet, fitted on 2020–21).
3. **Anytime** follows from 1 and 2. **First** is the share, raised to a power fitted on 2020–21, times the team's part of all touchdowns, times the chance that anyone scores.

It knows who played, which is settled 90 minutes before kickoff, and the closing line. So it is compared with Pinnacle's last look (0.25 hours).

**The tests.** For players with both, two logistic fits on one season, scored on the other, both ways:

- Pinnacle alone: chance from a + b × logit(Pinnacle's fair chance).
- Both: the same, plus c × (logit(model) − logit(Pinnacle's)).

**AT-1, anytime** (Pinnacle's price, margin share fitted on the training season) and **AT-2, first** (AR-2's estimate from Pinnacle's anytime price and total). Each passes if adding the model lowers the average log loss, with the
95% interval below zero (games resampled, 5,000 draws), Holm across the two, and c is positive in both fits.

**What follows.** A pass: the live list shows the model beside Pinnacle, and a blended rule may be registered for 2027. No pass: the model isn't used, the live list keeps Pinnacle alone, and MS-139 closes.

**Reported beside it, never claimed:** calibration by quarter; the model alone against Pinnacle alone; by position; AR-2's 2023–24 bets split by whether the model also finds the price good.

## Addendum AU (2026-12-23): Monday totals get their own place after AR-1

Changes only the order of the follow-ups in Addendum AR and AS-1's level. Committed before any sealed 2025 or 2026 price was compared with a result or a later price. Jack left the choice to Claude on 2026-12-23.

**Why.** AS-1 stood fourth, behind the props short list and anytime touchdowns, so it would probably never have been tested. Those are player props and say nothing about game totals. Putting AS-1 second in the same chain would only
turn the problem around: it passes about 3 times in 10 if its 2021–24 value is real, and a miss would block everything behind it.

**After AR-1 passes, two branches run, each at 2.5% (97.5% intervals), so that together they keep the 5% the single chain had:**

1. **Monday totals:** AS-1, its rule unchanged. Passes if mean value at Pinnacle's close has a lower 97.5% limit above zero and mean actual profit is above zero.
2. **The rest, in Addendum AR's order,** each only if the one before it passed: the short list, anytime touchdowns, slow books after injury news (AN-1).

**The cost.** Each follow-up faces a stricter limit than before. AS-1's chance of passing falls from about 3 in 10 to about 2 in 10 if its true value is +1.1%.

If AR-1 doesn't pass, every follow-up is still computed and reported, and none is claimed. AR-1 and AR-2 are unchanged.

## Addendum AV (2026-12-23): MS-143 three follow-up tests, apart from the final test

Committed before any sealed 2025 or 2026 price was compared with a result or a later price. Jack approved separate tests on 2026-12-23. **The final test (Addenda AR, AS and AU) doesn't change,**
and nothing here can turn its result into a pass. Code: `run_next_tests.py`.

**Where they come from.** Five reviews on 2026-12-23 compared this project with OddsJam and similar tools on opened seasons only. They made about 330 comparisons of fair-price methods, 605 scans of possible factors with about 100 follow-ups, and
several dozen cuts of the props rule. The best few of that many look better than they are, so the figures below are expected to shrink.

**AV-1, bigger gaps at BetMGM and Hard Rock.** The best price at those two books that is 4% to 10% better than Pinnacle's no-vig price, with the rest as in AR-1 (12, 6, 1.5 and 0.25 hours; once per game, player, stat and side).
**The price paid is 0.04 worse in decimal odds than the one listed** (−110 becomes −115), because AR-1's rule loses all its value at that price. Passes if mean value at Pinnacle's last price has a lower limit above zero, and mean actual profit is above zero.
Rehearsed on 2023–24: 946 bets, value +0.6% (−0.1 to +1.2), profit +4.4% (−2.9 to +11.8). It would not have passed. If its true value is +0.6%, it passes about half the time.

**AV-2, wind and totals.** Outdoor and open-roof games, not at neutral sites, from 2026-12-24 through the 2028 season, playoffs included, with a forecast issued the day before (Open-Meteo, 1-day lead, as in R3). Windy is 10 mph or more at the kickoff hour.
The measure is actual points less the nflverse closing total, windy games less calm games of the same season, seasons weighted by their windy games. Passes if the 95% upper limit is below zero. It needs 30 windy games.
What was seen: with observed wind, −0.20 points per mph (−0.28 to −0.11) in 2006–24; with a forecast from near kickoff, games at 10 mph or more finished about 2.8 points under in 2021–24. **Against it:** 2024 alone shows nothing (−0.3, −3.9 to +3.2, with
the 1-day forecast), and R3 already read part of 2025–26 (−0.084 per mph, −0.377 to +0.198), which is why those games aren't used. About 40 to 50 games a season are windy, so even a true 3-point effect passes only about half the time.

**AV-3, anytime touchdowns priced by Pinnacle and the US books together.** Pinnacle's chance is its raw price less 0.5805 of its margin. The US books' chance is the median raw yes price of at least two, to the power 1.1828. The estimate is halfway between them
in log odds (`touchdown_blend.json`, frozen on 2023–24). Passes if its log loss is lower than Pinnacle's alone, with the upper limit below zero; each player-game counts once, over the looks at 24, 6, 1.5 and 0.25 hours.
On 2023–24, held out by season: −7.9 per 10,000 (−13.5 to −2.4), but −13.1 in 2023 and only −2.0 (−9.8 to +5.7) in 2024. This is a test of accuracy, not of profit.

**When.** AV-1 and AV-3 run once, together, on 2025 and 2026 through week 18, after the final test has run. Each has 97.5% intervals. AV-2 runs once, after the 2028 season, at 95%. Intervals resample games, 5,000 draws, seed 2026.

**What a pass allows.** AV-1 or AV-3: the live list may use the rule or the estimate in 2027, on paper, and betting on it needs a rule registered for 2027 that then holds up. AV-1's bets overlap AR-1's, so passing both isn't two pieces of evidence. AV-2: a totals rule may be registered.

**Not registered:** blending other books into Pinnacle's price for yardage and catch props (no gain, −0.3 per 10,000), skipping bets the other books disagree with (they did better, not worse), and rest, travel, referee, pace and red-zone factors (none survived a correction for the number tried).

## Addendum AW (2026-12-23): MS-144 rain and wind forecasts against closing totals, 2000–2026

Committed before any archived forecast was joined to a score or a total. It answers AV-2's question on history instead of waiting for 2028, because Jack asked for it and because forecasts issued before each game turn out to be archived since 2000.

**What was seen first.** Scott Barrett (Fantasy Points) posted in December 2026 that betting the under whenever the pregame forecast gave a 50% or greater chance of rain won 59.7% and returned +15.7% since 2001, about 480 bets. His article is behind a paywall, so his forecast source,
lead time and totals are unknown. Our own scans saw observed wind on 2006–24 and near-kickoff forecast wind on 2021–24 (Addendum AV). **So these are the same games his rule was found on: this checks whether the result is real with forecasts and totals we can verify. It is not fresh evidence.**

**Games.** US open-air stadiums (nflverse roof "outdoors"), regular season and playoffs, 2000 through the games final on 2026-12-23. Retractable roofs and games abroad are left out. No paid price from 2025 or 2026 is read; totals and scores are nflverse's.

**Forecast.** The National Weather Service's MOS station forecast from the 12:00 UTC run on the day before (AVN model to 2003-12-16, then GFS), 25 to 40 hours before kickoff, at the nearest airport.

- _Rain:_ the highest 6-hour chance of precipitation over the periods that overlap kickoff to three hours after it by at least an hour is 50% or more, and the mean forecast temperature then is 35°F or more.
- _Wind:_ the mean forecast wind from an hour before kickoff to four hours after it is 10 mph or more.

**AW-1, rain, and AW-2, wind.** Each passes if all three hold, with 97.5% intervals (games resampled within season, 5,000 draws, seed 2026):

1. Points less the closing total are lower in flagged games than in the season's other outdoor games, with the upper limit below zero.
2. Betting the under at the closing total has a lower limit above zero. The price is nflverse's closing under price, or −110 where it has none (before 2006).
3. That profit is also above zero in 2018–2026 alone, as a point estimate.

**Reported beside them, never claimed:** by era and season; rain at 30% and 70%; wind at 15 mph; rain without wind and wind without rain; snow; cold; the game-morning run; weather measured at the game, to show how much hindsight adds; the best under on Jack's five books at the last look and 24 hours out, 2020–24;
how far the total moves from the day before to the close; teams' passing and receiving unders in flagged games, 2023–24.

**What follows.** A pass: the rule is frozen, and paper positions start with the next game it fits, at real prices on Jack's books. It is shown on the owner's page as supported on history and not yet confirmed. The forward record is read after 40 and 80 bets. A miss: no rule, and wind stays closed.
AV-2 is withdrawn either way, because its games come after this test's.

**Amendment 1 (2026-12-23, before any forecast was joined to a score).** The archive writes some missing values as 99 or 999. A chance of rain outside 0–100, a temperature outside −60 to 130°F or a wind above 80 knots is missing. A second copy of the same archive exists for 2008–26, built by the public hike2vec project
with its own definitions (rain chances over the game combined, the newest run at least 24 hours old). Its results are read after AW-1 and AW-2 and reported beside them as a cross-check of our data handling.

**Amendment 2 (2026-12-24, after AW-1 passed and before its first paper position).** How the forward record is kept, as strategy `rain-under`:

- **Which games:** AW-1's rule unchanged, on every US open-air game from Houston at Philadelphia on 2026-12-24.
- **The bet:** one unit on the under, once per game, at the first odds collection within about six hours of kickoff. It takes the highest total among DraftKings, FanDuel, BetMGM, Caesars and Hard Rock, ties by price, from quotes at most 6.5 hours old.
- **The reading, after 40 and after 80 graded bets:** confirmed at 80 if the profit's 95% lower limit is above zero. With so few bets that needs a much larger edge than we expect, so the closing-line value against Pinnacle's total and the points against that total are read beside it. The rule is dropped at 80 if profit is below zero. Anything else is "still unproven".
- A game that fits but was missed because the forecast archive or a collection was down is counted and listed, never filled in as a live bet.

## Addendum AX (2026-12-26): the final test's follow-ups, in detail

Committed before the follow-ups' code was run on any season, and before any sealed 2025 or 2026 price was compared with a result or a later price. It fills gaps that Addenda AR and AU left open, and drops one test that can't be run.

**The short list (branch 2, first).** Everything as in AR-1, with two changes: the gap is 5.54% to 10%, and at most two bets a game, the earliest look first and then the biggest gap. Addendum AP counted it on six looks; here it uses
AR-1's four (12, 6, 1.5 and 0.25 hours). Passes if mean value at Pinnacle's last price has a lower 97.5% limit above +0.5% and mean actual profit is above zero.

**Anytime touchdowns (branch 2, second).** Addendum AO's rule for that market, unchanged, with its six looks (48 to 0.25 hours) and prices up to +400. Value is measured on bets before the last look. Passes if its lower 97.5% limit is above zero and mean
actual profit is above zero.

**Monday totals (branch 1).** AS-1 with the frozen blend in `monday_totals_rule.json`. The paid 2026 prices are hourly instead of every 15 minutes; Monday at 12:00 UTC and one minute before each kickoff are both among them, so the rule doesn't change.

**AN-1, slow books after injury news, is withdrawn.** From 2025 on, nflverse's injury reports have no time of publication, and the rule starts at that time. Our own feed has times only from week 6 of 2026, when the paid prices are hourly, while the rule needs a price
that is still there 20 minutes later. It made 31 bets in five seasons, three a season in 2023 and 2024, so nothing we could buy would answer it. It was last in its branch, so no other test's level changes.

**Names.** The rule in Addendum AR (more than 1% of bets on names that are on no roster stops the test) covers both prop follow-ups. Their names are checked together with AR-1's and AR-2's, before the final test runs.

**Order.** `run_final_test --names` and `run_follow_ups --names`; `run_final_test --final`; `run_follow_ups --final`, once. If AR-1 doesn't pass, all of them are computed and reported, and none is claimed.

**Reported beside them, never claimed:** each by season and book; and AR-2's bets split by whether the touchdown model of Addendum AT also finds the price good, as ADR-148 promised.

## Addendum AY (2026-12-26): details for AD-1 and Addendum AF

Committed before either was computed. Known so far: 6 games have a stored prop response, and AD-1 has 13 positions in 9 games after five days. No price was compared between the feeds, and no closing price or result of a position was read.
Only player names were compared across the feeds. The rules of Addenda AD and AF don't change; these are the points they left open.

**Rounding, for both.** The history keeps FanDuel, BetRivers, BetMGM and Bally Bet at two decimals (−190 becomes 1.53, which reads back as −189), and other books at three. Two prices are the same if the decimal odds differ by at most 0.0051 at those four books and 0.0011 elsewhere.
MS-094's comparison with our snapshots used exact American odds. Redone this way it says the same: 1 of 6 for AC-1, and 13 of 16 instead of 12 for AC-2.

**Addendum AF (`prop_check`).**

- **Books:** DraftKings, FanDuel, BetMGM, Hard Rock, theScore, BetRivers and Pinnacle, where a book is in our response for that game.
- **Set 2** applies AE-1's rule at the moment of our response instead of 24, 6 and 1 hours before kickoff, for receptions, among those books except Pinnacle: the best counted price per player and side, worth 2% to 10%.
  It matches only if our response shows that price at that line for that book. A line our response doesn't show is a miss.
- **Left out and counted:** players missing from the other feed, names two players in a game share, and, in set 1, prices at a line the history lacks.

**AD-1 (`own_prices`).**

- Pinnacle's price needs both sides at that line in the same snapshot. If two books tie, the first in alphabetical order is used.
- "In the next snapshot" means the book's next snapshot of the same game. "In the history feed" means that price was active within five minutes of ours.
- The rule goes on through 2027 if it has fewer than 29 positions scored at the close. Only a verdict of claim or no claim joins the confirmation family.

**Order.** The final test (Addendum AR) runs after the regular season and reads 2026 prop prices from the paid feed. AC, AD-1, AE, AG and AH run after the Super Bowl, so the final test will have opened 2026 from week 10 on before AE, AG and AH do, from another feed. They were frozen before that and run unchanged, and their reports say so.

## Addendum AZ (2026-12-26): does the props result hold if you take the listed price or pass?

Committed before any sealed 2025 price, or any 2026 prop price from the paid history, was compared with a result or a later price. **AR-1 and AR-2 don't change,** and nothing here can turn a miss into a pass.

**Why.** AR-1 bets every price the moment it is seen. Jack looks later, bets only if the listed price is still there, and passes if it isn't. That costs nothing on price, but the prices that last may be the worse ones. AR-2 also checks its yardstick against results, and AR-1 doesn't.

**This replaces a first draft that failed on 2023–24.** The draft paid every bet 0.02 less in decimal odds: 0.0% (−0.3 to +0.3). Jack then said he would pass instead of paying a worse price, which made it the wrong question. The new rule was chosen after that, and after seeing the
figures below, on which it passes. The draft never left its pull request.

**What was seen, all on 2023–24.** Of AR-1's bets made before the last look:

- _An hour later_ (hourly history): 79% were still up at the same price or better, worth +0.9% (+0.6 to +1.2) at Pinnacle's last price.
- _At the next look, 1 to 6 hours later:_ 58% were still up, worth +0.4% (+0.2 to +0.7). The rest were worth +1.9% (+1.4 to +2.3), so the better prices do go first.

**AZ-1, take it or pass.** AR-1's bets made at 12, 6 and 1.5 hours whose price is still up at the next look (6, 1.5 and 0.25 hours): the same book and line, at the bet's price or better. A price that can't be seen then counts as gone. It passes if all three hold:

1. AR-1 passes.
2. Mean value of these bets at Pinnacle's last price, at the price listed first, has a lower 97.5% limit above zero.
3. Their mean actual profit is above zero.

It can only pass after AR-1 has, so it needs no share of the error rate. **It is harsher than real use:** Jack would look within minutes, not hours. The next look is used because both sealed seasons have it, and hourly prices exist only for part of 2026.

**What each outcome means, fixed now:**

- **AR-1 and AZ-1 pass:** the edge doesn't depend on being first. MS-133's page and MS-140 can go ahead, and the page says to pass when the price is gone.
- **AR-1 passes and AZ-1 doesn't:** the prices were good, but not shown to be good for someone who looks later. No page suggests a stake on the rule. It may be followed on paper in 2027.
- **AR-1 doesn't pass:** AZ-1 is not decided, whatever its figures.

**The yardstick, reported and never deciding.** For AR-1's bets before the last look, without voids and pushes: how often they won, less how often Pinnacle's last price said they would, with a 95% interval. On 2023–24 they won 54.0% where it said 52.5%, a difference of +1.6 points (0.0 to +3.1).
If the whole interval lies above zero, the report says the value figures are too low; if below, too high. Neither changes a verdict.

**Beside it, never claimed:** the bets whose price didn't last; and all of AR-1's bets at 0.01 to 0.04 worse. The app check (MS-131) is reported with the results.

**Power.** On as many bets as 2023–24 (2,138 with a value), AZ-1 passes about 8 times in 10 if the true value is +0.45%, the 2023–24 figure, and 2 in 10 at +0.2%. The rule was chosen on those seasons, so the true value is probably lower.

**What it can't see.** Whether the price was really in the app, stake limits, and accounts restricted for winning. First touchdowns and the follow-ups get no such test.

Intervals resample games, 5,000 draws, seed 2026, as in Addendum AR.

## Addendum BA (2026-12-27): MS-149 are S1 and S2 real, or is the free feed late? 2020–2024

Committed before any code for it was written, and before any line change, lead or stale number was counted in the paid history.

**Why.** S1 (Pinnacle moves first) and S2 (retail books leave old numbers up) are marked confirmed. Both read retail prices from the free feed (`line_moves`). That feed matches only 82% of DraftKings' and 93% of FanDuel's quotes in our own snapshots, usually because it is late (Addendum AK, Amendment 1). A late retail quote
makes Pinnacle look first and makes an old number look available. The confirmation on weeks 7–14 used the same feed, so it can't rule this out. How late the feed is for Pinnacle was never recorded.

**What was seen.** S1 and S2's results on 2026: Pinnacle first in 74% of matched changes; old numbers worth +0.47 points, which is the +0.51 head start they begin with less 0.04 of later movement; no value at their price (S2c). On the paid 2020–24 history: Addendum AK's good prices failed, and the best US
spread at the first look after injury news was worth −2.2% (Addendum AN). For this addendum, only games, snapshot times and quote ages were read.

**Data.** The paid history's main spreads, regular seasons 2020–24, from 7 days before kickoff. Snapshots are 10 to 20 minutes apart (every 15 from 2022). DraftKings, FanDuel, Caesars and Hard Rock (from 2023), as in S1 and S2. A quote counts if it was updated within 20 minutes of its snapshot. 2025 and 2026 stay sealed, except the
2026 week 5 pilot, which Addendum AK already opened.

**BA-1, who moves first.** S1's rule on snapshots: a change is dated by the first snapshot that shows it, and the same change (a to b) at Pinnacle and a retail book within 60 minutes is a pair. **Both in the same snapshot is a tie: counted, reported and left out.** Primary: the share of the other pairs in which Pinnacle was first.
It holds if the interval lies above 0.5.

**BA-2, the old number at its price.** Pinnacle's home spread goes from a to b between two snapshots. At the **next** snapshot, at most 20 minutes after b first shows, a retail book still has a, at −110 or better on the side Pinnacle moved toward. The price is the one shown then. Waiting a snapshot means the old number was
really seen after Pinnacle moved. One case per Pinnacle change and book; none within 15 minutes of kickoff. Primary: mean value per unit at Pinnacle's last main line before kickoff, with Addendum AK's fair price and conversion. It holds if the interval lies above 0. **A null is expected.**

**Statistics.** Intervals are 97.5% for each of the two, resampling games (5,000 draws, seed 2026). With fewer than 200 pairs or 100 cases, a miss is inconclusive.

**What each outcome means, fixed now:**

- **BA-1 holds:** S1 stays confirmed, with the paid result beside it. **It doesn't:** S1's card becomes "no claim", with both results shown, and nothing may cite S1 as established.
- **BA-2 doesn't hold:** S2 stays "in points only", and the card says the points are the head start. **It holds:** that contradicts S2c, so it is a lead to test on new games. No stake.
- **Either way,** the card's figures for how often and how long old numbers stay up are replaced by the paid ones.

**Reported beside them, never claimed:** by season, book and time to kickoff; the share of ties; BA-2 at the first snapshot, and at −125 or better; value in points, split into head start and later movement. Two checks of the feed itself:

- Week 5 of 2026 in both feeds, with the free one read at the paid one's snapshot times: S1's share, and how often an old number is still up.
- S1's own 2026 games from the free feed, read every 15 minutes, to show how much the coarser times alone change the share.

**What it can't see.** Leads shorter than a snapshot: most retail books that followed within an hour in S1 did so within 15 minutes, so ties will be common and BA-1 speaks only for slower follows. Whether the provider reads some books later than others: in 2020–22 Pinnacle's quotes are up to a minute older than most retail
books', which works against BA-1. Why a book moved, or who bet.

### Result, and a check made afterward (2026-12-27)

Run once, from code committed before it (`research/reports/late-feed.md`). **BA-1 doesn't hold:** Pinnacle was first in 26.9% (24.1 to 30.1) of 1,579 pairs, the reverse of S1. **BA-2 doesn't hold:** −2.0% per unit (−2.6 to −1.3) on 1,115 old numbers. The outcomes fixed above apply: S1 becomes "no claim", and S2 stays in points only.

**Afterward, to explain the reversal** (`research/reports/late-feed-lines.md`, week 5 of 2026, decides nothing): the paid history's Pinnacle prices are current, but the two feeds name different main lines. The free feed's is the line closest to even; the paid history keeps the line it names and moves the price. A "line change" therefore comes at different
times in each. So BA-1 doesn't show that retail books lead, and S1 didn't show that Pinnacle does. A test of who leads should compare fair prices at one fixed line. None is registered.

The report was generated twice from the same data: the second time only hides shares based on fewer than 10 looks and links the check.

## Addendum BB (2026-12-27): MS-150 situations on player props, against luck, 2023–2024

Committed before the code was written and before any result below was computed. **The final test doesn't change,** and no 2025 or 2026 price is read.

**Why.** On 2026-12-27 Carson Szeder (@carsonszeder) posted a search of 4,592 situations on 42,535 NBA props from one season: 93 looked good in October and November, 10 were left after his checks, and a season with no edge leaves about 4. All 10 were unders.
Our factory (Addendum AJ) does this for game lines. For props it was tried only on nine weeks of free 2026 prices (4,176 systems, nothing beyond luck). The paid 2023–24 prices allow a proper version.

**What was seen.** These seasons' props have been read many times (Addenda AL, AO, AP, AV): at the best price every over lost 6.7% and every under 1.4%, and rest, travel, referee, pace and red-zone factors didn't survive as additions to Pinnacle's price.
The situations below were not tried as betting rules at these prices. A result here is a lead, never a claim.

**Bets.** The eight stats of Addendum AL, at 24 and 1.5 hours before kickoff, on the line most US books share, both sides, at the best price on Jack's five books, from −200 to +200. Prices worth more than 10% at the market's fair price are left out as errors.
A player who didn't play is void. The measure is actual profit per unit.

**Conditions, at most one from each group and one to three together:**

- side: over; under
- stat: one of the eight
- role, by Pinnacle's spread a day out: favorite by 7 or more; favorite; underdog; underdog by 7 or more
- total a day out: 41.5 or less; 47.5 or more
- place: home; away
- rest: 6 days or fewer; 9 days or more
- kickoff: 7 pm Eastern or later
- season: weeks 1–6; week 13 on
- line against his average this season (at least three games): 15% or more above; 15% or more below
- last five games this season against today's line: over in at most one; over in at least four
- opponent, by what it allowed his position in this stat this season (at least three games) against the league: 10% or more above; 10% or more below
- books with a price at that line, of the seven US books: one or two; six or seven
- price: +100 or longer; −130 or shorter
- teammates listed out who had 15% or more of the team's recent targets

**BB-1, the search.** Addendum AJ's engine and steps 1–5: 2023 is the early period and 2024 the later one, at least 60 games in each, 200 luck worlds, a 10% false discovery rate in both steps. Two systems overlap if they share more than half of their bets, counting a player, stat and side in a game as one bet at either time.

**BB-2, his three survivors, carried to the NFL as he wrote them.** Both seasons together, 1.5 hours before kickoff, with 98.3% intervals because there are three. Each holds if the lower limit is above zero.

1. Unders on receptions (the nearest thing to rebounds) for home favorites by 7 or more.
2. Unders at home priced by one or two books. His was rebounds only; ours is all eight stats, because so few props have so few books.
3. Any under with the line 15% or more above the player's average and over in at most one of his last five games. He doesn't define "cold", so this is our reading.

**Beside them, never deciding:** value at Pinnacle's last price for each system shown, and the same rules by season.

**What a pass allows.** Only a rule registered for the sealed seasons, run after the final test. With one season on each side, an edge under about 5% will usually be missed, so nothing passing means no large situational edge, not that none exists.

Intervals resample games, 5,000 draws, seed 2026.

## Addendum BC (2026-12-27): MS-151 limit orders and automatic watching on exchanges, 2026

Committed before the code, and before any fill or its value was computed. The final test doesn't change.

**Why.** Jack asked whether leaving limit orders on exchanges, accepting partial fills, or watching them automatically, would get better prices. Until now exchanges were tested only by taking the price shown: old prices −1.2% after fees, Novig alone +0.1% (−0.5 to +0.6) (Addenda K and L).
Papers disagree on whether posting pays: small gains before fees in one Kalshi study, losses after fees in another.

**Data.** Every 2026 price change on Novig, ProphetX and Kalshi in the research lake, with the size at the top: spreads, totals and moneylines, finished games. Fair price: Pinnacle's own no-vig price at exactly that line, both sides active.
Fees as in Addendum K: Novig none, ProphetX 2% of winnings, Kalshi 7% × p(1 − p). Kalshi may charge less for posted orders; its schedule couldn't be read, so Kalshi is also shown without a fee.

**BC-1, the resting order.** At 24, 6 and 1.5 hours before kickoff, on Pinnacle's main line, an order on each side at each exchange, at the price that is worth **+2%** after fees at Pinnacle's price then. It is left alone until 15 minutes before kickoff.
It fills when the exchange first shows that price or better for that side, after at least 5 seconds. An order that could be filled at once is a price taken, not a resting order, and is left out and counted. One fill per game, exchange, market, line and side: the earliest order that fills.
The measure is the fill's value at Pinnacle's last price on that line, at the order's price.

**This rule sees only fills where the whole market came to our price.** An order inside the spread can also be filled by someone taking it while the market stays put; the history holds prices, not trades, so those fills can't be seen. They would be the better ones, so BC-1 is a floor.
The ceiling is every order filled, whatever happened next: its value is reported beside it. The truth lies between the two.

**BC-2, automatic watching.** Every time from 72 hours to 15 minutes before kickoff that an exchange shows a price worth +2% or more after fees at Pinnacle's price at that moment (at most +10%), counted once per game, exchange, market, line and side. A computer takes it if it is still there **5 seconds** later, a person if it is there **5 minutes** later. The measure is as in BC-1.

**Each is judged** pooled over the three exchanges, with 97.5% intervals resampling games. It holds if the lower limit is above zero in weeks 1–9 and again in the later weeks. By exchange, market and week group beside them, never claimed, and orders at +1% and +3%.

**Size.** The dollars shown at the top at each fill, and how often it is $100 or more. A small size is a partial fill.

**The feed may be late** (Addendum BA). A late exchange price would make old prices look available and flatter both tests. A failure is therefore solid and a pass is not: a pass would need our own live snapshots before anyone used it.

**What a pass allows.** A paper-only watcher, with no orders. Nothing here places a bet.

## Addendum BD (2026-12-27): MS-152 do coaches' words about a player's role say anything the prices don't? 2023–2024

Committed before any quote was joined to a snap, a result or a price. Seen first: one day of quotes (2023-11-03), to check that the source works and which words coaches use.

**Source.** The GDELT Project's Global Quotation Graph: quotes from online news with the minute each article was seen, open data. Transcripts on team and league sites aren't used, because their terms forbid systematic copying. Quote texts stay on this computer; reports carry counts only.
English articles whose title or address names the league or a team, Wednesday to Saturday, noon to 4 am UTC, regular-season weeks 1–18 of 2023 and 2024.

**Who speaks.** The words around the quote name a head coach's or an offensive coordinator's last name with a verb of speech. Each belongs to the team he worked for that week.

**About whom.** A quarterback, running back, receiver or tight end of that team who played or was listed that week, by last name, in the quote. If the quote names nobody, the 100 characters on either side; then the title. Exactly one player must match; otherwise the quote is dropped.

**What he says,** by fixed word lists in the code, written before the join:

- **up:** a bigger role, more touches, carries, snaps or targets, getting him the ball, no restrictions, being the starter or the lead
- **down:** a pitch or snap count, easing him in, limiting or managing his work, a committee, a rotation, a smaller role
- **neutral:** any other quote about him. A quote with both is dropped.

Per player and week: up if he has more up than down quotes, down if the reverse. The same words repeated by several articles count once.

**BD-1, is there information?** The player's share of his team's offensive snaps that week less his average over his last four games that season (at least two), players who played only. Up less down, in points. It holds if the 97.5% interval lies above zero.

**BD-2, do prices miss it?** Every prop on him at the first look (48, 24, 12, 6 or 1.5 hours) after the first such quote was seen: the over for up, the under for down, at the best price on Jack's five books, on the line most US books share, −200 to +200. Profit per unit. It holds if the lower 97.5% limit is above zero.

**Beside them, never claimed:** up and down apart, each season, neutral quotes, players listed as questionable, and how Pinnacle's price moved from that look to its last.

**Power.** Unknown until the quotes are counted. The count is made, and written down, before any outcome is joined. With fewer than 200 player-weeks a miss is inconclusive.

**What a pass allows.** BD-1 alone: the site may describe it. Both: a rule registered for the sealed seasons, run after the final test. GDELT goes on, so no collector of our own is needed.

Intervals resample games, 5,000 draws, seed 2026.

**Amendment 1 (2026-12-27), before any quote was joined to a snap, a result or a price.** The matched quotes from the first 55 days were read. The word lists took "limit the mistakes", "a huge part of" and "it's going to start on the practice field" for words about his role, and missed "no more pitch count". Those are corrected.
Even so, by eye only about half to two thirds of the up and down quotes really are about the player's role, so any real effect will look smaller than it is.

**The count, before any outcome was joined (2026-12-27).** 144 days, 23,404 quotes about a player: 162 player-weeks up, 35 down, 1,912 neutral. That is 197 with a direction, under the 200 fixed above, so **a miss will be inconclusive**. Few quotes say anything about a role, which is itself a finding.

## Addendum BE (2026-12-27): MS-153 passing and rushing unders in rain, on the sealed seasons

Committed before any 2025 price, or any 2026 prop price from the paid history, was compared with a result. Jack asked for it on 2026-12-27. **The final test runs first and doesn't change.**

**What was seen.** `rain-totals.md`, beside AW-1, on 2023–24: passing unders +16.9% (+0.1 to +33.8, 174 bets), rushing unders +15.5% (+5.4 to +25.2, 241 bets), receiving unders +3.2% (−3.8 to +10.5, 935 bets), when the forecast the day before gave 50% or more rain.
These are the best two of nine cuts, so they will shrink. Rain unders on game totals passed on 26 seasons (AW-1).

**BE-1.** Games with AW-1's rain flag (50% or more, 35°F or warmer, the same archive and lead time), 2025 and 2026 through week 18. The code of `run_rain_prices.player_unders` unchanged: six hours before kickoff, one bet per player and stat, the highest line on Jack's five books, ties by price.
**Passing and rushing stats together,** as those two groups are defined there. It passes if the lower 95% limit of profit per unit is above zero.

**Beside it, never claimed:** passing, rushing and receiving apart; each season; dry games; value at Pinnacle's last price.

**Power.** About 50 rain games, so perhaps 400 bets and a range of ±10 to 12 points. It passes most of the time only if the true profit is near +15%; at +5% it passes about 1 time in 7. A miss says little.

**What a pass allows.** A paper rule for 2027. Nothing else.

## Addendum BF (2026-12-27): MS-154 teams that recently fell short of the market's expectations, 1999–2024

Committed before the measure was computed. From the second paper search: in 20 soccer leagues, teams that had done worse than their odds were underpriced afterward (Wheatcroft 2020). Only the last-game version has been tried here, among the factory's rules, on fewer seasons.

**Data.** nflverse closing spreads and results, regular seasons 1999–2024 and their playoffs. A labeled closing benchmark: no time stamps, and no opening prices.

**The measure.** For each team before each game: the average of its margin against the closing spread over its last 8 games that season, with at least 4 played.

**BF-1.** In every game where the two averages differ by **5 points or more**, take the team with the lower average at the closing spread, at the listed price, or −110 where none is listed. It holds if the lower 97.5% limit of profit per unit is above zero, resampling games.

**Beside it, never claimed:** gaps of 3 and 7 points; 1999–2011 against 2012–2024; points against the spread; the same games by over and under with totals in place of spreads.

**Power.** Perhaps 2,000 bets, so a range of about ±5 points: only an effect of 5% or more would be found. A null is expected, because a close is hard to beat.

## Addendum BG (2026-12-27): MS-159 two public first-touchdown bettors, short first-touchdown prices, and the first-team-touchdown market

Committed before the code. Jack asked for a second public account to be studied and compared with the first (ADR-153). **The final test runs first and doesn't change.**

**What was seen** (exploratory, about 60 cuts of opened 2023–24 prices, plus both accounts' own posted odds and public results through 2026):

- AR-2's rule did better at +1000 or shorter: +34% (+7 to +62) on 465 bets, both seasons positive, and similar at every cutoff from +800 to +1400. At longer prices it made about +9%.
- The frozen fair price understates favorites: the logit slope is 1.19 to 1.22 in both seasons and at every look, where 1 would be right.
- The second account's 2026 profit came from "first team touchdown" bets, where the player needs only his own team's first touchdown. The data source doesn't sell that market.

**BG-1, short first-touchdown prices, sealed seasons.** AR-2's bets exactly as the final test makes and settles them, 2025 and 2026 through week 18, keeping those priced 11.0 (+1000) or shorter. It passes if the lower 95% limit of profit per unit, resampling games, is above zero. `--final` runs once, after the final test.

**Beside it, never claimed:** longer prices, each season, value at Pinnacle's last price.

**Power.** About 450 bets with a standard error near 13 points. It passes about half the time if the true profit is +20%, and 1 time in 5 at +10%. A miss says little.

**What a pass allows.** A paper rule for 2027. Nothing else.

**BG-2, a fair price for a team's first touchdown (development on 2023–24, no claim).** Pinnacle's anytime price gives each player's touchdown rate, as in AQ. Pinnacle's total and spread give the team's expected points, and the frozen touchdowns-per-point its touchdown rate t. The chance is rate ÷ t × (1 − e^−t), corrected in one of two ways fitted on the other season at the last look: a scale, or a logit line. The one with the lower held-out log loss is kept.
Usable if touchdowns over expected is within AQ's limits. If so, it is fitted on both seasons, frozen, and shown to the owner as a number to compare with a price seen in an app. It says nothing about whether any book's price is good, because no price history exists.

**BG-3, prices seen (a log, no claim).** First-team-touchdown prices the owner reads in an app are saved with the fair chance at that time and, later, the result. Read after the Super Bowl, as counts and averages only.

## Addendum BI (2026-12-29): MS-163 do the boost finder's top touchdown choices score as often as it says? 2023–2024

Committed before the finder's choices were joined to a result. A check of a tool on opened seasons, not a claim. **It reads nothing from 2025 or 2026.**

**Why.** The boost finder (ADR-171) ranks bets by the gap between a book's price and Pinnacle's fair chance. The largest gaps are partly the fair chance's own mistakes, so the choices may score less often than shown. Anytime touchdowns are right on average for all listed players, by construction (`touchdown_rule.json` was fitted on these seasons). That says nothing about the top of the list.

**The choices.** Paid anytime-touchdown prices, regular seasons and playoffs. For each Eastern day and each of DraftKings and FanDuel apart, the finder's rule as built: Pinnacle posts yes and no with a margin of at most 15%; a chance of at least 10%; the book's price at most 20% better than fair; ranked by average profit with the boost. Each game is read at one look before its own kickoff: 1.5 hours is the main one. The share of Pinnacle's margin on "yes" is fitted on the other season. Players without an offensive snap are void and left out after the choice.

**BI-1, the measure.** Touchdowns divided by expected touchdowns, for the top five choices per day and book at a 25% boost, both books together, resampling games.

**The correction, fixed now.** If BI-1's value is below 1, every anytime-touchdown chance in the finder is multiplied by it, rounded to 0.01, whether or not the interval includes 1. If it is 1 or more, nothing changes: the finder doesn't raise chances. Other markets have no such check and get no correction; the page says so.
As a check on the correction itself, the value from each season is applied to the other.

**Beside it, never claimed:** what a 20%, 25%, 30% and 50% boost returned per dollar staked on the top choice and on the top three and five per day, each book apart and together, ranked with that boost and with the correction applied; the ratio for each book, season, look (24, 6, 1.5 and 0.25 hours), band of chance and band of gap; the sanity limit at 10% and 30%.

**Power.** About 90 days, two books and five choices: roughly 800 bets, often the same player at both books, so an error near 8% on the ratio. A shortfall under about 15% can't be told from luck, which is why the correction doesn't wait for significance.

## Addendum BH (2026-12-29): MS-164 prices 3% or more better than Pinnacle's, on the sealed 2025 season

**Withdrawn on 2026-12-29, before it ran and before any 2025 game price was compared with a close or a result.** Its 15-minute wait threw away the most valuable prices, and its value was too high. Addendum BJ replaces it and is the only test of 2025's game-line prices. The rest of this addendum is kept as written.

Committed before the code and before any 2025 game price was compared with a close or a result. Jack asked for it on 2026-12-29. **The existing final tests run first and don't change.**

**What was seen.** AK-1, the same rule at 1%, failed on 2023–24 and stays failed. Its reports listed a 3% cutoff, never claimed: +1.67% on 2020–22 and +1.23% on 2023–24. An exploratory look on 2026-12-29, 2020–24 at Jack's five books, gave the numbers below: value at Pinnacle's exact close, 95% ranges.

- All 3% prices still there at the next snapshot: +1.2% (+0.4 to +2.1), 373 prices. Found 3 to 7 days out +0.4%, 1 to 3 days +3.3%, in the last day +3.0%. Moneylines +2.6%.
- In the last 3 days and at Pinnacle's exact line: +4.4% (+2.6 to +6.4) on 66 that lasted, +1.2% (−0.3 to +2.6) on 109 that were gone by the next snapshot.

The timing, line and lasting cuts were chosen after seeing them, so they flatter. That is why the test takes every lasting 3% price and not the best-looking group.

**A price** is Addendum AK's good price with two changes: worth **3% to 10%** at Pinnacle's fair price, and only at DraftKings, FanDuel, BetMGM, Caesars and Hard Rock. Odds −200 to +200, within 3 points of Pinnacle's line, both quotes updated in the last 20 minutes, 7 days to 1 hour before kickoff.
It counts when the same line and price are still there and still worth 3% at the next snapshot (at most 20 minutes later). One per game, market and side: the first, at the best-valued book. `good_prices.positions` unchanged.

**The value** is AK's exact value: Pinnacle's no-vig price at the bet's own line 15 minutes before kickoff, from its main and alternate lines. Prices without one are counted and left out.

**BH-1 (the only claim).** All games of the 2025 season, playoffs included. It passes if the lower 95% limit of the mean exact value is above zero, resampling games (5,000 draws, seed 2026). Otherwise it is **not proven**.

**When.** `--final` refuses until the final test, its follow-ups, the next tests, the rain unders and the short first touchdowns have each written their record, and it runs once. `--rehearse` reads 2020–24 only, at any time.

**Beside it, never claimed:**

- days to kickoff: under 1, 1 to 3, 3 to 7
- moneylines, against spreads and totals
- Pinnacle's exact line, or another
- the first 3% price seen on each game, market and side, by whether it lasted to the next snapshot. A price with no snapshot in the next 20 minutes is left out
- the phone alert's own kind: lasted, exact line, within 3 days
- **who moved.** Between the last snapshot before the price first showed 3% (at most 20 minutes earlier) and that one: Pinnacle's line or price changed and the book's didn't, the book's changed and Pinnacle's didn't, both, or unknown
- the converted value and actual results

**Power.** About 90 prices with an exact close are expected. With the spread seen on 2020–24 the standard error is near 0.9 points, so it passes about 1 time in 4 if the true value is +1.2%, and 4 times in 5 only from about +2.5%. **"Not proven" is the likely answer, and it would not show that the value is zero.**

**What it can't see.** Stake limits, refused bets, how late a book's app is, and exchanges, whose fees aren't counted.

**What a pass allows.** The page and the alerts may say the 3% rule held on a sealed season. No stake: that is Jack's separate decision. A miss leaves them labeled unproven.

## Addendum BJ (2026-12-29): MS-168 what a price is really worth in the last 3 days, tested once on 2025

Committed before any 2025 game price was compared with a close or a result. Jack asked for alerts on value that holds up, sent at once, and approved this test and its timing on 2026-12-29.

**Why.** A price's gap to Pinnacle overstates its value. On 2020–24, prices 3% or more better than Pinnacle's were worth +0.1% at the close when first seen. The biggest gaps are partly Pinnacle's own error, or a move about to come. BH's cure was to wait 15 minutes. That also threw away the best prices: in the last 3 days of 2023–24, those whose book then changed its price were worth +3.0%, and those Pinnacle moved toward −1.6%.

**The value** (`real_value.py`). Everything is linear and uses only what was known at the snapshot.

1. **A corrected fair price.** A regression of Pinnacle's last price before kickoff, at its line now, on seven differences from its price now: the book's own fair price, the average of the other sportsbooks, the average of BetOnline and LowVig, Pinnacle's moves over about 15 minutes, 1 hour and 24 hours, and the book's own move since the last snapshot. Fitted apart for each market and for under a day and 1 to 3 days before kickoff.
2. **What such prices were worth.** A ridge regression of the converted value at Pinnacle's close, for prices at least 0.5% good after step 1, on the corrected value, the raw value, the same seven differences and the market.

**The rule.** At each snapshot from 3 days to 1 hour before kickoff, at DraftKings, FanDuel, BetMGM, Caesars and Hard Rock, a price counts when step 2 predicts **1% or more**. Odds −200 to +200, within 3 points of Pinnacle's line, both quotes updated in the last 20 minutes, and neither value above 10%. **Nothing waits:** the first such moment counts, once per game, market and side, at the best such book.

**What was seen.** 2020–24, in several versions on 2026-12-29: with trees instead of ridge, without each group of inputs, with and without earlier days, at cutoffs of 0.5% to 3%. All of the last-3-day versions were positive in 2023–24. The one kept gave, each season priced from earlier ones only, **+1.47% (+0.81 to +2.11) on 253 prices, predicted +1.58%** (`reports/real-value-rehearsal.md`). It was chosen after seeing these, so expect less. Prices 3 to 7 days out were worth about nothing in 2023–24 and aren't in the rule.

**Frozen.** `--freeze` fits both steps on 2020–24 and writes `real_value_rule.json`, committed before `--final`.

**BJ-1 (the only claim).** All games of the 2025 season, playoffs included. The value is Pinnacle's no-vig price at the alert's own line 15 minutes before kickoff, from its main and alternate lines (AK's exact value). Prices without one are counted and left out. **It passes if the lower 95% limit of the mean exact value is above zero,** resampling games (5,000 draws, seed 2026). Otherwise it is not proven. It runs once.

**Coverage, checked before the run by book names and times only:** LowVig is in the files for 2020–22 only, so from 2023 on, 2025 included, BetOnline is the only one of the two. All five books, Pinnacle and BetOnline are in at least 93% of 2025's snapshots. The code and the frozen rule are unchanged.

**Beside it, never claimed:** the predicted value, prices gone or still there at the next snapshot, market, time to kickoff, predicted value, raw value, book, the converted value and actual results.

**Order.** It runs before the final test (Addendum AR) and the tests that follow it, which until now opened 2025 first. Their rules are committed and frozen, none of them reads a number from this one, and none changes whatever it shows.

**Power.** About 125 prices are expected, with a standard error near 0.47 points. It passes about 9 times in 10 if the true value is +1.5%, and 6 times in 10 if it is +1.0%.

**What it can't see.** Stake limits, refused bets, how late a book's app is, and what happens between 15-minute snapshots. About 4 in 10 alerts were gone at the next snapshot, and those were worth more, so a slow bettor earns less than the test shows. Value at the close is an estimate of profit; actual results are too noisy to confirm it in one season.

**What a pass allows.** The page and the alerts may show the predicted value and say that it held on a sealed season. No stake: that is Jack's separate decision. A miss leaves them labeled unproven, and the rule isn't adjusted and rerun on 2025.

**Result (2026-12-29).** BJ-1 passed: +1.58% per unit (+0.49 to +2.66) on 128 prices with an exact close, against +1.51% predicted (`reports/real-value.md`). Unlike 2020–24, prices gone by the next snapshot weren't worth more than those still there (+0.98% against +1.84%, a difference within noise).

## Addendum BK (2026-12-30): MS-169 the same corrected value, earlier in the week and at longer odds, tested once on 2025

Committed before the test's code, and before any 2025 price outside BJ-1's range was compared with a close or a result.

**Why.** BJ-1's rule looks only at the last 3 days and at odds from −200 to +200. Jack asked whether that misses value, such as a moneyline at +215 four days out, and whether early prices should count only when the value is large.

**The rule.** BJ's frozen `real_value_rule.json`, with no number refitted, at the same five books and with BJ's other conditions (kickoff at least 1 hour away, quotes updated in the last 20 minutes, within 3 points of Pinnacle's line, no value above 10%). It may also count:

- **A. Longer odds:** the last 3 days, odds beyond −200 or +200 and up to −400 or +400, predicted value **1% or more**.
- **B. Early prices:** more than 3 and up to 7 days before kickoff, odds −200 to +200, predicted value **2% or more**. They use the rule's weights for 1 to 3 days.

The first such moment counts, once per game, market and side, BJ-1's own alerts included, at the best such book. **New alerts** are those of kind A or B.

**What was seen, on 2020–24 only (2026-12-30).** About 50 versions: early prices by predicted value (0.5% to 5%), by plain gap to Pinnacle (1% to 5%), with their own fitted weights and with the live rule's, by season, market, book and day; cutoffs of 0% to 2% in the last 3 days; odds to 400; two more books; without FanDuel. In short:

- With their own fitted weights, early prices were worth about nothing in 2023–24. A plain gap of 5% early was worth less than one of 1%.
- With the live rule's weights and a 2% bar they were positive. A 3% bar was no better in 2023–24.
- A lower cutoff in the last 3 days added alerts but no total profit over five seasons.
- **The rule above, in 2023–24, each season priced from earlier ones only: new alerts +1.28% (+0.03 to +2.58), 195 prices, predicted +2.32%** (`reports/wider-value-rehearsal.md`). Each season priced from the other four: +2.11% (+1.34 to +2.93), 541 prices, positive in all five. _(Corrected 2026-12-30, before the 2025 run: the first version said +1.05% on 231 and +1.97% on 625, which wrongly counted early prices at longer odds. The rule itself is unchanged.)_

It was chosen after seeing these, so expect less than they show, and less than it predicts.

**The claims,** on all games of the 2025 season, playoffs included. The value is BJ's: Pinnacle's no-vig price at the alert's own line 15 minutes before kickoff. Prices without one are counted and left out. 95% intervals, resampling games (5,000 draws, seed 2026).

1. **BK-1:** the mean value of the new alerts. It passes if the lower limit is above zero.
2. **BK-2 (kind A) and BK-3 (kind B),** each the same way, and claimed only if BK-1 passes.

It runs once. **Beside them, never claimed:** both kinds by market, book and time, the whole rule with BJ-1's alerts, prices gone or still there at the next snapshot, converted values and actual results.

**Power.** About 100 to 125 new alerts, standard error near 0.85 points. If their true value is +1.2%, BK-1 passes about 3 times in 10; at +2%, about 6 in 10. So a miss would be weak evidence against the rule, and is likely even if the rule is good.

**What a pass allows.** The page and the alerts may include the new kinds, with their own measured value, except a kind whose own mean is below zero. A miss leaves the alerts as they are. The rule isn't changed and rerun on 2025. Later evidence, from 2026's prices or the live record, needs its own registration and must count this look.

**What it can't see.** As in BJ: limits, refused bets and how late an app is. Limits are usually lower early in the week, and a bet placed 6 days out ties up its stake for longer.

**Order.** Like BJ-1, it opens some 2025 game prices before the final test (Addendum AR). Those rules are frozen and none reads a number from this one.

**Result (2026-12-30).** BK-1 missed: −0.07% per unit (−2.13 to +1.88) on 108 prices with an exact close, against +2.28% predicted (`reports/wider-value.md`). Longer odds were worth −2.90% (−7.16 to +0.63, 37 prices) and early prices +1.41% (−0.66 to +3.55, 71 prices). Neither is claimed, and the alerts stay as they are.

## Addendum BL (2026-12-30): MS-170 the corrected value at every Arizona book, longer odds and early prices, tested once on 2026

Committed before the test's code, before its prices were bought, and before any 2026 paid game price was compared with a close or a result.

**Why.** Jack asked for more books, longer odds and earlier prices in the list of prices worth more than they cost. BK tested the last two on 2025 and missed, with little power. 2026 is the only season left that no version of this rule has seen.

**The rule.** BJ's frozen `real_value_rule.json`, with no number refitted, and BJ's other conditions. Inputs come from the nine feeds the live checker reads, and no others. Besides BJ's own alerts it counts:

- **A. Longer odds:** the last 3 days, odds beyond ±200 and up to ±400, predicted value **1% or more**.
- **B. Early prices:** more than 3 and up to 7 days before kickoff, odds within ±200, predicted value **2% or more**.
- **C. Other Arizona sportsbooks:** BetRivers, theScore Bet, Bally Bet and Fanatics, under BJ's rule and under A and B. A book is priced as one of the five would be; it isn't an input unless the live checker already reads it.

The first such moment counts, once per game, market and side, at the best such book. **New alerts** are those BJ's rule couldn't have sent at that moment: kind A or B at any of the nine books, or any alert at a kind C book. An alert at a kind C book under A or B belongs to C.

**What was seen, on 2020–24 only (2026-12-30), each season priced from the other four.** Seven books, without Bally and Fanatics, which have no history there:

|                  | New alerts' exact value             | All alerts                 | BJ's rule alone            |
| ---------------- | ----------------------------------- | -------------------------- | -------------------------- |
| All five seasons | +1.93% (+1.36 to +2.50), 809 prices | +1.74%, about 386 a season | +1.57%, about 222 a season |
| 2020, 2021, 2022 | +1.89%, +2.84%, +2.39%              |                            |                            |
| 2023, 2024       | +1.15%, +1.77%                      |                            |                            |

Also seen: odds from −500 to +500 in nine bands (−500 to −300 was worth nothing); early cutoffs of 1% to 3%, by day, market and season; five refits of step 2 on wider prices (no clear gain, so none is used); each book alone. Counting only sides that BJ's rule never alerts at any time, long odds were worth +1.8% (+0.7 to +2.9), early prices +0.5% (−0.5 to +1.5) and the two extra books +0.7% (−0.2 to +1.5). **So early prices and more books mostly get the same sides sooner or cheaper, and add few new ones.** All of this shaped the rule, so expect about +1.0% to +1.5%.

**The data.** 2026 game lines every 15 minutes from the paid history, as in 2020–25, with the other books in a second pull. Games of weeks 1 to 17. Until now 2026 was bought hourly, which lacks two of the rule's inputs. Bought when the plan's credits renew, about 715,000 credits, inside the 7,000,000 already approved for the month. If a book is missing from the history for part of the season, it is counted for the rest.

**The claims.** The value is BJ's: Pinnacle's no-vig price at the alert's own line 15 minutes before kickoff, after which prices without one are counted and left out. 95% intervals, resampling games (5,000 draws, seed 2026).

1. **BL-1:** the mean value of all new alerts. It passes if the lower limit is above zero.
2. **BL-2 (A), BL-3 (B) and BL-4 (C),** each the same way, claimed only if BL-1 passes.

It runs once. **Beside them, never claimed:** BJ's own alerts on 2026, which are a second season for the live rule; both together, in units a season; market, book and days before kickoff; ProphetX and Kalshi after fees, valued the same way but kept out of every row above; converted values; actual results.

**Power.** About 180 to 220 new alerts, standard error near 0.6 points. BL-1 passes about 5 times in 10 at a true +1.2% and 7 in 10 at +1.5%.

**What a pass allows.** The page and the alerts may include the kinds whose own mean is above zero, each with its measured value. A miss leaves them out. Neither is rerun on 2026. BK's 2025 result is shown beside this one wherever either is quoted.

**What it can't see.** As in BJ and BK. Fanatics and Bally Bet can only be checked by their feeds, and a quote in the feed may not be the price in Arizona.

**Order.** It opens 2026 game lines before the final test (Addendum AR). Those rules are frozen, they are about player props and Monday totals, and none reads a number from this one. **It runs only after Jack approves opening 2026.**

## Addendum BQ (2026-12-31): MS-179 does the value rule do better on the side Pinnacle has moved toward? Tested once on 2026

Committed before 2026's 15-minute prices were bought, before the test's code, and before any 2026 paid game price was compared with a close or a result. Jack approved adding it to Addendum BL's one run.

**Why.** Following Pinnacle's move alone lost money (Addendum BN). Jack asked whether it helps when the price is also good. It is a second look at BL's alerts, not a new way to find prices.

**The move.** Pinnacle's no-vig chance at the alert, less its chance at its first price in our files, both at its line at the alert (BN's `moved_to`). Our files start 7 days before kickoff, so "first" is never the opening line. A side is **moved toward** when that difference favors it. No size is required and no number is fitted.

**What was seen, 2020–24 only (2026-12-31).** Every season priced from the other four, seven books, BL's rule:

| Alerts                                   | Exact value             | With an exact close | Units a season |
| ---------------------------------------- | ----------------------- | ------------------- | -------------- |
| All of BL's rule                         | +1.74% (+1.36 to +2.14) | 1,295               | 4.5            |
| At the alert, moved toward               | +1.83% (+1.35 to +2.37) | 874                 |                |
| At the alert, not moved toward           | +1.54% (+0.76 to +2.34) | 421                 |                |
| Alerting only while moved toward         | +1.97% (+1.50 to +2.48) | 949                 | 3.7            |
| **Moved toward, less not, at the alert** | +0.29 (−0.69 to +1.34)  |                     |                |

- **An earlier look was more flattering:** +1.71% against +0.25% at the five tested books, with step 1 fitted on fewer seasons for 2020–22. The fuller look above replaces it.
- In 2021, 2022 and 2023 the sides not moved toward did as well or better.
- Giving step 2 the move as one more input took BL's rule from +1.74% to +1.89%, and BJ's from +1.56% to +1.60%. In 2023–24 priced from earlier seasons only, neither way added more than 0.15 points.
- **So the likely answer is that it raises the value of each alert a little and loses more by sending fewer.**

**The claims.** BL's rule, feeds, books, seasons, value and bootstrap, unchanged. Weeks 1 to 17 of 2026.

1. **BQ-1:** the mean exact value of alerts sent only while the side is moved toward: the first moment both hold, once per game, market and side. It passes if the lower 95% limit is above zero.
2. **BQ-2:** among BL's own alerts, old kinds and new, moved toward less not moved toward. It passes if the lower 95% limit is above zero, and counts only if BQ-1 passes.

It runs once, with BL. **Beside them, never claimed:** units a season each way; the split by kind, market and book; and sides the rule predicts to be worth 0.5% to 1% that are moved toward (2020–24: +1.0% at the five books).

**Power.** BQ-1 rests on about 190 to 250 prices, with a standard error near 0.5 points: about 8 times in 10 at a true +1.5%. BQ-2's standard error is near 1.1 points, so it passes only about 1 time in 15 if the true gap is +0.3, and 1 in 4 at +1.5. **A miss on BQ-2 is the expected result, and doesn't show that the move is useless.**

**What a pass allows.** BQ-1 alone changes nothing: it could pass simply because the rule works. BQ-2 as well: alerts may be limited to sides moved toward, if that also earned more units. Otherwise the move stays what it is now, context on the game page. No change to BL's claims, and no rerun on 2026.

_(Note added 2026-12-31, before 2026's prices were bought: the seven-book tables here and in Addendum BL came from an exploration whose first step learned from all seven books. The frozen rule learned from the five, and so does the runner. Its rehearsal, `reports/every-book-rehearsal.md`, gives +1.95% on 792 new alerts, +1.78% on all 1,260, +1.99% on 922 while moved toward, and a gap of +0.19 (−0.79 to +1.24). No rule or claim changes.)_

## Addendum BU (2027-01-02): the sealed 2025–26 tests stop at week 17 instead of week 18

Committed before its code, and before any 2025 or 2026 player price, touchdown price or fantasy line was compared with a result or a later price. Jack approved it on 2027-01-02.

**What changes.** 2026 is tested through **week 17** (its last game is January 4, 2027) instead of week 18, in every test that shares the sealed player prices: AR-1, AR-2 and AZ-1; the follow-ups of Addenda AS, AU and AX; AV-1 and AV-3; BE-1; BG-1; BM-1; BS-1. Each may run once every game of weeks 1 to 17 is final and bought, from about January 5. 2025 stays whole, playoffs included.

**Why.** Waiting for week 18 adds 16 of 557 games (3%) and puts the answers after that week's games. Some teams also rest starters then, which makes its player props less like the rest of the season.

**What doesn't change.** Every rule, number, bar, order and interval. Each test still runs once. The stopping point is a date chosen before any result was seen, not a reply to one. **Week 18 and the playoffs of 2026 are never added to these tests afterward.** They stay unread, and could serve a later registered question.

**What it costs.** About 3% fewer bets, so intervals about 1.5% wider.

**Not affected:** Addenda BL and BQ (already weeks 1 to 17), AD-1, AE, AG and AH (after the Super Bowl), BT (its record goes on through January), and the free checks due after week 18.

## Addendum BT (2027-01-01): MS-185 a live record of fantasy picks and entries, January 2027

Committed before its code and before any look was stored. Jack approved it, one new table and at most 75,000 credits in January.

**Why.** Addendum BS looks twice a game, at Pinnacle alone. Apps should be easiest to beat when news breaks and they are slow to move, which needs frequent looks at several sharp books. No history can show that.

**The record.** PrizePicks, Underdog and Pick6, every hour from 48 to 6 hours before kickoff, then every 10 minutes, from week 17 until the credits or the paid plan end (January 22). Chances come from `fantasy_live` as it stood when this was committed (ADR-190): at least two sharp books, the middle chance, the app's multiplier, no chance under 30%.

- **A pick is kept** when its chance times its multiplier is at least 54.2%, what each pick of a six-pick flexible entry needs. From then on it is priced at every look, offered or not, so how long it lasted and its last chance before kickoff are known.
- **An entry** is two to six picks at one app, **one per game**, in the PrizePicks table of December 10, 2026: whichever size returns the most on average. It counts when that average is above zero. Picks in one game can move together, and the apps change the payout for them, so they are never combined. Flexible entries use standard-payout picks only. Arizona's tables for the other two apps aren't confirmed, so their entries are marked that way.

**What will be reported, once, after BS-1 has run.** Nothing here is opened before then.

1. Picks found a game, how long they lasted, and when before kickoff they appeared, by app and stat.
2. The chance when found against the chance at the last look before kickoff.
3. The share that won against the chance given, resampling games.
4. Entries: on how many looks one was worth more than it cost, and what one entry per app and day, the first found, returned.

**No claim.** About 40 games can't settle whether entries make money. This says whether the idea deserves a registered test next season, and whether alerts could arrive in time to be used. Alerts wait for evidence and Jack's yes.

**Amendment A (2027-01-01, before any stored look was read).** In Arizona, two sources say Underdog offers only entries that share a pool, so what one returns can't be worked out: its picks are still reported, its entries aren't. Pick6 entries are valued at two to four picks, the only sizes whose guaranteed payout was found. Every figure is also split into "more" and "less": on sportsbooks' lines in 2023 and 2024, "less" won about 2 points more often than "more" at the same stated chance.

## Addendum BS (2027-01-01): MS-183 fantasy apps' lines that differ from Pinnacle's, 2025–26

Committed before any line this test uses was bought, and before its code. Jack approved up to 115,000 credits.

**Why.** Addendum BR only counted a pick when Pinnacle's own line was the same or harder, which left 76 picks. A public account that says it has made money on these apps looks for lines that **differ** from the sportsbooks'. BR couldn't judge that.

**What was seen.** BR's 2024 lines, scored after its run with the gap between the two lines counted (a normal spread around Pinnacle's line, fitted on 2023 results):

- PrizePicks, worth 55% or more: 56.5% won (51.6 to 61.5) on 329 picks; 47.8% in weeks 1–9, 62.7% after. Receptions alone won 48.4% of 111.
- Underdog: 53.7% (46.4 to 61.0) on 162.

So 2024 can't confirm this, and isn't asked to. No 2025 or 2026 fantasy line has been read. One game of 2026 week 5, already open, was asked only whether lines carry a payout multiplier: Underdog's and Pick6's do, all standard; PrizePicks' don't say.

**The data.** PrizePicks, Underdog, Pick6, Dabble and ParlayPlay, 6 and 1.5 hours before kickoff, in the eight stats Pinnacle prices: receptions, receiving yards, rushing yards, rush attempts, passing yards, pass attempts, completions and passing touchdowns. 2025 with its playoffs, and 2026 through week 18. For 2024, the three passing stats BR didn't buy. Sides marked with a payout other than standard are dropped and counted.

**Part 1, development on 2023 and 2024 (no claim).**

- **The conversion.** For each stat, a normal spread or a count distribution around Pinnacle's line, whichever gives the lower log loss on 2023, moving Pinnacle's last price to its own earlier, different lines and scoring against results. Fitted on 2023 only.
- 2024 is a check that the chances are honest. A stat is dropped only if its 2024 picks won less than 50% **and** its conversion is off by more than 3 points.
- The result is written to `fantasy_rule.json`, committed, and never changed after.

**Part 2, the rule.** For each player and stat, each side, at each look: Pinnacle's no-vig chance, moved to the app's line. Both prices updated in the last 20 minutes. Gaps worth more than 10 points are treated as errors, counted and left out. **A pick counts at 55% or more,** the first such look, once per player and stat.

**BS-1 (the only claim), PrizePicks.** The share of picks that win, leaving out pushes and players who didn't play, less the 54.3% that five flexible picks need. It passes if the lower 95% limit is above zero, resampling games (5,000 draws, seed 2026).

**Beside it, never claimed:** the other four apps; each season; each stat and look; picks whose line is the same as Pinnacle's against those that differ; 54.3% to 55% and 57% or more; Pinnacle's chance at its last look; the return of five flexible and three all-must-win entries, as a range over weeks.

**When.** Once, after `run_final_test --final`, `run_follow_ups --final` and the other runs that use the same sealed player prices (ROADMAP MS-132). The code refuses earlier.

**Power.** At 2024's rate, with twice the stats, perhaps 1,000 picks over two seasons: a standard error of about 1.6 points. If the true rate is 56.5%, it passes only about 3 times in 10. A miss would not show there is no value.

**What it can't show.** The source calls these prices "indicative only". Whether an app takes the entry, changes the payout for picks that go together, or limits a winner isn't in the data. Touchdown picks have no history here. On 2027-01-01 PrizePicks' "no touchdown" picks carried their own lower payouts, so they don't follow this rule's table. A pass leads to a list on the owner's page only with Jack's yes.

**Amendment A (2027-01-02, before the code and before any 2025 or 2026 line was read).** It fills in what Part 1 and the rule left open.

- **Weeks:** 2026 through week 17 (Addendum BU).
- **The two shapes.** Around Pinnacle's last line and no-vig chance, a player's result is either normal, with a spread of a × line^b, or a negative binomial count, whose mean is set so that its chance above the line is Pinnacle's. Each stat's spread, or its count's dispersion, is the one that makes the 2023 results most likely. The shape is then the one with the lower log loss at Pinnacle's own earlier lines of 2023 that differ from its last. Ties, or fewer than 100 such lines, go to the normal. A whole-number line is a push when hit, so chances there leave pushes out.
- **The chance at the app's line** is Pinnacle's own when the lines are the same. Pinnacle's line is its evenest one at that look.
- **A gap worth more than 10 points** is a difference of more than 0.10 between Pinnacle's chance at its own line and the chance at the app's.
- **PrizePicks' one-sided lines are left out and counted.** On 2027-01-01 the app's lines offered only one way carried their own payouts, which the feed doesn't show. So a PrizePicks line counts only when both "more" and "less" are posted. Two different lines for one player and stat at one look are ambiguous and left out, as in Addendum BR.
- **The 2024 check** uses PrizePicks' and Underdog's lines: BR's four stats and the three bought since. Rush attempts weren't bought for 2024, so that stat is kept unchecked and shown apart.
- **Rush attempts only on the same line (added 2027-01-02, after part 1 had run on 2023–24 and before any 2025 or 2026 line was read).** Pinnacle priced them 8 times in those two seasons, so no shape can be fitted. A rush-attempts line counts only where it equals Pinnacle's, and a last look at another line has no chance shown.
- **"Off by more than 3 points"** is read on Pinnacle's own moved lines of 2024: the likelier side's average chance against the share it won.
- **Names** are checked before the run, as in Addendum AR: more than 1% of picks on names that are on no roster stops it until they are fixed.
- **Beside it, one more split:** "more" against "less". On sportsbooks' lines in 2023 and 2024, "less" won about 2 points more often at the same stated chance. It is shown, never claimed, and doesn't change the rule.

## Addendum BR (2026-12-31): MS-180 do PrizePicks' lines lag far enough behind Pinnacle's? 2024

Committed before any PrizePicks price was bought and before the test's code. Jack approved up to 23,000 credits. Whether the source has PrizePicks at all was checked on two 2024 dates (Addendum BP); no line was read.

**Why.** PrizePicks pays a fixed table, whatever the pick. Five or six flexible picks break even when each wins 54.3% or 54.2%, and three all-must-win picks at 55.0% (`reports/fantasy-apps.md`). A pick is only worth making if its line has fallen behind.

**The data.** PrizePicks' main lines from The Odds API for receptions, receiving yards, rushing yards and passing yards, 6 and 1.5 hours before each 2024 game, playoffs included. History starts at some unknown date in 2024; games before it are counted as missing. Its "demon" and "goblin" lines are separate markets and aren't bought. The same request returns Underdog's lines at no extra cost; they are shown beside, because its payouts in Arizona aren't confirmed. Pinnacle's prices at the same two looks, and results, are already ours.

**The rule.** For each player and stat, each side, at each look:

- Pinnacle's no-vig chance (two-sided, as in Addendum AL) at **its own line** when that line is the same as PrizePicks' or harder for that side (at or above it for more, at or below it for less). So the chance is never overstated by a conversion, only understated.
- Both prices updated in the last 20 minutes.
- **A pick counts when that chance is 55% or more.** The first such look, once per player and stat. If both sides qualify it is an error and neither counts.

**BR-1 (the only claim).** The share of picks that win, leaving out pushes, less 54.3%. It passes if the lower 95% limit is above zero, resampling games (5,000 draws, seed 2026).

**Beside it, never claimed:** how often the two lines differ, by how much and for how long; the same at 54.3% to 55% and at 57% or more; by stat and look; Pinnacle's chance at its last look; picks per week; and the average return of five flexible picks from different games drawn from the same week, from the payout table.

**What it can't show.** 2024 has been used for many props questions, so a pass is a lead, not proof: it would need 2025–26, which stay sealed, and Jack's yes. The Odds API calls fantasy prices "indicative only". Whether PrizePicks changes a payout or refuses an entry isn't in the data, and picks from one game are linked.

**Power.** Unknown until the lines are read. With 1,000 picks the standard error is about 1.6 points, so a true 57.5% would pass about half the time.

## Addendum BN (2026-12-31): MS-175 the side Pinnacle has moved toward by noon on game day, 2020–2024

Committed before the code, and before any lean was counted or compared with a close or a result.

**Why.** A public account lists, around noon Eastern, the sides Pinnacle has moved toward since opening ("leans"), and says which moves held and which other books followed. Jack asked whether that is worth using. This is one fair test of its rule. Nothing is tuned.

**What was seen.**

- **The account's own tables:** all steady leans over five weeks of 2026, every sport, −4.5% on about 2,050; with a public-betting label +4.0%; with 4 to 7 other books agreeing as well, +10.5% on 192, and −0.3% in the last 11 days. It changed which plays it posts at least four times.
- **Our own AC-2** (weeks 1–9 of 2026): following a quick Pinnacle move was worth −0.30% (−0.89 to +0.31) at the close.
- **These same seasons, 2020–24, have been read many times.** Addendum BJ's rule was fitted on them and already uses Pinnacle's moves over 15 minutes, 1 hour and 24 hours. Prices Pinnacle had just moved toward were worth −1.6% in one look at 2023–24, for prices already 3% better than Pinnacle's. The move since the first stored price, read at noon, has not been looked at.
- **Checked today, names and times only:** 1,408 games, 15 of which kick off before noon Eastern. The other 1,393 all have a Pinnacle look within 20 minutes before noon. Circa was asked for in 2023–24, but the files hold no Circa price.

**The rule.** For each game and market (spread, total, moneyline):

1. **First stored price.** Pinnacle's first two-sided price in our files. They start at most 7 days before kickoff, so **this is not the opening line**, and moves before it can't be seen.
2. **The noon look.** The latest stored Pinnacle look at or before noon Eastern on the day of the game. **Games that kick off at or before noon** (mostly 9:30 am games abroad) are read 2 hours before kickoff instead. The look must be at most 20 minutes old, with a price updated in the 20 minutes before it. Otherwise the game is counted and left out.
3. **The move.** Pinnacle's no-vig chance (Shin's method) at any earlier look is moved to its line at the noon look with the repo's converter (`good_prices.Converter`, built from earlier seasons only). So a move across points and a move in price are in the same unit: percentage points of chance for the bet as it stands at noon.
4. **A lean** is the side whose chance is higher at noon than at the first stored price, **by any amount**. If the two are the same, there is no lean and no bet.
5. **Steady:** at no stored look between the two was the leaning side the other one. A partial pullback, or a return to exactly the first price, is still steady.
6. **The bet:** the leaned side at the noon look, at DraftKings, FanDuel, BetMGM, Caesars or Hard Rock, updated in the last 20 minutes, within 3 points of Pinnacle's line. The best price is the one worth most at Pinnacle's noon price. Ties go to the first book by name. A price worth more than 10% is treated as an error, counted, and passed over for the next best. There is no other limit on odds or value.

One bet at most per game and market.

**What is theirs and what is ours.** The account gives no cutoffs and says its exact formula isn't disclosed.

- **Theirs:** the noon reading, and "a couple of hours" before kickoff for earlier games; a lean as Pinnacle's move in line and price since the open; steady as a lean that never flipped; other books having followed, grouped as 4 to 7 books.
- **Ours, the simplest reading:** any move counts; 2 hours for "a couple"; the first stored price in place of the open; how a line move is compared with a price move; Jack's five books; closing value as the judge; 4 or more books; and which books those are.
- **Not tested:** its strength labels, which have no published cutoffs, and its labels based on public betting, for which we have no data.
- No other versions will be tried.

**The value** is the expected profit per unit at Pinnacle's no-vig last pregame price: its last stored look before kickoff (at most 2 hours before), moved to the bet's own line if the line differs (`good_prices.settle`, "converted"). It covers all five seasons. Pinnacle's own price at the exact line 15 minutes before kickoff is shown beside it. "Last pregame price" is not the closing line.

**BN-1 (the only claim).** The mean value of all steady leans, the three markets together. **It passes if the lower 95% limit is above zero,** resampling games (5,000 draws, seed 2026). Otherwise it is **not proven**.

**Beside it, never claimed.** Actual profit is always shown next to the value.

- **Others followed:** 4 or more US retail books moved the same way, by any amount, each since its own first stored price and measured at Pinnacle's noon line. The books are DraftKings, FanDuel, BetMGM, Caesars, BetRivers, Hard Rock, ESPN BET, PointsBet and Barstool, as stored each season. The rest: fewer than 4.
- **Other books lagging,** which is part of the published idea: Jack's best price is better than Pinnacle's no-vig price at noon, or isn't.
- By market, season and size of move (under 1.5 points, 1.5 to 3, 3 or more); leans that had flipped; moneylines from −200 to +200; games read before noon; the value at Pinnacle's noon price; and the other side of each steady lean.

**Circa agreeing can't be tested.** There is no Circa price for 2020–24, and no other book is put in its place.

**Checks on the method.** Lean directions dealt to the wrong games, within market and season (1,000 deals), must show only the cost of betting. A test changes every price after the noon look and must get the same bets.

**Power.** Perhaps 1,000 to 2,500 bets in about 1,000 games. With about 3% to 4% of noise a bet from decision to close, the standard error is near 0.1 to 0.15 points, so a true +0.5% would almost surely pass. Actual profit has a standard error of 2 to 3 points and can settle nothing.

**It runs once.** A second run refuses.

**What a pass allows.** Only a new registration on later games. These seasons are well used, 2025's prices at Jack's five are used up and 2026's are sealed. No alert, no stake and no filter on the site follow. **A miss** leaves Pinnacle's move on the site as context, with this result beside it, and the rule isn't adjusted and rerun.

**What it can't see.** Stake limits, refused bets, how late an app is, moves before the first stored price, and public betting.

**Result (2026-12-31).** BN-1 failed: −3.19% per unit (−3.40 to −2.99) on 1,328 steady leans in 810 games (`reports/pinnacle-leans.md`). Actual profit was −2.5% (−8.4 to +3.3). The other side of the same games was worth −3.09% (−3.32 to −2.86), and leans dealt to the wrong games −3.26%, so the direction of Pinnacle's move carried no measurable value by noon. With 4 or more books following it was −3.14% (−3.35 to −2.93).

## Addendum BO (2026-12-31): MS-176 live betting on game lines, and an averaged sharp price on game day, 2026

Committed before the code, before any in-play price was downloaded for this study, and before any gap was valued except in the one game named below. Jack asked whether live betting can add value. Addendum BL and the final test don't change.

**What was seen.**

- **One game's in-play moneyline** (Green Bay at Chicago, week 5, from a saved response). Prices 2% or more better than Pinnacle's lasted 5 to 12 seconds typically; 14 lasted 30 seconds across Jack's five books; Pinnacle was closed 45% of the time. That look shaped the 30-second wait.
- **The same game's timestamps**, prices not compared. A feed sends many lines at one instant, and Novig's sends only about every 200 seconds. **So a time is when the provider's collector heard a price, not when the book posted it.** Feeds spoke within the last 60 seconds this share of the game: Kalshi 100%, Caesars and ProphetX 94%, DraftKings 88%, FanDuel 83%, BetMGM 77%, Pinnacle 75%, Hard Rock 74%, Bookmaker.eu 34%, Novig 30%, Circa never.
- **2026 before kickoff** has been used by many studies (Addenda K, L, P, BA, BC and others), and Polymarket was seen to sit within 0.5 points of Pinnacle. No in-play price of any other game has been looked at. That game stays in weeks 1–9.

**Data.** OddsPapi's free history for finished 2026 games, main markets only: spread, total and moneyline for the whole game. Play times and halftime come from nflverse play-by-play (`time_of_day`). Weeks 1–9 explore. **Weeks 10–17 in play stay closed** until the one confirmation run; they aren't downloaded before it.

### Question 1: live betting (BO-1 and BO-2)

**In play** runs from 60 seconds after the opening kickoff to the last play. A line counts only if it has had an entry since that kickoff, so a price left over from before the game never does.

**Open and closed.** A price is open while both sides of that line are active at that book. When either side is switched off or missing, the line is closed: nothing is carried across, and what comes back is a new price. A feed that has said nothing about the game for 60 seconds is treated as closed until it speaks again. Pinnacle is held to the same rules.

**A gap** is a sportsbook price at odds from −200 to +200 worth **2% to 10%** at Pinnacle's no-vig chance (Shin) at exactly the same line, both open. The book's own two sides must add to 100% or more, and the line must agree in order with the book's other lines (the lake's coherence rule). Gaps above 10% are counted apart: they are mostly mistakes and leftovers.

**The wait.** The gap must stay a gap without a break for **30 seconds**, and the book's feed must have spoken in that time, so silence isn't read as a standing price. The bet is made at the end of the wait, at the price shown then.

**Counted once.** Per game, market and side, at the best-valued of the five books that qualify at that moment. The next can count no sooner than five minutes later.

**Its value** is the price times Pinnacle's no-vig chance at the same line **five minutes after the bet**, less one. If Pinnacle is closed then, the first moment it is open in the next five minutes is used. If there is none, the game's own result stands in, because that is unbiased while dropping the gap would not be. The share judged each way is reported. **Actual profit is reported beside the value**; a push is zero.

**Books.** Jack's five decide: DraftKings, FanDuel, BetMGM, Caesars and Hard Rock. Every other book is shown beside them. Exchanges are shown after fees as in Addendum K (Novig none, ProphetX 2% of winnings, Kalshi 7% × p(1 − p)), with the size shown, and never join the claim.

**BO-1, any time in play, and BO-2, halftime only** (from 30 seconds after the last play of the second quarter begins to the third-quarter kickoff, by the time of the bet), are judged apart. Each passes in weeks 10–17 if all of these hold:

1. the lower limit of the mean value's 95% interval is above zero, resampling games (5,000 draws, seed 2026)
2. mean actual profit is above zero
3. the lower limit is still above zero when **the book's clock is moved** by 10 seconds, or by that book's own measured lag if longer: the bet is made at the price its feed shows that much later, and is refused if the line has closed or the price is worse
4. at least 50 gaps in at least 25 games

**The clock check decides whether anything means anything.** A book's feed that runs behind Pinnacle's shows prices that were already gone, and makes profits that never existed. Each feed's lag is measured in weeks 1–9 two ways: how long after a scoring play it first moves or closes, against Pinnacle; and the shift at which its price changes line up best with Pinnacle's. The value is then shown with the book's clock moved from 60 seconds one way to 60 the other. If the value is gone within the size of the measured lag, the answer is that this feed can't show live value, whatever row 1 says.

**What a person could catch,** beside the claim and never part of it. The paid feed refreshes in-play prices about every 40 seconds. The same gaps are looked at only every 40 seconds; the person needs 15 seconds; the book holds the bet 8 seconds and refuses it if the price got worse or closed. Averaged over eight starting points.

**Also reported:** how many gaps last 10, 30, 60 and 120 seconds and their value at each; each book; each market; halftime and other breaks; the share of time Pinnacle and each book are closed; odds beyond ±200; gaps over 10%; the silence rule at 30 and 120 seconds; without BetMGM, whose feed misses many updates; exchanges.

**Checks.** The same bets with results from other games must show no profit, and the opposite side at the same moment must lose. A test cuts the data at the moment of the bet and must find the same bets.

**Going on.** Weeks 10–17 are worth opening only if weeks 1–9 meet rows 1 and 3. If weeks 1–9 point to a different rule, it is written as an amendment before those weeks are opened. Weeks 1–9 alone prove nothing.

**What it can't see.** Whether a book would have taken the bet, limits, the exact delay in the app, voided bets, and how late the provider's own collector was on a given day. So a pass would lead to a paper check on a live feed, not to alerts with stakes.

### Question 2: Pinnacle alone, or averaged with the exchanges, before kickoff (BO-3, weeks 1–9 only)

**The question.** On game day, is the average of Pinnacle's, Novig's and Kalshi's no-vig chances closer to the final market than Pinnacle's alone? **Main look: 3 hours before kickoff;** 6 and 1 hours beside it.

**The line** is Pinnacle's main line at that moment, for each game and market, when all three are open there. An exchange's chance is the middle of its two sides, before fees, and it counts only if they are within 10 points of each other.

**The target** leaves out every candidate. It is the average no-vig chance, at that same line, of the **other** books: DraftKings, FanDuel, Caesars, Hard Rock, Circa, Bookmaker.eu, BetRivers, bet365 and ProphetX, each at its last open price in the 15 minutes before kickoff, at least three of them. So neither side is favored by being its own target. Pinnacle's own last price and the three-way average's own last price are shown beside it, to show how much that would favor each.

**The measure** is the squared error in points, averaged over games and markets, Pinnacle's less the average's, with a 95% interval resampling games. The average is better if the interval is above zero. By market, by exchange, by hour, and log loss against actual results beside it. **Polymarket** (moneylines only) is compared the same way, for research on this computer and never on the site (ADR-102).

**What it allows.** Nothing changes from this alone: it is one half-season. A clear result would be written up as a rule to test on later games.

**Results, weeks 1–9 (2026-12-31).** BO-1: +3.6% (+1.8 to +5.4) on 4,534 gaps, +3.6% (+1.6 to +5.7) with the clocks moved. BO-2: +1.6% (−2.2 to +5.1) on 189. BO-1 meets rows 1 and 3, but **the registered check on other games' results failed** (+4.8%, where it must show no profit), so the result isn't accepted and weeks 10–17 stay closed.
Checks written afterward found that Pinnacle, not the book, usually stood apart from the market, and that some prices were leftovers in the feed (`reports/live-betting.md`). BO-3: the average was closer than Pinnacle alone by 0.13 squared points (+0.06 to +0.21) on 258 lines (`reports/sharp-average.md`).

## Addendum BP (2026-12-31): MS-177 boosted parlays: does the finder's estimate hold, and how do bets in one game move together?

Committed before the code and before any parlay or any pair of bets in one game was measured. Checks of a tool on opened seasons, not claims. **It reads no 2025 or 2026 price or result.**

**Why.** Jack asked which 1 to 4 bets a profit boost is worth the most on, and whether a same-game parlay's price is fair. Two things can be wrong. The finder picks the best-looking of about 90 prices, so its estimate may be too high, and a parlay multiplies that mistake. And bets in one game aren't independent, so their chances can't simply be multiplied.

**What was seen.** For the first question: the corrected value itself (Addenda BJ, BK, BL) was built and tried many times on 2020–24, always for prices worth 1% or more, never for the ordinary prices a boost can also go on, and never in a parlay. For the second: the projections and the touchdown model were chosen and scored on 2016–24 (Addenda AG, AT), one player at a time. How two results in one game move together was never measured here. That a quarterback's yards rise with his receivers' is common knowledge.

### BP-1. The finder across games, 2020–2024

**A leg** is a moneyline, spread or total at one book, as in BJ: 1 hour to 3 days before kickoff, odds −200 to +200, within 3 points of Pinnacle's line, both quotes updated in the last 20 minutes, no value above 10%. Its value is **the lower of** BJ's step 1 (the corrected fair price) and step 2 (what such prices were worth). Step 2 was fitted only on prices at least 0.5% good, so for the rest it can lower a value and never raise it. The chance follows from the value and the price.

**The choice.** On every Eastern day with at least three games, at the last snapshot 90 minutes or more before that day's first kickoff, at each of DraftKings, FanDuel, BetMGM, Caesars and Hard Rock apart: the 1, 2, 3 and 4 legs, one per game, with the highest average profit at a **25% boost** on winnings, no limit on winnings and no minimum odds. Both steps are fitted on the other four seasons.

**The measure.** For each number of legs: the predicted average profit per dollar, and the same bet's average profit with every leg's chance taken from Pinnacle's price 15 minutes before kickoff (its own price at that line, or its last main line converted). Beside it: actual results. 95% intervals, resampling days (5,000 draws, seed 2026).

**The correction, fixed now.** Take the legs of the 3-leg choices. If their mean predicted value is above their mean value at the close, every leg's value in the finder is lowered by the difference, rounded up to 0.1 points, whether or not the interval includes zero. Otherwise nothing changes: the finder never raises a value.

**Beside it, never claimed:** each season and book; boosts of 0% and 50%; legs valued by step 1 alone and by the plain gap to Pinnacle; the share of days on which fewer legs had the higher average, as predicted and at the close.

### BP-2. Bets in one game, 2018–2024

**Each leg's own chance** has to come from what was known before the game. No free source has past player prices, so this test makes its own, and says so:

- **Winner, spread, total:** nflverse's closing prices, without the margin. **Team points:** the points those lines imply, rounded to a half, with the chance from earlier seasons' misses.
- **Passing, rushing and receiving yards:** Addendum AG's projections with its settings, each season trained on the seasons before it, and the chance over a line from earlier games with a similar projection. Each player gets one line: 0.6, 0.9 or 1.25 times his projection, drawn at random (seed 2026) and rounded to a half. Players meet AG's minimum recent use. Rushing yards are running backs' only: a quarterback's runs are another kind of bet and stay unjudged. _(Clarified 2026-12-31, before any code ran.)_
- **Anytime touchdown:** Addendum AT's model, each season trained on the seasons before it. Only chances of 10% or more.
- Every kind of leg then gets one shift, so that its last 17 weeks of legs were right on average. It uses earlier weeks only.

A player who doesn't play voids the leg, as at a book: his legs are left out.

**How legs move together** is a normal copula: one correlation for each pair of kinds. The kinds are margin, total, team points, passing yards, receiving yards (projected 50 or more, or fewer), rushing yards, and a touchdown by a runner, a receiver or tight end, or a quarterback; for the same player, the same team or opponents; and margin with total is taken from the favorite's side. **They are fitted on 2018–2021 only** (touchdowns from 2019) and need at least 300 pairs. **They are checked on 2022–2024 and those same numbers go on the site. Nothing is refitted.**

**The check.** Every pair in each 2022–24 game, with every combination of sides (a touchdown only as "yes"). Pairs come in eight families:

1. the game's result, total and team points
2. a quarterback and his own receivers
3. a scorer and his team's result, points or the total
4. a runner and the same
5. a quarterback or receiver and the same
6. a scorer and yards by himself or a teammate
7. two scorers, teammates or opponents
8. any other two players' yards, and anything paired with an opponent's yards

**A family passes only if all three hold,** resampling games (5,000 draws, seed 2026):

- its log loss is better than multiplying the chances: the 95% interval of the difference is below zero
- **pairs that help each other** (the estimate is above the product): hits divided by expected hits is 0.95 to 1.05, and its 95% interval lies inside 0.90 to 1.10
- pairs that hurt each other: the same

**Three and four legs.** From kinds whose families passed, 30 slips of each size are drawn at random per game (seed 2026). Each size passes by the same three rules.

**What the site may do.** The slip check gives a fair price only when every pair on the slip is in a family that passed and its number of legs passed. Otherwise it says it can't judge that slip. Beside the fair price it shows a cautious one: the chance multiplied by the lower limit of its helping pairs' hits over expected, the lowest among the families on the slip, never above 1. **A slip counts as good value only at the cautious price.**

**Proof that it isn't fooling itself.** With each second leg taken from another game, the correlations must lose to multiplying, in every family that passed. A test shows that no chance uses a game from the same week or later.

**Beside it, never claimed:** each pair of kinds; the share of hits by fifths of the estimate; each season; the same check without the 17-week shift, and with a shift that makes each season right on average, which separates mistakes in the legs' own chances from mistakes in how they move together.

**Power.** About 850 games. Pairs in one game repeat the same players, so the error on hits over expected should be 2 to 4%. A family with few hits, such as two scorers, may miss the bar on noise alone; it then stays unjudged.

**What it can't see.** The closing line is a benchmark with no time stamp. Our own chances know less than a sportsbook's. When a player is simply better than our projection, his and his quarterback's yards both beat it, so correlations fitted here may be **a little too high** for use with market prices, which would make same-game slips look better than they are. No past same-game price is free, so what books charge for them isn't tested.

## Addendum BM (2026-12-31): MS-174 crossed prices against Pinnacle, tested once on 2025–26

Committed before the code, and before any 2025 price in these markets, or any 2026 price for them from the paid history, was compared with a result or a later price. **The final test (Addendum AR) and its follow-ups run first and don't change.** Jack approved the plan on 2026-12-31.

**Why.** A public teacher of this kind of betting takes a softer book's price when betting it _and_ a sharp book's opposite side would lock in a profit. It is a stricter form of "better than Pinnacle's fair price": the price must beat Pinnacle's margin too.

**The rule.** At one look, take a price on one side at one of Jack's books, and Pinnacle's own price on the **opposite** side: same game, market, player or team, and exact line, in the same snapshot.

- **Locked profit** = 1 ÷ (1/price + 1/opposite) − 1, both prices decimal. It must be **above 0 and at most 6%**. Exactly break-even is not crossed: anything up to 0.0001% counts as zero, because stored prices are rounded. A price above 6% is skipped as a likely mistake and the next one is used.
- **Books:** DraftKings, FanDuel, BetMGM, Caesars, Hard Rock (`small_markets.MINE`). Pinnacle is the only reference. It must post the opposite side; its own price on the same side isn't needed.
- **Odds:** decimal 1.5 to 5 (−200 to +400).
- **Quotes** at both books updated within 20 minutes of the snapshot, as in Addenda AL and AO.
- **Looks:** 48, 24, 12, 6, 1.5 and 0.25 hours before kickoff. Alternate lines, halves and team totals were bought at 24, 6 and 0.25 only, so they have three.
- **Markets, 16:** receptions; receiving, rushing and passing yards; rushing and passing attempts; completions; passing touchdowns; longest reception; anytime touchdown (yes or no); team totals; first-half spread, total and moneyline; alternate spreads and totals.
  First-touchdown and 2+ touchdown prices aren't included: Pinnacle posts one side only.
- **Once** per game, market, player or team, and side: the first look with a crossed price, then the largest locked profit, then the first book in alphabetical order, then the lower line. Nothing after that look is read.

**How a bet is judged.** _Value_ is the chance Pinnacle's price at the last look (0.25 hours) gives the bet's side, without its margin (Shin, both sides posted, margin up to 15%), times the price, minus 1. It covers bets made at the five earlier looks only. A bet made at the last look would be judged by the same snapshot that chose it.

1. **Same line still posted:** that line's price.
2. **The line moved:** Pinnacle's evenest line in that market is moved to the bet's line, as in the final test (`prop_gaps.moved`): the 2023–24 distribution of result ÷ Pinnacle's last line, for that market. The final test does this for the eight player stats.
   Here the same step also serves longest reception, team totals and the two totals markets. Spreads can't be divided, so they use result plus line, the distance from Pinnacle's last line, in the same way.
3. **No line to move** (anytime touchdown, first-half moneyline) and that price is gone, or **the whole market vanished** at Pinnacle: no value. These bets are counted, left out of the value, and kept in the profit.

_Actual profit_ covers every bet, the last look's included, as in Addenda AL and AO: a push returns the stake, and a player without an offensive snap is void. Void bets are left out of both measures.

**BM-1, the only claim.** 2025, playoffs included, and 2026 through week 18. It passes if both hold:

1. Mean value has a lower 95% limit above **+0.5%**.
2. Mean actual profit over all bets is above zero.

Intervals resample games, 5,000 draws, seed 2026. Anything else is **not proven**.

**When.** `run_crossed --final` runs once. It refuses until the final test, its follow-ups, the next tests, the rain unders and the short first touchdowns have each written their record, and refuses again once its own record exists. Names are treated as in Addendum AR: tags removed, compared with rosters by
name only (`--names`), and more than 1% unmatched stops the run. A season's looks that couldn't be bought are left out and counted.

**What was seen first, all on 2023–24.** An exploration on 2026-12-30, in a script that isn't in the repository. It scored six of the eight player stats, and value only where the exact line was still posted.

| 2023–24                         | Bets | Value (95%)                 | Actual profit (95%)          |
| ------------------------------- | ---- | --------------------------- | ---------------------------- |
| **Jack's five books**           | 878  | +3.1% (+2.5 to +3.7) on 424 | +7.6% (+0.6 to +14.8) on 812 |
| 2023                            | 486  | +3.4% (+2.7 to +4.1)        | +7.3% (−2.7 to +16.8)        |
| 2024                            | 392  | +2.8% (+1.8 to +3.7)        | +7.9% (−3.1 to +18.3)        |
| Seven US books                  | 1277 | +3.1% (+2.6 to +3.6)        | +7.0% (+0.8 to +12.8)        |
| 2%+ better than Pinnacle's fair | 8632 | +1.0% (+0.8 to +1.2)        | +2.7% (+0.3 to +5.0)         |

**What else was tried on those seasons,** so the row above was chosen among these and should shrink:

- **Do at least two other books agree the price is good?** Agreeing +3.2% value and −1.5% profit, not agreeing +2.2% and +10.5%. No filter is used.
- **BetOnline as the reference** where Pinnacle didn't also cross: +2.1% value, −0.8% profit. **Two soft books crossing each other:** −0.5% value. Neither is used.
- **Odds.** To +200: +2.6% value. +200 to +400: +7.1%. +400 to +1000: +20.1% value but −14.1% profit on 59 results. Over +1000: +121% value and −39.4% on 33. Longer odds are left out because their value and their results disagree.
- **The look it was first seen.** Value +1.7% at 48 hours, then +2.6%, +3.8%, +3.2% and +3.5%. The last look has no value and returned +1.5% on 268. All six stay.
- **Size of the locked profit, over against under, each book and each group.** Larger was better: +2.7% value up to 1%, +5.0% from 1 to 2%. Halves and team totals lost money on few bets. Nothing was dropped for that.
- **How long crosses last,** in 20 games of 2024 with 5-minute snapshots: 53% lasted 5 minutes, 44% 10, 11% 30.

Results and prices of these seasons were also read by Addenda AL, AO, AP, AQ, AR, AV and AZ. **BM-1's bets overlap AR-1's:** most crossed player stats are also at least 2% better than fair. If both pass, that is not two independent pieces of evidence.

**Still to come on 2023–24, before the final run, and unable to change the rule:** the same table in proper code and in a second, separate calculation; whether the value comes from a stale Pinnacle price, rounding, misaligned or double lines, one player or a few games; and value and profit without the last look.
If they show the exploration was wrong, that is reported here and in the results. The test still runs as written, or Jack withdraws it before it runs.

**Reported beside BM-1, never claimed:** odds longer than +400 (to +1000, and beyond); each book; each group of markets; each look; the seven US books; season, weeks 1–9 and later in 2026, playoffs; size of the locked profit; value on the exact line and on moved lines apart; profit without the last look;
bets whose price was still up at the next look; prices still crossed with exact American odds; how often the bets won against what Pinnacle's last price said; voids, vanished markets and unmatched names.

**Power (ADR-092).** The effect worth finding is +2% value: below that, limits and lost time eat it. About 850 bets are expected, 500 or more with a value, and the exploration's standard error was 0.3 points. The first condition passes almost surely at a true +2% and about 4 times in 10 at +1%.
A bet's profit has a standard deviation near 1.0, so its average has a standard error near 3.6 points: the second condition holds about 8 times in 10 if the true profit is +3%, and 9 in 10 at +5%. At a true profit of zero it still holds half the time, so **the first condition carries the test and the second is a check.**

**What it can't see.** Stake limits, which are low in these markets and lower for accounts that win; refused bets; whether the app showed the price; and what happens between looks. Pinnacle's own limits on props are low too, so its last price is a good yardstick, not a perfect one.

**What a pass allows.** Jack may decide on alerts and bet sizes for crossed prices. A miss keeps the live list marked "Not proven yet", and the rule isn't changed and rerun on these seasons.

**A separate question on 2026 weeks 1–9 only,** exploratory, with no claim: among prices crossed against Pinnacle, does an exchange price with real money behind it say more about Pinnacle's last price than Pinnacle's price alone? "With real money" means at least $250 at the top on the exchange's opposite side, at the bet's exact line, after fees.
The measure is the difference in value at Pinnacle's last price between crossed prices the exchange confirms (it also locks a profit) and those it doesn't, with $100 and $1,000 beside it. Week 10 on stays closed. Any rule from this needs its own addendum and its own unseen data.

### Amendment 1 to Addendum BM (2026-12-31, before any sealed price was opened)

The code and the first rehearsal on 2023–24 showed two gaps. Neither changes a bet that matters: 2 of 881 bets are touched by the first.

- **Doubled lines.** Pinnacle's feed sometimes lists one line twice at two prices in the same answer (about 0.2% of its lines). The first one listed counts, as the paid-history reader already does.
- **The exchange question needs other data.** The research lake has exchange sizes for game lines only: 65 crossed prices in weeks 1–9, 34 with a value, too few on one side to compare. The same free feed has exchange prices and sizes for player stats. They may be downloaded for weeks 1–9 and read at 24, 12, 6, 1.5 and 0.25 hours
  for the four stats we hold from that feed (receptions; receiving, rushing and passing yards). The measure and the $250 stay as registered. Week 10 on isn't downloaded.

## Addendum BV — Which book to trust on player stats (MS-186, 2027-01-02)

**Frozen on 2027-01-02, before any of the comparisons below were run. Exploratory, on 2023–24 only, which other tests have opened: nothing here is a claim.** Analysis, not betting advice.

**Why.** Every player-stat rule in this project measures a price against Pinnacle. A public chart from an odds-screen company (2027-01-01) says FanDuel moves before Pinnacle on US player props: FanDuel had already moved 56% of the time when half the books had, Pinnacle 38%. It covers 1,710 moves in three days, mostly basketball and hockey, timed by when each price reached that company's feed.
If it holds for the NFL, our rules may be using the wrong yardstick.

**Data.** The paid 2023–24 `props` pull (eight stats, six looks from 48 hours to 15 minutes) and the `minutes` pull (20 games of 2024, every 5 minutes for three hours). Quotes are read by `props_v2.quotes`: fresh within 20 minutes, both sides posted, margin removed the same way for every book. Books: Pinnacle and the seven retail books.

**Questions,** each at the exact same line, with 95% intervals that resample games (5,000 draws, seed 2026):

1. **Closer to what happened?** Log loss of each book's no-vig chance of the over, less Pinnacle's, on the props both price. Pushes and players who didn't play are left out. All looks together, then each look, season and stat.
2. **Who follows whom?** For Pinnacle and each other book, at consecutive looks with the line still posted at both: the share of the gap between them that each one closes by the next look (a slope through zero). The leader is the one that closes less.
3. **Who moves first?** In the 20 games with 5-minute looks: the public chart's own measure. A move is a no-vig change of at least 1 point within 30 minutes, in the same direction, at four or more books; the measure is how often each book had already moved when half of them had.
4. **Better together?** The weight on FanDuel, mixed with Pinnacle in log odds, that fits 2023 best, scored on 2024 and the other way round.
5. **Does it pay?** Prices from −200 to +200 at the other books on Jack's list (DraftKings, BetMGM, Caesars, Hard Rock), worth 2% to 10% more than fair, first time per player, stat and side, by four yardsticks: Pinnacle, FanDuel, the average of the two, and both agreeing. Actual profit, and value at the last look by the average of the two.
   For the same reason, FanDuel's own prices against Pinnacle, apart from the other four books'.

**What could follow.** Nothing changes in any registered test: AR, AX, BM, BS and the rest run as written. If FanDuel or the mix is clearly better, meaning question 1's or 4's interval leaves out zero **and** question 5's actual profit is higher than with Pinnacle in both seasons, a new rule may be registered for one run on sealed prices, with Jack's yes. Otherwise this is written down and closed.
Five questions, several books and four yardsticks: some differences will look large by luck.

## Addendum BW — Book limits, opposite moves, and who gets the ball first (MS-187, 2027-01-02)

**Frozen on 2027-01-02, before any of the numbers below were computed. Exploratory, on seasons other tests have opened (2023–24 prices, 2016–24 results): nothing here is a claim.** Analysis, not betting advice. Three questions raised by posts Jack shared. No registered test changes.

**A. What does losing a sportsbook cost?** Books limit accounts that keep beating the closing price, which is what the value rule does. On the live rule's 2023–24 alerts, each season priced from earlier ones (as in BJ's rehearsal), at Jack's five books:

1. Alerts, and their total value at Pinnacle's close in units, with all five books; without each one; and with each one alone.
2. How often another of the five also had the same side at a predicted 1% or more, or 0.5% or more, at the moment of the alert: the room to spread bets around.
3. The share of alerts that beat Pinnacle's last price, by market. It is what a book's risk team would see.

**B. Does a book moving against Pinnacle make a price better?** An odds tool sells this as its strongest signal. Prices the live rule's first step calls at least 0.5% good, 2020–24, each season's second step fitted on the other four, first look per game, market, side and group. Over the last 15 minutes, a move counts from 0.5 points of no-vig chance. Groups:
Pinnacle moved toward our side and the book moved away from it; Pinnacle moved toward our side and the book didn't move; only the book moved, away from it; neither. The measure is value at Pinnacle's close **less the value the rule already predicts**. The rule already sees both moves, so zero means nothing is missing.

**C. Can the opening kickoff be predicted, and do first-touchdown prices know?** A team that likes to receive gets the ball first almost every game, since most teams that win the toss defer.

1. Chance that the home team receives, from each team's own share of its last 16 games (regular season and playoffs, earlier games only, four games of 50% added to each, the two teams' log odds subtracted), on 2018–24 regular seasons. Log loss against 50%, and how often the forecast's favorite side did receive when it was at 60% or more and 70% or more.
2. How much more often the team that receives scores the first touchdown, among games of 2016–24 with one, adjusted for the closing spread by a logistic fit.
3. Real prices, 2023–24 (MS-134's data and its fair estimate fitted on the other season, "first, from anytime"): first touchdowns ÷ expected for players on teams forecast to receive at 60% or more, at 40% or less, and between; then the same by who did receive, which is hindsight and only shows the most there is to gain.
   Then profit at the best of the five books at the first look, for every listed player, and for MS-134's own bets worth 5% to 30%, in the same three groups.

**D. Are second backs and third receivers underpriced to score?** Same prices. Within a team and position, players are ranked by Pinnacle's anytime chance at that look. Touchdowns ÷ expected, and profit on every listed player at the best of the five books at the first look, for first, second and third or lower backs; first, second and third or lower receivers; tight ends.

**What could follow.** C could become a registered test on 2025–26 only if the forecast beats 50% clearly, and in 2023 and 2024 alike the teams forecast to receive scored more than expected and the others less, and the difference between them leaves out zero. D only if a role's touchdowns ÷ expected leaves out one on the high side and its bets made money in both seasons. B only if a group's extra value leaves out zero. All intervals resample games (5,000 draws, seed 2026).
There are more than twenty comparisons here, so about one will look good by luck. Nothing is added to the sealed tests of January 5–6.

### Amendment 1 to Addendum BW (2027-01-02, after the first run, before the numbers below)

The first run showed that the opening kickoff can't be forecast from a team's past, but that it matters: players on the team that received scored first 1.17 times as often as expected, players on the other team 0.81 times. The coin toss settles it about three minutes before kickoff. So, **added after seeing those results and labeled so:**

- **If you could bet after the toss.** Fair chances at the last look (15 minutes before kickoff) are multiplied by the ratio for the side that received or kicked off, fitted on the other season. Bets worth 5% to 30% at the best of the five books' prices at that same look, odds up to +2500 as in MS-134: count, expected value and actual profit, by season and by side. Beside it, the same look without the toss.
- **What this assumes,** and can't show: that the books still take the bet after the toss, and at the price of 15 minutes before kickoff. Our history has no price in those last minutes. Only recording live prices can answer that, so no claim or alert follows from this table.
