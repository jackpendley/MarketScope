# MarketScope Roadmap

The approved implementation plan, distilled from `PRODUCT_SPEC.md`. Phases run in order and each one ends with something demonstrable. There is **no calendar**: we build continuously, and paid services are bought only when a milestone needs them, with explicit approval each time.

Status legend: `[x]` done · `[~]` in progress · `[ ]` not started

## Goals

1. **Product:** "Compare the market. Replay its history. **Understand the matchup.** Investigate the signals. Test the evidence."
   - The odds board for 5 books (DraftKings, FanDuel, BetMGM, Caesars, Hard Rock AZ) is the entry point.
   - Historical replay and evidence-backed signals are the differentiators.
   - **Football context (added 2026-10-17, ADR-028): "KenPom for the NFL".** MarketScope Ratings show adjusted offense, defense, special teams and pace (AdjO, AdjD, AdjST, AdjPace, AdjEM) with uncertainty, luck, strength of schedule and the Five Factors. Alongside them:
     - results
     - market-implied ratings
     - injuries and availability
     - weather, rest and travel
     - coaching and play-callers
     - a weekly Matchups page with predicted scores
     - a labeled, explained model line next to the market
     - a public live scorecard of how the model is doing

     Design: `docs/RATINGS.md`.
2. **Career:** a deployed, tested, documented, data-intensive system that Jack can explain without AI. It should demonstrate:
   - backend and API design
   - relational modeling
   - ingestion and data quality
   - cloud deployment
   - honest ML evaluation
   - multi-source pipelines (Python ↔ Postgres)
   - point-in-time feature engineering
   - state-space (Kalman) rating models
   - walk-forward evaluation and event studies
3. **Integrity:** no fabricated data, no causal claims from correlations, and uncertainty shown in the UI. Model output is always a labeled estimate with its measured error, never a pick.

**Definition of done (portfolio-ready):**

- Deployed, using real permitted data.
- Persistent history, with at least one game replayable.
- Correct exact-line comparisons; honest handling of missing and stale data.
- Observable, cost-controlled ingestion.
- Tests on the business rules, and CI.
- Architecture documented.
- At least one research hypothesis investigated.
- Jack can explain every major design decision.

## Verified provider facts (The Odds API, docs checked 2026-10-15)

| Topic         | Fact                                                                                                                                                                                                            |
| ------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Book keys     | `draftkings`, `fanduel`, `betmgm`, `williamhill_us` (Caesars, **paid plans only**), `hardrockbet_az` (us2, **empty for NFL** as of 2026-10-16), plus the fallback `hardrockbet` (us2, multi-state). See ADR-012 |
| Cost          | `/odds` = markets × regions. Named `bookmakers` count as 1 region per 10 books, so our call costs **3 credits**                                                                                                 |
| Free          | `/sports`, `/events`, and any request that returns no events                                                                                                                                                    |
| Quota headers | `x-requests-remaining`, `x-requests-used`, `x-requests-last`                                                                                                                                                    |
| Historical    | `/v4/historical/sports/{sport}/odds?date=`. Costs **10 × markets × regions = 30 credits per snapshot**. Paid only, 5-minute resolution                                                                          |
| Plans         | Free 500/mo · $30 20K · $59 100K                                                                                                                                                                                |
| Timestamps    | Bookmaker-level `last_update` is deprecated. Use market-level `last_update`                                                                                                                                     |
| 429           | No Retry-After header documented. Back off exponentially                                                                                                                                                        |

**Budget:**

- 4 polls/day ≈ 360 credits/month, which fits the free tier with about 140 left for development.
- Hourly history for one NFL week ≈ 5,040 credits.
- A full season at 6-hour resolution ≈ 15K credits, which fits the $30 tier.

---

## Phase 0 — Foundation

- [x] **MS-001 Repository initialization**
  - Delivered: pnpm monorepo, Next.js 16 + TS strict + Tailwind 4, ESLint and Prettier, CI workflow, docs set, `CLAUDE.md`.
  - _Accept:_ a fresh clone passes `install`, `lint`, `typecheck`, and `build`.
- [x] **MS-002 Provider verification**
  - Delivered: collector config (Zod env), Odds API client (retry/backoff, quota headers, key redaction), `pnpm verify:provider` (free checks; the paid call is gated by `--spend`), and a coverage report with no prices.
  - **Live-verified 2026-10-16:** 25 games returned, 3 credits per call. DraftKings and FanDuel complete; BetMGM current week only; Caesars absent (paid-only); Hard Rock AZ empty, so we also collect the multi-state `hardrockbet` feed (ADR-012). See `PROVIDER_COVERAGE.md`.
  - _Accept:_ at least one real NFL game fetched, normalized, and summarized in `PROVIDER_COVERAGE.md`.
- [x] **MS-003 Normalization + first UI**
  - Delivered:
    - Domain types and Zod provider schemas.
    - `normalizeEventOdds` (issues are reported, never repaired).
    - `compareIdenticalMarketPrices`.
    - The synthetic edge-case fixture.
    - `/nfl` renders the fixture with a "synthetic" banner.
    - American odds math (conversions, payout, overround).
  - _Accept:_ all tests green.

## Phase 1 — Persistence + collector (MS-004–006)

**Setup:** `brew install postgresql@17 && brew services start postgresql@17`, then create `marketscope_dev` and `marketscope_test`.

- [x] **MS-004 `packages/db`.** Drizzle + postgres.js, with committed SQL migrations (`drizzle-kit generate` / `migrate`). Tables:
  - `events`: uuid PK, unique `provider_event_id`, sport_key, season, nullable week, home/away, `commence_time_utc`, timestamps. **No stored status**: derive it from `commence_time` until `/scores` is integrated.
  - `bookmakers`: the 5 books, seeded in a migration.
  - `ingestion_runs`: unique `job_key`, provider, request_type, requested/provider snapshot times, started/finished, status enum, credits used/remaining, events/quotes seen, attempt, http_status, duration_ms, error code/message (sanitized).
  - `ingestion_payloads`: run_id → raw jsonb, so normalizer bugs can be fixed by re-deriving instead of re-buying data. Confirm the terms allow storing it.
  - `odds_observations`: bigint identity PK, FKs, market/selection enums, `point numeric(5,1)`, american_price int, bookmaker_updated_at, observed_at, is_live, source.
    - UNIQUE (run, event, book, market, selection).
    - CHECK: h2h ⇔ point IS NULL; selection valid for market; price ∉ (−100, 100).
    - Indexes: `(event_id, market_type, selection, bookmaker_key, observed_at DESC)` and `(ingestion_run_id)`.
- [x] **MS-005 `pnpm collect:nfl`**
  1. **Budget guard:** monthly `sum(credits_used)` plus the estimate must stay ≤ `MONTHLY_CREDIT_BUDGET`, and the last remaining count must stay ≥ `MIN_CREDITS_REMAINING`.
  2. **Claim the run:** `INSERT … ON CONFLICT (job_key) DO NOTHING RETURNING`. The key is `live:nfl:<slot>` when scheduled, `manual:<uuid>` when run by hand.
     - If the key exists: completed → exit with no spend. Failed, or started more than 15 minutes ago → conditional reclaim (attempt+1).
  3. **Fetch** outside any transaction.
  4. **One transaction:** upsert events (update `commence_time` on flex), insert the payload and observations, mark the run completed.
  5. **On error:** record quota headers and a sanitized error in a separate statement.
- [x] **MS-006 Integration tests** against `marketscope_test`: fixture → DB, upsert, same `job_key` twice, rollback on failure, budget refusal. CI gets a `postgres:17` service and a migration-drift check.
  - **Accepted 2026-10-16:** two live runs into `marketscope_dev` produced two distinct sets of 468 observations (25 games, 4 feeds with data), 3 credits each. Re-running the same scheduled slot was a no-op.
  - _Accept:_ two runs, then SQL shows two distinct observation sets.
- [x] **MS-006b Scheduled collection** (2026-10-16): Supabase (Postgres 17, session pooler) is migrated and locked down (ADR-018). `collect-odds.yml` runs 4×/day and `migrate-production.yml` applies migrations on merge (ADR-019). Repo secrets: `DATABASE_URL`, `ODDS_API_KEY`.

## Phase 2 — Read API + Odds Board (MS-007–010)

- [x] Query layer (`packages/db/src/queries/odds.ts`): `listGames`, `getGame`, `latestQuotesForEvents` (`DISTINCT ON`, index-ordered), `gameObservationStats`, `latestCompletedRun`, `recentRuns`. ISO UTC timestamps are formatted in SQL.
- [x] Server components call the query layer directly. `GET /api/games`, `GET /api/games/:id/odds`, and `GET /api/health/data` wrap the same functions (ADR-015, `docs/API.md`).
  - Zod params; strict, bounded; `{ data, meta }` / `{ error }` envelopes; 400, 404, and 503 handling.
- [x] Freshness metadata: collection age vs book update age, labeled `recent` or `snapshot`. Stale-book detection (ADR-016).
- [x] UI:
  - `/nfl`: games grouped by ET date, filters for team, market, kickoff window, and books (GET form, ADR-017).
  - `/nfl/games/[id]`: board, per-feed coverage, history counts.
  - Consensus shown only with ≥ 3 current books.
  - Empty and error states for: DB unavailable, no snapshots, no games, no matches, unknown game.
  - No horizontal page scroll at 390 px.
- [x] Tests: query integration tests (db), API route integration tests and view-model unit tests (web).
- Deferred: shadcn/ui (ADR-017).

## Phase 3 — History + deployment (MS-011–015)

- [x] **MS-011** `GET /api/games/:id/history` (market, selection, books, from/to, resolution, gapMinutes, includeLive). Value-based changes as intervals; explicit gaps; `changes` downsampling keeps every movement (ADR-020).
- [x] **MS-012** `/nfl/games/[id]/history`:
  - Recharts step charts, line and price separate, breaks at gaps, change dots.
  - Toggle legend and crosshair tooltip.
  - Per-book first/last-observed table, change log, data-gap list.
  - Synthetic-data banners across the app (ADR-021).
- [x] **MS-015** Playwright e2e against a synthetic e2e DB, seeded through the real collector. Covers the board, filters, empty and missing-book states, detail, history charts and legend toggles, moneyline price-only view, 404, health, and phone width. Runs in a CI job; the suite was stable over 3 repeats.
- [x] **MS-013** Deployment (2026-10-16): **https://marketscope-delta.vercel.app** (private).
  - Terms reviewed (ADR-022).
  - App-level Basic auth on everything except liveness.
  - Transaction-pooler support and footer disclaimers.
  - Vercel project linked to the repo; runbook in `docs/DEPLOYMENT.md`.
