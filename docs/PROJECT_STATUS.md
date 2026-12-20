# Project Status

_Rewrite this file at the end of every session. Last updated: 2026-12-20 (session 4: security update, injuries on the matchups, MS-063 pre-registration)._

## Current milestone

**Phase 16 (ROADMAP): injuries and news (MS-061–063).**

- **MS-061 done (ADR-079):** injuries on the matchups.
  - Every listed player is shown beside each estimate (`nfl_game_availability`, migration 0023): designation, reserve list with the IR four-game arithmetic, snaps, and his term in the estimate.
  - The terms add up to the estimate's `absences` and `qb` contributions.
  - Matchup cards get a significant-absences line and `/matchups/[game]/injuries`.
- **Miami week 15 diagnosis (ADR-079):**
  - nflverse's depth chart switched from McCord to Willis 11 hours before kickoff, two days after the news, and v1.1 reads only charts at least 24 hours old.
  - A returning-starter rule doesn't help (+17/−13 on 2016–22).
  - A 6-hour chart lead helps a little (2 fewer misses in 2025) and would have caught Willis.
- **MS-062 (news speed), next.**
  - Free parts:
    - the shorter chart lead and sourced news overrides, as a pre-registered ratings-v1.2;
    - a forward log of Sleeper's free feed against nflverse.
  - Paid part, waiting on Jack:
    - X API pay-per-use for reporters' posts, at $0.005 per post read (about $25–45 a month for a handful of reporters);
    - automatic extraction.
  - Schefter's Bluesky account is inactive (3 posts, last 2024).