- [x] **MS-014** Scheduled collection: done in MS-006b via GitHub Actions. Lambda + EventBridge stays an optional upgrade.

## Phase 4 — Market Replay (MS-016–017)

- [x] **MS-016** Replay cursor on `/nfl/games/[id]/history`:
  - Steps through actual snapshots (slider, prev/next/latest, keyboard).
  - State-at-T table, one feed per board book.
  - Consensus and dispersion at T.
  - Cursor line on both charts.
  - Movement timeline that jumps the cursor (ADR-023).
- [x] **MS-017** Data-quality correctness:
  - Stale books flagged with their age, never carried forward.
  - "First observed" / "last observed (pregame)" labels.
  - Value-based changes reported as intervals, with "across gap" flags.
  - Key-number crossings (3 and 7; crossed, landed-on, left; sign-safe).
  - `GET /api/games/:id/movements`; `/replay` index of games with history; Market Replay in the nav.

## Phase 5 — Signal Lab + first study (MS-018–021)

- [x] **MS-018/019/020** Signals A–F as pure, versioned functions (`computeSignals`):
  - Stored in `market_signals` with evidence observation ids.
  - Idempotent recompute after every scheduled collection.
  - `/signals` lab with filters, definitions, and replay deep links; game-page signals; `/api/signals`.
  - Documented in `docs/SIGNAL_DEFINITIONS.md` and ADR-024.
- [x] **MS-021** First study (`research/`, Python):
  - Pre-registered design; point-in-time `book_divergence` onsets; outcome = consensus 18–30 h later moved toward / away / not at all.
  - Chance baseline; game-clustered bootstrap CI; Python consensus cross-checked against stored signals.
  - **v1 result (2026-10-17): inconclusive.** 9 scored events from 5 games, below the pre-registered 30/15 minimum. Cross-check 13/13.
  - Re-run as history accumulates (`research/reports/outlier-convergence-v1.md`).
  - 2026-10-17 re-run with OddsPapi history: **conclusive**. 476 events from 83 games; toward-rate 29.0% vs a 10.3% chance baseline. Exploratory check: 63% of consensus moves went toward the book (CI 58.5–68.6%).

## Phase 6 — Historical data expansion

- [x] **Paid-data decision gate:** replaced by **OddsPapi**: free line-move history since Jan 2026, evaluated and validated 2026-10-17 (PROVIDER_COVERAGE.md).
- [x] **MS-022 Historical import** (`import:oddspapi`, ADR-026):
  - Completed pre-live games, stored as derived 6-hourly plus near-close snapshots.
  - One idempotent run per fixture; refuses games collected live (no mixed sources).
  - BetMGM excluded; Pinnacle stored as a reference book; no raw payloads.
- [x] **MS-023** Coverage, performance, storage (`docs/PERFORMANCE.md`, ADR-027):
  - `/data` page: live collection health, history by source, per-game × per-book spread coverage.
  - `pnpm --filter @marketscope/db explain`: EXPLAIN ANALYZE of the app's own queries, read-only.
  - Migration 0006: sort-matching `DESC NULLS FIRST` indexes (Signal Lab `LIMIT` stops early).
  - Fix: run-health queries count live runs only. Storage projection: about 35% of the free tier by the Super Bowl.

## Phase 7 — Market ML baseline (MS-024–025)

Market-only first, so Phase 10 can measure what football features add. Lives in `research/src/marketscope_research/ml/`.

- [x] **MS-024** Targets, gate, feature table. **Gate passed 2026-10-18**: 79 games, 292 positives; test week 5 has 15 games and 79 positives. Leakage audit clean (`research/reports/market-ml-gate-v1.md`).
  - **Primary target:** |consensus(t+24h) − consensus(t)| ≥ 0.5, using the nearest snapshot within ±3 h. If none exists, the label is missing. Board books only, at least 3.
  - **Secondary target:** direction, given a move.
  - **Gate,** pre-registered before results: ≥ 60 games, ≥ 150 positives, ≥ 15 test games. Otherwise exploratory only.
  - **Features:** dispersion, movement, volatility, quote age, key-number proximity, active divergence, Pinnacle − board (with a missingness flag), totals movement.
  - **Leakage audit:** a planted leaky feature must fail it.
  - **Split:** chronological and grouped by game.
- [x] **MS-025** Baselines and model card. **v1 result (2026-10-18):** logistic regression ranks moves (test AUC 0.72, CI 0.57–0.86) but its Brier and log-loss gains over the constant baseline are not yet distinguishable (the CIs include 0). Direction shows no skill. See `docs/MODEL_CARD.md` and `research/reports/market-baseline-v1.md`; re-run as v2 once the live forward check reaches 15 games.
  - Models: majority, empirical rate, volatility heuristic, logistic regression, and an outlier-direction rule.
  - Metrics: Brier, log loss, reliability, precision/recall, each with a game-clustered CI, broken out by time-to-kickoff window.
  - `docs/MODEL_CARD.md`.

## Phase 8 — Football data foundation (MS-026–028)

New Python app `apps/football/` (nflreadpy, polars, psycopg). The schema stays in Drizzle. Raw play-by-play stays in a gitignored Parquet cache; only aggregates go to Postgres.

- [x] **MS-026** (2026-10-18; 3,033 games for 2016–2026 in production; 104 of 104 odds events linked; nflverse close vs our consensus: correlation 0.996, 98.7% within 1 point) Migration 0007:
  - Tables: `nfl_teams`, `nfl_games` (results, venue, observed weather, referee, coaches, home-oriented nflverse close), `nfl_ingest_runs`.
  - Linker from odds `events` to games.
  - Seasons 2016–2026.
  - Data-quality check: the nflverse close vs our last-pregame consensus, which also confirms the sign convention.
- [x] **MS-027** Data tables:
  - [x] Team-game efficiency channels: raw, neutral and luck-adjusted variants (`nfl_team_game_stats`, 5,682 team-games 2016–2026, ADR-029). Counts match nflverse team stats 100%; EPA r = 0.996 when aligned.
  - [x] Snaps (`nfl_player_game_snaps`) and injuries (`nfl_injury_reports`, live history twice daily from 2026-10-18, ADR-030); depth charts stay in nflverse (read directly by MS-031).
  - [x] Curated `nfl_coaching_staff` with play-callers and sources: 1,473 spans 2016–2026, validated per team-week; nflverse head coaches found stale for 2024+ interims (ADR-031).
  - [x] P(plays | status, position): Out 0%, Doubtful 0.9%, Questionable 68% (2016–22); the practice-status gradient weakened in 2023–25 (`reports/plays-given-status.md`).
  - [x] `football-data.yml`, using the existing secret (daily: schedules/results/links + team stats).
- [x] **MS-028** Weather and context:
  - [x] Open-Meteo point-in-time forecasts (`nfl_weather_forecasts`, 2024+, leads 0/1/3/7 days). Wind skill fades by 7 days (r 0.74 → 0.34), so wind uses short leads only (ADR-032).
  - [x] Rest, travel, time zones, body clock, altitude, road streaks, coaching tenure (`nfl_game_context`), from a 49-venue catalog with overrides for nflverse's mislabeled 2025 international games.
  - Week-18 clinch/elimination state moved to MS-034 (needs tiebreakers).

## Phase 9 — MarketScope Ratings (MS-029–034)

- [x] **MS-029** Evaluation harness:
  - Walk-forward runner, clustered CIs, ablations.
  - Benchmarks: naive, SRS, Elo, market-implied ratings.
  - 2023–24 margin MAE: close 9.84, Elo 10.33, SRS 10.37, market-implied 10.37, naive 11.16 (ADR-033, `apps/football/reports/benchmarks.md`).
- [x] **MS-030** Kalman unit ratings (engine and evaluation):
  - Channel filters (pass, rush, success rate, points per drive, special teams), ML fit on 2016–22, game layer, ablations.
  - 2023–24: ties Elo/SRS (10.33); better in weeks 1–4; bar not met by unit ratings alone (ADR-034).
- [x] **MS-030b** KenPom contract outputs (ADR-035):
  - AdjO, AdjD, AdjST, AdjPace, AdjEM, each with a standard error.
  - Luck and its decomposition, SOS, Five Factors.
  - `kenpom_classic` benchmark.
  - Point-in-time `rating_snapshots` for 2016–26.
  - Totals from pace × points per drive (2023–24: −0.36 vs naive, +0.26 vs the close).
- [x] **MS-031a** QB layer (ADR-036):
  - Point-in-time expected starter (92% accurate), shrunk QB ratings, team QB baseline, P(plays | Questionable).
  - Oracle vs expected starter quantified. 2023–24: overall null; QB-change games −0.19 (CI includes 0).
- [x] **MS-031b** Non-QB availability (ADR-037):
  - Snap-share-weighted absences by position group × learned values, expected value over P(plays | status).
  - 2023–24: model MAE 10.25 (Elo 10.33, SRS 10.37, close 9.84); availability +0.08 (borderline).
- [x] **MS-032a** Factor selection and probabilities (ADR-038):
  - Pre-registered rule; none of 10 candidates kept; RB absence dropped.
  - Key-number margin distribution adopted.
  - Against the close the model's cover probabilities are worse than a coin flip.
- [x] **MS-032b** Freeze `ratings-v1`, 2025 test (once), parameter comparison, live `model_predictions` (ADR-039):
  - 2025: MAE 10.06 (Elo 10.19, SRS 10.19, close 9.67); vs Elo −0.13 (CI includes 0), vs close +0.39.
- [x] **MS-033a** Ratings UI (ADR-040):
  - `/ratings` (KenPom table, week time machine, sortable ranks, conference filter), `/teams/[abbr]` (ratings, trend, Five Factors, luck, schedule with model estimates, staff), `/api/ratings`.
  - Synthetic ratings seed for e2e; EXPLAIN review.
- [x] **MS-033b** Matchups, scorecard and game panel (ADR-041):
  - `/matchups` (FanMatch analog: model scores, win probability, contribution waterfall, expected QBs, consensus or close, quality and excitement), `/model` (live forward test vs results and the close, 2025 test record), the game-page model panel, `/api/matchups`, `/api/model`.
- [x] **MS-034** Season simulation (ADR-042):
  - Posterior strength draws + weekly drift, key-number games, NFL tiebreakers through SOS (reproduce every 2016–24 playoff field), bracket.
  - `season_projections` for every week since 2016; `/projections`, team-page season outlook, `/api/projections`.
  - Backtest 2016–24: better than coin flips on playoffs/division/#1 seed/wins (CIs exclude 0), calibrated; no Super Bowl skill.

## Phase 10 — Research studies + ML with football features (MS-035–036)

- [ ] **MS-035** Pre-registered studies (`research/PREREGISTRATION.md`, ADR-043/044).
  - **035a done:** R1, R3, R4 and R5 in `research/reports/football-studies-v1.md`. No primary claim was met; R3 was one windy game short of its gate.
  - **035b done:**
    - R6 (the blend is worse than the close) and R7 (no play-caller continuity effect once the QB is held fixed), under addendum A.
    - The `/research` page.
  - **035c done:**
    - Coaching-data audit (ADR-045). R6 and R7 re-run on the corrected data, both unchanged.
    - Historical injury studies R2h (no claim) and R2w (claim met: about 0.4 pts per newly-out starter), ADR-046.
  - **Remaining:** the live R2 and the R3 re-run, once their gates are met.
  - R1: market accuracy over time.
  - R2: injury-news event study.
  - R3: weather → totals.
  - R4: is performance priced?
  - R5: luck regression.
  - R6: model + market blend.
  - R7: play-caller impact.
- [x] **MS-036** Re-run the Phase 7 pipeline with football features (ADR-047, `research/reports/market-football-v1.md`). No lift on will-it-move, and worse on direction (overfit on a 32-game training set). Forward check pending.

## Phase 11 — Portfolio release (MS-037+)

- [x] **MS-037** Portfolio release (ADR-048):
  - Architecture diagram and schema overview (ARCHITECTURE.md).
  - Screenshots from the synthetic database (`docs/screenshots/`).
  - Accessibility pass: axe-core WCAG 2.1 AA on every page in CI, contrast and link fixes, a skip link (ACCESSIBILITY.md).
  - Secret audit: clean (SECURITY.md).
  - README rewrite and case study (CASE_STUDY.md).

---

## Post-release projects

- [x] **MS-038** Invite-only accounts (ADR-049). Better Auth (username or email + password), a login page, `/account` (change password), the account CLI, a rate-limited and CSRF-guarded sign-in. Replaces the shared Basic-auth password.
- [x] **MS-039** ratings-v2 (QB-keyed offensive reversion, ADR-050). Pre-registered, tested and **not adopted**: the likelihood was 38.4 vs 38.6, and the 2023–24 changes were within noise. ratings-v1 stays.
- [x] **MS-040** ML Lab page (`/ml-lab`): the market-movement experiments, their verdicts and the model's main features.
- [x] **MS-040** Chart text alternatives for screen readers (line history, rating trend). A live VoiceOver walkthrough is still to do.

---

## Phase 12 — Sharp-Market Lab (MS-041+, ADR-051)

The goal is to study the market for moves that indicate sharp betting, learn from them, and test whether any signals or systems are profitable. CLV is the yardstick.

- [x] **MS-041** Data-source evaluation (`docs/DATA_SOURCES.md`). OddsPapi's free history has Pinnacle, Circa, Bookmaker.eu and the exchanges at minute level, with limits (tested). Paid options are costed; licensed splits come from Sportradar (quote) or SharpAPI (terms to confirm).
- [x] **MS-042** Line-move event store (`line_moves`), minute-level for sharp and retail books, every 2026 game, with a nightly job. Storage is measured first.
- [x] **MS-043** Sharp-market study, pre-registered: lead-lag, steam, stale retail lines, limits and key numbers, each scored by CLV. New versioned signals.
  - [x] Pre-registration (Addenda C, D), study code, discovery run on weeks 1–6 (ADR-053): S1, S2 and S3 met as discovery claims.
  - [x] Confirmation on weeks 7–14 (ADR-078): S1 0.741 (0.691–0.789), S2 +0.47 points (+0.38 to +0.57), S2b +0.51 and S3 +0.17 confirmed, all surviving Holm; S2c price-aware value −0.8% (−1.7 to +0.2), no claim. Pinnacle leads and stale retail numbers beat the close in points, but not once the price is counted, so no signal is built.
- [x] **MS-044** System backtester and Wong teasers (2016–25 nflverse closes, plus 2026 from our lines). Primary: no claim at −125 (ADR-054); `/systems`.
- [x] **MS-045a** System catalog F1–F10 (pre-registered; 0 of 10 supported; ADR-055).
- [x] **MS-045** Paper portfolio (immutable pre-kickoff paper positions, graded, with CLV; `/portfolio`; ADR-056).
- [x] **MS-046** Machine learning on minute-level market state (pre-registered, Addenda G and H).
  - [x] Discovery, walk-forward on weeks 3–6 (ADR-057): G1 Pinnacle direction, no claim (worse than baseline); G2 retail value, no claim (break-even). Price-aware re-score of S2: −2.0%.
  - [x] Confirmation (ADR-078): G1 the opposite (log loss +0.407 worse than the baseline); G2 +1.7% (−1.7 to +5.7), no claim.
- [x] **MS-047** Injury news and the line (pre-registered, Addendum I).
  - [x] Discovery, weeks 2–6 (ADR-058): I1 no claim (the official report window holds almost none of the move; about two-thirds is priced four days out); I2 inconclusive (18 cases, gate 50).
  - [x] Confirmation (ADR-078): I1 +0.06 points per event (−0.03 to +0.16), no claim; I2 +5.1% (−0.1 to +9.8) on 33 cases, inconclusive (gate 50).
- [ ] **MS-048** (needs a near-real-time feed: OddsPapi permission or a paid plan) Live collector and alerts; live paper positions for market-signal strategies.
- [ ] **MS-049** (needs licensed splits) Reverse line movement.
- [x] **MS-050** Openers and totals, price-aware (pre-registered, Addendum J).
  - [x] Discovery, weeks 1–6 (ADR-059): J1 openers no claim (21 cases); J2 stale totals −1.8% (below 0); J3 better-than-Pinnacle totals −3.0%.
  - [x] Confirmation (ADR-078): J1 −1.8% (−4.5 to +1.2), no claim; J2 −1.2% (−2.0 to −0.3), the opposite.
- [x] **MS-051** Exchanges, price-aware with fees (pre-registered, Addenda K and L).
  - [x] Exchange import (Novig, ProphetX, Kalshi spreads and totals; 217k rows, about 46 MB) and discovery, weeks 1–6 (ADR-060): K1 stale exchange prices −1.2% after fees (below 0); K2 −3.0%. Novig +0.4% (exploratory), registered as K1n.
  - [x] Confirmation (ADR-078): K1 −1.4% (−1.9 to −0.9), the opposite; K1n Novig +0.1% (−0.5 to +0.6), no claim.
- [x] **Phase 12 write-up:** `docs/CASE_STUDY.md` and the README updated with the market findings; screenshots refreshed.

---

## Approval checkpoints

**Standing approvals (2026-10-16):**

- Claude merges its own PRs once CI is green.
- Claude spends Odds API credits within the collector's guards (`MONTHLY_CREDIT_BUDGET=400`, `MIN_CREDITS_REMAINING=25`).

**Still ask before:**

- Adding repo secrets.
- Creating any cloud resource.
- Buying any paid plan or raising the credit budget.
- Opening the site (a sign-up page or no login).

Managed DB: **Supabase**, used as Postgres only (ADR-018). Its session-pooler URL is stored locally as `SUPABASE_DATABASE_URL` in `apps/collector/.env.local`, and in GitHub as the `DATABASE_URL` secret.

## Concepts (Claude implements; explains these in milestone summaries)

Jack doesn't write code for the project. These are the ideas he should be able to explain in interviews, and each milestone summary should cover the relevant ones:

- American odds, implied probability, and overround: Phase 0
- Normalization at the boundary; why team orientation comes from event metadata: Phase 0
- The run claim/retry state machine and idempotency keys: Phase 1
- `bookmaker_updated_at` vs `observed_at` vs `provider_snapshot_at`: Phase 1
- Transactions, constraints, and indexes on an append-only table: Phase 1
- `DISTINCT ON` for latest-quote-per-book: Phase 2
- `LAG()` window functions for line movement: Phase 4
- Data leakage and chronological, game-grouped splits: Phase 7
- Point-in-time joins; filtered vs smoothed estimates (Kalman): Phases 8–9
- Opponent adjustment (classic KenPom iteration vs state-space filter): Phase 9
- Walk-forward evaluation, ablations, and why the closing line is the benchmark: Phase 9
- Event studies (injury news, weather): Phase 10
- Devig methods (multiplicative, power, Shin), EV, Kelly and fractional Kelly; one specification in two languages held to a shared fixture: Phase 17
- Power and sample size, multiple testing and best-of-N nulls, bootstrap and Monte Carlo risk, the favorite–longshot bias: Phase 17
- The evidence ladder; calibration slopes; a power check that is also a sign check (when the measure is forecast by what the rule already sees): Phase 17
- Best-price hold, and why a middle is worth only the sum of its two positions; fee-adjusted exchange prices: Phase 17
- Additive data versioning (content-hashed add-ons beside a frozen dataset) and as-of joins in DuckDB: Phase 17
- Point-in-time ratings vs hindsight evaluation lenses (champion badges, results-based tables): Phase 18

## Phase 13 — Real value on NFL spreads, totals and moneylines (MS-052+, ADR-061)

**Goal:** test the sources of main-line value that sharp bettors actually use, on better fair prices. Phase 12 tested whether following Pinnacle pays, which it doesn't, with tight intervals. Phase 13 tests:

- being early on information;
- a model that predicts the move from the open;
- one market mis-priced against another: moneyline versus spread, alternate lines and teasers.

The phase is NFL only and free first. A criteria-based gate decides whether paid history is worth buying.

- [x] **MS-052** Research data lake (ADR-061, ADR-064): full spread, total and moneyline ladders for 10 books and exchanges as Parquet (DuckDB), streamed with no size limit, rebuilt on demand from free history. 93 games and 37.3 million entries in 151 MB; matches `line_moves` at 100% (Kalshi 99.93%).
- [x] **MS-053** Fair-value engine v2 (ADR-062): kernel margin model (−0.13 log loss; the total turned out not to help), kernel total model (−0.09), Shin devig; frozen parameters in `fair_value_params.json`.
- [x] **MS-054** Cross-market value: moneyline against the book's own spread; same-line retail prices against the consensus fair price.
  - [x] Discovery (ADR-064):
    - A: −4.9%, the opposite of the hypothesis.
    - B: +3.6% as registered, but weakened by ghost markets and engine tails. After corrections it is +2.2% (−0.1 to +4.3) direct-scored, so inconclusive.
  - [x] Confirmation on weeks 7–14 (ADR-078): A −3.2% (−5.4 to −1.1), the opposite again. B corroborated (30 positions): engine +0.3% (−1.0 to +3.2), direct −5.4%: no claim.