- **MS-063 pre-registered (#103):** QBs and missing starters.
  - Part A: six candidate factors under the MS-032 rule.
  - Part B: does the close under-adjust when the starting QB is missing?
  - Study code and run next.
- **Security (#101; #100 replaced because GitHub never built its merge ref):** Next.js 16.4.6 and patched dev tooling; `pnpm audit` is clean.

**Earlier this week: confirmation on the held-out weeks 7–14 (ADR-078, `research/reports/confirmation-summary.md`).**

**Confirmation on the held-out weeks 7–14 (ADR-078, `research/reports/confirmation-summary.md`).** 17 of 18 registered primaries ran (MS-056 waits for week 18).

- **Four claims, all surviving Holm (informational, not value):**
  - S1: Pinnacle moves first, 0.741.
  - S2 and S2b: stale retail numbers beat the close in points, +0.47 and +0.51.
  - S3: steam continues, +0.17.
- **What the four claims don't give:** priced in, the stale retail number is worth −0.8% (S2c, no claim), so no signal is built.
- **Everything else is no claim, inconclusive or the opposite:**
  - G1 (the opposite), G2, I1;
  - I2: 33 cases against a gate of 50, inconclusive;
  - J1, J2 (the opposite), K1 (the opposite), K1n.
- **MS-057:** the slope was +0.122 (−0.003 to +0.229), the same size as in discovery but not confirmed.
- **MS-054:**
  - A: −3.2%, the opposite.
  - B, corroborated: engine +0.3%, direct −5.4%; no claim.
- **MS-055b:** engine +3.6%, direct −6.2%; no claim, the discovery artifact again.
- **The paid-data gate is not triggered.** It remains Jack's option for testing the MS-057 slope at scale.
- **Where it's recorded:**
  - every runner records the Addendum V sensitivities (week-block interval, frozen-first subset) and a run record;
  - two-interval primaries record both intervals;
  - `/research` shows each confirmation under its discovery result.

**Phase 15:** see below.

**Phase 15 (ROADMAP): who plays (MS-060, ADR-077).** Jack saw wrong expected QBs on `/matchups`: Lawrence (week 15, ruled out after our last run), Penix (week 14, on injured reserve), Winston (week 7, after McCarthy took over). The audit (`apps/football/reports/starter-audit.md`) found:

- ratings-v1's starter rule R5 reads only the injury report, so reserve-list and released QBs kept being named;
- its "previous starter" is nflverse's schedule QB field, a projection that isn't always corrected (6.5% wrong in 2024), and for upcoming games it is treated as played;
- non-QB availability missed departed players (about 6% of absence weight);
- one daily estimate, from a cron GitHub delayed 3–11 hours, so late rulings reached the page a day late.

ratings-v1.1 (pre-registered in #97 as `b0377c1`, then fitted):

- uses play-by-play starters, rule R6 (reserve lists, departures, timestamped depth chart) and departed players as absent;
- is adopted under non-inferiority: 2023–24 Δ MAE −0.031 (−0.081 to +0.017), and −0.50 in the 44 games where the QBs differ;
- starter accuracy 93.5% vs 92.5% (2016–22) and 98.3% vs 91.4% (2026).

Every affected evaluation was rerun with the originals kept: 2025 (seen), 2026 (retrospective), season simulation, R2h, R6 and R7 (play-by-play starters; conclusions unchanged). Starters are backfilled 2016–2026 in `nfl_games`. ratings-v1 is byte-identical and keeps its forward test; both versions write estimates; the site shows v1.1, with v1 standing in, labelled, for earlier games. Estimates now run at 07:37, 12:37 and 17:37 UTC, after nflverse's refreshes.

**Phase 14 (ROADMAP): evidence, reproducibility and operations**, from an external review reconciled against the local state. Done:

- timestamp correctness (ADR-067; no impact on existing data);
- evaluation boundaries (Addenda V and W, ADR-069);
- lake dataset identity, snapshots and run records (ADR-070);
- partial imports and gap-based freshness (ADR-071; production shows 5 partial imports, 0 finals without moves);
- generated `/research` numbers (ADR-072);
- data gap analysis (`docs/DATA_SOURCES.md`);
- private lake snapshot bucket (ADR-073); serving-database backup with a restore check (ADR-075);
- ratings-v1 ML workflow: feature schema, prediction provenance, generated model card (ADR-074);
- streaming OddsPapi history in the collector (ADR-076); the 5 partial imports were re-imported, 0 left;
- reviewer docs: case study stories, `docs/WALKTHROUGH.md`, architecture.

Phase 14 is complete except the first `lake push`, which waits for `SUPABASE_STORAGE_KEY` in `research/.env.local`.

**Phase 13 (ADR-061): finding real value on NFL spreads, totals and moneylines.** Phase 12 discovery is complete, with no value against the close (its confirmation runs after 2026-12-16).

- **Done:**
  - MS-052 research lake (93 games, 37.3M entries, 151 MB; 100% agreement with `line_moves`);
  - MS-053 engine v2; MS-055a Wong 2.0 (break-even);
  - MS-057 (**the market moves toward the ratings early in the week, +0.116 per point: a discovery claim**);
  - MS-054 and MS-055b discovery (ADR-064);
  - MS-058 ghost markets in the collector (ADR-065): corrections in `line_move_fixes` (backfilled: 10,887 rows, 44 of 2,409 book-market timelines in 33 games, 3.1% of `line_moves` rows), shown on the replay page; `line_moves` unchanged for the registered studies (fingerprint checked);
  - MS-056 discovery (ADR-068): weather-forecast revisions from archived Open-Meteo runs; primary inconclusive (2 games with events); no detectable Pinnacle reaction to ECMWF wind revisions (908 runs). Confirmation on weeks 7–18;
  - MS-057 shared-line check (ADR-069): the slope is not mostly the shared early line (permutations +0.020 against +0.116); against the market's own earlier closes the model coefficient is +0.100 (−0.008 to +0.238), not established at discovery;
  - MS-059 engine v3 (ADR-066): logit-scale line conversion fitted to the sharp books' own alternate prices, outcome-free; adopted for spreads (KL −19%) and totals (−46%), moneylines stay v2. Registered primaries stay on v2; confirmation reports add v3 secondaries.
- **ADR-064 in one paragraph:**
  - **The positives:** both lake studies had positive primaries as registered: B +3.6% and alternates +4.3%.
  - **The checks found two measurement problems:**
    - the engine's additive line conversion overstates far tails, which the same engine then "confirms" at the close;
    - OddsPapi keeps some dead sportsbook markets "active" (ghost markets), and the main-line rule picks them.
  - **Alternates:** withdrawn. Against the sharp books' own same-line prices they are −3.6%.
  - **B:** after corrections +2.2% (−0.1 to +4.3), inconclusive. Confirmation counts only prices our own collector also saw (Addenda R and S, registered before week 7).
- **Phase 13 remaining:** MS-056 confirmation after week 18 (about 2027-01-12). The other confirmations ran on 2026-12-18 (ADR-078).

- **Site:** live at https://marketscope-delta.vercel.app behind invite-only accounts (ADR-049). Jack's account is `jackpendley` / jackpendley9@gmail.com.

## Done so far

- **Phases 0–6:**
  - board, collector, API/UI, Supabase/Vercel, replay
  - signals and the outlier study
  - OddsPapi backfill, `/data`, EXPLAIN review

  ADRs 001–027.

- **Phase 7 (MS-024/025):**
  - Market-movement ML: pre-registered gate, leakage audit, baselines plus logistic regression.
  - v1: test AUC 0.72, but the Brier and log-loss gains are not yet distinguishable from the constant. Direction: no skill.
  - Results in `docs/MODEL_CARD.md`.
- **MS-026** (PRs #21/#22):
  - `nfl_teams`, `nfl_games`, `nfl_ingest_runs`; 3,033 games 2016–2026; all odds events linked.
  - nflverse close vs our consensus: r = 0.996, so it serves as the benchmark for 2016–25.
- **MS-027:**
  - **#23, team-game stats:**
    - Play-by-play Parquet cache with a manifest.
    - `nfl_team_game_stats`: 5,682 team-games, raw EPA plus the model channel (luck-adjusted, capped, WP-weighted EPA), Five Factors, pace/PROE, drives, special teams (ADR-029).
    - Counts match nflverse team stats 100%; EPA r = 0.996.
  - **#25, availability:**
    - `nfl_player_game_snaps` and `nfl_injury_reports`, a point-in-time history. Live rows have been captured twice daily since 2026-10-18 (ADR-030).
    - P(plays | status): Out 0%, Doubtful 0.9%, Questionable 68%. The practice-status gradient weakened in 2023–25.
  - **#26, coaching:**
    - `nfl_coaching_staff`: 1,473 sourced, validated spans; exactly one HC, offensive and defensive play-caller per team-week (ADR-031).
    - **nflverse head coaches are stale for 2024+ interims and the 2026 season.**
    - Offensive play-callers are sourced for 69% of team-weeks, defensive for 10%.
  - **Daily `football-data.yml`:** 13:00 UTC runs everything; 23:00 UTC runs injuries only. Uses the existing `DATABASE_URL` secret.
- **MS-028** (#27):
  - **Weather:** `nfl_weather_forecasts`, Open-Meteo Previous Runs forecasts at leads 0/1/3/7 days for 2024+, 546 games.
    - Temperature r = 0.98 at 1 day.
    - Wind r = 0.74 at 1 day but 0.34 at 7 days.
  - **Context:** `nfl_game_context` (6,066 team-games): rest, travel, time zones, body clock, altitude, road streaks, coaching tenure.
  - **Venues:** a 49-venue catalog, with overrides for nflverse's mislabelled 2025 international games (ADR-032).
  - Week-18 incentives move to MS-034.
  - Footer now credits Open-Meteo and the injury/snap sources.
- **MS-029** (#28): evaluation harness in `apps/football/src/marketscope_football/eval/` (ADR-033).
  - Walk-forward runner: results removed before `predict`; the runner refuses 2025 unless MS-032's one-time run asks.
  - Pre-registered `eval/design.py`; paired game-bootstrap scoring; ablation runner.
  - 2023–24 margin MAE: close 9.84, Elo 10.33, SRS 10.37, market-implied 10.37, naive 11.16. Elo/SRS trail the close by ≈ 0.5 (paired CI ±0.25).
  - Report: `apps/football/reports/benchmarks.md`; summary in RATINGS.md Results.

- **MS-030** (#29): Kalman unit ratings in `apps/football/src/marketscope_football/ratings/` (ADR-034).
  - One filter per channel: pass, rush, success rate, points per drive (offense/defense + league mean); special teams.
  - ML fit on 2016–22, frozen in `ratings/params.json`; burn-in from 2012 (play-by-play 2012–15 now cached).
  - **2023–24: ties Elo/SRS** (MAE 10.33; paired CIs ±0.2). Better in weeks 1–4 (−0.31 vs SRS). The bar (beat Elo/SRS) is not met by unit ratings alone.
  - Ablations: none of luck/cap/WP weighting/channels/play-caller continuity is distinguishable; the filter beats a half-life ridge (+0.17).
  - Report: `apps/football/reports/kalman-ratings.md`, including current ratings through 2026 week 6.
  - New dependency: scipy 1.16.3.

- **MS-030b** (#30): the KenPom contract (ADR-035).
  - `rating_snapshots` (migration 0012, RLS): AdjEM/AdjO/AdjD/AdjST/AdjPace with SEs and ranks, luck + decomposition, SOS (played, remaining, non-division), Five Factors, prior weight. Every team after every week since 2016 (≈ 7.4k rows); `ingest ratings` rebuilds it daily (Actions cache for play-by-play).
  - A pace filter feeds AdjPace and totals: 2023–24 total MAE 10.22, −0.36 vs naive, +0.26 vs the close.
  - Luck fits: logistic on per-game net adjusted EPA (home term kept: home teams beat their efficiency by ≈ 1.4 pts); Pythagorean exponent 2.79.
  - Classic KenPom agrees with the Kalman ranks: ≈ 0.6 at week 4, ≈ 0.92 at the end of the season.
  - Report: `apps/football/reports/ratings-contract.md`, with the current table and model estimates for next week.

- **MS-031a** (#31): QB layer (ADR-036).
  - Expected starter: previous starter, injury report (Out/Doubtful → depth chart), week-1 depth chart; Questionable plays 64%. Names the actual starter 92% of the time (vs 88%).
  - QB ratings (shrunk, decayed adjusted EPA/dropback; replacement −0.106), team QB baseline, game feature.
  - 2023–24: overall null (Δ −0.00); QB-change games −0.19 (CI −0.53 to +0.16); oracle starter would add 0.08.
  - Play-by-play cache now includes `passer_id` (Actions cache key bumped to `pbp-v2`).

- **MS-031b** (#32): non-QB availability (ADR-037).
  - Expected absences per group (OL, WR/TE, RB, front 7, DB) = Σ P(miss | report or IR) × recent snap share; OLS positional values (OL −0.72, WR/TE −0.84, front 7 −0.55, DB −0.57; RB −2.41 noisy).
  - **2023–24 model MAE 10.25** (Elo 10.33, SRS 10.37, close 9.84); availability +0.08 (CI −0.00 to +0.17); vs Elo −0.08 and vs SRS −0.12, CIs include 0.
  - Report next-week estimates show QB and absence contributions.

- **MS-032a** (#33, rebase-merged to keep the pre-registration commits): factor selection and probabilities (ADR-038; rules pre-registered in separate commits).
  - None of 10 candidates kept (rest, bye, travel, time zones, body clock, altitude, division, playoffs, new HC, new play-caller); RB absence dropped.
  - Key-number margin distribution adopted (3 → 2.9×, 7 → 2.0×, ties 0.04×).
  - The model's cover probabilities vs the close are worse than a coin flip (no information against the market).

- **MS-032b** (#34, rebase-merged; #35 docs): ratings-v1 (ADR-039).
  - Frozen: params sha256 `c2f6ed74…` pinned and test-guarded.
  - **2025 test (once): MAE 10.06** (Elo 10.19, SRS 10.19, market-implied 10.30, close 9.67); vs Elo −0.13 (CI −0.42 to +0.17); vs close +0.39 (CI +0.07 to +0.70). Cover probabilities vs the close worse than a coin flip.
  - `model_runs` + `model_predictions` (migration 0013); daily `ingest predictions` (append-only, before kickoff) and `ingest model-runs`.
  - Parameter-comparison table in RATINGS.md.

- **MS-033a** (#36): ratings UI (ADR-040).
  - `/ratings`: KenPom table with week time machine, sortable ranks, AFC/NFC filter, ± SE, diverging rank shading.
  - `/teams/[abbr]`: ratings header, AdjEM trend with SE band, Five Factors with ranks, luck decomposition, schedule (opponent ranks then/now, last pre-kickoff model estimate), coaching staff.
  - `/api/ratings`; `queries/ratings.ts` with integration tests; synthetic ratings seed (`synthetic-demo`) and e2e tests; EXPLAIN on production (< 10 ms each).

- **MS-033b** (#37): matchups, scorecard and game panel (ADR-041).
  - `/matchups`: a week's games (default: the next week with an unplayed game) with model scores, win probability, a contribution waterfall (ratings, home, QB, absences), expected QBs, the board consensus (or the nflverse close once final), and quality/excitement scores.
  - `/model`: the live forward test (last pre-kickoff estimate vs result and close: margin MAE, Brier, total MAE, paired bootstrap CIs from 30 games, weekly table, calibration from 50) and the 2025 test record from `model_runs`.
  - Game pages: a model panel for the linked football game. `/api/matchups`, `/api/model`; `queries/model.ts` with integration tests; nav adds Matchups.
  - Forward test so far: 18 estimates, 0 scored (it began with today's week-6 late games).

- **MS-034** (#38): season simulation (ADR-042).
  - `ratings/simulate.py` (pure: posterior strength draws with full covariance + weekly drift, key-number games, NFL tiebreakers through SOS then coin flip, bracket with re-seeding) and `ratings/project.py` (point-in-time inputs from the running model; next week = full model estimate; final-week rest for clinched #1 seeds).
  - Game noise 12.64 (fitted 13.05 minus rating-error variance 10.55 pts², 2016–22) in `ratings/simulation.json`.
  - Tiebreakers reproduce every 2016–24 playoff field and Wild Card matchup (fixture `tests/fixtures/results_2016_2024.csv`).
  - Backtest 2016–24 (`reports/season-sim.md`): vs home-field coin flips, Brier playoffs −0.0077, division −0.018, #1 seed −0.005, wins MAE −0.22 (all CIs exclude 0); calibrated (70–80% → 69%); Super Bowl no skill; rating uncertainty ≈ no effect on scores.
  - `season_projections` (migration 0014, RLS), daily `ingest projections` (every week since 2016; 10k sims current season, 2k history); `/projections`, team-page season outlook (win distribution, odds by week), `/api/projections`; nav adds Projections.

- **MS-035a** (#39, rebase-merged; #40 fixed the SHA references): research studies (ADR-043).
  - `research/PREREGISTRATION.md` (R1–R7) committed and pushed before any study code.
  - `football_studies.py` + `run_football_studies.py` → `research/reports/football-studies-v1.md`:
    - **R1:** consensus 6 days out as accurate as the close (+0.03, −0.26 to +0.28; 77 games); no book beats the consensus.
    - **R3:** inconclusive (29 of the 30 windy games the gate needs); the market lowers totals ≈ 0.19 pts per mph.
    - **R4:** ratings carry no information beyond the close (claim not met; 2023–24 slope −0.11). Exploratory: 2026 consensus moves toward the ratings (+0.10 per pt of gap).
    - **R5:** market does not overrate lucky teams; luck does not persist.

- **MS-035b (#41, rebase-merged so the addendum stays first):** R6, R7 and the `/research` page (ADR-044).
  - **Addendum A** to `research/PREREGISTRATION.md` (145a5de on `main`; first pushed as 9314b78 in PR #41), committed before any R6 or R7 code. It fixes:
    - R6's weight rule: the Brier-optimal weight on the previous 4 week slots, model weight capped at 0.60.
    - R7's measure: observed points per drive, because filtered ratings already embed play-caller continuity in their reversion.
    - The continuity definitions.
  - **R6** (`apps/football/.../ratings/blend.py`, `run_blend.py` → `research/reports/r6-model-market-blend.md`, 570 games, 2023–24 walk-forward, frozen params):
    - Result: the blend is **worse** than the close, Δ Brier +0.0026 (+0.0006 to +0.0047).
    - The weight was 0 in 30 of 44 weeks.
    - A fixed 35% model weight was also worse. nfelo's gain does not replicate.
  - **R7** (`football_studies.py`, `run_playcaller_study.py` → `research/reports/r7-play-caller.md`, 256 pairs):
    - Play-caller: no continuity effect once the QB is held fixed, +0.02 (−0.22 to +0.25).
    - QB continuity matters: +0.33 (+0.04 to +0.61).
    - Defence: no effect.
    - Scheme: 19 movers, nothing clear.
    - Implication: ratings-v1's play-caller-keyed reversion probably proxies QB changes. That is a candidate for a future version.
  - **`/research`:** a static page from `lib/research-studies.ts`, with numbers copied from the reports and unit-tested for consistency. The nav link is enabled, plus e2e and mobile checks.

- **MS-035c, part 1 (#43): coaching-data audit (ADR-045).** Prompted by Jack's spot checks.
  - **Week-by-week coordinator audit:** `coaching_audit.py` compares each game with Wikipedia staff-template revision history. It found 13 missing mid-season coordinator changes (e.g. 2025 NYJ Wilks → Harris; 2017 OAK, 2018 ARI/MIN/TB, 2019 LAC, 2020 ATL/LV/NYJ, 2022 CAR/IND, 2024 NYJ, 2025 NYG). It now reports 0 unexplained (`reports/coaching-audit.md`).
  - **Defensive head coaches checked one by one:** 21 sourced overrides: Allen (NO 2022–24), Eberflus (CHI 2024), Quinn (ATL 2016 from week 13), Ryans (HOU 2025 weeks 1–3), Kuhr (NE 2025 from week 2), Ulbrich (NYJ 2024), Patricia (DET 2019), Saleh (TEN), Minter (BAL), Hafley (MIA 2026).
    - Verified correct: Flores (MIN), Payton taking over from Webb in DEN week 5 2026, Ryans taking over in HOU in October 2026, and Glenn (NYJ 2026).
  - **New basis `shared`:** BUF 2016 and 2025, DET 2019, ATL 2020. Team pages now show "calls defense (assumed)" for rule-only rows and "(shared)" for split calling.
  - **Effect:** defensive rule-only weeks drop from 90% to 86%. On 2023–24, margins move 0.05 pts on average; MAE goes from 10.268 to 10.259. R6 is unchanged (+0.0026).

- **MS-035c, part 2 (#44, rebase-merged so addendum B stays first): historical injury studies (ADR-046).**
  - **Addendum B** (00d778b on `main`; first pushed as f431f0a in PR #44), committed before any code.
  - **R2h** (`ratings/injury_priced.py`, `run_injury_priced.py`; 2016–24 walk-forward, 2,367 games): ATS residual per point of the model's availability adjustment is +0.11 (−0.27 to +0.50), so no claim. The close has priced injuries by kickoff.
  - **R2w** (`football_studies.injury_events`/`r2w`, `run_injury_moves.py`; 2026 weeks 1–6, 77 games, 80 events): the consensus moved **+0.40 pts toward the opponent per newly-out starter** (+0.14 to +0.73). **Claim met**, the first in MS-035. Non-QB only: +0.30 (added after the result, labelled). Only 5 QB events.
  - **R7 re-run** on the corrected production staff: unchanged (+0.02, −0.23 to +0.25; QB +0.33).
  - **`/research`** now lists 9 studies (R2h and R2w added).

- **MS-036 (#46, rebase-merged so the design commit stays first): football features in the market-movement model (ADR-047).**
  - Pre-registered design `ml/design_football.py` (9c3ef34 on `main`; first pushed as 85fd030 in PR #46).
  - Point-in-time features (`ml/football_features.py`, with a leakage test): rating gap, in-game injury signal from snap counts, forecast wind and change, rest and travel.
  - Same v1 protocol (`ml/experiment_football.py`, `run_market_football.py`, `research/reports/market-football-v1.md`, MODEL_CARD §1b):
    - **Will it move:** no lift (Δ Brier +0.0011, −0.0015 to +0.0039).
    - **Direction:** worse (+0.0373, +0.0045 to +0.0776), overfit on 152 training rows.
    - **Exploratory:** the injury family came closest (−0.0025, −0.0052 to 0.0000).
    - **Forward check:** pending (13 and 6 live games labelled; needs 15).

- **MS-037 (this PR): portfolio release (ADR-048).**
  - **Architecture:** ARCHITECTURE.md rewritten (Mermaid system diagram, pipeline, schema overview, boundaries, security model).
  - **README and case study:** README rewritten with screenshots; new `docs/CASE_STUDY.md`.
  - **Accessibility:** `e2e/a11y.spec.ts` runs axe-core WCAG 2.1 AA checks on every page. Fixed `--color-subtle` contrast, secondary text on rank cells (`rankText`) and colour-only links, and added a skip link (ACCESSIBILITY.md).
  - **Screenshots:** `e2e/screenshots.spec.ts` (opt-in) captures the synthetic database into `docs/screenshots/` (14 images, 3.9 MB).
  - **Secret audit:** clean (SECURITY.md): no secret value or pattern anywhere in history, and no env file ever committed.
  - **Wording:** "password-protected", not "private" (Jack confirmed the site is public behind the password).

- **MS-038 (#49): invite-only accounts (ADR-049).** Rolled out 2026-10-19: `BETTER_AUTH_SECRET` added on Vercel (separate values for Production and Preview), migration 0015 applied, and Jack's account created.
- **MS-038b (#50): password rule.** At least 9 characters, plus a capital letter and a special character (`lib/password-policy.ts`, server hook plus CLI plus form, tested).
  - **Library:** Better Auth 1.7.7 (username or email + password), with the five `auth_*` tables (migration 0015, RLS).
  - **Proxy:** session-checking, failing closed without `BETTER_AUTH_SECRET` on Vercel.
  - **Pages:** `/login` (polished card, show/hide password, generic errors) and `/account` (change password, sign out). The header shows the user and "Sign out".
  - **Account CLI:** `pnpm --filter @marketscope/web users list | create | reset-password | sign-out`, with a hidden prompt and confirmation for non-local databases.
  - **Hardening:** 5 attempts a minute per IP (in Postgres), same-origin guard on `/api/auth/*` writes, origin check forced on, open-redirect guard on `next`, allowed hosts.
  - **Tests:** `tests/auth.integration.test.ts` (hashing, sign-in by username or email, generic failures, rate limit, no sign-up, origin, reset ends sessions); unit tests for the redirect, message and same-origin helpers; e2e auth specs and a signed-in session for the rest.

- **MS-038 rollout finished:** Jack signed in; `BASIC_AUTH_USER` and `BASIC_AUTH_PASSWORD` were deleted from Vercel.
- **MS-040 (#51): ML Lab page and chart text alternatives.**
  - `/ml-lab` shows the market-movement experiments with verdicts checked against the claim rule.
  - Line-history charts get screen-reader summaries, and the rating trend gets a data-bearing label.
- **MS-039 (#52, rebase-merged): ratings-v2, not adopted (ADR-050).**
  - Design `ratings/design_v2.py` (adc7fdf on `main`) plus a clarification (e7a5372), both pushed before the fit (as bae64e9 and 1f9b3ba).
  - QB-keyed offensive reversion: 2016–22 likelihood 38.4 vs 38.6 for v1's structure refitted on the same data, so the rule fails. 2023–24: Δ MAE −0.005 (−0.035 to +0.026).
  - Fitted carryover is higher when the QB changes, because the game layer's QB term already models the new starter.
  - Report `apps/football/reports/ratings-v2.md`; no `params_v2.json`.

- **MS-041 (#54): data-source evaluation (`docs/DATA_SOURCES.md`, ADR-051).**
  - **OddsPapi** (free, tested): minute-level history with limits for Pinnacle, Circa, Bookmaker.eu/BetCRIS, Kalshi, Novig, ProphetX and SBOBet, plus the US retail books. No WebSocket on the free plan.
  - **The Odds API:** plans run $30/$59/$119/$249. Historical data goes back to 2020 in 5-minute snapshots since September 2022 (paid only). Pinnacle is in `eu`, with a delay; no Circa.
  - **SportsGameOdds Pro** ($299): sub-minute, with Pinnacle and Circa.
  - **Splits:** Sportradar (licensed, quote) or SharpAPI ($229, DraftKings/Circa, 48 h history, terms to confirm).
  - **Recommendation:** stay free for MS-042/043; then The Odds API at $59/month for live 5–10-minute snapshots, and optionally one month at $119 for a 2022–25 backfill.
  - **Security:** the OddsPapi account endpoint echoed the API key into the session; Jack rotated it on 2026-10-19.

- **MS-042 (#55, #56): minute-level line moves (ADR-052).**
  - `line_moves` (migration 0016): one row per change to a book's main line, both sides and reference-book limits together; suspensions of 60 s or more are rows without prices. Changes under 1 s apart are merged; 14 days before kickoff are kept.
  - Books: Pinnacle, Circa, Bookmaker.eu (references, never on the board) plus DraftKings, FanDuel, Caesars, Hard Rock.
  - Backfilled all 92 finished 2026 games: 132,952 rows, 23 MB (about 70 MB a season). Cross-check against the stored snapshots: 99.99% match.
  - The import was re-run as v2 after v1's rows turned out to be half FanDuel limit changes.
  - Replay page: a "Minute-level line moves" panel with step charts per book (references dashed), ranges, and a change log showing which book posted each number first.
  - Nightly `line-moves.yml` at 11:00 UTC (repo secret `ODDSPAPI_API_KEY`, approved and set 2026-10-19).

- **MS-043 discovery (#57, rebase-merged; ADR-053).**
  - Pre-registration Addendum C (`dd570b1`) before code; code and tests (`fa4afd5`) before the first run; Addendum D (`3acbccf`) registers a post-hoc split for confirmation only. SHAs are main's after the rebase merge (#57).
  - Results on weeks 1–6 (91 games):
    - **S1:** Pinnacle moved first in 0.741 (0.680–0.798) of matched changes with retail books.
    - **S2:** stale retail numbers +0.44 (+0.36–+0.52) points of CLV, mostly the half-point head start; hypothetical cover 53.7% vs 52.9% break-even.
    - **S3:** steam continues +0.17 (+0.01–+0.34) points.
  - All three are "discovery claims" on `/research`; signals wait for confirmation.

- **MS-044 (#59, rebase-merged; ADR-054): Wong teasers.**
  - Addendum E (`d431cb9`) before code; code (`33238e4`) before the first run. SHAs are main's after the rebase merge (#59).
  - Primary (V0, 2016–25): 75.7% (72.5–78.9%) of 687 legs vs the −125 break-even of 74.5%: **no claim**. V1 (total ≤ 49) 76.8%; V2 (also road teams) 80.2% but weaker in 2024–25.
  - 2026 to date at −125: +0.2 units at the nflverse close, −1.6 at Caesars' own lines (16 teasers).
  - Engine `research/backtest.py`, systems `systems.py`, runner `run_systems.py`; `/systems` page from a generated JSON.

- **MS-045a (#61, rebase-merged; ADR-055): system catalogue F1–F10.**
  - Addendum F (`b41edfb`) before code; code (`2c75e7e`) before the first run (main's SHAs).
  - 0 of 10 supported (Holm plus a 2024–25 check). Best: F8 primetime unders, 54.7%, not significant. F10 (walk-forward ML) 48.6%, no better than the rules. Re-run in MS-045b after fixing a neutral-site context join; the first run's F10 "worse than chance" claim was an artifact and is withdrawn (ADR-055).
  - `/systems` now shows the catalogue table.

- **MS-045b (#63, ADR-056): paper portfolio.**
  - `paper_positions` (migrations 0017/0018): placement immutable by trigger, live rows undeletable, quotes and live placement before kickoff.
  - `research/paper.py` places (live), reconstructs (finished games) and grades (result, Pinnacle close, CLV). `paper-portfolio.yml` places after each collection and grades at 11:30 UTC.
  - `/portfolio`: cumulative units and mean CLV by strategy, a strategy table with backtest verdicts, and open and graded positions. Synthetic positions in the e2e seed.
  - Found and fixed a neutral-site context join in the catalogue loader; re-run unchanged at 0 of 10, and F10's earlier "worse than chance" claim withdrawn (ADR-055).
  - Production: 245 reconstructed positions for weeks 1–7, all graded; live placement starts with the next game inside the 6-hour window.

- **MS-046 discovery (#64, rebase-merged; ADR-057): ML on minute-level market state.**
  - Addendum G (`02360c6`) before code; code (`7a103bf`) before the first run; Addendum H (`b980392`) before any confirmation game (main's SHAs).
  - **G1** (Pinnacle direction): worse than the baseline, +0.417 log loss (+0.153 to +0.697). **G2** (price-aware retail value): model selections +0.0% (−1.9 to +2.0); the no-model rule −2.0%; all numbers −4.6%.
  - **Price-aware re-score of S2:** −2.0% (−2.7 to −1.3); at −110 or better −0.6% (−1.5 to +0.3). Points CLV overstated stale numbers.
  - `/research` adds M1 and M2 and the price-aware line on S2.
  - **OddsPapi:** its free history endpoint returns near-real-time logs for upcoming games (Pinnacle's latest entry was 17 s old). An email asking whether polling is acceptable is drafted for Jack (to contact@55-tech.com, from the OddsPapi terms page).

- **MS-047 discovery (#66, rebase-merged; ADR-058): injury-report windows.**
  - Addendum I (`50762d0`) before code; code (`9fb408f`) before the first run (main's SHAs).
  - **I1:** Pinnacle's move in the game-status filing window was +0.02 points per net newly-out starter (−0.00 to +0.05): no claim. **I2:** 18 cases against a gate of 50: inconclusive.
  - **Exploratory:** about two-thirds of the injury move is priced four days out, before the official designation.
  - `/research` adds I1 and I2.

- **MS-050 discovery (#68, rebase-merged; ADR-059): openers and totals, price-aware.**
  - Addendum J (`b48baf6`) before code; code (`ba56350`) before the first run (main's SHAs).
  - **J1 openers:** 21 cases, −2.3% (−6.3 to +1.8), no claim. **J2 stale totals:** −1.8% (−2.5 to −1.1). **J3 better-than-Pinnacle totals:** −3.0%.
  - `/research` adds O1 and T1 and a summary paragraph for the market studies.

- **MS-051 (#70, rebase-merged; ADR-060): exchanges.**
  - Addendum K (`32c2199`) before the import and code; code (`bb9d71d`) before the first run; Addendum L (`6df5a39`) before any confirmation game (main's SHAs).
  - **Import:** Novig, ProphetX and Kalshi spreads and totals, 217k rows, about 46 MB (database 181 MB). Five Kalshi histories and one Novig history were too large to parse; they are skipped and recorded.
  - **K1** stale exchange prices −1.2% (−1.6 to −0.8) after fees; **K2** −3.0%. Novig +0.4% (−0.2 to +0.9), exploratory, registered as K1n.
  - `/research` adds X1.

- **Phase 13 so far (#73, rebase-merged; ADRs 061–063).**
  - Addenda M (`9ccff2d`) and N/O (`0def715`) were committed before their code (`524f8cf`, `69ff544`); main's SHAs.
  - **MS-052 research lake** (`research/src/marketscope_research/lake/`):
    - streaming parse; Parquet per game plus DuckDB; a Python port of the main-line rules;
    - `lake build|check|status`;
    - local under `fixtures/oddspapi/local/lake` (rebuildable, gitignored; about 1 GB a season with exchanges).
  - **MS-053 engine v2:** kernel margin model (−0.130 log loss; the total doesn't help margins), kernel total model (−0.094), Shin devig. Frozen in `fair_value_params.json`.
  - **MS-055a:** model-priced teaser legs 74.5% on 2023–25, break-even. `wong-model` paper strategy added.
  - **MS-057:** slope +0.116 (+0.048 to +0.189), a discovery claim; early-line value −1.0%. Paid-data gate: wait for confirmation.

- **MS-054 and MS-055b discovery (this PR, ADR-064).**
  - Addenda P and Q before code (`f31fc81`, `dd81c16` before the first runs); Addendum R (`a4d3c87`) and S (`a12b8af`) before any confirmation game.
  - **Lake:** built for all 93 finished games; `lake check` 100% for nine books, Kalshi 99.93%.
  - **A** (moneyline vs the book's own spread): −4.9%, the opposite.
  - **B** (retail above the sharp consensus, same line):
    - as registered: +3.6% (+2.3 to +4.8);
    - with the coherence rule: +3.0% engine-scored, and +2.2% (−0.1 to +4.3) direct-scored.
    - Caesars' strongest positions were ghost markets: a −10 last updated on 1 September, still "active" at kickoff.
  - **MS-055b:** +4.3% as registered; −3.6% against the sharp books' own same-line prices. Withdrawn. Within 1 point of the main line: +1.6%, confirmation only.
  - `/research` adds C1, C2 and A1 (24 studies); `docs/PROVIDER_COVERAGE.md` documents ghost markets.

- **Confirmation runbook (this PR, merge commit for run records; ADR-078).**
  - Addendum V sensitivities and run records in every confirmation runner; `run_confirmation_summary` writes the Holm table and `apps/web/lib/generated/confirmation-family.json`.
  - Lake rebuilt through week 15: `lake-587e825f59f93bd9`, 209 fixtures, `lake verify` ok.
  - Reports: `*-confirmation.md` (sharp-market, market-ml, injury-windows, openers-totals, exchanges, model-open, cross-market, alt-ladders), `fair-value-v3-stability.md` (no flag), `confirmation-summary.md`, `r7-play-caller-pbp-starters.md`.
  - `/research`: confirmation blocks on 14 cards with Holm verdicts; `/api/model?version=`.
- **MS-061 (#102): injuries on the matchups (ADR-079).** See "Current milestone".
- **MS-060 (#97 pre-registration, rebase-merged; #98 fit, reruns and live): ratings-v1.1 (ADR-077).** See "Current milestone". Reports: `apps/football/reports/starter-audit.md`, `ratings-v1.1.md`; research `r2h-injuries-priced-v1.1.md`, `r6-model-market-blend-v1.1.md`. Migration 0022 adds `nfl_games.home_starter_qb_id`/`away_starter_qb_id`.

## Tests

- **Football pytest:** 148 (unit tests, plus integration against the migrated test DB; includes validation of the committed coaching CSV and the 2016–24 seeding reproduction).
- **Research pytest:** 229.
- **TS:** db 62, shared 192, collector 92, web 155 (unit + integration), e2e 66.

## Quotas

- **Odds API:** about 12 credits/day from the cron (≈ 372 of 500/month).
- **OddsPapi:** 14 of 250 this month; the nightly line-move job adds about 2 a day (fixtures + market catalog). History calls are free. Open-Meteo, Wikipedia and nflverse: free, no keys.

## Data (production, Supabase)

- **Size:** 186 MB of Supabase's 500 MB (2026-10-22: `line_moves` 69 MB, `odds_observations` 57 MB); earlier breakdown: 181 MB: `line_moves` 69 MB (books 23 MB, exchanges about 46 MB), the other odds tables ≈ 75 MB, football tables ≈ 20 MB, auth and the rest small.
- **Migrations:** 0000–0023 (0020 adds the `partial` ingestion status; 0021 adds prediction provenance; 0022 adds play-by-play starters to `nfl_games`; 0023 adds `nfl_game_availability`).
- **Research lake (local):** dataset `lake-587e825f59f93bd9`, 209 fixtures (weeks 1–15); `lake verify` checks every file hash. Discovery cards cite `lake-2d40bfbafd04b8f2` (93 fixtures).

## Waiting on Jack

- **`SUPABASE_STORAGE_KEY`:** the bucket exists (approved 2026-10-22). The first push needs the project's secret key in `research/.env.local`; Jack adds it locally, never in chat.
- **MS-062 decisions:**
  - X API pay-per-use (and an Anthropic API key for extraction), or manual sourced overrides only;
  - how overrides are entered: a CLI, or an admin form on the site.

## Known issues / open decisions

- **nflverse quirks found:**
  - schedule QB fields are projected starters, not always corrected after the game (ADR-077; use `*_starter_qb_id`)
  - stale head coaches for 2024+ interims and the 2026 season
  - 2025 international venues labelled with the home team's stadium
  - typos (e.g. "Jay Rosburg")

  The pipeline works around all four (ADR-031/032/077).

- **Defensive play-callers** are mostly the coordinator default (90% of team-weeks), so treat defensive-caller findings as provisional. This includes R7's defence result.
- **Research page upkeep:** `/research` is static; update `apps/web/lib/research-studies.ts` whenever a study is re-run (R2, R3).
- **Live injury history** begins 2026-10-18 (Week 6). Earlier weeks are final reports only.
- **Market model v2:** re-run once the live forward check has ≥ 15 games.
- **Generated reports:** run `pnpm exec prettier --write research/reports apps/football/reports apps/football/src/marketscope_football/ratings/params.json` after regenerating.
- `docs/PERFORMANCE.md` thresholds still apply. GitHub disables scheduled workflows after 60 days without repo activity: the last gap (2026-10-22 to 2026-12-18) came within 3 days of it.
- **News between official reports** (a ruling reported before Friday's injury report, or a starter named before the depth chart changes) reaches the model only when nflverse has it. MS-062 addresses it. ESPN's undocumented endpoints stay rejected (DATA_SOURCES.md).
- **GitHub occasionally never builds a PR's merge ref** (#100: mergeable stayed UNKNOWN, no CI). Closing and reopening didn't help, and neither did an empty commit; a new PR from a new branch did.

## Next task

1. **`lake push`** once Jack has put `SUPABASE_STORAGE_KEY` in `research/.env.local` (never in chat), then `lake pull --dataset <id> --to /tmp/x` to prove the restore. Push the current dataset (`lake-587e825f59f93bd9`), which the confirmation run records cite.
2. **MS-056 confirmation after week 18** (about 2027-01-12): `lake build`, then `run_weather_timing --phase confirmation`, then `run_confirmation_summary` (the last primary; the Holm summary becomes final). Add the confirmation to card F1.
3. **MS-063:** after #103 is rebase-merged, write the study code (features point in time, Part A factor runs, Part B market residuals and records), run it and report.
4. **MS-062:**
   - pre-register ratings-v1.2 (6-hour chart lead plus sourced overrides, on v1.1's parameters);
   - build the overrides table and the entry path Jack chooses;
   - log Sleeper daily.
5. **Model cards:** re-run `ratings.model_card` (read-only) as forward-test games accumulate. A v1.1 card follows once it has 30 scored games.
6. **Optional (Jack):** buy The Odds API 2020–25 history ($119) to test the MS-057 slope over about 1,400 games. ADR-078 explains why the gate wasn't triggered.

**Pre-registration default:** confirm on weeks 7–18 (plus playoffs where the question allows), not 7–14.

**On hold (Jack, 2026-10-21):** the OddsPapi email (`docs/DATA_SOURCES.md`).

**Waiting on Jack (optional):** a Sportradar quote or SharpAPI terms; data purchases (gate in ADRs 063, 064 and 078).