- [x] **MS-055** Alternate lines and model-based teasers ("Wong 2.0").
  - [x] MS-055a model-priced teaser legs (ADR-063): 74.5% on 2023–25, break-even, no claim; `wong-model` paper strategy.
  - [x] MS-055b alternate ladders (ADR-064): +4.3% as registered, withdrawn as an engine-tail artifact. Against the sharp books' own same-line prices it is −3.6%.
  - [x] MS-055b confirmation (ADR-078): engine +3.6%, direct −6.2% (−7.5 to −4.8): no claim, the same artifact. Within 1 point of the main line: −2.7%.
- [ ] **MS-056** Information timing (Addendum U, ADR-068): weather-forecast revisions from archived Open-Meteo runs, as event studies.
  - [x] Discovery: inconclusive (2 games with events); Pinnacle shows no detectable reaction to ECMWF wind revisions (908 runs).
  - [ ] Confirmation on weeks 7–18 (after week 18).
  - Injury half not registered: no free source with minute-level publication times (a paid-data case).
- [x] **MS-057** Does the market move toward the MarketScope model from the open?
  - [x] Discovery (ADR-063): slope +0.116 (+0.048 to +0.189), a discovery claim; early-line value −1.0%, no claim.
  - [x] Confirmation (ADR-078): slope +0.122 (−0.003 to +0.229), not confirmed; early-line value −0.1%.
- [x] **MS-058** Ghost markets in the collector (ADR-065): near-even and flat-pair rules checked against our own The Odds API snapshots; corrections in `line_move_fixes` (backfilled), shown on the replay page; `line_moves` unchanged for the registered studies.
- **Standing rule: future pre-registrations confirm on weeks 7–18** (plus playoffs where the question allows): about 55% more games than weeks 7–14, at no cost. Registered confirmations keep weeks 7–14.
- [x] **MS-059** Fair-value engine v3 (ADR-066): logit-scale line conversion fitted to the sharp books' own alternate prices (outcome-free); adopted for spreads (KL −19%) and totals (−46%), moneylines stay v2; v3 secondaries in the MS-054/055b/057 confirmation reports.
- [x] **Paid-data gate:** buy The Odds API history ($119, one month) only if MS-057 or MS-054 B shows a positive estimate too uncertain to decide on one season. Not triggered (ADR-078): the MS-057 slope didn't confirm (ADR-063's condition) and MS-054 B's direct-scored mean is negative. Buying to test the slope at scale remains Jack's option.

## Phase 14 — Evidence, reproducibility and operations (ADR-067+)

Prompted by an external review (of commit `7a62f87`), reconciled against the local state on 2026-10-22. Ordered by dependency; each item has acceptance criteria in the plan recorded in `docs/PROJECT_STATUS.md`.

- [x] **Timestamps and reconstruction** (ADR-067): instants, not text; zone required; per-outcome order asserted; ties kept in provider order. Measured impact on existing data: none.
- [x] **Evaluation boundaries** (Addenda V and W, ADR-069): frozen-first subsets, week-block bootstrap, declared confirmation family with a Holm sensitivity, and MS-057's shared-line check (a market baseline and permutation nulls).
- [x] **Dataset identity and reproducible runs** (ADR-070; dataset `lake-2d40bfbafd04b8f2`; private Supabase Storage copy, ADR-073): lake manifest v2 (schema and transform versions, file and catalog hashes, coverage), dataset ID independent of build time, atomic resumable builds, run records per report, peak-memory measurement, and a snapshot/restore command. Durable private copy: needs approval (a Supabase Storage bucket).
- [x] **Generated results** (ADR-072): five cards (C1, C2, A1, M3, F1) read runner output; the older cards move over when their runners next run.
- [x] **Operations:**
  - [x] partial imports marked `partial` and retryable; gap-based freshness per dataset in `/api/health/data` (ADR-071);
  - [x] backup and restore of the serving database demonstrated (ADR-075);
  - [x] streaming JSON in the TypeScript importer (ADR-076); the 5 partial games were re-imported.
- [x] **One complete ML workflow** (ADR-074): ratings-v1 with a versioned dataset, feature schema, reloadable artifact, prediction provenance, and a generated model card.
- [x] **Data and service gap analysis** in `docs/DATA_SOURCES.md` (no purchases).
- [x] **Reviewer documentation:** README, case study and architecture around three stories, plus a synthetic walkthrough.

## Phase 15 — Who plays (MS-060, ADR-077)

- [x] **MS-060 audit and design:** expected starters and availability audited (`reports/starter-audit.md`); ratings-v1.1 pre-registered (`ratings/design_v1_1.py`).
- [x] **MS-060 fit and reruns:** adopted on non-inferiority; 2023–24 validation, 2025 labeled re-run, 2026 retrospective, season simulation, R2h and R6 sensitivity reruns (ADR-077).
- [x] **MS-060 live:** v1.1 estimates beside v1; site shows v1.1 with v1 standing in for earlier games; estimates timed after nflverse refreshes; starters from play-by-play stored on `nfl_games`.
- [x] **R7 sensitivity rerun** with play-by-play starters (`research/reports/r7-play-caller-pbp-starters.md`): primary +0.02 (−0.23 to +0.25), unchanged; no claim.

## Phase 16 — Injuries and news (MS-061–064, ADR-079+)

Jack's request (2026-12-20): injuries on every matchup, news into the model as fast as it breaks, and whether QBs and missing starters deserve more weight.

- [x] **MS-061 Injuries on the matchups** (ADR-079): every listed player beside each estimate, with the designation, reserve list and IR arithmetic, snaps, and his term in the estimate; significant absences on each card; `/matchups/[game]/injuries`.
- [ ] **MS-062 News speed** (Miami week 15: the depth chart lagged the news by two days):
  - [ ] pre-registered rule change: the freshest depth chart (lead 6 h instead of 24 h), as a new version on v1.1's parameters;
  - [x] ~~sourced overrides entered by hand~~ (Jack: no manual entry; replaced by the free feeds);
  - [x] free feeds logged forward (ADR-081): Sleeper daily; ESPN's injuries feed hourly once Jack turns it on (`NEWS_ESPN`); shown on the injuries page, not used by any model;
  - [ ] measure each source's lead over nflverse and how often it names the actual starter (forward), as the evidence for ratings-v1.2's inputs;
  - [ ] the paid option: X API pay-per-use for reporters' posts (Schefter is not active on Bluesky), with automatic extraction. Only if the free feeds leave a measured gap; needs Jack's approval.
- [x] **MS-063 QBs and missing starters, pre-registered** (ADR-080: the line prices a missing QB; only the QB–coach pairings pass, fragile): do the model and the close under-adjust when the starting QB is out or many starters are missing (count and nonlinearity)? Do QB–head coach and QB–play-caller continuity add anything? Select on 2016–22, validate on 2023–24, using the ≤ 0 rule for new factors.
- [x] **MS-064 Long absences and returns, pre-registered** (ADR-080: passes on 2023–24, not in 2025–26; IR return rates) (`ratings/design_ms064.py`): the availability layer stops counting a starter after three missed games and never credits a return (Nacua and Sewell showed 0). Candidate: count each absence against how much of it the ratings have already learned (a half-life in games), with a return credit; v1.1's residuals by absence length; how often players on IR play once eligible.
- [ ] **ratings-v1.2** (design pre-registered in `ratings/design_v1_2.py`, 2026-12-20): MS-064's memory-matched availability with receivers by target share, the QB–head coach pairing, a 6-hour chart lead, and ESPN/Sleeper news as inputs (forward only). Gate 1 on 2023–24 before going live; shown after 40 forward games if non-inferior to v1.1.
  - [x] timing addendum (`ratings/design_v1_2_timing.py`, 1b7a780): estimates at every run plus a post-inactives estimate per kickoff window; charts and news up to the estimate time; inactives (ESPN live, nflverse INA in history);
  - [x] kickoff-window and post-game workflows (ADR-084: post-inactives estimates; ratings refreshed after each game window);
  - [x] fit and gate 1 (ADR-085: −0.096 on 2023–24, optimistic; 2025 +0.002, 2026 +0.055);
  - [x] live beside v1.1 (news inputs read point in time from `nfl_news_status`);
  - [ ] gate 2 at 40 forward games.
- [x] **MS-065 Player quality for non-QBs, pre-registered** (ADR-082: receivers by target share pass, barely; RBs by touches fail): value skill players by what they do (target share, receiving and rushing EPA), not only snap share. Linemen have no free quality data.
- [x] **MS-066 Player value for every position, pre-registered** (ADR-086: OL pass-protection plus-minus passes, r +0.41 with on-field plus-minus; the other nine groups don't) (`ratings/design_ms066.py`): OL by market prior and pass/run-block plus-minus (snaps × team pressure), front seven by pressures and stops, DBs by coverage, WR/TE by air yards / WOPR / expected points / efficiency, RBs by expected points and rush yards over expected, QB CPOE and pressure-to-sack, kicker value, team pressure and explosive-play features; one choice per group in-sample (2018–22), tested on 2023–24; OL checked against participation plus-minus and ESPN win rates (paid gate if weak); then ratings-v1.3.
- [x] **ratings-v1.3, pre-registered before it is fitted** (ADR-087: gate 1 failed, +0.008 vs v1.2; a published null): ratings-v1.2 plus linemen valued by pass-protection plus-minus (MS-066 OL-b); fit 2018–22; gate 1; live as a candidate.
- [x] **MS-068 Model edge, line movement and systems, pre-registered** (Addendum X; ADR-089): no value against the close; the market moves toward the model from the opener (+0.38 per point, every season); CLV grows with the edge; profit only at edges ≥ 5 on 59 bets, unconfirmed.
  - [x] paper strategies at the first quote (edge ≥ 3 and ≥ 5, edge-proportional stakes; migration 0027 stake), placed after each collection; evaluated on positions placed within 12 h of their quote;
  - [ ] The Odds API 2020–25 openers (paid gate: Jack's decision).
- [x] **MS-067 Player value (WAR) for every position** (`ratings/design_ms067.py`; ADR-091: values on the points scale, weight → −1 with more seasons; −0.005, not significant): FTN allowed (ADR-088); lineup plus-minus 2016–25 with box-score priors, box-score model for in-season values, test in the availability layer under the rolling-origin protocol.
- [x] **MS-067b, season value and forecast value** (ADR-093: C3 passes, not significant; C3b fails; season value compressed 2.8× for QBs; Tagovailoa 21st) (ADR-091 amendment; pre-registered in `ratings/design_ms067b.py`): season value with a cross-validated penalty per group and replacement from actual backups; forecast value with season weights chosen out of sample; the C3b QB variant computed. Pre-registered first.
- [x] **MS-068 confirmation on free 2022–25 openers** (Addendum AA, ADR-095): E2 and D3 confirmed on 2022–24; E2-5 not; the effect needs early openers.
- [x] **ratings-v1.4, pre-registered before it is fitted** (`ratings/design_v1_4.py`; ADR-105: gate 1 failed, +0.113 MAE on 2023–24; a published null): v1.2 with the forecast-value availability term (ADR-091, ADR-093; the QB term stays EPA-based); rolling-origin gate 1; live as a candidate.
- [x] **ratings-v3, the new EPA** (ADR-126: non-inferior in 3 of 4 comparisons; +0.101 vs v1.1 in 2026 → live candidate, gate 2) (ADR-122; pre-registered in `ratings/design_v3.py`; ratings-v2 is MS-039's unadopted model): v1.2's design re-fitted on nflfastR 7.0 play-by-play; non-inferior to v1.2 and v1.1 on 2023–25 and retrospective 2026 → shown.
- [x] **Player value on the site (C4):** `/players` (forecast and season value by position), `/players/[id]`, "Players by value" on team pages, `nfl_player_values` (migration 0028), daily `ingest player-values`; the injuries view keeps the model's own breakdown (v1.4 failed, ADR-105). Was: "Players by value" on team pages, `/players/[id]`, value in the injuries view, CC-BY-SA notice.
- [x] **Injuries view, round 2** (ADR-081): significant absences sorted by value when playing, that value beside the estimate's term, and Part C's return rates instead of "eligible to return".

## Phase 17 — The quantitative method layer (MS-069–075, ADR-090+)

Prompted by two quant notes Jack shared (2026-12-20): Jasper Bell, "How to Use Statistics to Win on Prediction Markets", and Goaty/@holyliquidd, "The Quantitative Edge in Sports Pricing". About 70% of their method is already here. Phase 17 adds the rest:

- sizing and risk;
- power and sample size;
- a count of every test;
- two studies and a new prediction-market venue.

Jack's decisions:

- **Sizing:** research plus an educational calculator.
- **Polymarket:** research lake only, after a terms check.

- [x] **MS-069 Shared quant core** (ADR-090): `pricing.ts` and `quant.py`, one API, held to the 62-case `pricing-cases.json` (every worked example in both notes) in Vitest and pytest.
- [x] **MS-070 Evidence layer** (ADR-092): every `/research` card shows its evidence level (no claim → discovery → strong discovery → confirmed out of sample) and its power (minimum detectable effect; the sample an open question would need), derived from the card's own interval with no re-runs; a standing pre-registration rule requires a power statement in every new addendum.
- [x] **MS-071 Trials ledger** (ADR-094): `research/trials_registry.json` counts every registered claim rule (68; 67 run; 13 claims against ~1.7 expected by chance; 4 confirmed, 3 not, 6 waiting), test-guarded against PREREGISTRATION.md and the confirmation family; best-of-N nulls for the systems catalogs; ratings factor gates counted separately (34 candidates, 8 kept); shown on `/research`.
- [x] **MS-072 Sizing and risk** (ADR-096):
  - quarter-Kelly (2% cap) per paper strategy, at the record (Beta-shrunk) and at the rate it can defend (Wilson lower bound); sized only at evidence level 4, so every size is 0 today;
  - a week-block bootstrap fan of units and drawdowns on `/portfolio` (2,000 resamples, seeded; at least 4 weeks and 20 results);
  - a `/methods` page: the five-question check linked to where the site answers each, the evidence ladder, and a calculator on user-entered numbers only (devig three ways, EV and Kelly less model error, positions needed, combo margin, middle break-even).
- [x] **MS-073 Favorite–longshot bias, pre-registered** (Addendum Y, ADR-098): no bias detected at the NFL close. Calibration slope 1.030 (0.947–1.118) in 2016–22 and 1.035 (0.879–1.215) in 2023–26, against a minimum detectable change of about 0.18; Shin stays the engine's devig; ten 2026 venues described (exchanges keep 0.5–1.0% margin, US retail 4.1–4.3%).
- [x] **MS-074 Locks, middles and best-price hold, pre-registered** (Addendum Z, descriptive; ADR-100): best-price hold 1.9% / 2.9% / 3.4% (moneyline / spread / total) against 4.6–4.8% at one book; 18 moneyline locks in 13 games, none verified; 814 middle pairs landed 4.1% against an 8.2% break-even, −3.7% per unit at the sharp close. Second run after week 18; a best-price hold figure on game pages only if it holds.
- [x] **MS-075a Polymarket in the research lake** (ADR-102): Jack proceeded after the terms check (no data license; automated collection restricted; his call, local research only, never on the site). Moneylines for all 209 games from OddsPapi's free per-outcome history, stored as a lake add-on so the core dataset ID is unchanged. Polymarket tracks Pinnacle within 0.5 points; its 1% spread plus a 5% taker fee leaves a 3.3% margin, so it was the strict best price on at most 1% of sides (Novig, no fee, sets the best price).
- [x] **MS-075b K1's stale-price test on Polymarket: not registered** (power check, ADR-102). On decision-time prices only, a moneyline K1 finds 985 cases in 186 games, already worth a median −3.3% after the fee at Pinnacle's current no-vig price (8% above 0), so its sign is known; the 2-point variant is near 0 but has 21 cases. No close or result was read.

Phase 17 is complete (MS-069–075). **Due after week 18 (about 2027-01-11), owner: the remaining session** (commands in CLAUDE.md):

- [ ] Refresh the lake: `lake build`, then `lake addon-build --venue polymarket`; `lake verify`.
- [ ] MS-074 second run: `run_middles --out reports/middles-2026.md`; update ADR-100's numbers. A best-price hold figure on game pages only with Jack's approval.
- [ ] MS-073 Y5 venues with Polymarket (added as a row beside the registered venues, on the same games): `run_longshot --phase confirmation`, exploratory only; Y1 is unchanged.
- [ ] MS-056 confirmation on weeks 7–18: `run_weather_timing --phase confirmation`.
- [ ] MS-035 gates: rerun `run_football_studies`; report R3 (wind, 29 of 30 games in October) and the live R2 only if their gates are now met.

## Phase 18 — The champion lens (MS-076–077, ADR-097+)

Jack's request (2026-12-21): KenPom highlights each season's champion, and its final #1 is usually the champion. Show our ratings the same way and test thoroughly how well they identify the Super Bowl winner. Fix the week picker, which offered only 2026's weeks after a season switch.

Jack's decisions:

- **History:** the archive and the study go back to 2003 (the filter starts in 2002, the first 32-team season).
- **Tuning:** the champion is an evaluation lens only. Changes reach the displayed rating only through factors that pass the existing gates on all games (rule 8).

- [x] **MS-076a Season-aware pickers** (ADR-097): every season's own weeks; a past season opens on its final snapshot (matchups: Week 1); works without JavaScript.
- [x] **MS-076b Champion and playoff results** (ADR-097 amendment): a playoff-result badge (Champion, Lost SB, Conf, Div, WC) and a highlighted champion row on every week of a completed season, labeled as the season's outcome shown for hindsight comparison.
- [x] **MS-076c Ratings archive 2003–2015** (ADR-097 amendment; written to production 2026-12-21; seam 0.15 AdjEM in 2016, below 0.002 from 2023): frozen ratings-v1.1 params, filter from 2002; stored 2016+ snapshots unchanged (convergence checked).
- [x] **MS-076d Projections archive 2003–2015** (ADR-097 amendment): `ingest projections-archive`, units-only replay from 2002, labeled on `/projections`; range-limited replace.
- [x] **MS-077 Do the ratings find the champion?** (Addendum AB, ADR-099: the champion was top 5 before the playoffs in 15 of 23 seasons, #1 in 2; final #1 in 8 vs Elo 17, because results-based tables count the playoff wins; playoff games within noise across models). A pre-registered addendum: a descriptive champion rank by checkpoint against benchmarks; the predictive endpoints (all playoff games, and bracket P(champion) from pre-playoff ratings) with a power statement; diagnostics feed candidate factors only through the gates.
- [x] **MS-078 Backup-QB games in the rating filters** (ADR-103: K1 chose no down-weighting in any season; K2 passes the rule, −0.003 MAE, not significant; no change to the displayed rating) (pre-registered in `ratings/design_ms078.py` before any computation): down-weight unit observations from team-games the established QB didn't start (K1 all, K2 the last two regular-season weeks); rolling origin 2019–26 against ratings-v1.1; kept only for a new pre-registered version. Runner and results next.

## Phase 19 — Every Arizona book, line shopping and +EV tests (MS-090–096, ADR-106+)

Jack's request (2026-12-21): comprehensive book coverage, line shopping across every book and prediction market he can use in Arizona, and research-backed +EV strategies.

Jack's decisions:

- **Cost:** free first. The Odds API's $59 plan only if a confirmed strategy needs it (gate after MS-095).
- **Books:** filter by any book, plus a "My books" view. Research always considers every book.
- **Bets and stakes** may be shown on his own account only. The rule change lands with MS-092.
- **Markets:** spreads, totals and moneylines first, core props after.

- [x] **MS-090 Storage** (ADR-106): exchange line moves every 15 minutes, the full history archived and verified; database size on `/data`. Applied to production: 452 MB to 284 MB.
- [x] **MS-091 All Arizona books, free** (ADR-107): one book catalog with Arizona status; theScore, BetRivers, Bally, Kalshi and ProphetX in the live feed at the same 3 credits; 2026 backfill of the new books in the lake; `/data` separates "not posted yet" from "missing".
- [x] **MS-092 My books and `/shop`** (ADR-108): owner role, registered books, best price per exact line with fees and quote age. The manual refresh button waits for Jack to approve a new hosting secret.
- [x] **MS-093 Portfolio at real prices** (ADR-109): results at any book's price from the stored snapshots, and an owner-only log of real bets at `/portfolio/bets`.
- [ ] **MS-094 Strategy tests, pre-registered** (Addendum AC). Discovery on weeks 1–9 is done (`research/reports/arizona-value-discovery.md`):
  - Crossed prices met the rule at +3.3% per unit, but our own snapshots confirm only 1 of 6 checkable prices. The edge may be feed errors.
  - Following Pinnacle's moves failed (−0.3%).
  - Registered next (Addendum AD, ADR-120): the crossed-price rule on prices we collect ourselves, with Pinnacle now in the live feed at no extra cost. Scored after the Super Bowl, with the confirmation of the first two.
- [x] **MS-095 +EV finder and game brief** (ADR-121; owner only): the value finder, a bonus and boost calculator, and a brief on each game page.
  - Done: the value finder at `/nfl?view=value` (ADR-121), and the bonus calculator at `/portfolio/bonuses`.
- [ ] **Paid-data gate:** buy only for a confirmed strategy that needs fresher quotes, live Caesars and Fanatics if OddsPapi declines polling, or props.
- [ ] **MS-096 Core props** (Addendum AE), on OddsPapi's free history. Weeks 1–9 are done (`research/reports/props-discovery.md`):
  - Prop prices above the sharp books met the rule (+2.9%), but other books' closes say about +1% and the bets themselves lost, within a wide interval. Unders broke even.
  - Collecting now (Addendum AF, ADR-123): one live receptions snapshot per game, 1 credit each, to check whether the history feed's prop prices are real. Compared once 30 games are final (`prop_check`, MS-146).

## Phase 20 — Stability, speed and fewer tabs (MS-097–101, ADR-110+)

Jack's request (2026-12-21): the site is slow and crashes, and it has too many tabs. Jack uses Ratings, Matchups and Portfolio most.

Jack's decisions: five tabs (Odds, Matchups, Ratings, Portfolio, Research) with Data in the footer; Odds opens on the board; the research pages stay separate under one tab bar.

- [x] **MS-097 Stop the hangs** (ADR-110): node-postgres in the web app, time limits, error pages, a 503 when the session check fails, and no session tokens in logs.
- [x] **MS-098 Cut wasted work** (ADR-110 amendment): no link prefetching, index lookups for the ratings version, weeks and freshness, cached `/data` coverage, one session read per page render, loading states.
- [x] **MS-099 Five tabs** (ADR-111): Odds Board and Line Shop are two views of `/nfl`; old addresses keep working.
- [x] **MS-100 Lighter pages:** the bundle report showed the chart library already loads only on the pages with charts, so nothing was split further. The validation library no longer reaches the browser (31 KB less on game history).
- [x] **MS-101 Lighter jobs** (ADR-112): the ratings and projections jobs write only seasons whose rows changed, compared by content.
- [x] **MS-155 The page stays where you are** (ADR-163): sorting, filtering, switching a view and saving no longer jump to the top. Another page still opens at its top.

## Phase 21 — A portfolio you can follow (MS-102–105, ADR-124+)

Jack's request (2026-12-22): track Wong teasers as real two-leg bets, find the best teaser price in Arizona, describe every system in plain words, show where value is in this week's games, and build machine-learning models on our data.

- [x] **MS-102 Teaser tickets:** two-leg tickets that could really have been placed (both legs from one book in one snapshot, before the first kickoff), with each book's published price and push rule.
- [x] **MS-103 System guide:** what each system does, why it might work and what the evidence says, F10 included.
- [x] **MS-104 This week's board:** every system's picks for upcoming games, at the best current price, valued against Pinnacle.
- [x] **MS-105 Props model** (Addendum AG): a football-only projection tested against prop prices. Discovery: prices move slightly toward it and it adds information on results, but its own probabilities lose to the books' margin. The blended rule is registered for week 10 onward (Addendum AH).

## Phase 22 — Player value 2.0 (MS-106, ADR-127+)

Jack's request (2026-12-22): the `/players` rankings put a 2-game QB, backup running backs and a replaced starter near the top, show 365-day games, rank linemen like their teams, and miss blocking tight ends. Re-evaluate the model and its data with advanced stats and free providers, on offense and defense. Plan: `docs/PLAYER_VALUE.md`.

- [x] **MS-106 Player value 2.0** (ADR-127; pre-registered in `ratings/design_ms106.py`; report `apps/football/reports/ms106-player-value.md`): pressure, passing and run components with position-specific penalties, penalties charged to the player, sample-size shrinkage, role and market priors, season / forecast / current views. Both rules pass: team reconstruction Δ MSE −0.0011 (not significant), All-Pro panel +0.019. QB values now on the points scale; individual linemen and blocking tight ends still can't be separated with free data.
- [x] **MS-107 Site** (ADR-127): `/players` opens on season value ranked by WAR (2026 to date from box scores), with a current view (quality × expected plays, players active in their team's last three games); components on player pages; team pages use current values; migration 0033.

## Phase 24 — Linemen, blockers and absences (MS-113, MS-114, ratings-v4)

Jack's request (2026-12-22):

- explain exactly why individual linemen and blocking tight ends can't be separated, and research ways past it;
- fix the other player-value limits;
- use player data in the ratings and matchups model (Puka Nacua out should move the Rams' win and cover probabilities).

He chose to use the Big Data Bowl's charted data in the model (ADR-129).

- [x] **Data** (ADR-129, #193): depth-chart slots, run direction, Big Data Bowl loaders, Pro Bowl panel; the non-commercial license class.
- [x] **MS-113 Player value 3.0** (ADR-130): fails team reconstruction (a tie) and both line rules, so the site keeps MS-106. Linemen do differ (charted reliability 0.65), but play data can't place it on the right lineman.
  - What it adds: directional run blocking, charted pass protection, line unit values and their allocation, the tight-end route/block split, special teams, κ chosen on next-season prediction, pressure-flag rescaling, value intervals.
  - Rules: team reconstruction, the All-Pro + Pro Bowl panel, OL stability, held-out charted protection.
- [ ] ~~**MS-113 Site:** line unit values on team pages, intervals, the TE split~~. Not needed: MS-113 isn't published (ADR-130).
- [x] **MS-114 Absences** (ADR-131): half of games have 1+ point of missing value. The market moves about ⅓ point per point of value after the open (a lower bound). v1.2 under-prices absences by about 0.4 points per point. The point-in-time value history is the shared output.
- [x] **ratings-v4** (ADR-132): fails gate 1. 2023–24 −0.003 MAE, but 2026 +0.030 MAE against v3. The value term (−0.26, SE 0.42) adds little beyond v3's memory terms, so v4 is a published null.
- [x] **Matchup "if he plays / if he's out"** (ADR-132): under each absence the estimate counts, the same model estimate with his term at zero or at full, as win and cover chances against the consensus spread, from the version's own margin distribution. His MS-106 value and the market's typical move after the opener (MS-114) are shown beside it, labeled separately.

## Phase 24c — Valuing the starting quarterback, and free lineman data (MS-162)

Jack (2026-12-28): a new version with a heavier QB weight and a lower rating for first starts, "yes if you recommend"; start with SIS's free data and look for other free lineman data.

- [x] **MS-162 ratings-v5** (`design_v5.py`, ADR-170): **failed gate 1**, a published null. Fitted on results, an expected QB change got 1.04 (v3 0.87) and a first start a wrong-signed +1.5 points (noise); 2026 Δ MAE +0.037. Learned from the close (research only, football rule 7), an expected change is worth about twice v3's weight and a first start −0.8 points; it was slightly better on 2023–24 and worse on 2026, all within noise. No live version changes.
- [x] **Free lineman data** (`docs/DATA_SOURCES.md`): SIS's free DataHub shows every lineman's blown blocks by season and game, view-only. Downloads are Pro, and nothing allows automated collection, so we don't pull it. Next steps are Jack's: ask SIS for a non-commercial research license, or hand-copy a local validation panel.

## Phase 24b — Starting quarterbacks, values relative to team, the timed price of a player (MS-156–158)

Jack (2026-12-27): look for free lineman data; make sure team performance isn't inflating linemen's values; run the timed version of MS-114; check that starting QBs are valued properly in matchups (Will Howard's first start, four interceptions).

- **Free lineman data, checked:** no free source charts every lineman. The 2026 Big Data Bowl tracks only passers, receivers and coverage players. The 2019 tracking was withdrawn. SIS DataHub's free tier is view-only. Paid charting (PFF or SIS) is Jack's decision.
- [x] **MS-156 Values relative to team** (ADR-165): the site keeps MS-106. Removing the team share helped movers, but linemen then tracked charted protection worse, because part of a good line's shared value is good blockers. DBs' shared part is the team's: a DB-only version can be pre-registered if Jack wants it.
- [x] **MS-157 Starting QBs** (ADR-164): no rule claims. The QB term looks too small (slope +1.4) and debuts look about 2 points over-rated, both short of the bar. The close prices a QB change about 1.6 times as heavily as the model. A heavier QB weight would be its own version, if Jack wants it.
- [x] **MS-158 The timed price of a player** (ADR-166, Amendment A): from the Sunday-evening open the line moves about 0.18–0.32 points per point of our value (claimed; MS-114 had 0.33). 71% of it comes before Friday's report, and the inactive list barely moves it.

## Phase 23 — The system factory (MS-108–112)

Jack's request (2026-12-22): find edges with our models and data, not teasers, by testing hundreds of thousands of systems instead of 10–17, and check leads before relying on them. Approved 2026-12-22, without the $59 purchase of prop history.

- [x] **MS-108 Early totals on 2026** (#187, Addendum AI): with exact posting times, +0.49% at the first line (58 positions) and −3.49% on Tuesday (59); both one or two short of the 60 required, so inconclusive. The older lead rested on openers without times.
- [ ] **MS-109 System factory** (`research/src/marketscope_research/factory/`, Addendum AJ): generate, compare with luck, merge, validate, shrink, promote.
  - [x] Engine, and the `prices`, `openers` and `closing` slates.
  - [ ] More books (the twelve Arizona books in the lake), moneylines, related markets, weather.
  - [x] Nightly run and stored results (ADR-128).
- [x] **MS-110 `/portfolio`:** the funnel, a searchable leaderboard and a page per system; F1–F10 and teasers moved to `/portfolio/benchmarks`. "This week" says nothing qualifies until a system is promoted; its paper-trial tables come with the first promotion.
- [ ] **MS-111 Props:** confirm AE, AG and AH after the last game, then decide on the $59 month. A new projection version waits for player values.
- [ ] **MS-112 Probes:** PrizePicks, Kalshi posted offers, first-half and team totals across books.

**Unblocked by player value 2.0 (MS-106, MS-107 merged 2026-12-22).** Jack's order: first update everything that reads player values, and only then build:

- **Prop projections, version 2.** Exploratory (`research/reports/prop-values-exploration.md`): expected snaps cut the error of all four stats by 1–2% in 2022–24; player quality adds nothing reliable. Register the version with expected snaps before any week 10+ prop price is read.
- System conditions on absences or player value.
- **The quarterback term in the model total.** `model_total` uses pace and points per drive only. Exploratory, walk-forward 2019–24 (1,675 games): adding both teams' quarterback terms changes the total's MAE by −0.071 (−0.150 to +0.009), and by −0.72 in the tenth of games with the weakest quarterback situations. Today's absence weights add nothing (+0.001). The close already prices most of it, so this makes the total more accurate and is not an edge by itself. It needs a pre-registered model version, best bundled with the new player values.

## Phase 24 — Remove the limits (MS-115–122)

Jack asked why nothing beats luck and how to fix it (2026-12-22). The audit is `research/reports/limits-audit.md`. Plan approved 2026-12-22; Jack buys one month of The Odds API at $119 when the tools are ready. The rest of Phase 23's open items move here.

- [x] **MS-115 Price history** (ADR-133): a downloader with a hard credit cap, tested on synthetic responses. Bought 2026-12-22; the paid history matches 99.3% of our own live quotes.
- [x] **MS-116 Good prices** (Addendum AK, ADR-136): the first moment a US book beats Pinnacle's fair price by 1%. **Fails:** +1.06% on 2020–22, −0.43% (−0.82 to −0.05) on the 2023–24 check. The model that picks among them fails too.
- [ ] **MS-117 Live checker and phone alerts** (ADR-134, migration 0035): built and tested on synthetic prices, and switched off. It stays off since MS-116 failed (ADR-136).
- [ ] **MS-118 Factory version 2:** replaced by MS-129 (Phase 26).
- [x] **MS-119 Early lines** (Addendum AM, ADR-138): Monday spreads add nothing. Monday totals are worth +1.3% (+0.0 to +2.4), a near miss. The quarterback term doesn't help on Monday.
- [x] **MS-120 Props version 2** (Addendum AL, ADR-137): expected snaps improve the projections, but the model adds nothing to the market. Prices 2% better than Pinnacle's returned +2.1% (+0.2 to +4.1), a near miss that goes to MS-122.
- [x] **MS-121 Slow books after injury news** (Addendum AN, ADR-138): +2.3% (+0.3 to +4.9) on 31 bets in five seasons, a finalist for MS-122. Betting at once on a report loses 2.2%.
- [ ] **MS-122 Final test:** replaced by MS-132 (Phase 26), so 2025 is opened once for everything.

## Phase 25 — MarketScope on a phone (MS-123–125, ADR-135)

Jack will add the site to his Home Screen and test it (2026-12-22). Phones get their own layout; from 640 px up nothing changes, checked pixel by pixel.

- [x] **MS-123 The app shell:** tab bar at the bottom, one-row header, section tabs, notch and home-bar spacing, pull to refresh and refresh on return, and the shared table patterns in `app/phone.css`.
- [x] **MS-124 The daily pages:** board, best price, value finder, game, replay, matchups, injuries, ratings, projections, teams and players.
- [x] **MS-125 The rest:** Portfolio and its pages, Research, Systems, Signals, ML Lab, Methods, Scorecard and Data. Long pages get links to their sections. The calculator's price fields now open the full keyboard: the iPhone's number pad has no minus sign.
- [ ] **Jack's testing on his iPhone,** then a list of fixes.
  - [x] Ratings on a sideways phone (2026-12-28): records split over two lines, so rows had two heights. Records no longer split on touch screens, and the table uses team abbreviations and tighter cells to fit (`phone-side`).

## Phase 26 — Player-prop price gaps to a yes or no (MS-126–133, ADR-139)

Approved by Jack 2026-12-22. Worktree `MarketScope-ev`. Compare prices first and predict second: our models choose which price gaps are real.

- [ ] **MS-126 Data:** 2026 main lines, props and smaller markets, and hourly props for 2023, 2024 and part of 2026 (stopped: they don't help, ADR-141), while the paid month lasts (cancel before 2027-01-22). 2026 is sealed like 2025.
- [x] **MS-127 Smaller markets** (Addendum AO, ADR-140): inconclusive, −0.2% (−5.7 to +5.5) on 2,410 bets. Only touchdowns go to the final test.
- [x] **MS-128 Which prop gaps are real** (Addendum AP, ADR-141): no model and no extra looks beat the plain rule, so it is frozen: +3.9% (+1.6 to +6.1) on 2023–24, worth +0.6% at Pinnacle's last price.
- [x] **MS-129 One combined model for game lines,** trained on 2020–22 and checked on 2023–24 at the real best price. **Closed 2026-12-23:** replaced by MS-138 (ADR-147).
- [x] **MS-130 Kalshi, research only: closed 2026-12-27** (ADR-159). Its developer agreement limits the API to a member's own trading and forbids storing or benchmarking its data. MS-151 answered the question with prices we already hold.
- [ ] **MS-131 Reality check:** how long prop gaps last, from 5-minute paid history (no recorder needed), and a short live list Jack checks in the apps: still there, and the largest bet allowed. First half done (`reports/gap-life.md`): 54% of new gaps are still there after 10 minutes, 26% after 30 and 11% after an hour; FanDuel's last longest.
- [ ] **MS-132 Final test, after week 17's last game** (Addendum BU, ADR-192; design: MS-135, Addenda AR, AU and AX; the follow-ups are written and rehearsed, ADR-152). In order: refresh the 2026 nflverse files and paid prices; `export_monday_totals --through 2026`; `run_final_test --names` and `run_follow_ups --names`; fix names; `run_final_test --final` once; `run_follow_ups --final` once; `run_next_tests --final` once; `mos_forecasts` for the latest forecasts, then `run_rain_unders --final` once; `run_short_firsts --final` once.
- [ ] **MS-133 A page to act on** if it passes; a boost finder either way. The boost finder is done (ADR-142).
- [x] **MS-134 First and 2+ touchdown prices** (Addendum AQ, ADR-143): first touchdown is a lead, +8.9% at the last look and +18.0% (−1.0 to +36.8) in profit on 1,456 bets; it goes to MS-132. 2+ is dropped.

**From the review of 2026-12-23** (three independent reviewers: betting research, data and platform, models). The props result reproduced exactly from separate code. In order:

- [x] **MS-135 The final test, settled before any sealed price is opened** (Addendum AR, ADR-144; approved by Jack 2026-12-23): props judged by Pinnacle's last price and profit together, from 12 hours before kickoff on; first touchdowns get their own test. Rehearsed on 2023–24.
- [x] **MS-136 Odds close to kickoff** (ADR-145): the game-day watcher starts collections about 90 and 20 minutes before each kickoff window, and a daily check fails loudly on missed runs, old injury news and database size.
- [x] **MS-137 Records** (ADR-145, ADR-146): paper placement uses the earlier of two start times and refuses old quotes; game pages show the full home-field edge; MS-068 carries its correction; ESPN's 25-player limit was checked and did no harm.
- [x] **MS-138 Monday totals with a better total** (Addendum AS, ADR-147): the estimate's error fell from 10.61 to 10.45 points. Its betting rule was worth +1.1% on 2021–24, just over the bar, so it enters the final test; the evidence is thin. It replaces MS-129.
- [x] **MS-139 A touchdown model** (Addendum AT, ADR-148): well calibrated, but it adds nothing to Pinnacle's price, so it isn't used. A published null.
- [ ] **MS-140 Players and props in the database** for next season, built only if the final test passes: a player identity table, prop bets in the bet log, and one job that records each candidate price and whether Jack found it.
- [x] **MS-141 A more useful live list** (ADR-150): the lowest price that still fits, what moved when the gap opened, BetMGM and Hard Rock first, and a record of what the app showed.
- [x] **MS-142 Closing value in the bet log** (ADR-150): each bet's value at Pinnacle's last price before kickoff, moneylines included, and player props with a typed-in result. Their last price is collected near kickoff, one credit per game and stat.
- [ ] **MS-143 Two follow-up tests** (Addendum AV, ADR-150), apart from the final test: registered, coded and rehearsed. AV-1 and AV-3 run once after the final test (`run_next_tests --final`). AV-2, on wind, was withdrawn for MS-144.
- [x] **MS-144 Rain and wind on 26 seasons of forecasts** (Addendum AW, ADR-151): unders in rain pass, +11.2% (+1.8 to +20.1) on 503 games; wind isn't proven. The rain rule is on a paper trial from 2026-12-24, read after 40 and 80 bets.
- [ ] **MS-145 A log of a public bettor's first-touchdown picks** (ADR-153): `pick_log` is built; no repeatable edge was found in 382 past picks. Log each new pick, run `close` after its game, and read it after the Super Bowl.
- [ ] **MS-146 The two missing data checks** (Addendum AY, ADR-154): the code is written and tested on made-up prices. `prop_check` runs once 30 games with a stored prop response are final (early January). `own_prices --final` runs once after the Super Bowl.
- [x] **MS-147 What a data plan costs beside what the rules return** (ADR-155): `plan_costs`, fixed before the final test. The test's four looks a game fit the $30 plan. Run `--final` after the follow-ups.
- [x] **MS-148 Does the props edge hold if you take the listed price or pass?** (Addendum AZ, ADR-156): AZ-1 is part of `run_final_test`, and MS-133's page and MS-140 need it to pass as well as AR-1. No new command.
- [x] **MS-149 Are S1 and S2 real, or is the free feed late?** (Addendum BA, ADR-157): S1 is withdrawn (26.9% on paid prices, 74% on the free feed) and S2 stays in points only. The feeds name different main lines (`late-feed-lines.md`).
- [x] **MS-150 Situations on player props, against luck** (Addendum BB, ADR-158): `prop_situations`, 3,027 rules on 2023–24. None beat luck, and three ideas from a public NBA search lose in the NFL.
- [x] **MS-151 Limit orders and automatic watching on exchanges** (Addendum BC, ADR-159): `exchange_orders`. Limit orders lose 2.4% once filled. Watching is worth +0.7% within five seconds and nothing after 30, so no watcher is built.
- [x] **MS-152 Coaches' words about a player's role** (Addendum BD, ADR-160): GDELT's open archive, 2023–24. Only 197 player-weeks say anything about a role; playing time is inconclusive and prices show nothing to use. No regular pull.
- [ ] **MS-153 Passing and rushing unders in rain** (Addendum BE, ADR-161): coded and rehearsed. `run_rain_unders --final` runs once, after the final test.
- [x] **MS-154 Teams that recently fell short of expectations** (Addendum BF, ADR-162): `run_shortfall`, −0.3% (−4.4 to +4.1) on 2,522 bets, 1999–2024. Closed.
- [ ] **MS-159 Two public first-touchdown bettors compared** (Addendum BG, ADR-167): neither one's advantage since 2023 is proven, though the second's 2021–22 record probably wasn't luck. `run_short_firsts --final` runs once, last of the sealed tests. `team_first` gives fair prices for a team's first touchdown; Jack compares them with an app, and the saved prices are read after the Super Bowl. The Rundown sells this market's history; buying it is Jack's decision.
- [x] **MS-160 Next Gen Stats on the player and game pages** (ADR-168): separation, cushion, yards over expected, yards after contact, stacked boxes and more, as context. They didn't improve any forecast, so no model uses the new table.
- [x] **MS-161 Player value and Next Gen Stats; TruMedia-style stats rebuilt** (ADR-169): repairing MS-106's three input errors or adding every public Next Gen field doesn't predict better, so the site keeps MS-106. Routes, yards per route, expected points and charting rates since 2016 are on `/players/stats`.

## Phase 27 — Real value alerts, boosts and the right quarterback (MS-163–169, ADR-171–177)

- [x] **MS-168 A corrected value that passed a sealed test** (Addendum BJ, ADR-176): +1.58% per unit (+0.49 to +2.66) on 2025, +1.51% predicted. The first rule here to hold at the close on a season kept sealed.
- [x] **MS-164 Alerts at the first check that sees such a price** (ADR-176; ADR-172 is superseded): every 5 minutes, every minute in a game's last 6 hours. The page shows only the corrected value and scores every alert at the close.
- [x] **Turn the alerts on** (2026-12-29): the checker runs, and a test notification reached Jack's phone.
- [ ] **Read the live record** after 100 scored alerts: below zero, turn them off.
- [x] **MS-171 Every Arizona book with a feed is valued live** (ADR-179): eleven books and exchanges in the top list, Caesars and Fanatics included; the odds pages use the live prices. bet365 isn't worth a feed, and Desert Diamond posts Bally Bet's odds.
- [ ] **BetCris:** compare its Arizona app with Bookmaker.eu's odds if Jack opens an account.
- [x] **MS-170 Bankroll and bet sizes** (ADR-178): a bankroll on the account page; half Kelly, at most 2%, on the tested prices only, on the page and in alerts (`research/reports/bet-size.md`).
- [ ] **MS-170 Every Arizona book, longer odds and early prices, tested once on 2026** (Addendum BL): when credits renew on January 1, buy the `quarter` and `arizona` pulls (about 715,000 credits, inside the 7.0M cap); write and rehearse the runner on 2020–24; after week 17's last game (January 4) and **Jack's yes to opening 2026's game lines**, run it once. Until then the page doesn't change.
- [x] **MS-169 Earlier prices and longer odds** (Addendum BK, ADR-177): the same rule on 2025, once: −0.1% (−2.1 to +1.9) on 108 prices, not proven. The alerts don't change; the value finder says why a price isn't one.
- [x] **MS-163 Boost finder** (ADR-171): `/portfolio/bonuses` reads DraftKings and FanDuel NFL profit boosts from screenshots and names the bet with the highest average for each. A first real screenshot is still to be checked.
- [x] **MS-165 Quarterbacks have their own line** (ADR-173): if the starter is out or doubtful, the likely replacement's result leads.
- [x] **MS-166 ratings-v1.5** (ADR-174): v1.1's weights with a better starter rule, the shown version since 2026-12-29. After the season's last game, compare its last starters with v1.1's: if it named fewer, v1.1 is shown again.
- [x] **MS-167 The site opens on Ratings and Odds is the middle tab** (ADR-175).

### Dated work, January and February 2027

The one list of what is due and when. Commands are in CLAUDE.md. Week 17 ends January 4, week 18 is January 10 and the Super Bowl is February 14 (all in US time).

**While the paid plan lasts (it ends 2027-01-22; Jack cancels before then):**

- [ ] **January 1:** check that the credits reset. If they didn't, the 17,883 left don't cover everything: about 9,300 is due already and each further week adds about 7,000. Then buy `props` and `touchdowns` first, `main` next, `extra` last, and stop at 1,000 left.
- [ ] **After each week:** `lake.theoddsapi fetch`, then `build`, for those four pulls with `--seasons 2026`; then `scripts/history-backup.sh`.
- [ ] **January 5, once 30 games are ready** (`prop_check --counts`): `lake build`, `lake.props --snapshotted`, `prop_check --out` once. If a few snapshots were missed, after week 18.
- [ ] **January 5–6, after the every-book test, once week 17 is bought and nflverse has its stats and snap counts** (Addendum BU): the final test in MS-132's order, then its follow-ups. Then `plan_costs --final`, for the decision on a data plan; then `run_crossed --names` and `--final`; then `run_fantasy_lines --names` and `--final`. Each once. Week 18 is never added.
- [ ] **Then:** MS-133's page and MS-140 if AR-1 and AZ-1 both pass; "What limits us" on `/portfolio` either way.
- [ ] **By January 21:** last purchases, last backup, and the last `pick_log add` and `close`. Later picks can't be priced, because `pick_log` reads the paid history.

**After week 18, free:** Phase 17's checklist (lake refresh, middles, longshot venues, weather timing, football studies).

**After the Super Bowl, each once:**

- [ ] `lake build` and `lake addon-build --venue arizona`; `lake.props --confirmation`.
- [ ] `run_arizona_value --phase confirmation` (AC), `own_prices --final` (AD-1), `run_props --phase confirmation` (AE), `run_props_model --phase confirmation` (AG, AH).
- [ ] **Once nflverse publishes 2026 lineups:** rebuild the player-value files, after Jack decides whether to register MS-161's narrow repair.
- [ ] **September 2027, before week 1:** `play_stats` (the route file for 2027), then `ingest advanced-stats --seasons 2026` to replace 2026's snap-count routes with lineups. Both need nflverse's current season to be 2027.
- [ ] `pick_log report`; the champion lens with 2026 added (MS-077); archive the season's odds snapshots, since the database is over 60% full.

## Phase 28 — Crossed prices, live betting, parlays and local times (MS-172–180, ADR-180–187)

- [x] **MS-178 nflverse upkeep** (ADR-186): `nflreadpy` 0.2.1. 177 of 183 table loads are the same as before and the other six are explained; published ratings don't move. One snap-count loader takes both today's file and the NFL game-book file nflverse switches to in the offseason, and the daily job fails if counts stop arriving.

- [x] **MS-172 Times in the reader's own zone** (ADR-180): every time follows the browser's zone, and phone alerts and their quiet hours follow the last one saved. The bet log can note the most a book allowed.
- [x] **MS-173 Projections in one column, and tables that fit** (ADR-181): columns line up through the whole page, no row wraps, and the conferences sit side by side only where both fit. A browser test checks every table page for cut-off or wrapped values.
- [x] **MS-175 Pinnacle leans** (Addendum BN, ADR-183): a public account's rule, tested once. The side Pinnacle had moved toward by noon on game day was worth −3.2%, no better than the other side. The game page shows the move as context.
- [x] **MS-176 Live betting on game lines** (Addendum BO, ADR-184): not pursued. In weeks 1–9 of 2026, prices 2% or more better than Pinnacle's that lasted 30 seconds showed +3.6% by Pinnacle's later price, but the registered check with other games' results failed, and other books valued the same prices at about zero. Weeks 10–17 stay unopened.
- [x] **MS-177 Boosted parlays** (Addendum BP, ADR-185): the bonuses page shows the best 1 to 4 bets in different games for a boost, from stored live prices, and checks a same-game slip's price from a screenshot. On 2020–24, three legs with a 25% boost averaged +17.3% (+15.9 to +18.6) at the close, nearly all from the boost. Two scorers together, and slips of four, can't be judged yet.
- [ ] **MS-174 Crossed prices** (Addendum BM, ADR-182): registered, rebuilt and checked on 2023–24, where the rule was chosen (+2.9% value, +7.9% profit on 877 bets). The owner's value page has a "Not proven yet" list; its collection is off until Jack approves the credits. Left: one test on 2025–26, after the final test.
- [ ] **MS-179 Pinnacle's move as a second look at the value rule** (Addendum BQ, ADR-187): registered before 2026's prices were bought; runs once with BL. On 2020–24 it added little (+1.97% an alert against +1.74%, but fewer units), so it stays context unless 2026 says otherwise.
- [x] **MS-180 PrizePicks against Pinnacle, 2024** (Addendum BR, ADR-187): not proven. Only 76 sides in the season reached 55% at Pinnacle's price, and they won 53.9% (42.9 to 64.9) against the 54.3% needed. Used 22,700 credits. Too rare to pursue on sportsbook-style lines; 2025–26 stay sealed.
- [x] **MS-181 Boosts answered in chat:** `parlays` turns boosts read from a screenshot into the best bet or 2- to 4-leg parlay each, from stored live prices, with no API charge.
- [ ] **MS-182 Jobs without an open session** (ADR-188): posted touchdown picks are read through X's API, priced and alerted by `posted-picks.yml`; the January 5 test runs through launchd. Built; waits for the X key and Jack's yes.
- [ ] **MS-183 Fantasy apps' lines that differ from Pinnacle's, 2025–26** (Addendum BS, ADR-189): bought through the start of week 17 (93,570 credits of the 115,000 approved). `fantasy_rule.json` is frozen and `run_fantasy_lines` is written and tested (ADR-192). Left: fetch `apps` for the rest of week 17, then run once after the final test, its follow-ups and `run_crossed`.
- [x] **MS-184 Fantasy pick finder** (ADR-190): `fantasy_live`, by hand.
- [ ] **MS-185 Fantasy picks as whole entries, recorded in the cloud** (Addendum BT, ADR-191): built; on while `FANTASY_WATCH` is `on`. Report once, after BS-1. Turn it off when the paid plan ends (January 22).

- [x] **MS-186 Which book to trust on player stats** (Addendum BV, ADR-193): Pinnacle. On 2023–24 it was closer to the results than each of eight other books, and FanDuel added nothing to it. ProphetX's December 9 fee is in the price ranking.

- [ ] **MS-187 Book limits and the coin toss** (Addendum BW, ADR-194): the team that receives the opening kickoff scores first more than first-touchdown prices expect, and that is known about three minutes before kickoff. `toss_watch` records whether books still take the bet then. Left: Jack's yes, then a few games of recordings. If prices hold, register a test. Opposite moves and player roles led nowhere new.

**Ideas kept for later,** from posts Jack shared. None is started:

- **A cheaper live feed after January 22.** One odds screen sells a pushed feed for about $22 a month with Pinnacle, four of Jack's five books (no Caesars), Circa and the exchanges, and with the money waiting at each exchange. It has no history, no named company and no uptime promise, so it needs a side-by-side check against our feed first. Buying it is Jack's call.
- **Forecasts anyone can verify.** Publish a hash of each week's stored estimates before kickoff. The rows are already immutable; this would prove it to an outsider.
- **The 2025 kickoff rule.** Touchbacks fell from about 64% of kickoffs to under 20%. Check whether totals and field position in the ratings caught up.
- **Big home underdogs.** Home teams getting 7.5 to 14 points covered 57.9% (52.4 to 63.4) of 318 games in 1999–2024, and more than half in each of four eras. The range came from a post and the edge disappears at 7, so it is a lead, not a rule. About 12 games a season: register it before the 2027 season and track it on paper.
- **Pinnacle mixed with several books,** not FanDuel alone, as the yardstick for player stats.

## Out of scope until the core works

Props, alternate lines, live betting, bet placement, other leagues, betting splits, CLV tracking, and alerts. (Sharp-book references are done: Pinnacle is a reference book since MS-022.) See spec §5 "Future releases".

One cheap future option: the 10-book region group has 5 free slots, so a sharp reference book could be added at zero extra credit cost.
