# Architecture Decision Log

Short records of meaningful decisions. Newest at the bottom. Format: context → decision → consequences.

## ADR-001 — pnpm workspace monorepo, no Turborepo/Nx (2026-10-15)

**Context:** One web app, one worker, a few shared packages.
**Decision:** Use a plain pnpm workspace (`apps/*`, `packages/*`). Root scripts fan out with `pnpm -r`.
**Consequences:** Simple and fast enough at this size. Revisit only if build times or task graphs become a real problem.

## ADR-002 — Just-in-time internal packages (2026-10-15)

**Context:** Shared code has to be consumed by Next.js and by a Node worker.
**Decision:** Workspace packages export TypeScript source (`"exports": {".": "./src/index.ts"}`) with no build step. Next compiles them via `transpilePackages`; the collector runs through `tsx`.
**Consequences:** No dist folders and no watch builds, and edits are visible everywhere immediately. Trade-off: every consumer needs a TS-aware loader, which is fine for our two consumers. If we deploy the collector to Lambda, bundle it (esbuild) at deploy time.

## ADR-003 — Per-app environment files (2026-10-15)

**Decision:** `apps/collector/.env.local` holds `ODDS_API_KEY`, `DATABASE_URL`, and budgets. `apps/web/.env.local` will hold `DATABASE_URL` only. The collector loads env with Node's built-in `--env-file-if-exists`, so there's no dotenv dependency.
**Consequences:** The web app structurally cannot leak the odds key, because it never has it.

## ADR-004 — TypeScript 5.9, not 7.0 (2026-10-15)

**Context:** npm `latest` is TypeScript 7.0, the native compiler. `typescript-eslint` 8.71 declares `typescript >=4.8.4 <6.1.0`, and `create-next-app` 16.4 pins `typescript ^5`.
**Decision:** Pin `typescript ^5` (5.9.3) across the workspace. ESLint stays on 9 because `eslint-config-next` 16.4 pins it.
**Consequences:** Revisit when typescript-eslint and Next support TS 7.

## ADR-005 — Homebrew PostgreSQL locally, Postgres service container in CI (2026-10-15)

**Context:** No Docker on the dev machine.
**Decision:** Local development and integration tests use `postgresql@17` from Homebrew, with separate `marketscope_dev` and `marketscope_test` databases. CI uses a `postgres:17` service. A managed free-tier DB is added for scheduled collection and deployment.
**Consequences:** Dev and CI are the same major version but not byte-identical environments, which is acceptable.

## ADR-006 — Provider schema + normalizer live in `packages/shared` (for now) (2026-10-15)

**Context:** Both the fixture-backed web page (MS-003) and the collector need normalization.
**Decision:** Put them in `packages/shared/src/providers/the-odds-api/`. The HTTP client stays in the collector.
**Consequences:** Once the web app reads only from Postgres (Phase 2), consider moving provider code into the collector so the web bundle can't depend on provider shapes.

## ADR-007 — Normalizer reports issues instead of throwing or repairing (2026-10-15)

**Decision:** `normalizeEventOdds` returns `{ event, quotes, issues }`.

- Structurally invalid events are rejected individually by `parseOddsResponse`.
- Value problems (invalid price, unknown outcome name, bad timestamp, duplicate selection, missing book or market, inconsistent spread) become typed `NormalizationIssue`s.
- Data is never invented or "fixed".

**Consequences:** One bad price can't sink a whole collection run, and data quality is visible in the UI and, later, in ingestion metrics.

## ADR-008 — Split "freshness" into two concepts (2026-10-15)

**Context:** The spec's `QUOTE_FRESHNESS_MINUTES=15` would mark everything stale at 4 polls a day.
**Decision:**

- **Collection age** (`now − observed_at`) drives the "timestamped snapshot" labels.
- **Book update age** (`now − market.last_update`) decides whether a book is fresh enough for consensus.

All books in one run come from a single request, so "contemporaneous" means "same run".
**Consequences:** The UI can be honest about snapshot cadence without throwing away usable data.

## ADR-009 — No stored `events.status`; nullable `events.week` (2026-10-15)

**Context:** `/odds` and `/events` don't provide game status or NFL week. `/scores` costs credits.
**Decision:** Derive pregame/started from `commence_time` at read time. Keep `week` nullable and fill it later from a season calendar or the nflverse schedule.

## ADR-010 — Real provider captures are never committed (2026-10-15)

**Context:** The repo is public, and the provider's terms restrict redistributing raw data.
**Decision:** Raw responses go in gitignored `fixtures/the-odds-api/local/`. Committed tests use the hand-authored synthetic fixture, and committed docs contain coverage summaries without prices.

## ADR-011 — Next.js Cache Components off for now (2026-10-15)

**Context:** Next 16 offers Cache Components (`"use cache"`, PPR) as an opt-in model.
**Decision:** Scaffold without it. Pages are static or dynamic by default, which is easy to reason about while the data layer is built.
**Consequences:** Revisit in Phase 2/3, when caching DB reads per collection run may be worthwhile.

## ADR-012 — Collect Hard Rock AZ and the multi-state feed; board prefers AZ (2026-10-16)

**Context:** In the live check, `hardrockbet_az` returned 0 NFL games. `hardrockbet` (the docs call it the Indiana feed, "same odds as several other states"), `hardrockbet_fl`, and `hardrockbet_oh` each returned the 14 current-week games.
**Decision:** Collect both `hardrockbet_az` and `hardrockbet`. Six named books still cost one region-equivalent, so a call stays at 3 credits. The two are stored as separate feeds and never merged.

- The odds board has five columns (`BOARD_BOOKS`), each listing feeds in preference order. The Hard Rock column shows AZ when present and otherwise falls back to the IN feed, labeled "IN feed".
- Best-price comparison uses only the feed each column displays, so a book can never be counted twice.

**Consequences:** Research and consensus code must choose feeds explicitly (default: one feed per board book, using the same preference order). Re-probe AZ occasionally with `pnpm --filter @marketscope/collector probe:books --books hardrockbet_az`.

## ADR-013 — Collection runs: claim by job key, guard budget, fetch outside the transaction (2026-10-16)

**Context:** Scheduled jobs get retried and can overlap. Credits cost money. Partial writes would corrupt history.
**Decision:**

1. **Claim:** `INSERT … ON CONFLICT (job_key) DO NOTHING`. If the key exists, a conditional `UPDATE … WHERE status IN ('failed','skipped') OR (status='started' AND started_at < now() − 15 min)` reclaims it with `attempt + 1`. Postgres row locking means only one racing worker can match. A completed key never re-runs.
2. **Budget guard** before any paid call. The run is marked `skipped` if any of these trips: the estimated cost exceeds `MAX_CREDITS_PER_RUN`; this calendar month's (UTC) recorded spend plus the cost would exceed `MONTHLY_CREDIT_BUDGET`; or the last provider-reported remaining minus the cost would fall below `MIN_CREDITS_REMAINING`.
3. **Fetch with no transaction open**, so slow HTTP never holds locks.
4. **One transaction** writes bookmakers, events, the raw payload, the observations, and run completion. A failure rolls everything back, and the run is marked `failed` in a separate statement that keeps the credit headers.

**Consequences:** A failed run leaves no observations, so a retry produces one clean set. Scheduled slots are exactly-once in effect. Manual runs always get a fresh key.

## ADR-014 — Index choices for odds_observations (2026-10-16)

**Decision:** No separate `(ingestion_run_id)` index. The unique constraint `(ingestion_run_id, event_id, bookmaker_key, market_type, selection)` already provides a B-tree whose leading column is `ingestion_run_id`, so "all rows of run X" can use it. The history index `(event_id, market_type, selection, bookmaker_key, observed_at DESC)` serves both per-book history and latest-quote-per-book (`DISTINCT ON`).
**Consequences:** One fewer index to maintain on the hottest write path. Revisit with `EXPLAIN ANALYZE` once Phase 2 queries exist.

## ADR-015 — Read path: server components call the query layer; API routes wrap the same functions (2026-10-16)

**Decision:** Pages (`/nfl`, `/nfl/games/[id]`) call `apps/web/lib/server/games.ts` → `@marketscope/db` queries directly. The `/api/*` route handlers wrap the same functions for external clients. Pages never make HTTP calls to their own API.

- DB-backed pages call `connection()`, so they render per request and the build never needs a database.
- `@marketscope/db` splits its entry points: runtime (`.`), `./migrate` (filesystem access, never bundled into the web app), and `./testing`.

**Consequences:** One data path, two presentations. The web app gets `DATABASE_URL` only (ADR-003).

## ADR-016 — Latest quote = DISTINCT ON; absent books are stale, not current (2026-10-16)

**Decision:** "Latest odds" is the newest observation per (event, market, selection, book), via `DISTINCT ON`. The column order matches `odds_observations_history_idx`, and `EXPLAIN` confirmed the index is used per event.

- A book missing from a game's **newest snapshot** still has an older row. The UI shows it italic as "last seen …" and the API flags it `stale: true`. It is never ranked for best price and never counted in consensus.
- Consensus (`calculateConsensusSpread`) is the median home spread across current, pregame, displayed feeds, and needs ≥ 3 books. An even count can produce a quarter point, which is documented as a summary statistic, not a bettable line.

## ADR-017 — No shadcn/ui yet; filters are a server-rendered GET form (2026-10-16)

**Context:** The spec suggests shadcn/ui "where useful". The board needs dense tables, a select, and checkboxes.
**Decision:** Plain Tailwind and native form controls for now. Filters (`q`, `market`, `days`, `books`) live in URL search params, submitted with a GET form and parsed on the server (`lib/board-filters.ts`). That needs no client JavaScript, and URLs are shareable.
**Consequences:** Fewer dependencies. Revisit when Market Replay needs interactive client components (charts, time cursor).

## ADR-018 — Supabase as managed Postgres only; Data API locked down (2026-10-16)

**Context:** Supabase's default privileges grant the `anon`/`authenticated` roles access to new tables in `public`, and those roles are reachable through its REST Data API with the **publishable key**, which is public by design. Unprotected, the odds tables would have been readable and writable by anyone holding the key, which also conflicts with the provider's no-redistribution terms.
**Decision:**

- Use Supabase purely as managed PostgreSQL 17 through the **session pooler** (port 5432; direct connections are IPv6-only on the free tier and GitHub runners can't reach them). Access stays server-side through Drizzle.
- Do **not** add `supabase-js`, `@supabase/ssr`, or the shadcn Supabase blocks until a feature needs Auth, Realtime, or Storage.
- Every table has RLS **enabled with no policies** (`.enableRLS()` in `schema.ts`, migration 0002). Migration 0003 also revokes current and default privileges from `anon`/`authenticated`; it's a no-op where those roles don't exist (local, CI).
- Our connections use the table owner, which bypasses RLS.
- `createDb` requires TLS for any non-local host.

**Verified 2026-10-16:** REST reads and writes with the publishable key return 401 permission denied on every table.
**Consequences:** If a browser-side Supabase feature is added later, it must come with explicit, minimal grants and RLS policies, and be reviewed against the provider's terms.

## ADR-019 — Scheduled collection on GitHub Actions; migrations applied on merge (2026-10-16)

**Decision:**

- `collect-odds.yml` runs at 00:07, 06:07, 12:07, and 18:07 UTC (plus manual dispatch) with `--scheduled`. The job key is the 6-hour slot, so late or duplicate cron runs still collect once per slot. About 124 runs/month × 3 credits ≈ 372, under `MONTHLY_CREDIT_BUDGET=400`.
- `migrate-production.yml` applies committed migrations to Supabase when `packages/db/drizzle/**` changes on `main` (CI has already run them against Postgres 17).
- Secrets `DATABASE_URL` (Supabase pooler) and `ODDS_API_KEY` are GitHub repository secrets.

**Caveats:**

- GitHub cron can run late or skip runs under load.
- GitHub disables scheduled workflows in public repos after 60 days without repo activity.
- Failure emails go to the account that last changed the cron.
- The monthly budget sum is per database: local dev runs don't count toward Supabase's total. The provider-reported remaining-credits floor (`MIN_CREDITS_REMAINING`) is account-wide, so it still protects the quota.

AWS Lambda + EventBridge remains an optional later upgrade (Phase 3).

## ADR-020 — Line history semantics and charts (2026-10-16)

**Decision:**

- History is computed per book (`buildBookSeries`).
  - A **change** is a different point or price from the previous observation. It's detected by value and reported as an interval, never an exact time.
  - A **gap** is consecutive observations more than 12 h apart (2× the collection interval).
  - The default `changes` resolution keeps first, last, changes, and gap edges, so downsampling never drops a movement.
- Charts (Recharts, client component) use step-after lines and hold a value only _within_ a continuous segment:
  - null before a book's first and after its last observation;
  - null across gaps, so the line breaks.
- Point and price are separate charts (never a dual axis).
- Prices are plotted on a continuous scale (−110 → −10, +110 → +10), so moves through even money aren't exaggerated by the 200-point jump between −101 and +101. Ticks are labeled in American odds.
- Each feed has a fixed color (`FEED_COLORS`). The palette was validated for CVD and contrast on the dark surface, and a legend, change dots, and change tables mean color is never the only cue.

## ADR-021 — Synthetic history for demos and end-to-end tests (2026-10-16)

**Context:** Real history accumulates slowly (4 snapshots a day), but the history UI and e2e tests need multi-day data now. Fabricated odds must never be mistaken for real data.
**Decision:**

- `generateSyntheticHistory` (deterministic PRNG) produces provider-shaped payloads.
- `seed:synthetic` runs them through the **real collector** with `source = "synthetic"` and job keys `synthetic:<time>`. Synthetic runs skip the credit-budget guard.
- The seed script refuses any database whose name lacks `e2e` or `demo`, and it doesn't read `.env.local`.
- Every page shows a "Synthetic data: not real odds" banner when synthetic rows are present.

**Consequences:** UI work and Playwright tests are reproducible without touching production or spending credits.

## ADR-022 — Odds API terms review; private deployment (2026-10-16)

**Terms review** (https://the-odds-api.com/terms-and-conditions.html, read 2026-10-16; not legal advice):

- **Allowed:**
  - Displaying data in a website or app, including commercially, as long as the data isn't "the primary product being sold or redistributed".
  - "Storing our data and retaining it indefinitely" (this covers `ingestion_payloads`).
  - Research, analytical dashboards, and training ML models.
- **Prohibited:** reselling or redistributing the data "as a standalone data product", including "through your own API, data feed, downloadable files", or as a competing raw-data source.
- **Optional:** attribution. **Encouraged:** responsible-gambling messaging. Brand names may be used for identification only.

**Decision:**

- Deploy privately for now. `proxy.ts` enforces HTTP Basic auth on every page and API route whenever `BASIC_AUTH_PASSWORD` is set. That covers `/api/*` too, because a public JSON API would be redistribution.
- `/api/health/live` stays open; it returns no data.
- Comparisons are constant-time over SHA-256 digests.
- Auth is app-level rather than Vercel Deployment Protection, so it works on any plan and protects the production domain too.
- **Fails closed:** on Vercel (`VERCEL` set), a missing `BASIC_AUTH_PASSWORD` returns 503 instead of serving data.
- A site-wide footer adds the not-betting-advice notice, "Gamble responsibly. 21+ where legal. 1-800-GAMBLER", and a statement that MarketScope isn't affiliated with any sportsbook.

**Consequences:** For a portfolio launch, the UI could go public (permitted) while `/api/*` stays behind auth. Revisit the matcher then.

## ADR-023 — Market replay semantics (2026-10-16)

**Decision:**

- **State at T** (`stateAt`): each book's latest observation at or before T. If it's older than the freshness window (12 h, the same as the gap threshold), the book is _stale_. It's shown as "last seen … (N h old)" and excluded from consensus and dispersion. Books with nothing yet show "no data yet". Nothing is carried forward silently, and nothing after T is ever used.
- **Exact replay needs every observation.** The replay page loads `resolution: "all"`, because change-compressed series would make unchanged-but-observed books look stale.
- **One feed per board book at T:** the preferred feed if it's fresh, otherwise any feed with data. Hard Rock AZ and IN are never both counted.
- **Consensus at T:** the median line of fresh books (≥ 3), with dispersion (range, σ, mean absolute deviation, books ≥ 0.5 off) from `calculateBookDispersion`. Moneylines have no line consensus.
- **Movements** (`describeMovement`) give direction in home orientation:
  - The home spread rising (−3.5 → −2.5) moves _toward the away team_; AWAY series are sign-flipped so labels agree.
  - Totals move up or down; price-only changes are labeled as such.
- **Key numbers** (`detectKeyNumberCrossings`, 3 and 7) use signed values, so −3.5 → +3.5 crosses −3 and +3 while −1.5 → +1.5 crosses nothing. Events are classified as crossed, landed-on, or left. This is descriptive only.
- The replay cursor steps through actual snapshot times only, never interpolated times.

**Consequences:** The Signal Lab (Phase 5) can reuse `stateAt`, consensus, dispersion, and `describeMovement` directly.

## ADR-024 — Signal Lab: pure versioned definitions, stored with evidence (2026-10-17)

**Decision:**

- Six v1 signals (`docs/SIGNAL_DEFINITIONS.md`) are computed by `computeSignals`, a pure and deterministic function (total ordering) over a game's pregame observations.
- They're stored in `market_signals` with type, version, window, value, details, and `evidence_observation_ids`.
- Recompute is idempotent: delete and insert per (game, type, version) in one transaction. It runs after every scheduled collection (`signals:compute`, games kicking off from −2 d to +14 d) and on demand.
- Contemporaneous signals compare only same-snapshot quotes, with one feed per board book.
- **Divergence** uses the full-snapshot median. This replaces my initial leave-one-out design after a test showed it flags the non-outliers when only 3 books report.

**Consequences:**

- The UI (`/signals`, plus game pages) and `/api/signals` only read stored rows.
- Every signal deep-links to the replay at its snapshot (`?at=`).
- Changing a definition means bumping its version; old rows remain for comparison.

## ADR-025 — Research in Python with pre-registered designs (2026-10-17)

**Decision:**

- Studies live in `research/` (Python 3.11, pandas, psycopg; pinned `requirements.txt`) and read the database through a **read-only session**.
- Each study fixes its event definition, outcome, baseline, and minimum sample in code and in the report _before_ results are read. Below the minimum, the verdict is "inconclusive" and no claim is made.
- Inference resamples games (clustered bootstrap), because observations within a game are correlated.
- Key quantities are recomputed independently in Python (e.g. the consensus) and cross-checked against what the TypeScript engine stored.
- Synthetic data is never mixed with real data.
- Pytest runs in CI.

**Consequences:** The first study (outlier → convergence) is honestly inconclusive on 2 days of data, and the report is the reproducible baseline to re-run. Phase 7 (ML) will follow the same rules.

## ADR-026 — Historical backfill from OddsPapi as derived snapshots (2026-10-17)

**Context:** The study and ML need more games than live collection, which began 2026-10-16, can provide. OddsPapi's `/v4/historical-odds` is free and returns per-line-move history since January 2026. Validation against our own observations matched 100% for FanDuel, 92% for DraftKings, 85% for Hard Rock, and 44% for BetMGM (PROVIDER_COVERAGE.md).
**Decision:**

- Import completed NFL games that **kicked off before live collection began** (default `--to 2026-10-16T00:00Z`). The importer also refuses any game already present from another source, so **each game has exactly one source** and snapshots never mix providers.
- **Derive snapshots** from the change log on the live cadence: every 6 hours at 00/06/12/18 UTC within the 30 days before kickoff, plus a **near-close snapshot 5 minutes before kickoff**.
  - At each snapshot, a book's quote is its latest _active_ entry, following OddsPapi's change-log semantics: no heartbeats, a price holds until replaced or deactivated.
  - The main line is the market whose sides are both active and priced closest to even (matched 30/32 in validation).
  - `bookmaker_updated_at` is the provider's change time; `observed_at` is the snapshot time.
- **Books:** DraftKings, FanDuel, Caesars → `williamhill_us`, Hard Rock → `hardrockbet` (the provider's generic feed), and Pinnacle as a **reference book** (`REFERENCE_BOOKMAKERS`; never on the board or in consensus). **BetMGM is excluded.**
- One idempotent run per fixture (`oddspapi:<fixtureId>:v1`, `request_type = historical`) and one transaction per game. Failures are recorded and retried cleanly.
- **Raw payloads are not stored** (about 90 MB per game; Supabase free tier is 500 MB).
- The per-run unique constraint gains `observed_at` (migration 0005), because a historical run holds many snapshot times. Live runs are unaffected since they have one `observed_at`.

**Consequences:**

- About 3,500 rows per game; 79 games from Weeks 1–6 is roughly 280K rows.
- Replay, signals, and the study work unchanged on imported games. The replay page labels the source.
- Carry-forward depends on OddsPapi capturing every change, which is why BetMGM is excluded. Treat imported timing as approximate within a snapshot.
- Uses about 1 billable request per run (fixtures). History calls are free.

## ADR-027 — Sort-matching indexes, live-only run health, coverage page (2026-10-17)

**Context:** MS-023 reviewed the hot queries with `EXPLAIN ANALYZE` against production (about 160K observations after the OddsPapi import).
**Decision:**

- **Indexes match the query's ORDER BY exactly, including null ordering.** A plain `ORDER BY x DESC` means `NULLS FIRST`, and Drizzle's `.desc()` index generates `NULLS LAST`. The planner won't treat those as the same ordering, even on a NOT NULL column. So:
  - Signal Lab read every row in its window and heap-sorted it.
  - `latestQuotesForEvents` sorted instead of reading groups off the index.

  Migration 0006 rebuilds the three `DESC` indexes as `DESC NULLS FIRST`. The signals index becomes `(detected_at DESC, id)` to match `listSignals`' tie-breaker.

- **Run health counts live collection only.** `latestCompletedRun` and `recentRuns` filter `request_type = 'live'`. Before this, the import's 79 `completed` runs made the board's "snapshot collected" label and `/api/health/data` report the import time, which would have masked a dead cron.
- **Coverage page** (`/data`): counts only, never prices. Coverage is measured on the home spread, the one market every book posts. Feeds are mapped to board columns in SQL so Hard Rock's two feeds count once per snapshot.
- **Reproducible EXPLAIN tool** (`packages/db/src/scripts/explain.ts`): runs the real query functions, captures their SQL via Drizzle's logger, and explains each one in a read-only transaction.

**Consequences:**

- Index matching is now a review rule for any new `ORDER BY … DESC` query.
- The coverage query aggregates once and joins. Correlated per-game subqueries cost 575 ms; the rewrite costs 141 ms. If it passes about 500 ms as history grows, move it to a summary table refreshed after each collection run.

## ADR-028 — Football context and MarketScope Ratings ("KenPom for the NFL") (2026-10-17)

**Context:** Jack asked for MarketScope to model the football itself as well as the market: results, home/away, weather, injuries and active players, snap counts, coaching and play-callers. The core is an internal team model of offense, defense and special teams built on EPA, in the style of KenPom (adjusted efficiency, tempo, luck, strength of schedule). The original spec listed weather, injuries and team stats as later ML features, "subject to licensed point-in-time availability". Free, licensed sources now cover them:

- nflverse (CC-BY 4.0): play-by-play with EPA since 1999, schedules, injuries, PFR snap counts, depth charts, rosters, officials.
- Open-Meteo Previous Runs (CC-BY 4.0): point-in-time forecasts from 2024.

**Decision:**

- **New product pillar, "Football context."** MarketScope Ratings follow a KenPom output contract:
  - AdjO and AdjD in points per drive, AdjPace, AdjST, and AdjEM in points per game, each with a standard error.
  - Luck (actual minus expected wins) and its decomposition.
  - SOS (played, remaining, non-division, opponents' AdjO/AdjD) and the Five Factors.
  - A weekly Matchups page with predicted scores, and a week-by-week time machine.

  The full design is frozen in `docs/RATINGS.md` before any data is seen.

- **The engine is a dynamic, opponent-adjusted Kalman filter** (Glickman–Stern state-space) over unit strengths. It is fed luck-adjusted, win-probability-weighted EPA channels and has a QB layer and an availability layer.
  - Continuity of play-caller and QB conditions the between-season carryover.
  - A classic KenPom iterative adjustment runs alongside it as an explainable benchmark.
- **The model line is shown in the app** (Jack's decision), labeled "model estimate" with its measured historical error. It is never presented as a pick.
  - The displayed rating uses no market inputs. Market-implied ratings are shown beside it for comparison.
  - A model + market blend is research only.
- **Validation:**
  - Walk-forward, week by week.
  - Seasons: 2016–22 for fitting, 2023–24 for validation and factor selection, 2025 as a test run exactly once.
  - **2026 is a live forward test**, with immutable predictions written before kickoff.
  - Benchmarks: naive, SRS, Elo, market-implied ratings, and the closing line.
  - A candidate factor enters the model only if it improves validation beyond noise.
- **New Python app `apps/football/`.**
  - Why Python: nflverse and the numerical tooling are Python-native. `research/` stays read-only.
  - The schema stays in Drizzle migrations, with RLS on every table.
  - Raw play-by-play and participation stay in a gitignored local cache; only aggregates go to Supabase.
  - Coordinators and play-callers come from a curated, sourced CSV, because no free dataset covers them.
- **Order** (Jack's decision): the market-only ML baseline first (Phase 7), then football data (8), ratings (9), and studies plus ML with football features (10). That way the football features' lift is measured, not assumed.
- **Player depth** (Jack's decision): team ratings plus an availability adjustment (snap-share-weighted, probabilistic by injury status, separate QB value). Player on-field impact from participation data is local research only, because FTN's data is CC-BY-SA and only arrives after each season.

**Consequences:**

- New CLAUDE.md rules: point-in-time features, no same-game results, the nflverse close as a labeled benchmark, labeled model output, attribution, immutable predictions, no market inputs in the displayed rating, factors earn their place.
- Storage: aggregates, snaps for the current and previous season, ratings and predictions are estimated at about 30–40 MB. Measured after the backfill against the PERFORMANCE.md thresholds.
- A new scheduled workflow (`football-data.yml`) reuses the existing `DATABASE_URL` secret. No new secrets, cloud resources or paid plans.
- Expected and stated up front: the model should beat SRS and Elo and lose to the closing line. The interesting findings are which components matter, and where performance and price disagree.

## ADR-029 — Team-game measurement layer: definitions frozen before ratings (2026-10-18)

**Context.** MarketScope Ratings (ADR-028) observe each team-game through efficiency "channels". How those channels are defined (which plays count, how garbage time and turnovers are treated) shapes every rating. Choosing definitions after seeing ratings would be tuning on the answer.

**Decision.**

- **One row per team per final game** (`nfl_team_game_stats`), offense plus own special teams. Defense is the opponent's row, so offense and defense come from the same observations.
- **Raw and model channels side by side.** Raw EPA follows nflfastR conventions (passes incl. sacks/scrambles and runs, including penalty-nullified plays). The model channel (`adj_*`) applies, in order:
  1. a **luck adjustment** that replaces fumble-recovery and interception outcomes with expectations (recoveries at the 2016–22 lost rate, 46.1%; interceptions at 19.0% of passes defensed);
  2. a **cap** at ±4.5 EPA per play (≈ the 1st/99th percentile), so one return touchdown cannot dominate a game;
  3. **win-probability weighting**: full weight inside 10–90% WP, falling linearly to 0.25 at the extremes (FPI-style garbage-time handling without discarding plays).
- **Constants are fit on 2016–22 only** (`python -m marketscope_football.luck_fit`) and frozen in `design.py`. Changing any of them bumps `STATS_VERSION`, and each season is replaced wholesale, so versions never mix.
- **Play-by-play stays out of Postgres.** A gitignored Parquet cache with a manifest (nflreadpy version, rows, SHA-256) records exactly what each run aggregated. The DB holds ~6K rows (≈ 2 MB).
- **Cross-check, not trust.** Counts must match nflverse's independently built team stats; EPA must match once aligned to their definition. The report is committed.
- **Automation.** `football-data.yml` runs daily at 13:00 UTC for the current season (schedules/results/links, then team stats), reusing the existing `DATABASE_URL` secret. Runs are idempotent per UTC day and data hash.

**Consequences.** Whether each treatment helps (luck adjustment, WP weighting, cap) is an ablation in MS-030, measured on 2023–24, not an assumption. League-wide luck relative to the 2016–22 baseline is not exactly zero in later seasons (interception rates fell), which shifts all teams equally and cancels in opponent-adjusted ratings.

## ADR-030 — Availability data: injury snapshots, snap counts, and what stays out of Postgres (2026-10-18)

**Context.** Availability (who plays) is a large part of any NFL prediction (ELWAY, FPI). Three nflverse sources matter: injury reports (2009+), PFR snap counts (2012+) and depth charts (2001+, daily snapshots from 2025). Two questions: what is point-in-time, and what belongs in the database.

**Decision.**

- **Injury reports are captured as a history, not a table of final values.** nflverse publishes the latest report for each week, so intermediate statuses are lost unless we record them. Twice a day (13:00 and 23:00 UTC), `nfl_injury_reports` appends any change seen before the team's kickoff, with `first_seen_at`. This is our only irreplaceable football capture, and it feeds the R2 injury-news event study.
- **History is backfill, not live.** Rows first seen after kickoff, including every past season, get `first_seen_at` NULL and are assumed known before kickoff, because teams must publish the final status report the day before the game. The import time is never assigned to history (the same rule as odds, ADR-026).
- **Postgres holds what the product shows plus irreplaceable captures:** injury reports and snap counts for the current and previous season (≈ 11 MB). Modeling reads older seasons, and depth charts, directly from nflverse. They are re-fetchable, and depth charts would add tens of MB for nothing the UI shows yet.
- **P(plays | status) is measured, not assumed** (`reports/plays-given-status.md`):
  - Out: 0%. Doubtful: 0.9%, against ELWAY's ≈ 7% for quarterbacks.
  - Questionable: 68% (2016–22) and 66% (2023–25).
  - The last practice of the week moved the Questionable rate from 41% (missed) to 85% (full) in 2016–22, but only from 52% to 71% in 2023–25. MS-031 therefore lets the practice effect drift instead of freezing 2016–22 values.

**Consequences.** Live injury history starts on 2026-10-18 (Week 6). Earlier 2026 weeks and 2025 exist only as final reports. Injury-news timing studies can use only live rows, and timing is known only to the interval between two snapshots, as with odds.

## ADR-031 — Coaching staff and play-callers: assembled, sourced, validated (2026-10-18)

**Context.** The ratings design conditions season-to-season carryover on play-caller and QB continuity, and Jack asked for coaching to be modeled. No free dataset records coordinators or play-callers. nflverse has head coaches per game, but they turned out to be stale for recent seasons: interims are missing from 2024, and the season in progress shows last season's coaches.

**Decision.**

- **Assemble rather than hand-type.**
  - Head coaches come from nflverse (exact weeks) wherever it names every head coach the Wikipedia staff page lists. Elsewhere they come from the staff page plus dated changes.
  - Coordinators come from Wikipedia's end-of-season staff (current staff templates for 2026), cited by revision.
  - The Wikipedia pages are fetched through the MediaWiki API (polite user agent, cached).
- **Play-callers are a separate fact from titles.** Several OCs did not call plays (Lombardi 2022–23) and several callers held no coordinator title (Patricia 2022, Sullivan 2023, Downing 2024, Steve Belichick 2019–23).
  - The caller for each team-week is a season list, then dated overrides, then the default rule (the side's coordinator, or the head coach when there is none).
  - Every row states its basis (`list`, `direct`, `bracketed`, `stint`, `rule`) and source. Unsourced defaults are visible, not hidden.
- **One CSV is the source of truth**, versioned in git and validated before load:
  - exactly one HC, one offensive and one defensive play-caller per team-week
  - no overlapping spans
  - a source on every sourced fact

  CI runs the same validation on the committed file.

- **Current season.** Changes are applied by hand when announced, with their effective date. A daily drift check warns when a team's Wikipedia staff page differs from the CSV.

**Consequences.**

- Offensive play-callers are sourced for about 69% of team-weeks (51% by full season lists); defensive play-callers for about 10%.
- Defensive analyses must treat the coordinator-calls default as an assumption. RATINGS.md R7 states this.
- About 40–55% of teams start each season with a new offensive play-caller, so the continuity factor has plenty of variation.

## ADR-032 — Weather and game context: reproducible point-in-time inputs (2026-10-18)

**Context.** Weather, rest, travel and time zones are standard factors in NFL models (538, ELWAY, nfelo). The factor catalog marks them `test`: they must earn their place on 2023–24 validation. For a forecast to be usable in a backtest, we must know what it said before the game, not after.

**Decision.**

- **Weather forecasts:**
  - Use Open-Meteo's Previous Runs API. `*_previous_dayN` is the value predicted N × 24 h before the hour, so forecasts at 1, 3 and 7 days are reproducible point-in-time inputs from 2024 (the archive's start). Lead 0, the latest run, is kept as a near-kickoff reference.
  - Fetch only outdoor and retractable venues. Average over the game window.
  - The daily job adds leads as they elapse. No API key, no new secret.
  - Observed game weather (nflverse) stays post-hoc and is used only to measure forecast skill.
- **A venue catalog instead of nflverse stadium strings:**
  - 49 venues with curated roof type, Wikipedia coordinates, and Open-Meteo elevation and IANA time zone.
  - An alias table maps nflverse's 64 stadium names.
  - A sourced override table fixes the 2025 international games that nflverse labels with the home team's stadium.
- **Context features are computed, not curated:** rest, bye, short week, travel, time-zone shift, body clock, altitude, road streak, and head-coach and play-caller tenure. Censored tenures are NULL rather than understated.
- **Week-18 incentives** (clinched or eliminated) need standings and tiebreakers. They move to MS-034 with the season simulation.

**Consequences.**

- Forecast skill is measured (`reports/weather-forecast-skill.md`). Temperature r = 0.98 at 1 day and 0.94 at 7 days; wind r = 0.74 at 1 day but 0.34 at 7 days. So wind enters only from short leads, and the R3 study uses 1 and 3-day leads.
- Weather exists only for 2024+, so any weather factor is validated on 2024 alone, then tested once in 2025. It must show a large effect to earn a place.

## ADR-033 — Evaluation harness: structural point-in-time, paired comparisons, a guarded test season (2026-10-18)

**Context.** Every rating and factor from MS-030 on is judged by walk-forward accuracy on 2023–24 against simple benchmarks and the market close (RATINGS.md, Validation protocol). Each one must be scored the same way. Look-ahead must be impossible rather than just discouraged, and 2025 must stay untouched until MS-032.

**Decision.**

- **One runner for every model** (`eval/walkforward.py`). Models implement `predict(games)` and `update(results)`. For each (season, week) the runner calls `predict` with every result column removed, records the predictions, and only then calls `update`.
  - Tests: a model that reads a result column fails, and predictions don't change when later games are deleted.
- **The test season is guarded in code.** The runner raises if asked to score 2025 without `allow_test=True`, which only MS-032's one-time run will pass.
- **Pre-registered design** (`eval/design.py`): season roles, bootstrap, benchmark constants and tuning grids, fixed before any benchmark ran.
- **Benchmarks:**
  - naive home field
  - FiveThirtyEight Elo with its published constants (no tuning)
  - SRS and market-implied ratings as **one weighted-ridge estimator on two targets** (results vs past closing spreads), tuned only on 2016–22
  - the nflverse close itself
- **Win probability from a margin:** Φ(margin / σ), with σ fit by maximum likelihood on 1999–2015 closing lines, outside every scored season. The key-number-aware distribution replaces it in MS-032.
- **Paired comparisons:** every table reports bootstrap CIs resampling games and paired differences against a reference on the same games.

**Consequences.**

- On 2023–24 (570 games) the close has margin MAE 9.84; Elo 10.33, SRS 10.37 and market-implied ratings 10.37 sit about 0.5 behind (paired CI about ±0.25); naive home field is 11.16. These match the published ranges.
- Absolute MAE CIs are wide (±0.7), but paired differences are tight. So a model or factor is judged by its paired difference against a baseline, never by comparing two separate intervals.
- The bar for MS-030 is concrete: beat Elo/SRS by a margin whose paired CI excludes 0, and close part of the 0.5-point gap to the close.

## ADR-034 — Kalman unit ratings: separate channel filters, a fitted game layer, and an honest first result (2026-10-18)

**Context.** RATINGS.md specifies a Kalman filter over opponent-adjusted unit strengths, with parameters fit by maximum likelihood on 2016–22 and judged in the MS-029 harness (ADR-033). Building it required four choices the frozen design did not pin down. All four were made on 2016–22 before 2023–24 was scored, and are recorded here as deviations.

**Decision.**

- **One filter per channel, no cross-channel covariance:**
  - pass EPA/dropback, rush EPA/rush, success rate, points per drive: each with 32 offense + 32 defense units and a league mean
  - special teams: 32 units
  - This makes the likelihood fast (0.05 s) and every parameter interpretable. The cost is that correlated channels don't share strength inside the filter. The game layer combines them instead.
- **Points per drive is a channel.** KenPom's AdjO is defined in points per possession, and nfelo finds margin carries signal beyond EPA. Adding it cut in-sample MAE from 10.05 to 10.02, so it was kept before validation.
- **The game layer is OLS** of the actual margin on the filter's pre-week expected features (one weight per channel plus home field), on 2016–22. It is not part of the joint likelihood.
- **QB continuity is deferred to MS-031**, which owns QB state. Season reversion is conditioned on play-caller continuity only.
- **Burn-in:** the filter starts in 2012 (play-by-play cached from then). 2012–15 never enter the likelihood.
- **Ablations are refitted:** each measurement and structural variant is fitted from scratch. Channel ablations keep the filters and refit the game layer.

**Consequences (2023–24 validation, 570 games, run once).**

- Margin MAE 10.33, the same as Elo (Δ +0.00, CI −0.20 to +0.21) and SRS (Δ −0.04, CI −0.21 to +0.14). **The bar set in ADR-033 (beat Elo/SRS with a CI excluding 0) is not met by unit ratings alone.**
- The model is better early in the season: weeks 1–4 Δ −0.31 vs SRS (CI −0.61 to −0.00) and −0.28 vs Elo. That is where season reversion matters. From week 5 on it is level.
- The filter itself matters: ridge with a half-life on the same EPA is 0.17 worse (CI +0.01 to +0.32).
- None of the ADR-029 measurement adjustments (luck, cap, WP weighting) is distinguishable at this sample size. The same holds for play-caller continuity (likelihood-ratio p = 0.66 on 2016–22) and for any single channel. They stay in the model because the design specifies them and none of them hurts. Factor selection is MS-032's job.
- Offense carries over between seasons more than defense (pass ρ 0.72 vs 0.40; rush 0.58 vs 0.58). Offensive team spread is wider than defensive in every channel.
- The validation seasons have now been looked at once for this model. Further changes are decided on 2016–22, and 2025 remains the clean test.
- The expected source of further lift is MS-031 (QB and availability). That is consistent with MS-029's finding that the close's edge comes from news in the week of the game.

## ADR-035 — The KenPom contract: weekly point-in-time snapshots in Postgres (2026-10-18)

**Context.** The Kalman engine (ADR-034) estimates unit strengths. The product promise is KenPom-style output: AdjO, AdjD, AdjEM, pace, luck, SOS and the Five Factors, with uncertainty, for any past week. MS-033's pages need it in Postgres.

**Decision.**

- **One table, `rating_snapshots`.**
  - One row per model version, season, week and team. Week 0 is the preseason prior; week w is after all of week w's games.
  - Everything is computed from games played by then (plus the published schedule for remaining SOS), so every row is point-in-time.
- **AdjO/AdjD are in points per drive, derived through the game layer:** AdjO = league points per drive + (weighted offensive channel units ÷ league drives).
  - AdjEM = (AdjO − AdjD) × drives + AdjST therefore holds exactly, and AdjEM is the expected margin against an average team.
  - SEs come from the filters' covariances. The channels are independent filters, so variances add.
- **Pace and totals:**
  - A pace filter with 32 units and a league mean observes each game's drives per team as mean + pace[H] + pace[A], as in KenPom's tempo.
  - The game total = expected drives × both offenses' expected points per drive, calibrated linearly on 2016–22.
  - Each team's predicted score = (total ± margin) ÷ 2, so the scores sum to the total and differ by the margin.
- **Luck:**
  - Expected wins come from a logistic of each game's net adjusted EPA with a home term, fitted on 2016–22.
  - Pythagorean exponent fitted on 2016–22.
  - The decomposition: one-score games, fumble, INT and FG luck, and return TDs.
- **Classic KenPom** (iterative multiplicative adjustment on raw points per drive) is implemented as a benchmark. It is reported by rank correlation, not stored.
- **A week is published only when complete:** a week whose final games lack play-by-play is held back.
- **Daily refresh:**
  - `ingest ratings` rebuilds every snapshot for the version: about 7.4k rows, 20 s. Filtered snapshots are deterministic, so history is rewritten identically.
  - Play-by-play for 2012+ is kept in the Actions cache.
  - The model version stays `kalman-v0` until `ratings-v1` is frozen in MS-032.

**Consequences.**

- **Home term:** home teams outscore their scrimmage efficiency by about 1.4 points (2016–22). The expected-wins model keeps that as a home term rather than counting it as luck. Penalties, whose plays the channel excludes, are a plausible cause.
- **Pythagorean exponent:** 2.79 (classic 2.37).
- **Agreement with classic KenPom:** about 0.6 rank correlation at week 4 and about 0.92 at the end of the regular season. They agree on who is good once data accumulates; early on the Kalman engine leans on its prior.
- **Totals on 2023–24:** MAE 10.22, better than naive (−0.36, CI −0.64 to −0.10) and 0.26 behind the close (CI +0.04 to +0.48). That is a smaller gap than on margins (0.49).
- **Not yet built:** remaining-schedule projections (projected record) need the season simulation (MS-034).

## ADR-036 — QB layer: point-in-time expected starter, shrunk QB ratings, a team baseline (2026-10-18)

**Context.** MS-029 found that the close's edge over the ratings is news in the week of the game. The biggest single piece of that news is who plays quarterback. RATINGS.md specifies a QB layer that compares the expected starter's value with the team's QB baseline (538-style), using P(plays | status) from the injury history.

**Decision.**

- **Expected starter (rule R5, chosen on 2016–22 among five rules):**
  - Default: the team's previous starter.
  - If the injury report lists him Out or Doubtful: depth-chart QB1, or QB2 when QB1 is the injured starter.
  - In a team's first game of a season: depth-chart QB1.
  - If listed Questionable: he plays with probability 0.637 (2016–22: 79 of 124 started), else his replacement.
- **Sources and timing:**
  - Depth charts are weekly through 2024. From 2025 they are timestamped, and we take the latest chart at least 24 h before kickoff.
  - The injury report is the final weekly report.
  - Weekly charts showed no sign of leaking the actual starter: they predict starter changes worse (37%) than the timestamped charts (62%).
- **Accuracy (names the actual starter):**
  - 2016–22: 92.3%, vs 88.2% for the previous starter alone.
  - 2023–24: 91.0%. 2025–26: 93.1%.
  - A "the main starter returns" refinement was rejected: it mistakes benchings for injuries.
- **QB rating:**
  - Time-decayed (half-life 730 days), shrunk mean of the QB's adjusted EPA per dropback relative to the league. Same measurement as the pass channel.
  - Prior: 250 dropbacks at replacement level, −0.106 EPA/dropback (the first 150 dropbacks of QBs who debuted 2013–22).
- **Team baseline:** the dropback-weighted, time-decayed (half-life 112 days) average of the current ratings of the QBs who threw the team's recent passes. That is the QB quality its pass ratings were learned from.
- **Game feature:** league dropbacks per game × (expected starter rating − baseline), home minus away. It is added to the OLS game layer (weight 0.51; with the actual starter in hindsight, 0.89).
- **Settings:** the three settings were chosen on a 27-point grid by in-sample MAE. Two sit at the grid's edge; the grid was not extended.
- **AdjEM stays a team rating without the QB term.** The QB adjustment is a game-level factor, like home field.

**Consequences.**

- **In-sample (2016–22):** MAE 10.019 → 9.986 with the expected starter; 9.947 with the actual starter in hindsight.
- **Validation (2023–24, run once):**
  - Overall: no change (Δ −0.00, CI −0.09 to +0.09).
  - In the 87 games where a team's expected starter changed or might not play: Δ −0.19 (CI −0.53 to +0.16), Brier −0.008.
  - Knowing the actual starter would add 0.08 (CI −0.20 to +0.02).
  - The layer points the right way where it should matter, but 87 games is too few to show it.
- **QB continuity at the season boundary is not modeled separately.** The QB feature's baseline already handles a new starter in week 1.
- **Cross-season and live use:** expected starters for upcoming games use today's depth chart and injury report, so the report's model estimates for the next week include them.

## ADR-037 — Non-QB availability: expected absences from the injury report and recent snap shares (2026-10-18)

**Context.** ELWAY values non-QB injuries at 0.5–1 point typically (max about 2). RATINGS.md specifies snap-share-weighted absences by position group × learned positional values, as an expected value over P(plays | status).

**Decision.**

- **Absence per group:** absence[group] = Σ P(miss) × recent share.
  - Groups: OL, WR/TE, RB, DL+LB, DB.
  - Recent share: the player's mean offensive or defensive snap share over the team's previous 3 games this season (0 for games he missed).
  - P(miss) comes from this week's final injury report (Out 1.0, Doubtful 0.991, Questionable 0.323: P(plays | status) for 2016–22, ADR-030) or a reserve roster status (IR, PUP and so on: 1.0).
- **Window effects:**
  - Long-term absences drop out of the 3-game window. By then the filter's ratings reflect the team without the player.
  - Returning players are not credited, a known asymmetry.
  - A game with no snap rows enters the window as one where nobody played. A unit test caught that such games were being skipped.
- **Game features:** home − away absence per group in the OLS game layer, fitted on 2016–22 alongside the QB feature.
- **Data:** snap counts (PFR via nflverse) start in 2013, so 2013–15 give history before the fit seasons.

**Consequences.**

- **Positional values** (points of margin per missing full-time starter): OL −0.72, WR/TE −0.84, front seven −0.55, secondary −0.57, all inside ELWAY's range.
  - RB −2.41 is implausibly large. RB absences are rare and small (mean 0.09 starter-equivalents), so the estimate is noisy. MS-032's factor selection should shrink or drop it.
- **In-sample (2016–22) MAE:**

  | Model          | MAE    |
  | -------------- | ------ |
  | unit ratings   | 10.019 |
  | + QB           | 9.986  |
  | + availability | 9.950  |
  | oracle starter | 9.912  |

- **Validation (2023–24, run once):**
  - Model MAE 10.25 (was 10.33).
  - Without the availability layer it is +0.08 worse (CI −0.00 to +0.17), borderline.
  - Vs Elo −0.08 (CI −0.31 to +0.15); vs SRS −0.12 (CI −0.31 to +0.08).
  - The model now leads both benchmarks, but not yet beyond noise. The close remains 0.41 ahead.

## ADR-038 — Factor selection and win probabilities for ratings-v1 (2026-10-18)

**Context.** The factor catalog marks rest, travel, time zones, altitude, division, playoffs and coaching changes as `test`: each must earn its place. RATINGS.md also specifies a key-number-aware margin distribution. Both rules were pre-registered in `ratings/selection_design.py` and committed before any candidate or distribution was fitted (commits a48d601 and 73a9f33 on main).

**Decision.**

- **Selection rule:** a candidate is added alone to the MS-031 game layer and kept only if both:
  - its 2016–22 coefficient has the expected sign with |t| ≥ 2 (HC1), and
  - on 2023–24, paired against the MS-031 model, Δ MAE ≤ 0 and Δ log loss ≤ 0.

  The RB absence value faced the same test by removal.

- **Speed-up:** candidates are tested by refitting only the linear game layer on the recorded walk-forward feature matrix. This is identical to the harness; the matrix reproduces the frozen layer exactly.
- **Margin distribution:** a normal kernel on integer margins times key-number multipliers for |k| ≤ 21.
  - Shape fitted on 1999–2015 closing lines; scale refitted on the model's 2016–22 predictions.
  - Win probability = P(k > 0) + ½ P(0).
  - Adopted only if its 2023–24 log loss is no worse than Φ(m / σ).

**Consequences.**

- **No candidate factor passed.**
  - Rest, bye, travel, time zones, body clock and altitude are near zero or the wrong sign on 2016–22. That is consistent with the post-2011 rest null (arXiv 2408.10867).
  - Playoff home edge: +1.2 points (t 0.9).
  - New head coach: −1.4 points per game (t −2.2, the only one past |t| = 2), but no 2023–24 improvement.
  - RB absence (t −1.8) is dropped.
- **ratings-v1 game layer:** unit channels + QB + four absence groups + home. Its 2023–24 Δ vs the MS-031 model is +0.01 (CI −0.03 to +0.06).
- **Key-number multipliers:** 3 → 2.9×, 7 → 2.0×, 10 → 1.4×, 14 → 1.4×, ties 0.04×. Scale 13.66 for the close, 13.05 for the model (in-sample).
  - Adopted: log loss 0.6352 vs 0.6362 (Δ −0.0010, CI −0.0048 to +0.0025).
  - It also gives push and cover probabilities.
- **Against the closing line:** the model's P(home covers the close) has a log loss of 0.715, worse than a coin flip (0.693). Its disagreements with the market carry no information about who covers. That is the expected result for a model 0.4 points less accurate than the close, and it is why the UI shows a model estimate, never a pick.

## ADR-039 — Freezing ratings-v1, the one-time 2025 test, and the live forward test (2026-10-18)

**Context.** RATINGS.md's validation protocol has three stages:

- 2023–24 for selection
- 2025 as an untouched test, evaluated once
- 2026 as a live forward test with immutable pre-kickoff predictions

The test is only honest if the model is fixed before it runs and cannot be re-run after a peek.

**Decision.**

- **Freeze.** `ratings-v1` is the MS-032a parameters. Their canonical sha256 (`c2f6ed74…`) is pinned in `ratings/version.py`, and a test fails if `params.json` changes, so a change requires a new version. Snapshots are written under `ratings-v1`; the earlier `kalman-v0` rows are removed.
- **Test, once.** `ratings/run_test.py`:
  - refuses to run if its report exists or if the parameters differ from the frozen ones
  - requires `--confirm-once`
  - was rehearsed on 2024 (already scored) so a bug could not spend the test
  - writes `reports/test-2025.md` and a run record (`reports/model_runs/`) that `ingest model-runs` loads into `model_runs`

  `model_runs` allows one `test` row per version (a partial unique index).

  Commit order: freeze, test script, result, preserved on main by a rebase merge (8ab2547, af4c08f, a7b8cc9; on the PR #34 branch they were 20d04a0, 30ab657 and f567682, which is why the record's `code_sha` reads 30ab657). The record's NaN entries for metrics a model does not produce were rewritten as JSON null so Postgres accepts them; no result changed.

- **Live forward test.** `model_predictions` is append-only:
  - The daily job adds one row per upcoming game (next 8 days) with the margin, total, team scores, P(home), the expected QBs and the additive contributions (ratings, home, QB, absences).
  - Rows are never updated, and a CHECK requires `predicted_at < kickoff_utc`.
  - The scorecard (MS-033) uses each game's last row before kickoff.
- **Daily inputs.** Depth charts, injury reports, snap counts and weekly rosters are cached per season, and the daily job refreshes only the current season.

**Consequences (2025, 285 games).**

| Model                  | Margin MAE |
| ---------------------- | ---------- |
| ratings-v1             | 10.06      |
| Elo                    | 10.19      |
| SRS                    | 10.19      |
| market-implied ratings | 10.30      |
| close                  | 9.67       |

- Paired results:
  - vs Elo −0.13 (CI −0.42 to +0.17)
  - vs SRS −0.13 (CI −0.39 to +0.14)
  - vs market-implied −0.24 (CI −0.57 to +0.08)
  - vs the close +0.39 (CI +0.07 to +0.70)
- Totals: MAE 10.60 (close 10.42, naive 11.01).
- P(cover the close) scores worse than a coin flip again (0.714 vs 0.693).
- **The honest summary:** across validation and test, ratings-v1 is consistently a little better than Elo and SRS, but never beyond noise. It is clearly behind the market, and it holds no information about the market's errors. The interesting results are the components (QB, absences, luck, the parameter table), not a better line.
- Any later model is `ratings-v2`, with new rows. 2025 is no longer a clean test for it; the live 2026 forward test is.

## ADR-040 — Ratings pages: server-rendered KenPom table, URL state, honest labels (2026-10-18)

**Context.** MS-033 puts the KenPom contract (`rating_snapshots`) and the live forward test (`model_predictions`) on the site. The pages must read like KenPom: dense, ranked, browsable by week. They must also follow the model rules: point-in-time, labeled model estimates with their error, and no pick language.

**Decision.**

- **Server components only.**
  - `/ratings` and `/teams/[abbr]` query Postgres directly (`queries/ratings.ts`).
  - Sorting, conference filter, season and week live in the URL (plain GET forms and header links, like the odds board). That makes them shareable and back-button friendly, with no client JavaScript.
- **Which model is shown:** the frozen `ratings-v1` when present, else the newest other version. A version name containing "synthetic" triggers the synthetic-data banner; the e2e database is seeded with `synthetic-demo`. `/api/ratings` returns the same snapshot.
- **Ranks:**
  - Each sortable column sorts by its rank (AdjD's rank 1 = fewest points allowed).
  - Rank cells use a diverging scale: accent for the top eighths, danger for the bottom eighths, neutral in between.
  - The rank number is always shown, so color is never the only signal.
  - Five Factors ranks are computed on the page from the same snapshot.
- **Team pages:**
  - a server-rendered SVG trend of AdjEM with a ±1 SE band (one series, so no legend; native tooltips per point)
  - Five Factors, the luck decomposition, and the coaching staff with play-callers
  - a schedule with opponent ranks then/now and the last pre-kickoff model estimate (team perspective)
- **Labels:** the ratings intro states that every value is a point-in-time model estimate and gives the 2025-test error next to the market's. Schedule estimates say "not picks".

**Consequences.**

- **Speed:** every ratings query runs in under 10 ms on production (PERFORMANCE.md).
- **Mobile:** tables scroll inside their cards, with no page-level horizontal scroll (an e2e check at Pixel 7 width).
- **Followed by** `/matchups`, the `/model` scorecard and the game-page panel (ADR-041).

## ADR-041 — Matchups, scorecard and game panel: stored estimates only, scored in the open (2026-10-18)

**Context.** MS-033b shows the model's game estimates (a KenPom FanMatch analog), a live scorecard, and the estimate on each game page. Three risks: showing an estimate that wasn't made before kickoff, comparing against the wrong market number, and a scorecard that overstates a handful of games.

**Decision.**

- **Only stored estimates.** Every page reads `model_predictions` and uses each game's newest row created before kickoff. Nothing is recomputed in the web app, so what the scorecard grades is exactly what was shown before the game. Games before the forward test (it began 2026-10-18, week 6) say there is no stored estimate and point to the 2023–25 evaluation.
- **Which market number.** Upcoming games show the board's current consensus (median home spread, at least 3 books, the same rule as the odds board; "n/a" with the book count otherwise). Final games show the nflverse close, labeled. The scorecard grades against the close: margin MAE, Brier with the close's no-vig moneyline probability, and total MAE.
- **Scorecard statistics.** Differences are paired on the same games, with a 95% bootstrap interval that resamples games (2,000 draws, fixed seed, so the page is reproducible). The interval appears from 30 scored games and calibration bins from 50; before that the page shows the point values and says why. The one-time 2025 test record is read from `model_runs` and shown with its intervals, the params hash and the code SHA.
- **Contributions.** Shown as a diverging waterfall that sums to the expected margin: team ratings, home field, quarterbacks, other absences. Expected QBs are named, with their probability of playing when it is below 1.
- **Quality and excitement** are descriptive only. Quality (0–100) is the average league percentile of the two teams' AdjEM ranks going in. Excitement scales it by expected closeness, 1 − |2p − 1|.
- **Labels.** Each page calls the numbers model estimates, gives the 2025-test error next to the close's (10.1 vs 9.7), and says "not betting advice". No pick language anywhere, including "the model's favorite won" rather than a record of picks.

**Consequences.**

- **Speed:** all new queries run in under 3 ms on production (PERFORMANCE.md).
- **Small samples:** the scorecard starts with zero scored games and will be noisy for weeks. The intervals and minimums make that visible rather than hiding it.
- **e2e:** the synthetic seed links week-4 games to the synthetic odds events, adds estimates for played weeks, closes, QB names and a synthetic test record, so every page and the game panel are covered with a synthetic banner.

## ADR-042 — Season simulation: posterior draws, NFL tiebreakers, stored per week (2026-10-18)

**Context.** MS-034 adds playoff, division, #1-seed, conference and Super Bowl odds. The choices: how to carry rating uncertainty, how far to take the tiebreakers, what to assume about future weeks, and how to check it all without touching the 2025 test season.

**Decision.**

- **Uncertainty by posterior draws, not in-branch updating.** Each simulated season draws all 32 true strengths once from the filter posterior (full covariance on the points scale, mapped from the channel filters through the game-layer weights), then adds the filter's weekly random-walk drift. Updating ratings inside a branch (538, ELWAY) approximates the same thing; drawing from the posterior is exact for this model.
- **No double-counted noise.** The key-number distribution's scale was fitted on model errors, which include rating error, so games are played with scale √(13.05² − 10.55) = 12.64. The 10.55 pts² is the average rating-error variance of a matchup at prediction time over 2016–22 (`ratings/simulation.json`).
- **Point in time.** Next week's games use the full model estimate (the same as the stored predictions). Later games use ratings, home field and each team's current QB term: future injury reports aren't known. A team that has clinched the #1 seed (no rival can reach its win total) rests its starter in the final week with probability ⅔ (ELWAY), costing the starter-vs-replacement QB gap.
- **Tiebreakers through strength of schedule, then a coin flip** (nflseedR's default depth): the points-based steps need simulated scores and almost never decide. Division and wild-card procedures follow the NFL's two-club and multi-club rules, including the revert-to-step-one rule and one club per division in wild-card ties.
- **Verification before use.** On the real results the tiebreakers reproduce every 2016–24 playoff field and Wild Card matchup (a committed fixture and test). The backtest covers 2016–24 only, nothing is tuned on it, and it is published with its baselines.
- **Storage.** `season_projections` holds every team after every week since 2016 (10,000 simulated seasons for the current season, 2,000 for history), rebuilt daily with fixed seeds per (season, week), so history is reproducible.
- **Labels.** "100%" means every simulated season, never "clinched". All pages call the odds model estimates.

**Consequences.**

- **Backtest:** clearly better than home-field coin flips for playoffs, division, #1 seed, conference and wins; well calibrated; no skill for the Super Bowl winner. Rating uncertainty barely changes the scores.
- **Cost:** about 2 minutes per daily run (10,000 seasons take ≈ 2 s; history dominates).
- **Not modeled:** seeds other than #1 resting starters, in-season coaching changes beyond the filter's bumps, and future injuries.

## ADR-043 — Research studies: pre-registration committed before code, rating studies stop at 2024 (2026-10-18)

**Context.** Phase 10 runs seven studies over market and football data. With many possible tests and a public repo, the results are only credible if the questions, windows, metrics and decision rules are fixed before any outcome is seen, and if the ratings-v1 test season stays clean.

**Decision.**

- **Pre-registration first.** `research/PREREGISTRATION.md` (all seven studies, one primary hypothesis each, gates, decision rules) was committed and pushed (88adf4f on `main`; first pushed as 168538a, see PR #39) before any study code was written. Study code follows in a later commit, and the PR is rebase-merged so the order survives on `main`. Before writing it, only data counts were looked at, and the doc says so. It also states what was already known (R4 expected null from MS-032).
- **Seasons.** Rating-based studies use 2016–24 only; 2025 remains the untouched ratings-v1 test season. Studies without model output (R1 market accuracy, R3 weather) may use 2025–26.
- **Inference and reporting.** Game-resampled 95% intervals plus HC1 errors; a claim needs its interval to exclude zero in the stated direction. Gates are enforced: a study one game short is reported as inconclusive, with the estimate shown for transparency. Nulls are published. Secondary results are labeled exploratory, with no multiple-comparison correction but every test visible.

**Consequences.**

- **v1 results (R1, R3, R4, R5):** no primary claim met. The consensus 6 days out was as accurate as the close (77 games, 2026). The wind study missed its gate by one windy game. Ratings carry no information beyond the close, and the market does not overrate lucky teams.
- **Re-runs.** R2 (injury news) waits for live injury history; R3 is re-run when the windy-game gate is met. A re-run reuses the frozen design; any change to the design is a new pre-registration.

## ADR-044 — R6 and R7 operational rules (pre-registration addendum A); a static /research page (2026-10-18)

**Context.** The R6 and R7 entries in the pre-registration left details open: the blend's weight rule, which seasons warm it up, how to define "same play-caller" and "same QB". R7 also named a measure (the end-of-season points-per-drive rating) that would build in the effect it tests: ratings-v1 reverts less between seasons when the play-caller stays.

**Decision.**

- **Addendum before code.** Addendum A to `research/PREREGISTRATION.md` (145a5de on `main`, first pushed as 9314b78 in PR #41, before any R6 or R7 code) fixes the rules and says what was already known.
  - **R6 weight:** the Brier-optimal weight on the previous four week slots, clipped to [0, 0.60].
  - **R7 measure:** observed season points per drive instead of the filtered rating.
  - **R7 continuity definitions:** the engine's play-caller boundary rule, and the QB with the most starts.
- **R6 runs in the football eval harness**, a stated exception to "studies read the database only": the walk-forward predictions exist only there. Its pure functions and tests live in `apps/football/.../ratings/blend.py`, and the report goes to `research/reports/`.
- **The `/research` page is static.** `apps/web/lib/research-studies.ts` copies each headline number from a committed report. There is no database table, because results change only when a study is re-run. A unit test checks the shape: every completed study has an estimate inside its interval, a claim needs an interval that excludes zero, and there is no wagering language.

**Consequences.**

- **R6:** the blend is worse than the close (Δ Brier +0.0026, +0.0006 to +0.0047). The displayed rating stays market-free (rule 7) and nothing changes in the product.
- **R7:** no play-caller continuity effect once QB continuity is held fixed; QB continuity matters. This questions ratings-v1's play-caller-keyed reversion. That is a candidate for a future model version, not a change to the frozen one.
- **Upkeep:** the page has to be edited by hand when R2 or R3 is run.

## ADR-045 — Coaching-data audit: week-by-week coordinator check, sourced defensive play-callers, "assumed" and "shared" labels (2026-10-18)

**Context.** A review prompted by Jack found the coaching CSV wrong in two systematic ways.

1. **Mid-season coordinator changes were missed.** Coordinators came from each season article's latest Wikipedia revision, which shows the end-of-season staff. Mid-season changes were captured only through `coordinator_changes.csv`. Any change missing there was applied to the whole season: for example, 2025 NYJ showed Chris Harris, who only took over with three games left.
2. **Defensive head coaches who call their own defense were often missed.** 90% of defensive team-weeks rest on the coordinator rule because no season-wide list of defensive play-callers exists, and some defensive head coaches call the defense themselves.

**Decision.**

- **Week-by-week audit.** `coaching_audit.py` compares the CSV's coordinators for every game with the team's Wikipedia staff template as it stood before game day, using the template's revision history.
  - Disagreements become spans to check against a dated news source.
  - Explained spans are listed with a reason in `data/coaching_audit_accepted.csv`; the target is 0 unexplained.
  - The audit needs the network, so it runs on demand, not in CI.
  - First run: 20 spans. 13 were real coordinator changes, now added to `coordinator_changes.csv`. 7 are explained title differences with no play-calling effect.
- **Defensive head coaches checked one by one.** 21 sourced overrides were added, including:
  - Allen (New Orleans 2022–24, through his firing)
  - Eberflus (Chicago 2024, through his firing)
  - Quinn (Atlanta 2016 from week 13)
  - Ryans (Houston 2025 weeks 1–3)
  - Kuhr (New England 2025 from week 2)
  - Ulbrich (Jets 2024, all season)
  - Saleh, Minter and Hafley (2026)
- **Ambiguity is recorded, not hidden.**
  - A new basis, `shared`, marks seasons where sources say two coaches split the calls: Buffalo 2016 and 2025, Detroit 2019 and Atlanta 2020. The row names the coach reported as primary, because the engine needs one caller per side.
  - `rule` rows are shown as "calls defense (assumed)" on team pages, with an explanation. The page no longer presents an inference as a fact.
- **Corrections flow into the ratings.** ratings-v1's parameters are unchanged. Play-caller continuity is an input, and the daily job rebuilds `rating_snapshots` from it, so corrected data changes the filtered history the way any upstream data fix would.
  - Stored `model_predictions` stay immutable.
  - The 2025 test record stays as it was run.
  - On 2023–24 the corrections move game margins by 0.05 points on average (at most 0.84). Margin MAE goes from 10.268 to 10.259 and Brier from 0.2219 to 0.2216.

**Consequences.**

- **Coverage:** defensive team-weeks resting on the rule fall from 90% to 86%. The rest stay unverified: the coordinator is the likely caller, but no source confirms it.
- **Studies re-run:** R6 is unchanged. R7 is re-run once production holds the corrected staff.
- **Upkeep:** re-run the audit before any study that uses play-callers, and after each season.

## ADR-046 — Historical injury studies R2h and R2w (pre-registration addendum B) (2026-10-19)

**Context.** The live R2 event study needs a timestamp for when a player was first listed Out. Only the daily injury snapshots (from 2026-10-18) record that time, so R2 will wait weeks for its gate. Jack asked whether the historical injury reports could be used. They can, but they carry no publication time, and odds history with movement exists only from August 2026.

**Decision.**

- **Two new studies, live R2 unchanged.** Addendum B was committed before any code (00d778b on `main`, first pushed as f431f0a in PR #44).
  - **R2h** tests whether the close already prices the injury part of each ratings-v1 estimate (2016–24, walk-forward in the football harness, as with R6).
  - **R2w** measures the consensus move from 6 days out to the close against starters newly ruled Out on the final report who played the previous game (2026 weeks 1–6, R1's consensus rules).
- **Robustness added after the result is labeled.** R2w's non-QB-only slope was added after the primary result was seen, and the report and page say so.

**Consequences.**

- **R2h:** no claim (+0.11, −0.27 to +0.50).
- **R2w:** claim met (+0.40 per event, +0.14 to +0.73), robust to excluding QBs (+0.30). This is the first primary claim met in MS-035.
- **Together:** the market moves on confirmed absences during the week and has priced them by kickoff.
- **Live R2 still runs once its gate is met,** with exact first-seen times.

## ADR-047 — Football features in the market-movement model: point-in-time substitutes, v1 split kept (2026-10-19)

**Context.** MS-036 planned four kinds of football feature. Two can't be built point in time for the training weeks (2026 weeks 1–4):

- The full model margin uses the final injury report, published late in the week.
- Live injury statuses with timestamps start in week 6.

**Decision.**

- **Substitutes, fixed in `ml/design_football.py` before any feature code** (9c3ef34 on `main`; first pushed as 85fd030 in PR #46):
  - **Rating-only margin** from the latest usable ratings-v1 snapshot, 16 h after its week's last kickoff.
  - **In-game injury signal:** starters who barely played in their team's latest game, from snap counts at least 36 h old.
  - **Weather:** forecast leads used only once issued.
  - **Schedule:** context features.
  - A unit test perturbs every input usable after t and asserts that no feature changes.
- **Same protocol as v1.** The split, C grid, bootstrap and claim rule are unchanged, so the comparison with the market-only model is paired and like for like. Family ablations are exploratory.

**Consequences.**

- **Will it move:** no lift (Δ Brier +0.0011, −0.0015 to +0.0039).
- **Direction:** worse (Δ Brier +0.0373, +0.0045 to +0.0776). The extra signed features overfit 152 training rows.
- **Exploratory:** the injury family came closest to helping on will-it-move (−0.0025, −0.0052 to 0.0000).
- **Forward check:** pending.
- **v2 waits for more live weeks:** rolling-origin evaluation, plus the live injury snapshots as a direct feature.

## ADR-048 — Portfolio release: automated accessibility checks, synthetic screenshots, documented security audit (2026-10-19)

**Context.** Phase 11 prepares the repository for reviewers: an accurate architecture, a README and case study, screenshots, an accessibility pass and a secret audit. The repo is public, and the site stays password-protected (ADR-022).

**Decision.**

- **Accessibility in CI.** axe-core runs the WCAG 2.1 A and AA rules on every page in the Playwright suite (`@axe-core/playwright` 4.13.0, pinned two months old). Any violation fails the build.
  - The first run found low-contrast "subtle" text, low-contrast secondary text on tinted rank cells, and color-only links. These were fixed at the token level (`--color-subtle`, `rankText`, underlined links in running text).
  - A skip link was added for keyboard users.
  - Manual checks and known gaps are recorded in `ACCESSIBILITY.md`.
- **Screenshots only from the synthetic e2e database.** An opt-in spec (`SCREENSHOTS=1`) captures them, so no real odds appear in the public repo, and every image shows its synthetic-data banner. Desktop captures are capped at 2,200 px and phone captures are limited to three pages, which keeps the set under 4 MB.
- **Secret audit by value, not only by pattern.** Each real secret was searched for in the full git history, printing counts only, alongside pattern scans. The method and the results are in `SECURITY.md`, so it can be repeated.
- **Wording.** The docs now say "password-protected", not "private". Opening the site means removing the password, which still needs Jack's approval.

**Consequences.**

- **Clean results:** 0 axe violations on all pages and 0 secret matches in the history.
- **Upkeep:** screenshots need regenerating after visible UI changes (`SCREENSHOTS=1 pnpm exec playwright test e2e/screenshots.spec.ts`).

## ADR-049 — Invite-only accounts with Better Auth replace the shared Basic-auth password (2026-10-19)

**Context.** The site was protected by one shared HTTP Basic-auth password (ADR-022). Jack asked for proper accounts: sign in with a username or email and a password, on a well-designed login page. He chose (2026-10-19) invite-only accounts, the Better Auth library rather than our own session code or Supabase Auth, and no email for now.

**Decision.**

- **Library:** Better Auth 1.7.7, pinned 19 days old. It handles email + password plus the username plugin.
  - **Storage:** sessions live in our own Postgres through the Drizzle adapter. The five `auth_*` tables are in `schema.ts` with RLS (migration 0015), so there is no new cloud service and `supabase-js` stays out (ADR-018).
  - **Why a library:** password hashing (scrypt), session rotation and cookie signing are security-critical code better taken from a maintained library than written by hand.
- **Invite-only:** sign-up is disabled. Accounts are created, listed, reset and signed out from `pnpm --filter @marketscope/web users …`.
  - Passwords come from a hidden prompt or stdin, never from arguments.
  - The CLI shows the target database host and asks before changing a non-local database.
  - Users can change their own password on `/account`; that signs out their other sessions.
- **Enforcement in the proxy** (Node.js runtime in Next 16):
  - Every request except `/login`, `/api/auth/*`, `/api/health/live` and static assets needs a valid session.
  - Pages redirect to `/login?next=…`; API routes answer `401 UNAUTHENTICATED` in the standard error envelope.
  - **Fails closed:** on Vercel, a missing or short `BETTER_AUTH_SECRET` returns 503.
- **Hardening, each with a test:**
  - **Rate limit:** 5 sign-in attempts a minute per IP, stored in Postgres so all serverless instances share it.
  - **No account enumeration:** a wrong user and a wrong password get the same message.
  - **Same-origin guard on `/api/auth/*` writes.** Better Auth checks the Origin header only for some endpoints, not the username sign-in.
  - **Origin check forced on:** Better Auth skips its origin check when `NODE_ENV` is "test", so it is set explicitly on.
  - **Open redirects:** the post-login `next` only accepts same-site paths.
  - **Allowed hosts** for the base URL: production, previews and localhost.
  - **Cookies:** httpOnly, SameSite=Lax, and Secure over HTTPS.
- **Sessions last 30 days**, sliding daily, with a 5-minute signed cookie cache.
  - Most requests need no database lookup.
  - Trade-off: a revoked session keeps working for up to 5 minutes.
- **Login page:** a centered card with username-or-email and password (show/hide), plus inline errors. It is covered by the axe accessibility check. The site header and navigation appear only when signed in.
- **e2e:** the global setup creates a synthetic account through the real CLI. A Playwright setup project signs in once and shares the session; the auth specs run signed out.

**Consequences.**

- **Vercel environment:** needs `BETTER_AUTH_SECRET` (Production and Preview). `BASIC_AUTH_USER` and `BASIC_AUTH_PASSWORD` can be deleted after the switch. Rotating the secret signs everyone out.
- **No self-service reset:** a forgotten password is reset by the owner with the CLI. Email reset is a later, approved addition (a provider account and an API key).
- **Opening the site to sign-ups** remains Jack's decision. `/api/*` stays session-only under the Odds API terms either way.

**Amendment (2026-10-19, MS-038b): password rule.**

- **The rule:** at Jack's request, passwords now need at least 9 characters, including a capital letter and a special character. The original rule was 12 characters with no composition requirement.
- **One source:** the rule lives in `lib/password-policy.ts`. Three places use it:
  - a Better Auth `before` hook on `/change-password` and `/reset-password`, so direct API calls can't bypass the form
  - the account CLI
  - the change-password form
- **Trade-off, noted when the change was made:** NIST SP 800-63B prefers length over composition rules. The remaining protections are rate-limited sign-in, scrypt hashing and invite-only accounts.

## ADR-050 — ratings-v2 (QB-keyed offensive reversion) tested and not adopted (2026-10-19)

**Context.** R7 found that QB continuity, not play-caller continuity, carries an offense's level into the next season. ratings-v1 keys reversion on play-caller continuity, which MS-030 never supported (p = 0.66).

**Decision.**

- **Pre-registered** in `ratings/design_v2.py` before any fit (adc7fdf and e7a5372 on `main`, first pushed as bae64e9 and 1f9b3ba in PR #52).
  - **Variants:** two candidates, chosen by 2016–22 likelihood.
  - **Adoption rule:** the likelihood must be at least that of v1's structure refitted on the same data (a clarification committed before the fit, because v1's stored likelihoods predate the ADR-045 coaching corrections), AND the 2023–24 Δ margin MAE ≤ 0, AND the Δ log loss ≤ 0.
  - **Separate files:** v2 parameters would go in `params_v2.json`. v1's `params.json` is never touched.

**Consequences.**

- **Not adopted.** The QB variant's likelihood was 38.4 against 38.6. The 2023–24 point estimates leaned better but were within noise (Δ MAE −0.005, −0.035 to +0.026).
- **No v2 artifacts:** no `params_v2.json` is written, and ratings-v1 stays the only deployed and forward-tested version.
- **What we learned:** continuity keys barely matter to the filter. Fitted carryover is higher when the QB changes, because the game layer's QB term already models the new starter.

## ADR-051 — Phase 12: the Sharp-Market Lab; CLV as the yardstick; research language (2026-10-19)

**Context.** Jack restated the project's goal. MarketScope is not trying to out-predict sportsbooks. It studies the market to find moves that indicate sharp betting, to learn from them, and to test whether any signals or systems are profitable. The ratings are internal context. The current data and signals can't answer that:

- **Coarse data:** 4 snapshots a day is far coarser than sharp action.
- **No sharp reference:** the live feed has no market-maker book.
- **No profitability test:** the v1 signals aren't scored on whether they beat the close.

**Decision.**

- **Phase 12 order** (Jack's choice):
  1. **MS-041:** data-source evaluation (`docs/DATA_SOURCES.md`).
  2. **MS-042:** a minute-level line-move event store, sharp books included.
  3. **MS-043:** a pre-registered sharp-market study, covering lead-lag, steam, stale retail lines, limits and key numbers.
  4. **MS-044:** a system backtester, starting with Wong teasers.
  5. **MS-045:** a paper portfolio.
  6. **Conditional on data purchases:** MS-046 (a real-time collector and alerts) and MS-047 (reverse line movement with licensed splits).
- **Closing-line value is the primary yardstick.** A signal or system is "sharp" if its side beats the close, measured against Pinnacle's no-vig close or the sharp-book consensus. Win/loss and ROI are reported too, but over NFL samples they are noisy.
- **Pre-registration and holdouts continue** (ADR-043). Every system or signal states its rule before it is scored. Historical systems keep holdout seasons, and 2026 is the live forward test. Mining many systems produces false positives, so the number of systems tested is published.
- **Language (supersedes part of ADR-028 rule 4 and the signal wording rule).** Research pages may describe sharp-book-led moves, steam, backtests, ROI and CLV as analysis.
  - Still no picks, recommendations, "locks" or advice.
  - Paper results are always labeled hypothetical, with the responsible-gambling disclaimers.
  - The site stays invite-only.
  - Signals may say "a sharp book moved first", but not "sharp money" as a claim about who bet.

**Consequences.**

- **Data:** MS-042 builds on OddsPapi's free minute-level history, which was tested and includes Pinnacle, Circa, Bookmaker.eu and the exchanges, with limits. Paid feeds (The Odds API at $59/month for live 5–10-minute snapshots; one month at $119 for a 2022–25 historical backfill) and licensed splits (Sportradar, SharpAPI) each need Jack's approval and come after MS-043 shows what matters.
- **Supabase storage** may become the constraint (minute-level exchange data is large). MS-042 measures it before committing.

## ADR-052 — Minute-level line moves as a separate event table (MS-042) (2026-10-19)

**Context.** OddsPapi's free history logs every price change, for the sharp books (Pinnacle, Circa, Bookmaker.eu) as well as the retail ones. The snapshot import (ADR-026) kept only 6-hourly samples of it, which is far too coarse for the sharp-market study (MS-043). Supabase's free tier (500 MB, about 109 MB used) caps what can be stored.

**Measured on one game (Bears @ Packers, 2026-10-11) before building:**

| What is stored, per game (7 books)                              | Rows   |
| --------------------------------------------------------------- | ------ |
| Raw entries in full-game spread/total/moneyline markets         | ~100k  |
| Main-line state changes, suspensions included                   | ~7,400 |
| Same, but suspensions under a minute ignored, last 14 days only | ~2,200 |

Caesars alone toggled its markets on and off about 900 times, mostly weeks before kickoff. A second game (Buccaneers @ Cowboys) gave 1,734 rows. A full season (~285 games) is therefore roughly 0.5–0.6M rows, about 100 MB with the primary key.

**Measured after the backfill (all 92 finished games, 2026-09-10 to 2026-10-19):**

- **v1** stored 261,436 rows (54 MB). Half were FanDuel limit changes with the line unchanged, so v2 keeps limits for the reference books only.
- **v2:** 132,952 rows (about 1,450 per game) in **23 MB** with the primary key, so a full season is about 70 MB. The database is at 133 MB of 500.
- **By book:** DraftKings 57.8k (24.8k of them suspensions of a minute or more), Caesars 38.4k, Pinnacle 15.1k, Bookmaker.eu 9.6k, FanDuel 5.0k, Hard Rock 4.0k, Circa 3.0k.
- **Cross-check against the stored OddsPapi snapshots:** 98,259 of 98,266 matched (99.99%). Every miss is FanDuel's, consistent with the settle and suspension rules.

**Decision.**

- **New table `line_moves`, separate from `odds_observations`.** Snapshots keep their meaning (ADR-009/026); moves are a different grain. One row each time a book's **main line** changes: the line (home spread or total), both prices, and both limits, with the provider's `changed_at`. Both sides travel together so any row gives a no-vig price.
- **Main line** = the same rule as the snapshot import (`pickMain`: both sides active, priced closest to even). The snapshot transform and the move transform now share that code.
- **Three noise rules** (all in `providers/oddspapi/line-moves.ts`):
  - **Settle:** entries less than 1 s apart are one change, recorded when the burst ends (books write their two sides and alternate lines milliseconds apart).
  - **Suspensions:** a main line off the board for 60 s or more gets a row with no prices, so a later study never mistakes "off the board" for "still offering the old number". Shorter blips are ignored.
  - **Window:** the last 14 days before kickoff, plus the line in effect at the start.
- **Books:** Pinnacle, Circa (`circa`) and Bookmaker.eu (`bookmaker_eu`) as references (`LINE_MOVE_ONLY_BOOKMAKERS`: never on the board, in consensus or in snapshots), plus DraftKings, FanDuel, Caesars and Hard Rock. BetMGM stays out (ADR-026). **Limits are kept for the reference books only** (import v2): in the first backfill, FanDuel's reported limit changed constantly with the line unchanged, producing half of all rows. Exchanges (Kalshi, Novig, ProphetX) are deferred: their histories are order-book depth, millions of entries per game.
- **Games collected live are included.** Moves attach to the game's existing event, whichever source created it, because the separate table means sources never mix in `odds_observations`.
- **Idempotent per fixture** (`oddspapi-moves:<fixture>:v2`); a new import version replaces a game's moves in one transaction.
- **Cross-check:** `import:line-moves --check` compares every stored OddsPapi snapshot in the window with the move in effect at that time. A unit test proves exact agreement with the settle and suspension rules switched off.

**Consequences.**

- MS-043 can measure lead-lag, steam and stale retail lines at second-to-minute resolution, from free data, for the 2026 season.
- Storage is about 70 MB a season. Two or three seasons fit the free tier alongside everything else; beyond that, pruning or the Supabase Pro plan is a decision for Jack.
- History starts in January 2026 (OddsPapi's limit). Earlier seasons need a paid source (`docs/DATA_SOURCES.md`).

## ADR-053 — Sharp-market study: discovery results, a post-hoc split registered for confirmation, signals wait (MS-043) (2026-10-19)

**Context.** Addendum C (`dd570b1`) fixed S1–S5 before any code: CLV in points against Pinnacle's line at kickoff, discovery on 2026 weeks 1–6, confirmation on weeks 7–14 with the same code. The code and tests were committed (`fa4afd5`) before the first run.

**Discovery results** (`research/reports/sharp-market-discovery.md`, 91 games):

| Study                   | Primary                                                                                  | Estimate (95% CI)                           | Result                   |
| ----------------------- | ---------------------------------------------------------------------------------------- | ------------------------------------------- | ------------------------ |
| S1 lead-lag             | Share of matched Pinnacle–retail changes where Pinnacle moved first                      | 0.741 (0.680 to 0.798), 216 pairs           | Discovery claim          |
| S2 stale retail numbers | Mean CLV of taking a retail book's old number 60 s after Pinnacle moved (−125 or better) | +0.44 (+0.36 to +0.52) points, 1,450 cases  | Discovery claim          |
| S3 steam                | Pinnacle's further move to the close in the steam direction                              | +0.17 (+0.01 to +0.34) points, 120 episodes | Discovery claim (barely) |

**What the numbers mean.**

- **S2 is mostly mechanical in points.** The old number starts +0.54 points ahead of Pinnacle's new one, and Pinnacle gives back −0.10 by the close. Points CLV ignores price, and the hypothetical cover rate (53.7%) is not distinguishable from break-even (52.9%).
- **Retail books are not simply slow copies of Pinnacle.** Only 4–15% of Pinnacle's changes were matched by a retail book within an hour, and 43–83% never before kickoff. Many "stale" numbers are retail books holding a different number with different juice.
- **Post-hoc split:** cases at −110 or better looked better than juiced ones. Because that was found after seeing results, it was registered as Addendum D (`3acbccf`) and will be tested on weeks 7–14 only. The discovery numbers are not evidence for it.

**Decision.**

- **Labels.** Results are shown as "discovery claim" (`/research`, new status) until the confirmation run.
- **No new product signals yet.** `sharp_book_lead`, `steam` and `stale_retail_line` wait for confirmation, so the Signal Lab never shows a signal whose evidence is discovery-only.
- **Confirmation run:** after week 14's games are imported (the nightly job does this), `run_sharp_market --phase confirmation`. Both outcomes get published.
- **Next: MS-044**, the system backtester and Wong teasers, per Jack's order.

**Consequences.** The project now has evidence that the reference books move first and that steam weakly persists. It also has an honest caution against reading points CLV as profit, which is exactly the lesson the Phase 12 yardstick was meant to teach.

## ADR-054 — Wong-teaser backtest: no claim at −125; a reusable backtester; /systems (MS-044) (2026-10-20)

**Context.** Jack asked whether betting every Wong teaser this season would be profitable. His best available price is −125 at Caesars; public sources report −120 to −135 at legal US books. Addendum E (`d431cb9`) fixed the legs, variants, prices, push rules and the primary before any code; the code (`33238e4`) was committed before the first run.

**Results** (`research/reports/systems-wong-teasers.md`; hypothetical, closing lines):

| Variant                    | Legs 2016–25 | Leg win rate (95% CI) | Return at −120 | Return at −125 |
| -------------------------- | ------------ | --------------------- | -------------- | -------------- |
| V0 every leg (**primary**) | 687          | 75.7% (72.5–78.9%)    | +4.4%          | +2.5%          |
| V1 total ≤ 49              | 561          | 76.8% (73.3–80.2%)    | +9.8%          | +7.8%          |
| V2 total ≤ 49, road teams  | 247          | 80.2% (74.9–85.0%)    | +7.7%          | +5.8%          |

- **Primary:** the interval includes the −125 break-even (74.5%), so **no claim**. Every return interval except V1 at −110 includes zero.
- **Recent seasons were weaker** (V0 76.4% in 2016–23, 73.6% in 2024–25). This is consistent with reports that books now shade lines away from the Wong ranges and price teasers higher.
- **Underdog legs** (+1.5 to +2.5) won more often than favorite legs (77.4% vs 72.5%). Exploratory.
- **2026 to date at −125:** 25–9 legs at the nflverse close (+0.2 units over 16 teasers); 25–10 at Caesars' own closing lines (−1.6 units). Far too few to mean anything.

**Decision.**

- `research/backtest.py` is the reusable engine: grading of spreads, totals, moneylines and teasers, two push conventions, chronological and all-pairs pairing, drawdown and cluster bootstraps. `systems.py` holds system definitions. Later systems each get their own pre-registration.
- `/systems` shows the result from a generated JSON (`apps/web/lib/generated/wong-teasers.json`, written by `run_systems.py --web-json`), labeled hypothetical throughout.
- **Price matters most.** The gap between −120 and −125 is worth about 2 points of return. The page and report show every price so the comparison is visible without naming a book to use.

**Consequences.** MS-045 (paper portfolio) can track V0/V1 legs weekly at −125 as a live, hypothetical forward test, graded against Caesars' own lines.

## ADR-055 — System catalog F1–F10: none supported; all tracked forward (MS-045a) (2026-10-20)

**Context.** Jack asked for other sharp systems beyond Wong teasers. Addendum F (`b41edfb`) pre-registered nine public situational systems and one walk-forward ML system before code (`2c75e7e`). The correction is Holm–Bonferroni across all ten, plus a 2024–25 sign check.

**Result** (`research/reports/systems-catalog.md`, 2016–25 at the close, −110): **0 of 10 supported.**

- **Best:** F8 primetime unders, 54.7% (50.5–58.7%), p = 0.14, falling to 51.2% in 2024–25.
- **F10,** the ML logistic regression on rest, travel, body-clock and line features: 48.6% (44.2–52.9%), with a return of −7.0% (−15.2 to +1.0). No better than the simple rules; refitting each season on earlier seasons found nothing that carried forward.
- **Correction (2026-10-20, MS-045b).** The first run joined game context on the `is_home` flag, which is false for both teams at neutral sites. That duplicated the 66 neutral-site games and could give the away side the wrong team's context. Context is now matched on the team (`attach_context`, with a regression test) and the catalog was re-run with the unchanged pre-registered rules. Still 0 of 10. The first run had reported F10 at 47.1% with a return interval below zero; that claim was an artifact of the bug and is withdrawn. MS-036's 2026 context query had the same pattern and is fixed in code; its published report predates the fix and covers only a handful of neutral-site games.
- **The rest** (home underdogs, divisional underdogs, big underdogs, rest edge, short week, body clock, divisional unders, high-total unders) sit at 49–52%.

**Decision.**

- Shown on `/systems` (catalog table, from `apps/web/lib/generated/systems-catalog.json`).
- **Every F-system and both Wong variants are still tracked forward** in the paper portfolio (MS-045b), so the live record is not selected on these results.
- **Where to look next.** The closing line absorbs public situational information. The remaining places to look are the market's own microstructure (MS-043: who moves first, stale numbers, steam) and information that arrives during the week (R2w: injuries). ML effort should go there, not into situational features.

## ADR-056 — Paper portfolio: immutable hypothetical positions from every pre-registered system (MS-045b) (2026-10-20)

**Context.** Jack wants to see the systems tracked live and visualized. Backtests on closing lines (ADR-054, ADR-055) can't show what was actually available before kickoff.

**Decision.**

- **Table `paper_positions`** (migrations 0017/0018, RLS). One row per strategy, game and mode.
  - **Recorded at placement:** the book's posted line and price, the quote time and the placement time.
  - **Filled in at grading:** result, Pinnacle's closing line (`line_moves`; nflverse close as fallback) and CLV in points.
  - **Database guarantees:** a trigger makes the placement columns immutable and forbids deleting live rows. Checks require live positions to be placed before kickoff and every quote to precede kickoff.
- **Modes:**
  - `live`: placed by the scheduled job before kickoff.
  - `reconstructed`: games before the job existed, filled in afterward by the same rules from snapshots stored at least 10 minutes before kickoff. Labeled on the page.
  - `synthetic`: demo and e2e databases only.
- **Strategies:** Wong V0–V2 (teaser legs, paired chronologically per week at −125) and F1–F10, regardless of backtest verdict.
  - The rules are the same functions as the backtests (`systems.py`), applied to the book's line instead of the nflverse close. F10 is refitted on every final game before the season.
  - **Book:** Caesars (`williamhill_us`), else DraftKings. The free Odds API plan never returns Caesars, so live positions currently price at DraftKings.
- **The job** (`research/paper.py`) is the one research module that writes, and only to `paper_positions`. Studies keep their read-only session. It lives with the systems so the rules are not duplicated in TypeScript.
- **Schedule:** `paper-portfolio.yml` places positions after every odds collection (games kicking off within about 6 hours, from the snapshot just collected) and grades daily at 11:30 UTC, after the line-move import.
- **`/portfolio`:** cumulative units by strategy (toggleable), mean CLV by strategy, a strategy table carrying each backtest verdict, and open and graded positions. Live, reconstructed or all. Everything is labeled hypothetical.

**Consequences.**

- The forward record accumulates without selection: a system that failed its backtest is still tracked.
- CLV gives a faster read than units. At four snapshots a day, a quote can be up to about 6 hours old at kickoff; a paid real-time feed (MS-046) would tighten that and allow paper positions on the market-signal strategies (S2, S3).

## ADR-057 — Market ML finds no exploitable value; price-aware CLV replaces points CLV for retail numbers (MS-046) (2026-10-20)

**Context.** MS-043 found that Pinnacle leads retail and that stale retail numbers beat Pinnacle's close by +0.44 points. Jack asked whether machine learning on the market itself could turn that into significant results. Addendum G (`02360c6`) fixed two models before code (`7a103bf`).

**Discovery results** (walk-forward inside weeks 1–6; `research/reports/market-ml-discovery.md`):

- **G1, Pinnacle's direction to the close:** the model's log loss was **+0.417 (+0.153 to +0.697)** worse than the class-frequency baseline. With about 60 games per horizon it overfits. Pinnacle's own path looks unpredictable from this data, which is consistent with an efficient sharp market.
- **G2, price-aware value of retail numbers:**
  - The value model is coherent: all retail numbers average −4.6%, roughly the books' margin.
  - The no-model rule "a better number than Pinnacle's at −125 or better" averages −2.0%.
  - The model's selections average **+0.0% (−1.9 to +2.0)**: break-even, not positive.
- **S2 re-scored with price (exploratory, added after the first run).** Stale retail numbers are **−2.0% (−2.7 to −1.3)** per unit against Pinnacle's no-vig close. At −110 or better they are −0.6% (−1.5 to +0.3). The +0.44 points was real, but the books charge for the old number.

**Decision.**

- **The yardstick for retail numbers is now price-aware value.** It is expected profit at Pinnacle's no-vig close, converted between lines with an empirical margin distribution in which 3 and 7 carry the most value. Points CLV stays for Pinnacle-versus-Pinnacle comparisons, where the price is comparable.
- **Addendum H (`b980392`)** registers the standard-price stale-number test (S2c) for the confirmation weeks before any was played.
- **No signals are added.** The paper portfolio keeps tracking the systems.
- **Live data.** Near-real-time OddsPapi polling still matters for confirmation and for live tracking, but it is no longer expected to unlock profit. An email asking OddsPapi to confirm acceptable use is with Jack.

**Consequences.** The project now has a clear, evidence-backed answer to "where is the structure?":

- Information flows from the market makers to retail books.
- Retail books price the lag into their juice.
- Neither the sharp book's path nor the retail numbers offered an exploitable advantage in weeks 1–6.

The remaining candidates are information that reaches the market during the week, such as injury news (R2w, MS-047), and the confirmation weeks.

## ADR-058 — Injury news is priced before the official report (MS-047) (2026-10-21)

**Context.** R2w found the consensus moves +0.40 points per newly-out starter during the week. MS-047 asked whether that move happens when teams file game-status designations (4 pm ET, the day before Thursday games and two days before others), and whether retail books lag it. Addendum I (`50762d0`) was committed before code (`9fb408f`).

**Discovery results** (weeks 2–6, `research/reports/injury-windows-discovery.md`):

- **I1:** Pinnacle's move inside the window [deadline − 4 h, deadline + 2 h] was **+0.02 points per net newly-out starter (−0.00 to +0.05)**. No claim; the window holds about 0% of the news-driven move.
- **I2:** only 18 stale retail numbers followed a news-direction Pinnacle move in the window (gate 50). **Inconclusive**; their mean price-aware value was −0.3% (−2.9 to +2.5).
- **When the move happens** (exploratory, added after the first run, 29 games): toward the healthier side, +0.24 points by 4 days out (67% of the move to the close), +0.28 by 2 days out, +0.36 at the close.

**Decision.**

- **Official designations are a lagging record.** The market prices injury news earlier in the week, from practice participation, coach comments and reporting that the project has no timestamped feed for.
- **Live injury snapshots** (twice daily since 2026-10-18) keep accumulating. A timing study of practice-report changes (Wednesday and Thursday) is possible once enough weeks exist; it is not scheduled.
- **No signals are added.** Confirmation runs with MS-043 and MS-046 after 2026-12-16.

## ADR-059 — Openers and totals: no value against Pinnacle's no-vig close (MS-050) (2026-10-21)

**Context.** After MS-046 showed stale retail spread numbers are worth −2.0% once priced, two places remained where books might be softer: their first numbers (openers) and totals. Addendum J (`b48baf6`) was committed before code (`ba56350`). It adds a totals value model: 2016–25 total-points frequencies by closing-total bucket, calibrated to Pinnacle's no-vig closing total.

**Discovery results** (weeks 1–6, `research/reports/openers-totals-discovery.md`):

- **J1, openers:** only 21 retail openers beat Pinnacle's concurrent line at −125 or better, at −2.3% (−6.3 to +1.8). No claim. Retail books mostly open at Pinnacle's number.
- **J2, stale totals:** −1.8% (−2.5 to −1.1), interval below zero, against +0.55 points of CLV. At −110 or better: −1.0% (−1.8 to −0.1).
- **J3, retail totals better than Pinnacle's** at 48/24/6/1 hours: −3.0% (−3.5 to −2.4).

**Decision.**

- **The discovery picture is complete.** Across spreads and totals, closing lines, openers and stale numbers, retail books price their lag into the juice. No public or market-structure pattern in weeks 1–6 offered positive value against Pinnacle's no-vig close.
- `/research` summarizes the market studies together.
- **The next candidate is exchanges (MS-051).** Their margins are thin and their prices are set by other traders rather than a book's risk team, so a lag there would not be priced into juice. OddsPapi's free history covers Novig, ProphetX and Kalshi, but at order-book volume (about 1–2 million entries per game), so storage is measured first.
- **Confirmation** of MS-043/046/047/050 runs after 2026-12-16.

## ADR-060 — Exchanges: imported, and no value after fees (MS-051) (2026-10-21)

**Context.** Every retail pattern was priced into the juice (ADR-057, ADR-059). Exchanges have thin margins (median spread overround about 1%, against about 4.5% at retail books) and prices set by other traders, so a lag there might not be charged for. Addendum K (`32c2199`) was committed before any import or study code (`bb9d71d`).

**Import.**

- Novig, ProphetX and Kalshi spreads and totals go into `line_moves` under their own job key (`oddspapi-moves-ex:<fixture>:v1`).
- The size at the top of book is stored with each row but never creates a row by itself; moneylines are left out.
- Each exchange is a separate request. A history too large to parse (over V8's 512 MB string limit: five Kalshi games and one Novig game) is skipped for that game and recorded on the run.
- Result: 217k rows for 93 games, about 46 MB. The database is 181 MB of 500, and a full season adds about 140 MB.
- The nightly job imports both profiles.

**Discovery results** (weeks 1–6, `research/reports/exchanges-discovery.md`):

- **K1, stale exchange prices** (size ≥ 100, −125 or better): **−1.2% (−1.6 to −0.8)** after fees, over 1,715 cases. The opposite of the hypothesis.
  - **By exchange:** Kalshi −2.6%, ProphetX −1.4% (its old line lasted a median 32 minutes), **Novig +0.4% (−0.2 to +0.9)**.
  - **With a 1,000 size floor:** −1.6% overall, and Novig −0.1%.
- **K2, exchange prices better than Pinnacle's** at fixed horizons: −3.0% (−3.4 to −2.6).

**Decision.**

- **Novig, the no-fee exchange, is the only cell above zero.** That was exploratory and rests on thin quotes, so it is registered as **K1n (Addendum L, `6df5a39`)** for the confirmation weeks before any was played.
- **No signals.** Exchanges stay hidden by default in the replay panel; one click shows them.

**Consequences.** The discovery phase of the Sharp-Market Lab is complete. Across spreads, totals, openers, retail books and exchanges, the market prices its own lags. What remains are the pre-registered confirmation tests (S2b/S2c, K1n and the rest) after 2026-12-16, and the forward paper portfolio.

## ADR-061 — Phase 13: real value on main markets; a local research lake (MS-052) (2026-10-21)

**Context.** Phase 12 found nothing worth taking once price was counted. Its intervals are tight (closing-line value has low variance), so these are real absences: more of the same data would only confirm them. Jack chose: NFL only, real value on spreads, totals and moneylines (alternate lines and teasers welcome), free first, with a redirect if paid data would significantly change the findings.

**Decision: the Phase 13 plan.** Test what sharp bettors actually use (ROADMAP Phase 13):

- information timing;
- model versus opener;
- cross-market mis-pricing: moneyline versus spread, alternate lines, teasers.

These run on a better fair-value engine: a joint margin–total distribution and a sharp-consensus devig. Every pre-registration now states its power (the smallest detectable value per unit). A paid-data gate is written down in advance.

**Decision: the lake (MS-052).**

- **What it holds:** every book's full spread, total and moneyline ladders (all alternate lines), pregame, for Pinnacle, Circa, Bookmaker.eu, the retail books and the exchanges, as one Parquet file per game (zstd), queried with DuckDB.
- **Size and speed:** 0.3–5 MB per game; games heavy with Kalshi traffic run 1.6–1.8 million rows, because exchange top-of-book prices flicker constantly. That is roughly 1 GB a season, fine on local disk and another reason not to put it in the 500 MB database. Parsing takes about 1–2 minutes per game.
- **Streaming parser:** `ijson` parses responses from disk, so there is no size limit (the collector skipped five Kalshi games over V8's 512 MB string limit).
- **Lossless reduction:** a price-unchanged entry is dropped. Limit changes are kept for the market makers.
- **Local, not cloud:** the lake is a reproducible cache of free provider history. `python -m marketscope_research.lake build` rebuilds it, so it lives under `fixtures/oddspapi/local/lake` (gitignored, so provider data never enters the public repo). No storage bucket or new secret is needed. Supabase Storage remains an option if the lake is ever needed in CI.
- **Verified:** a Python port of the main-line rules (`lake/mainline.py`, JavaScript rounding included) reproduces `line_moves` on a 15-minute grid. On the first two games: 100% for nine books, 99.7% for Kalshi.

**Consequences.** Cross-market and alternate-line studies become possible on free data. The website keeps reading Supabase only.

## ADR-062 — Fair-value engine v2: kernel margin and total models, Shin devig (MS-053) (2026-10-21)

**Context.** Every value study prices lines through an empirical distribution calibrated to Pinnacle's no-vig close. The Phase 12 version bucketed by spread only (margins) or by total only (totals). Addendum M fixed the selection protocol before any code (`9ccff2d`); the code came before the first run (`524f8cf`).

**Results** (`research/reports/fair-value-v2.md`; fitted on 2016–22, validated once on 2023–25, 855 games):

- **Margin: the kernel model is adopted.** Log loss of the exact favorite margin improved by **−0.130 (−0.195 to −0.071)**. The moneyline implied by the spread tracks the devigged nflverse closing moneyline better: mean absolute difference 0.022, against 0.038 for the buckets.
  - The chosen bandwidths are spread 2.0 and total 1000, which means **the total is ignored**. The data does not support "3 matters more in low-total games": margins of exactly 3 were 7.2% of games with totals of 41.5 or less and 10.3% with totals of 47 or more in 2023–25.
  - The spread bandwidth is at the top of the pre-registered grid; a wider one is not tested in this version.
- **Totals: the kernel model is adopted** (spread 2.0, total 6.0): **−0.094 (−0.171 to −0.026)**.
- **Devig: Shin**, chosen on 2016–22. On NFL moneylines the three methods differ by less than 0.001 in log loss.

**Decision.**

- `fair_value.load_engine()` fits the adopted models on 2016–25 with the frozen parameters (`fair_value_params.json`).
- The engine's distributions plug into the existing calibration functions.
- MS-054 onwards use the engine. Phase 12 studies keep the version they were run with.

## ADR-063 — Wong 2.0 at break-even; the market moves toward the model early in the week (MS-055a, MS-057) (2026-10-21)

**Context.** Two Phase 13 studies needed no lake. Both were pre-registered in Addenda N and O (`0def715`), with code (`69ff544`) before the first runs.

**MS-055a, model-priced teaser legs** (`research/reports/teasers-model.md`):

- Every team's 6-point leg was priced with the engine's margin distribution, walk-forward by season, and legs at or above the −125 break-even were selected.
- **Primary (2023–25): 74.5% (68.7–79.8%) of 243 legs, exactly break-even. No claim.**
  - The model mostly re-selects Wong's legs and is slightly overconfident: it expected 76.7%.
  - Teasers at −125 over 2018–25: +0.8% (−11.3 to +12.7).
- **A forward observation, not evidence:** underdog legs (+1.5 to +3) won about 77–80% and favorite legs about 69–71%, as in ADR-054. Both looks use the same seasons, so only the 2026 forward record can test it.
- A paper strategy `wong-model` is added to the portfolio, as pre-registered.

**MS-057, model versus Pinnacle six days out** (`research/reports/model-open-discovery.md`, 66 games):

- **Primary:** Pinnacle's move to the close per point of ratings disagreement was **+0.116 (+0.048 to +0.189)**. **Discovery claim:** the market moves toward the ratings.
- **Secondary:** taking the model's side at Pinnacle's early line was worth −1.0% (−2.8 to +0.8) at its close. No claim. A move of about a quarter-point on a typical disagreement does not cover the vig.
- **Exploratory:** no pattern by size of disagreement (9–15 positions per group).

**Decision.**

- **This is the first Phase 13 result to bear on the paid-data gate.** The informational signal is significant on one season; the value is not.
- The gate says to buy history only for a positive result too uncertain to decide on one season. So: **wait for the free weeks 7–14 confirmation (after 2026-12-16).**
- **If the slope confirms,** buying The Odds API's 2020–25 history ($119, one month) is worthwhile. It would test value at the early line over about 1,400 games, ideally with the full model (QB and availability), not only the ratings.
- **If it doesn't confirm,** don't buy.

## ADR-064 — Cross-market and alternate-line discovery: ghost markets, engine tails and corroborated prices (MS-052, MS-054, MS-055b) (2026-10-22)

**Context.**

- **The research lake (MS-052) is built:** all 93 finished 2026 games, 37.3 million entries, 151 MB of Parquet. It reproduces `line_moves` at 100% for nine books and 99.93% for Kalshi, on a 15-minute grid.
- **Pre-registration:**
  - MS-054 is Addendum P and MS-055b is Addendum Q.
  - The code (`f31fc81`, `dd81c16`) was committed before the first runs.
  - Reports: `research/reports/cross-market-discovery.md` and `alt-ladders-discovery.md`.
  - The addenda cite branch SHAs from before the rebase merge: `0c1cd71` is `dd81c16` on main, and `0f5b772` is `e6f563d`.

**As registered (weeks 1–6):**

- **A, moneyline against the book's own spread:** −4.9% (−6.3 to −3.5), 51 positions. The opposite of the hypothesis; the spread was the number out of line.
- **B, retail main-line price above the sharp consensus:** **+3.6% (+2.3 to +4.8)**, 131 positions. A discovery claim on the letter of Addendum P.
- **MS-055b, retail alternates above the sharp consensus:** **+4.3% (+3.5 to +5.1)**, 6,278 alternates. Also a discovery claim on the letter.

**Post-hoc checks.** The first positive primaries in the project were checked before being believed, and both had measurement problems.

1. **Engine tails.**
   - **The flaw:** the engine moves a probability from a sharp book's main line to another line by adding the main-line calibration shift unchanged at every line. Far from the main line that overstates the chances.
   - **Why the design missed it:** the same engine scored the close, so the error showed up as value at both ends.
   - **The test:** scored against Pinnacle's, Circa's and Bookmaker.eu's own prices at the same alternate line, MS-055b's candidates are worth **−3.6% (−4.9 to −2.3)**. That is −5.1% beyond 3 points from the main line and +1.6% within 1 point.
   - **What it explains:** Wong 2.0's overconfidence (76.7% predicted, 74.5% won).
2. **Ghost markets.**
   - **The flaw:** OddsPapi sometimes keeps a sportsbook market marked active after the book stopped updating it. Example: Caesars' −10, last updated on 1 September, still "active" at kickoff on 18 October, when the real line was −7.
   - **How it got in:** the main-line rule picks whatever is closest to even, so it took the ghost.
   - **Where it shows:** the production `line_moves` table and the replay page, which share the rule.
   - **In B:** positions on prices unchanged for more than a day averaged +4.7%, against +1.7% for the rest.
3. **No independent record of the prices.** Our own collector (The Odds API) only started on 2026-10-16. It saw 6 of the B prices, and all 6 matched.

**Decision.**

- **Withdrawn.** MS-055b's claim is a measurement artifact, the same treatment ADR-055 gave F10. B is "inconclusive" on `/research`. MS-054 A is "no claim".
- **Addendum R (`a4d3c87`), registered before any confirmation game:**
  - A coherence rule for ghost markets: a market is kept only if its price is monotone with the book's fresher markets. Exchanges are exempt.
  - Direct scoring against the sharp books' own same-line prices, on half-point lines.
  - With both applied, B is +3.0% engine-scored and **+2.2% (−0.1 to +4.3) direct-scored** (descriptive only).
- **Addendum S (`a12b8af`):**
  - **Why:** the coherence rule misses ghosts priced almost level with the real line (the Caesars −10 survives it).
  - **Rejected:** a minimum-slope rule, without using any outcome. Hard Rock prices adjacent lines in equal pairs and real ladders flatten in the tails.
  - **The B confirmation primary instead:** only prices our own collector also saw while they were in effect (DraftKings, FanDuel, Hard Rock), with both engine- and direct-scored intervals above 0.
  - **Power:** about 3% per unit is detectable, so an inconclusive result is likely and is reported as no claim.
- **Two follow-ups:**
  - **MS-058:** the collector adopts a ghost-market rule, `line_moves` is re-derived, and the replay page is corrected.
  - **MS-059, engine v3:** calibrate line conversion against the sharp books' own alternate ladders, an outcome-free target that the lake now provides.
- **The paid-data gate gains a second reason.** If B holds, or is positive but inconclusive, The Odds API's 2020–25 snapshots would test it over about 1,400 games, with retail prices observed independently.

## ADR-065 — Ghost markets in the collector: a rule checked against our own snapshots, and corrections beside `line_moves` (MS-058) (2026-10-22)

**Context.** ADR-064 found that OddsPapi keeps some dead sportsbook markets "active", and that the main-line rule (`pickMain`: both sides active, closest to even) can take them. `line_moves` and the replay page show those ghosts. Pre-registered Phase 12 studies read `line_moves` as it is, and their confirmation runs on weeks 7–14 have not happened yet.

**Ground truth.** Our own collector records each book's main line from The Odds API, independently of OddsPapi. For 13 week-6 games (1,176 snapshots of DraftKings, FanDuel and Hard Rock), the registered rule agrees with it at 95.2% whenever both list a line. The rest are 0.5–1 point timing differences, plus one large miss: a DraftKings 64.5 total when the line was 39.5.

**Rules tried and rejected.**

- **Staleness** (a market much older than the book's freshest one): FanDuel's agreement falls from 97% to between 32% and 87%, depending on the thresholds. FanDuel's real main line can sit unchanged for five days while its alternates are repriced.
- **Staleness gated by distance:** still 85–90% for FanDuel.
- **Direction-aware slope:** removes real lines in a fixture whose whole ladder is labeled the other way round.

**Decision: two rules** (`withoutGhosts` in `transform.ts`, ported to `lake/mainline.py`), for spreads and totals at sportsbooks only:

1. **Near even, normal margin.** A main line has a no-vig probability between 0.3 and 0.7, and implied probabilities summing to at most 1.12. Example: DraftKings suspended its totals board but left 63.5 and 64.5 active at 13/1; the old rule called 64.5 the main line. A Hard Rock 25.0 total carried a 70% margin.
2. **Flat pair.** Two near-even lines at least 2 points apart whose probabilities differ by less than 0.005 per point cannot both be live. The one updated less recently is the ghost. Example: Caesars' −10 at 50.0% beside its real −7 at 50.2%.

**Checks.**

- **Against The Odds API:** no regressions (95.5% agreement when listed), and the 2-point-or-more misses fall from 2 to 0.
- **Across the lake** (93 games, hourly, final 7 days):
  - The rule changes 0.4% of book-hours: Caesars 1.5% of spread hours, the other retail books 0–0.4%, and Pinnacle and Bookmaker.eu never.
  - 99% of its changes move the line toward the cross-book median (2 of 404 hours move away).
  - Caesars' spread hours 2+ points off the median fall from 3.45% to 1.92%.
- **Known limit:** a ghost that is the book's only near-even market cannot be seen from inside the book. Caesars showed only its −10 from 11 October until it posted −7 on the 18th. A cross-book check would catch it, but would also erase the real off-market numbers that studies look for. So it is not used.

**Storage: corrections beside `line_moves`, not a rewrite.**

- `line_moves` stays exactly as derived. The pre-registered studies and their confirmation runs read it unchanged.
- A new `fixes` import profile derives each game with and without the rule, and writes the _whole_ corrected timeline of any book and market that differs to `line_move_fixes` (same columns, RLS on). A timeline that is entirely ghosts becomes one suspension row.
- The replay page (`lineMoveHistory`) shows a book's fixes instead of its registered rows.
- Size: only the differing timelines, a few percent of `line_moves`. A second full table would not fit in the 500 MB free tier by season's end.
- The nightly import runs the profile after the books, with 3 more free history calls per game. Backfill: `import:line-moves --profile fixes --from 2026-09-01`.

**Research.** No registered study changes. The B confirmation primary already counts only corroborated prices (Addendum S). Future studies may use `mainline.timeline(..., ghost_rule=True)`, and must say so in their pre-registration.

## ADR-066 — Fair-value engine v3: line conversion fitted to the sharp books' own ladders (MS-059) (2026-10-22)

**Context.** Engine v2 (ADR-062) moves a devigged probability to another line by adding the main-line calibration shift unchanged at every line. ADR-064 showed this overstates the tails: MS-055b's candidates were +4.3% engine-scored but −3.6% against the sharp books' own prices at the same line. Addendum T fixed the protocol before any code (`7a62f87`, before the first confirmation kickoff); the code came before the first run (`50a1946` on `main`; first pushed as `40d3690` in PR #79).

**Target (no game outcomes).** At 48, 24, 6 and 1 hours before kickoff and at the close, each sharp book's (Pinnacle, Circa, Bookmaker.eu) Shin-devigged price at its own half-point alternates within 10 points of the main line, and its own moneyline, predicted from the same book's main line. Loss: binary KL divergence; game bootstrap. Selection on weeks 1–3 (48 games), adoption on weeks 4–6 (45 games).

**Candidates:** V2 (additive), L (logit shift), M (continuous location shift of the pmf), S (logit scale: β·logit plus a calibrated shift, one β per market).

**Results** (`research/reports/fair-value-v3.md`):

- **Spreads: S adopted, β = 0.98.** Validation KL 0.592 → 0.478 ×10⁻³, difference −0.114 (−0.167 to −0.061). Mean absolute error 1.02 → 0.93 probability points; beyond 3 points from the main line 1.80 → 1.59.
- **Totals: S adopted, β = 1.06.** KL 0.813 → 0.437, difference −0.376 (−0.529 to −0.237). Mean absolute error 1.33 → 1.06; beyond 3 points 2.20 → 1.38.
- **Moneylines from the spread: V2 stays.** L was chosen on selection, but on validation −0.084 (−0.234 to +0.026) does not clear 0.
- β ≈ 1 for spreads means the gain is mostly working on the logit scale instead of adding probability. Totals' ladders are slightly steeper than the historical distribution implies. The location shift was worst for spreads: moving the whole margin distribution misplaces the key-number masses.

**Decision.**

- `fair_value_params.json` gains `conversion`. `load_engine(history, v3=True)` uses it; the default stays v2, so every registered study reproduces exactly. Checked: the MS-054, MS-055b and MS-057 discovery reports regenerate with identical numbers.
- `Engine.spread_side`, `total_side` and `moneyline_home` replace direct calls to the additive functions in `cross_market` and `model_open`. Their v2 path _is_ the registered function.
- Confirmation reports for MS-054, MS-055b and MS-057 add a v3 secondary. The registered primaries stay on v2. Studies registered from MS-056 onward use v3.

**What v3 does to the discovery numbers** (post hoc, descriptive only):

- **MS-055b alternates:**
  - candidates fall from 6,257 to 3,049;
  - engine-scored +2.3%, direct-scored −1.1% (−2.7 to +0.6);
  - the gap between the engine and the sharp books' own prices narrows from 7.9 to 3.4 points, but does not close. Shin on a sharp alternate is itself approximate (alternates carry more margin), so direct scoring remains the stricter check.
- **MS-054 B:** essentially unchanged (+3.0% engine-scored), because main lines are converted only short distances.
- **MS-057 secondary:** −1.0% under both.

**Reproducibility fix.** `run_model_open` resampled rows in SQL order, so the seeded bootstrap's interval for the MS-057 slope varied slightly between runs (+0.048 to +0.189 committed; +0.051 to +0.187 on re-run). It now sorts by event first: +0.051 to +0.189, deterministic. The claim is unchanged.

## ADR-067 — Timestamps compared as instants; reconstruction order checked (2026-10-22)

**Context.** An external review found that the lake parser (`lake/parse.py`, `stream_entries`) compared `createdAt` with kickoff as text. For a 17:00Z kickoff, `16:30-01:00` (17:30Z) would be kept and `17:30+01:00` (16:30Z) dropped. A kickoff spelled `+00:00` could also let an entry exactly at kickoff through.

**Measured impact: none on existing data.**

- **Lake:** 0 of 37,298,339 entries (93 fixtures) are at or after kickoff, checked on parsed UTC.
- **Formats:** all 2,418,151 timestamps in the two raw responses still on disk use one format (`YYYY-MM-DDTHH:MM:SS.mmmZ`), the same as the manifest's kickoffs. Text comparison is therefore correct on every response seen.
- **Re-parse:** re-parsing both raw fixtures with the old and new parsers gives identical entries (193,432 and 67,998).
- **Ordering:** within each outcome, entries are in ascending time order, with 48 exact ties in 2.4M.
- **Lake against raw (same provider, earlier capture):**
  - Fixture `…892`: every lake row equals the raw capture for all 10 requested books. The only difference is 876 BetMGM entries, a book the lake does not request.
  - Fixture `…902`: the raw file was captured before kickoff. Every one of its pregame entries is in the lake unchanged, and the lake adds the later ones.
  - So between captures the provider's history behaved as append-only, with no revisions to earlier entries. This is internal consistency of one provider, not independent verification.
- **Limit:** the other 91 fixtures' raw responses were deleted after parsing. Entries wrongly _excluded_ by the old comparison cannot be ruled out for them directly. The TypeScript importer always compared instants (`Date.parse`), and its `line_moves` agree 100% with the lake's main lines, which is strong indirect evidence.

**Decision.**

- **Python (`parse.py`):** `parse_utc` turns every timestamp into an aware UTC datetime. A timestamp without a zone, or an unparseable one, raises `ValueError` and fails that fixture; it is never read in local time. Entries are kept only if strictly earlier than kickoff.
- **Ordering:** dropping repeated states while streaming is lossless only if each outcome arrives in time order. That is now an asserted invariant: an entry earlier than its predecessor fails the fixture. The alternative, buffering and re-sorting every raw entry before deduplication, would hold about three times the stored rows in memory to guard against something never observed.
- **Ties:** entries carry their position in the response (`seq`), and `write_fixture` sorts by (book, market, outcome, time, seq). Equal timestamps therefore keep the provider's order, and the last one is the price in effect.
- **TypeScript (`transform.ts`):** `instantMs` rejects timestamps without a zone. `bookCandidates` filters and sorts by instant instead of comparing text; JavaScript's sort is stable, so ties keep provider order.

**What a timestamp means.** `createdAt` is the provider's record of when a book's price changed, not when we or anyone else could have seen it. Every lake-based study reconstructs availability from it, retrospectively. The Odds API snapshots are the only prices with our own receipt time (`observed_at`). That is why Addendum S corroborates against them.

## ADR-068 — Weather-forecast revisions and totals: discovery (MS-056) (2026-10-22)

**Context.** Phase 13's information-timing milestone asked whether markets lag information that is already public. Addendum U (`c4e4ad2`) registered the weather half before any code. The code came before the first run. The injury half was not registered: no free source gives news with minute-level publication times. nflverse snapshots twice a day (already tested in MS-047), and ESPN's endpoints are undocumented, with unclear terms.

**Key enabler: forecasts reconstructed after the fact, for free.**

- Open-Meteo's Single Runs API serves archived ECMWF IFS, GFS and HRRR runs by their initialization time, back to April 2026.
- The archive keeps 00, 06, 12 and 18 UTC runs only, including for HRRR.
- This needs no polling cron and no database storage. Weeks 1–6 were testable immediately, and weeks 7–18 will be too.
- Point in time: a run counts as available 6 hours after it starts (Open-Meteo states 4–6 hours for global models).
- Runs are cached as Parquet in `fixtures/open-meteo/local/` (gitignored). Weather data by Open-Meteo.com (CC BY 4.0).

**Results** (`research/reports/weather-timing-discovery.md`; 77 outdoor and retractable-roof games):

- **Primary: inconclusive.** Only 2 games (3 runs) had a qualifying revision (at least 4 mph, with at least 12 mph wind, 72–1 h out), against the 6–14 guessed in the power statement. Early-season wind was calm. The registered rule prints "the opposite" (−5.45% over 15 positions), but a game bootstrap over 2 games cannot support any conclusion. The placebo, the same positions 3 hours before the run existed, is just as negative (−5.68%). So the line simply moved against the forecast side in those two games for other reasons. The report now says this, as a reporting addition after the first run.
- **Reaction (908 runs):** Pinnacle's total moved +0.004 points per mph of revision within 6 hours (−0.008 to +0.016) and −0.020 by the close (−0.063 to +0.021). There is no detectable reaction to ECMWF wind revisions. Either the market prices forecasts from faster or private sources, or 6-hourly revisions of this size are too small to matter.
- **Exploratory:** GFS, HRRR and precipitation revisions are all negative, from 2–15 games. The median time from availability to Pinnacle's next total change is about 17 hours for ordinary runs.

**Engineering.** The first run took 22 minutes, because each game's lake candidates were rebuilt eight times. Building them once per game cut it to 4.3 minutes, with peak memory of 2.0 GB, and the numbers are identical (checked by regenerating the report).

**Next.** Confirmation runs on weeks 7–18 with the same code (`run_weather_timing --phase confirmation`), after week 18, with Addendum V's frozen-first and week-block sensitivities. More wind events are expected late in the season.

## ADR-069 — Evaluation boundaries and the MS-057 shared-line check (Addenda V and W) (2026-10-22)

**Context.** An external review asked whether confirmation samples respect decision times, and whether MS-057's "the market moves toward the model" could be an artifact. Addendum V (`1f07746`) registered sensitivities before any confirmation run. A planted-data test then showed that V's joint regression still credits a useless model when the baseline is noisy, so Addendum W (`8c66dfa`) added a permutation null before any real-data run. Code: `e1eec7f` on `main` (first pushed as `f9598a7` in PR #86).

**What was found.**

- **Decisions before the rule.** Confirmation samples are selected by kickoff, but MS-057 decides 6 days out, MS-054 and MS-055b 48 hours out, and MS-056 72 hours out. A few week-7 decisions, and part of their labels, came before their addendum was committed. Each confirmation report now adds a "frozen-first" subset. The registered sample still decides. Every one of these analyses is a retrospective reconstruction. "Frozen first" means only that the rule existed before the decision.
- **MS-057's shared early line.** y = close − L and x = model − L share Pinnacle's early line L. Discovery numbers, descriptive only:
  - **Permutation:** model lines shuffled within weeks give +0.020 (−0.006 to +0.046), against the observed +0.116. The shared line explains only a small part.
  - **Joint regression on the 50 games that have a market baseline** (team ratings fitted to Pinnacle's earlier 2026 closes; none in week 1): model coefficient +0.100 (−0.008 to +0.238); baseline −0.006. The model coefficient beats the Addendum W null (97.5th percentile +0.053), but its interval includes 0, so it is not established at discovery.
  - **Week-block bootstrap of the primary:** +0.040 to +0.189 (6 weeks).
- **Wording.** Addendum V suggested "the market moves toward the model, but no more than toward its own earlier lines" whenever the joint claim fails. That overstates when the baseline coefficient is itself near 0 and the model's interval is merely wide, as here. The report uses neutral wording instead ("not established beyond the market's own earlier closes"). This is a language change, not a decision rule.
- **Confirmation family** (Addendum V §4): 13 rows. Holm adjustment is reported as a sensitivity. `evaluation.py` provides `frozen_first`, `mean_bootstrap` (game or week clusters, with bootstrap p-values), `ols_ci` and `holm`. Each confirmation runner adds these when it runs after 2026-12-16.

**Why it matters.** Predicting where a line moves is not the same as earning at an available price. MS-057's price-aware secondary is −1.0% (−2.8 to +0.8). The slope survives the shared-line check better than expected, and confirmation on weeks 7–14 decides.

## ADR-070 — Lake dataset identity, atomic builds, snapshots and run records (2026-10-22)

**Context.** An external review noted that reports identify only a git commit and a build time. A commit says which code ran, not which data it read. The lake is local and rebuildable from OddsPapi, but re-downloading is not a reproducibility guarantee: providers revise, drop or stop serving history. The review also asked whether the "streaming" build really has bounded memory.

**Decision.**

- **Manifest v2** (`lake/store.py`). Per fixture, it records:
  - schema version and transform version (1 = before ADR-067, 2 = after);
  - request groups, and books requested but absent;
  - first and last entry;
  - the file's SHA-256 and the market catalog's SHA-256.

  Every catalog used is kept under `catalogs/<sha>.parquet`, so files are always interpreted with the catalog they were built with. `lake manifest-upgrade` filled these fields for the 93 existing fixtures from their files, marking them transform 1. ADR-067 showed that transforms 1 and 2 give identical output on every response seen.

- **Dataset ID:** a hash of the sorted (fixture, file hash, schema, transform, catalog) tuples. It does not depend on build time or manifest order. Parquet output is canonical (sorted, and the same writer settings give byte-identical files across independent builds), so the same content gets the same ID. The current lake is `lake-2d40bfbafd04b8f2`.
- **Atomic, resumable builds:**
  - fixture files, catalogs and the manifest are written to a temporary name and renamed;
  - a crash while writing the manifest leaves the previous manifest intact (tested);
  - a fixture written but not yet recorded shows up in `lake verify` as an unrecorded file. Rebuilding it gives the same hash and ID (tested).
- **Verify, snapshot and restore:**
  - `lake verify` re-hashes every file against the manifest;
  - `lake snapshot --to DIR` writes `<dataset id>.tar` with `SNAPSHOT.json` (every file's hash), and refuses a lake that does not verify;
  - `lake restore` re-checks every hash and the dataset ID, and refuses a tampered archive (tested).
- **Run records** (`provenance.py`). The lake and MS-057 runners write `<report>.run.json` beside the report, containing:
  - the lake dataset ID and coverage of the selected fixtures, or content hashes of the database tables read;
  - parameter-file hashes;
  - the git commit and whether the tree was dirty;
  - Python and package versions;
  - the corrections applied.
- **Bounded memory.** The parser streams, but the writer used to collect every kept entry as a Python object first. It now buffers Arrow column batches of 50k rows. Peak memory for 1.8M entries fell from 1.09 GB to 401 MB, with identical bytes (`docs/PERFORMANCE.md`).

**Durable copy: proposed, needs approval.** A private Supabase Storage bucket in the existing project would hold `lake snapshot` archives. That means 161 MB now, of the free tier's 1 GB, which is separate from the 500 MB database. The alternatives:

- Cloudflare R2 (10 GB free) needs a new account.
- Backblaze B2 (10 GB free) needs a new account.
- A GitHub release asset is rejected: the repository is public, and provider data must not be public.

OddsPapi's terms need checking for private storage of history before any upload. Until then, snapshots go to a local directory.

**Merging.** PRs that commit run records are merged with a merge commit, not squashed or rebased. Both of those rewrite commit hashes, which would leave each record's `git_commit` pointing at a commit that is not on `main`. A merge commit keeps the recorded commit in `main`'s history unchanged.

**What this does not do.** It does not verify the provider. Agreement between the lake and `line_moves` is two transformations of one feed. Independent verification means a price our own collector observed (Addendum S).

## ADR-071 — Partial imports and gap-based freshness (2026-10-22)

**Context.** An external review asked whether a job that finished can hide data that never arrived. It can.

- When a book's OddsPapi history is too large for the TypeScript importer, the importer skips that book. The response is parsed whole, and V8 strings stop at about 512 MB.
- It records `too_large_<book>` in `issue_counts`, then marks the run `completed`. A completed job key is never retried.
- In production, 5 exchange imports are in this state: Kalshi, plus Novig for one game.
- The data health endpoint looked only at live Odds API collection, so nothing showed the gap.

**Decision.**

- **`partial` status** (`ingestion_status`, migration 0020). An import that skipped a book records `partial`, never `completed`, and returns `missingBooks`.
- **Retries.** Partial games are kept by default, like completed ones, so the nightly job doesn't re-request a response it cannot parse. `import:line-moves --retry-partial` re-attempts them.
- **Legacy rows.** Runs from before this change, `completed` with a `too_large_*` issue, are treated as partial in code, both for retries and in the health check. A data migration was rejected: drizzle applies all pending migrations in one transaction, and Postgres cannot use a newly added enum value inside the transaction that adds it.
- **Gap-based freshness.** `/api/health/data` gains `datasets` (the `datasetFreshness` query):
  - line moves: partial imports, and final games of the current season more than 36 hours old with no line moves at all;
  - results: games more than 36 hours past kickoff with no score.

  These compare what should exist with what does, so a long outage that outran a fixed lookback window, or a job that succeeded but stored nothing, still shows up. Production today: 0 finals without moves, 5 partial imports, 0 unscored games.

**Not done yet.** A retry will fail the same way until the TypeScript importer streams its JSON. The Python lake already does (`ijson`), so research has these books, but the replay page does not. That is the backlog item that makes `--retry-partial` useful. Backup and restore of the serving database is a separate increment.

## ADR-072 — `/research` numbers generated by the runners (2026-10-22)

**Context.** `/research` cards carried numbers copied by hand from the reports, and they drifted. The MS-057 card still showed the slope interval +0.048 to +0.189 after ADR-066 fixed the bootstrap's row-order dependence (+0.051 to +0.189). The systems pages already read JSON written by their runners. The study cards did not.

**Decision.**

- **Writing.** `results.record_result` writes `apps/web/lib/generated/study-results.json`, keyed by card ID. Each entry holds:
  - the estimate and interval, unrounded, with the number of digits to display;
  - positions, unique games and unique weeks;
  - the git commit, and whether the code was dirty;
  - the lake dataset ID;
  - the report path.

  The MS-054 (C1, C2), MS-055b (A1), MS-057 (M3) and MS-056 (F1) runners call it.

- **Reading.** Those five cards build their `primary` with `generatedPrimary(id, label)`. The prose (question, finding, exploratory notes) stays hand-written, because it is interpretation, not output.
- **Tests.** A unit test fails if a generated result has no card, if a card's report link differs from the runner's report, or if a result came from a dirty tree.

**Not yet generated:** the Phase 10–12 cards (R1–R7, S1–S3, M1–M2, I1–I2, O1, T1, X1, W2). Their runners predate this. Each moves to generated results the next time it runs, at the latest in the confirmation runbook.

## ADR-073 — Private Supabase Storage bucket for lake snapshots (2026-10-22)

**Context.** ADR-070 made the lake verifiable, but its only copy was on one laptop. Re-downloading is not a guarantee: OddsPapi can revise, drop or stop serving history, and its terms allow access to be revoked (section 6). Jack approved a private Supabase Storage bucket in the existing project on 2026-10-22.

**Terms checked first.** OddsPapi's terms (section 3) prohibit reselling, repackaging or redistributing the data as a standalone product. They say nothing about private storage or caching. A bucket that nobody else can read is consistent with that. The data never goes into the public repository or onto the site.

**Decision.**

- **Bucket `lake-snapshots`:** created with SQL on the existing connection, private, 50 MB per file (the free-tier limit), with no `storage.objects` policies. The anon and authenticated roles cannot read or write it; only a secret key can.
- **Content-addressed layout.** Free-tier objects are limited to 50 MB and the snapshot archive is 161 MB, so the archive is not uploaded whole. Each file goes to `objects/<sha256>` (fixture files are a few MB), and `snapshots/<dataset id>.json` lists a dataset's files. A later snapshot uploads only new or changed files. Pulling checks every hash, then the dataset ID and `store.verify`.
- **Client.** `lake/remote.py` makes three Storage REST calls over the standard library. There is no `supabase-js` and no SDK, so ADR-018 (Supabase as managed Postgres plus nothing else unless a feature needs it) holds; this is that feature. The key travels only in headers, never in a URL or a log (tested).
- **Commands:** `lake push`, `lake snapshots`, `lake pull --dataset ID --to DIR`. They need `SUPABASE_URL` (in `research/.env.local`; not secret) and `SUPABASE_STORAGE_KEY`, the project's secret key, which Jack adds to the same gitignored file.

**Cost.** 161 MB of the free tier's 1 GB. That is separate from the 500 MB database.

## ADR-074 — ratings-v1 as a complete, reproducible ML workflow (2026-10-22)

**Context.** The external review asked for one ML model taken end to end: a versioned dataset, features, baseline and model, chronological evaluation and calibration, a reloadable artifact with its feature schema, predictions carrying provenance, and a model card and report generated from the same result. ratings-v1 already had most of the substance: frozen parameters (ADR-039), a one-time 2025 test, benchmarks, and an append-only live forward test. It lacked the connective tissue, and `MODEL_CARD.md` §2 still said the model was "not built yet". No new model was added.

**Decision.**

- **Feature schema** (`ratings/feature_schema.py`, `feature_schema.json`). Every feature of the linear game layer, with its frozen weight, unit and when it becomes available, generated from `params.json`. Tests check that:
  - the committed JSON matches the generated one;
  - every weighted feature is described;
  - the reloaded model computes exactly Σ weight × feature + home field. The saved artifact and its description cannot diverge.
- **Prediction provenance** (migration 0021). `model_predictions` gains `params_sha256`, `feature_schema_sha256`, `code_sha` (the Actions commit or local HEAD) and `input_sha256`, a content hash of the results, play-by-play channels and expected starters the estimate was built from. Rows written before this keep nulls; their provenance was not recorded.
- **Generated model card** (`ratings/model_card.py`). It writes one structured result, `apps/football/reports/model-card-ratings-v1.json`, and rewrites `MODEL_CARD.md` §2 between markers from it:
  - the schema and the fit summary;
  - the 2025 test record with every benchmark;
  - the 2026 forward test, using the same definitions as the site's `/model` scorecard (margin MAE and Brier against the nflverse close, total MAE, how often the favorite won, calibration bins after 50 games, intervals after 30).

  The production forward test is read with a read-only connection.

- **Honest evaluation history, stated on the card.** 2023–24 shaped the model, so it is not a test. 2025 was evaluated once and cannot be reused for a later model. The 2026 forward test is the only prospective evidence: today 5 final games, the model's margin MAE 7.84 against the close's 7.70.
- **Credential-free demo.** `tests/fixtures/synthetic_forward_test.csv` (synthetic, labeled in its name and README) produces a full card, including intervals and calibration, with no database.

**Alternatives rejected.** An experiment tracker such as MLflow: one frozen model, with run records and hashes in git and the database, does not need one. A new, simpler model to demonstrate the workflow: it would add a model count without adding evidence.

## ADR-075 — Backups of the serving database, proven by a restore check (2026-10-22)

**Context.** An external review asked for backup and restore of the state needed for the product and published results. The research lake has snapshots (ADR-070, ADR-073). The serving database had no backup we controlled, and no restore had ever been tried.

**Decision.**

- **`scripts/db-backup.sh`.** `pg_dump` (custom format, compressed) of the `public` schema plus the `drizzle` migration journal, with a manifest holding the dump's SHA-256 and per-table row counts just before and just after. Writes are rare (a few times a day), so the two usually agree and the check is exact.
- **`scripts/db-restore-check.sh`** restores into a scratch local database and fails unless every table's count matches. A backup that has never been restored is a hope, not a backup.
- **Plain shell around `pg_dump`/`pg_restore`.** No backup service: the database is small, and the standard tools are what a reader would expect.

**Measured.** 186 MB → 11.2 MB dump in 22 s (indexes are rebuilt, not dumped). Restore and check of 27 tables and 626,813 rows in 3–5 s, every count matching.

**Open.** Backups stay on the laptop in `backups/` (gitignored; they contain password hashes and session tokens). A durable off-machine copy needs separate approval. The `lake-snapshots` bucket was approved for lake snapshots, not for credentials data.

## ADR-076 — Streaming parse of OddsPapi history in the collector (2026-10-22)

**Context.** ADR-071 made skipped books visible (`partial`) and retryable, but a retry failed the same way. The client called `res.json()`, which materializes the whole body as one string, and V8 strings stop at about 537 million characters. A busy exchange's full history for one game exceeds that: 5 production imports are partial because of it. The Python lake never had this problem, because it streams with `ijson`.

**Decision.**

- **`parseHistoryStream`** (`providers/oddspapi/stream.ts`) parses the response byte stream incrementally with `@streamparser/json` (0.0.26, MIT, no dependencies). It emits each entry at `bookmakers.*.markets.*.outcomes.*.players.0.*` and keeps only the requested markets. Memory therefore grows with full-game spread, total and moneyline entries, not with the response.
- **`historicalOdds(..., { markets })`** streams. The line-move import always passes its main markets (`mainMarkets`). Without a filter the client behaves exactly as before.
- **A truncated body throws** (tested). It never returns partial data as if complete.

**Measured.** A synthetic 598 MB body, larger than V8's maximum string, streamed in 14 s with a 14 MB heap and 182 MB peak RSS, keeping one market of 200. The old path cannot parse it at all.

**Alternative rejected.** Asking OddsPapi for narrower time windows: the history endpoint has no time filter. A larger `--max-old-space-size` would not help, because the limit is the string, not the heap.

**Follow-up (done 2026-10-22).** `import:line-moves --profile exchanges --retry-partial` re-imported all 5 partial games: 14,940 exchange moves, 1 billable request, and 0 partial imports left. Peak memory was 2.7 GB. The busiest exchange games' main-market entries (millions) are held in memory to derive the lines, so reducing state per entry is the next step if more books are added.

## ADR-077 — ratings-v1.1: correct who plays (starters, reserve lists, departures) (2026-12-18)

**Context.** The Matchups page named the wrong starting QB in several 2026 games: Penix in week 14 while he was on injured reserve, Winston in week 7 after McCarthy had taken over, and Lawrence in week 15 after he was ruled out. The audit (`apps/football/reports/starter-audit.md`, `ratings/starter_audit.py`) found three defects in ratings-v1's inputs:

- **The expected-starter rule R5 (ADR-036) reads only the injury report.** Players on a reserve list (IR, PUP, suspended) and players released or traded aren't on it, so R5 kept naming them: 62 of its misses (2016–26) were starters already on a reserve list, and 11 had left the team.
- **R5's "previous starter" comes from nflverse's schedule QB field.** That field holds a projected starter before the game and isn't always corrected afterward. It names a QB who didn't take his team's first dropback in 0.2–0.6% of team-games in 2016–21, 6.5% in 2024 and 2.9% in 2026, and ratings-v1 treats the projection for an upcoming game as a game already played.
- **Non-QB availability (ADR-037) has the same blind spot:** a recent starter who was released or traded counted as playing. That is about 6% of absence weight.

A fourth problem is timing, not the model. nflverse refreshes its files at about 07:00 and 17:00 UTC; the official Friday report reaches them overnight. Our one daily estimate came from a cron that GitHub delayed by 3–11 hours, so a late ruling such as Lawrence's reached the page a day late.

**Decision.**

- **A new version, ratings-v1.1, pre-registered** in `ratings/design_v1_1.py` before any fit. ratings-v1 is frozen (ADR-039): its parameters, code path and forward-test rows don't change, and a byte-for-byte comparison of its estimates confirmed that this change leaves it untouched. v1.1 differs only in its inputs:
  - **actual starters from play-by-play** (the QB who took his team's first dropback);
  - **starter rule R6:** R5 plus reserve lists and departures from the weekly roster. From 2025 it also follows the timestamped depth chart's QB1, if he practiced when no game status is out yet. The game-day inactive list is never read: it would leak the answer.
  - **departed players counted as absent.**
- **Refit with ratings-v1's procedure on 2016–22:** the QB settings and game layers, and the margin scale with v1's key-number shape kept.
- **Adoption is non-inferiority:** on 2023–24, Δ margin MAE ≤ +0.02 and Δ log loss ≤ +0.001 against frozen v1, with R6 at least as accurate on starters in 2016–22. The ≤ 0 rule for new factors doesn't apply: this corrects an input that is visibly wrong, so it only has to do no harm.
- **Starter accuracy** (play-by-play truth; later seasons were seen while choosing R6):

  | Rule      | 2016–22 | 2023–24 | 2025  | 2026  |
  | --------- | ------- | ------- | ----- | ----- |
  | R5 (v1)   | 92.5%   | 89.6%   | 92.6% | 91.4% |
  | R6 (v1.1) | 93.5%   | 92.5%   | 97.0% | 98.3% |

- **Validation of the roster signals:** of 4,011 player-games flagged as departed, 9 players played for the team anyway; of 188 QBs flagged unavailable, 4 started.

**Consequences** (fit and reruns, 2026-12-18; `apps/football/reports/ratings-v1.1.md`):

- **Adopted.** 2023–24 against frozen v1: Δ margin MAE −0.031 (−0.081 to +0.017), Δ log loss −0.0013 (−0.0038 to +0.0012). In the 44 games where the two expect a different QB: −0.50 (−1.05 to +0.03).
- **Attribution.** Against ratings-v1's own inputs refitted on today's data, the corrected inputs alone are worth −0.035 (−0.083 to +0.008). The pass and rush weights halve in both refits: frozen v1 predates the ADR-045 coaching corrections, which change the filters' continuity flags. The QB weight rises from 0.48 to 0.54.
- **Every affected evaluation rerun, originals kept:**
  - 2025 (seen; Δ −0.010) and 2026 to date (retrospective; Δ −0.016);
  - season simulation 2016–24: playoff Brier −0.0006 (−0.0011 to −0.0001);
  - R2h (`research/reports/r2h-injuries-priced-v1.1.md`): slope +0.17 (−0.18 to +0.52), still no claim;
  - R6 (`r6-model-market-blend-v1.1.md`): the blend is still worse than the close;
  - R7 reads the schedule QB field: rerun with play-by-play starters once `nfl_games.*_starter_qb_id` is filled (`--starters play-by-play`).
- **Not affected:**
  - ratings-v2 (MS-039): no team-season's main QB differs before 2024, and its verdict rests on 2016–22;
  - MS-057 (ratings-only line);
  - R2w, MS-047 and the market ML (events and features from snap counts and Out designations).
- **Live and site:**
  - both versions write estimates, and ratings snapshots are written per version;
  - season projections follow the shown version;
  - `/matchups` shows v1.1, and a game v1.1 never estimated shows v1's estimate, labeled;
  - `/model` switches between the two forward tests.
- **Timing:** full runs at 07:37, 12:37 and 17:37 UTC (after nflverse's refreshes, off the busy top of the hour), and injury reports again at 23:17.
- **Data:** migration 0022 adds `nfl_games.home_starter_qb_id`/`away_starter_qb_id`, written by the team-stats job.

**Alternatives rejected.**

- **Editing ratings-v1 in place:** it would silently change a pre-registered forward test.
- **Following the weekly depth charts before 2025:** they make the rule worse (93.5% → 92.9% on 2016–22, 92.5% → 91.0% on 2023–24).
- **News sources for rulings between reports** (paid APIs; ESPN's undocumented endpoints, rejected in DATA_SOURCES.md): the official report, picked up promptly, is the free signal.

## ADR-078 — Confirmation on the held-out weeks 7–14: what held (2026-12-18)

**Context.** Phases 12 and 13 registered 17 confirmation primaries on weeks 7–14 (kickoffs 2026-10-22 to 2026-12-15, 115 games), each with its own claim rule, plus MS-056 on weeks 7–18. Addendum V (ADR-069) added three things every confirmation report shows beside the registered game-bootstrap interval, which decides:

- an interval that resamples weeks;
- the frozen-first subset;
- a Holm sensitivity across the 18 primaries, counting any not yet run at p = 1.

The runs used the research lake rebuilt through week 15 (dataset `lake-587e825f59f93bd9`, 209 fixtures, `lake verify` passed) and `line_moves` as it stands. Run records sit beside each report.

**Decision.** Each primary's registered rule decides; Holm is reported, not used to overturn. Results (`research/reports/confirmation-summary.md`):

| Primary                             | Weeks 7–14 (95% CI)                                      | Registered rule        | Holm     |
| ----------------------------------- | -------------------------------------------------------- | ---------------------- | -------- |
| MS-043 S1 Pinnacle lead share       | 0.741 (0.691 to 0.788)                                   | claim                  | survives |
| MS-043 S2 stale-retail CLV (points) | +0.47 (+0.38 to +0.57)                                   | claim                  | survives |
| MS-043 S2b CLV at −110 or better    | +0.51 (+0.38 to +0.65)                                   | claim                  | survives |
| MS-043 S3 steam continuation        | +0.17 (+0.08 to +0.27)                                   | claim                  | survives |
| MS-043 S2c price-aware value        | −0.8% (−1.7 to +0.2)                                     | no claim               | –        |
| MS-046 G1 log loss vs baseline      | +0.407 (+0.239 to +0.576)                                | the opposite           | –        |
| MS-046 G2 predicted-positive value  | +1.7% (−1.7 to +5.7)                                     | no claim               | –        |
| MS-047 I1 news priced in the window | +0.06 (−0.03 to +0.16)                                   | no claim               | –        |
| MS-047 I2 retail lag value          | +5.1% (−0.1 to +9.8), 33 cases                           | inconclusive (gate 50) | –        |
| MS-050 J1 openers                   | −1.8% (−4.5 to +1.2)                                     | no claim               | –        |
| MS-050 J2 stale totals              | −1.2% (−2.0 to −0.3)                                     | the opposite           | –        |
| MS-051 K1 stale exchange prices     | −1.4% (−1.9 to −0.9)                                     | the opposite           | –        |
| MS-051 K1n Novig                    | +0.1% (−0.5 to +0.6)                                     | no claim               | –        |
| MS-057 slope toward the ratings     | +0.122 (−0.003 to +0.229)                                | no claim               | –        |
| MS-054 A moneyline vs own spread    | −3.2% (−5.4 to −1.1)                                     | the opposite           | –        |
| MS-054 B corroborated (Addendum S)  | engine +0.3% (−1.0 to +3.2); direct −5.4% (−8.3 to +3.7) | no claim               | –        |
| MS-055b alternates (Addendum R)     | engine +3.6% (+2.6 to +4.6); direct −6.2% (−7.5 to −4.8) | no claim               | –        |
| MS-056 wind revisions               | after week 18                                            | not run (p = 1)        | –        |

- **What held is informational, not value.**
  - Pinnacle changes its number before the retail books (S1).
  - A retail number left behind beats the close in points (S2, S2b).
  - Steam keeps going (S3).
  - Counted at the price, the stale retail number is worth −0.8% (S2c). The books charge for the lag, as discovery found. No versioned signal is built from S1–S3 (MS-043's "signals only for what holds" needs value, which S2c denies).
- **Sensitivities agree.** For all four claims, the week-block interval and the frozen-first subset exclude zero. No primary's verdict changes under either.
- **MS-057 is not confirmed.** The slope repeated its discovery size (+0.116 → +0.122), but the registered interval reaches zero. Sensitivities:
  - frozen-first: +0.146 (+0.012 to +0.260);
  - against the market's own earlier closes: +0.107 (−0.067 to +0.268).
    Taking the model's side early was worth −0.1% again.
- **MS-054 B and MS-055b repeat their discovery artifacts.** The engine-scored means are positive. Against the sharp books' own prices at the same line, they are negative:
  - B's corroborated positions (30, 16 with a direct price): −5.4%;
  - alternates (1,786 with a direct price): −6.2%.
    The registered within-1-point alternates secondary is −2.7% (−5.2 to +0.5). Addendum S's corroboration share was lower than the power statement assumed: 30 of 61 checkable positions (49%, against 70%).
- **Ghost markets (Addendum R).** `line_moves` was not re-derived with the coherence rule: MS-058 put its corrections in `line_move_fixes` and left the registered input unchanged. So the Phase 12 confirmations ran on `line_moves` as it stands, as Addendum R specified. The lake studies applied the coherence rule themselves.
- **Engine v3 stability** (`fair-value-v3-stability.md`, informational). On weeks 7–14, re-scored with the frozen choice, v3 beat v2 for spreads (KL −0.08 ×10⁻³, −0.12 to −0.04) and totals (−0.37, −0.47 to −0.28). No flag.

**Consequences.**

- `/research` shows each confirmation under its discovery result, generated from the runners (ADR-072), with its Holm verdict. Only the S1, S2 and S3 cards carry a claim.
- **Paid-data gate (ADR-063, ADR-064): not triggered.** ADR-063 made buying The Odds API history conditional on the MS-057 slope confirming, and it did not. MS-054 B has no positive estimate to test: its direct-scored mean is negative. The MS-057 slope is positive but unsettled on one season. Buying the history to test it remains Jack's call ($119); the case is weaker than ADR-063 anticipated, because the early-line value was null twice.
- **Phase 12 and 13 close** except MS-056 (weeks 7–18, after week 18, about 2027-01-12).
- **Two-interval primaries** (MS-054 B, MS-055b) now record their direct-scored interval as well: in the family file, the Holm summary and the cards. One number no longer hides why there is no claim.

**Alternatives rejected.**

- **Holm as the decision rule:** Addendum V registered it as a sensitivity. Here it changes nothing anyway.
- **Pooling discovery and confirmation for MS-057:** discovery chose the design, so pooling would count the same evidence twice.

## ADR-079 — Injuries on the matchups, and why Miami's QB was wrong (2026-12-20)

**Context.** Jack asked for an injuries section per matchup: every player's designation, return status and whether he's out for the season, with a "significant injuries" part for the key players missing and how each changes the model's projection. He also reported a new wrong QB. Malik Willis was reported, at least two days before the game, to be returning from injured reserve to start for Miami (2026 week 15, at Green Bay). The page kept naming Kyle McCord.

**Why Miami was wrong** (diagnosed from the stored estimates and the nflverse files):

- **The rule followed its inputs.** McCord started every game while Willis was on injured reserve (roster code R01, weeks 11–13; R48, "designated to return", week 14). In week 15 the roster showed Willis active and the Friday report listed him Questionable. With McCord as the previous starter and healthy, rule R6 keeps him.
- **The depth chart lagged the news by about two days.** nflverse's timestamped chart had McCord at QB1 until 2026-12-19 17:01 UTC and switched to Willis at 2026-12-20 07:01 UTC, 11 hours before kickoff. ratings-v1.1 reads only charts published at least 24 hours before kickoff, so even the game-day runs (13:42 and 17:30 UTC) kept McCord.
- **Two free fixes were measured on starter accuracy only** (no margins or outcomes):
  - A "returning starter" rule (a starter back from a reserve list starts again) does not help. On 2016–22 it fixes 17 starters and breaks 13, and it is net −3 on 2023–24, because returning starters often don't start right away.
  - A shorter chart lead time helps a little. At 12, 6, 3 or 1 hour it has 2 fewer misses in 2025 (15 against 17 of 570) and no change in 2026. At 6 hours it would have caught Willis on game day.
- **What is left is news.** The seven 2026 misses that remain are late decisions that the official sources published late or not at all.

**Decision (MS-061): the injuries view.**

- **One row per listed player,** written beside each estimate (`nfl_game_availability`, migration 0023, RLS on). A player is listed if he is:
  - on the week's injury report;
  - on a reserve list;
  - gone from a roster he started for;
  - counted by the availability layer;
  - or the expected, previous or alternate QB.
    Each row carries the inputs the estimate used and the player's term in it, in points of his own team's margin. The non-QB terms add up to the estimate's `absences` contribution and the expected QBs' to its `qb` contribution. A test checks this on synthetic data, and on 20 live games all match to within rounding. The estimate itself is unchanged and stays append-only.
- **Significant** means:
  - the QB changed or might not start; or
  - a regular starter (at least half the snaps in his last three games played) is Out, Doubtful, on a reserve list or gone.
    A long absence is listed as "in the team ratings": the availability layer looks back three games, after which the filter's ratings already reflect the team without him.
- **Return status is what the rules allow, not a forecast.**
  - Injured reserve: games missed, and games still to miss under the four-game minimum. When that covers the rest of the regular season, the page says "not before the playoffs".
  - Free data has no season-ending flag, so the page says so instead of guessing.
  - Reserve-list labels are the NFL roster codes as nflverse publishes them ([nflreadr#232](https://github.com/nflverse/nflreadr/issues/232)). An undocumented code (R59) is shown as the code.
- **Site:**
  - each matchup card gets a "Significant absences" line and an **Injuries →** link to `/matchups/[game]/injuries`;
  - that page has the significant absences per team, each team's QB and absence terms, the net effect on the estimate, and everyone listed (status, injury, practice, return, snaps, term);
  - the injury body part comes from the latest `nfl_injury_reports` row;
  - the breakdown follows the version of the estimate shown (a stand-in v1 estimate gets v1's breakdown);
  - games before this change say none is stored.

**Consequences.**

- About 100 significant absences over 20 upcoming games (about 2.5 per team), most of them long injured-reserve stints already in the ratings.
- The breakdown is only as fresh as the official sources. The page says that statuses update about twice a day, and that a ruling reported between reports isn't there yet.
- The news-speed problem (Miami, and Lawrence before it) is not solved by this view. It is the next milestone (MS-062): a shorter chart lead, sourced news overrides, and the paid-source decision.

**Alternatives rejected.**

- **Showing every IR player's absence as an effect on the estimate:** the model doesn't use it after three games, so the page would claim something the estimate doesn't do.
- **Estimating return dates or season-ending status from injury type:** no free data supports it, and a guess on the page would read as fact.

## ADR-080 — QBs, missing starters and long absences: what the data says (MS-063, MS-064) (2026-12-20)

**Context.** Jack asked three things after the injuries view (ADR-079):

- whether QBs and missing starters deserve more weight (a college statistic: teams missing their starting QB were 5-23 outright, teams missing 6+ starters 4-18);
- whether QB–head coach and QB–play-caller continuity matter;
- why long-term IR starters such as Puka Nacua and Penei Sewell showed no effect on the estimate.

Both studies were pre-registered before any feature was computed: MS-063 in `ratings/design_ms063.py` (d1bfbde) and MS-064 in `ratings/design_ms064.py` (5dadd88). Both test candidates by refitting only v1.1's linear game layer on its recorded walk-forward feature matrix (`ratings/study_matrix.py`). The matrix reproduces v1.1's frozen weights, and a test asserts it. Reports: `apps/football/reports/ms063-qbs-and-starters.md` and `ms064-long-absences.md`.

**Results, MS-063** (fit 2016–22, rule on 2023–24, MS-032's rule for new factors):

| Candidate                  | Coef (pts), t | Holm p | Δ margin MAE 2023–24          | Kept   |
| -------------------------- | ------------- | ------ | ----------------------------- | ------ |
| Starting QB missing        | −0.18, −0.2   | 1.00   | −0.004 (−0.011 to +0.002)     | no     |
| Inexperienced starter      | −0.25, −0.3   | 1.00   | +0.000                        | no     |
| Starters out (count)       | −0.20, −1.4   | 0.61   | **−0.040 (−0.072 to −0.008)** | no (t) |
| 6+ starters out            | −0.40, −0.6   | 1.00   | −0.003                        | no     |
| New QB–head coach pairing  | −1.44, −2.7   | 0.043  | −0.021 (−0.087 to +0.046)     | yes    |
| New QB–play-caller pairing | −1.46, −2.7   | 0.043  | −0.028 (−0.099 to +0.042)     | yes    |

- **The college statistic holds straight up, and the line prices it.** NFL teams missing their starting QB (2016–24, opponent's not missing) went 224-334-1 (40%) straight up but 285-263-11 (52%) against the close, as underdogs 70% of the time. Teams with 6+ starters out, more than their opponent, went 252-440-1 (36%) and 336-341-16 (50%). B1 (the close in missing-QB games): **no claim**, −0.27 points (−1.31 to +0.73), 559 games. v1.1 in the same games: −0.64 (−1.72 to +0.39), also not distinguishable from zero.
- **QBs don't need an extra penalty.** v1.1's QB term already prices the drop: the extra "missing" indicator is −0.18 (t −0.2). Exploratory: the QB term × missing interaction is −0.36 (t −1.1), the wrong direction for "more weight".
- **The pairings pass the rule but are weaker than they look.** The two features are 0.74 correlated, and new pairings coincide with new head coaches (MS-032: −1.4, t −2.2, no validation gain). The play-caller pairing fails its pre-registered sensitivity (Part C): on team-weeks with sourced play-callers it is +0.51 (t +0.5). The 2025 (seen) and 2026 (retrospective) seasons don't confirm either pairing.
- **The count of starters out fails the in-sample test but has the only interval that excludes zero out of sample.** That points to long absences, which MS-064 tests directly.

**Results, MS-064** (one candidate, half-life chosen in-sample from a fixed grid):

- **Passes the rule:** memory-matched availability (each absence counted against the share of the rating already learned from games without the player, with a return credit; half-life 2 games). 2023–24 Δ margin MAE −0.056 (−0.114 to +0.001), Δ log loss −0.0021 (−0.0054 to +0.0010).
- **Without the return credit,** both intervals exclude zero: −0.032 (−0.057 to −0.005) and −0.0017 (−0.0031 to −0.0002).
- **Exploratory:** half-lives of 4–12 games score better on 2023–24 (about −0.075, intervals excluding zero) but were not chosen in-sample, so they can't be adopted after the fact. Neither variant improves 2025 (seen) or 2026 (retrospective). The 2026 version with credit is +0.050 (−0.021 to +0.124).
- **v1.1's residuals by absence length** (descriptive) lean the predicted way: −0.37 points with a starter 3–5 games into an absence, +0.54 in his first game back. None of these is distinguishable from zero.
- **Returns from injured reserve** (Part C, 2022 on, regular starters):
  - Not designated to return: 13.7% played their first eligible game, and 1.1% once three or more games past it.
  - Designated (R48): 30–40% played the next game.
  - Eligible doesn't mean back. A player must be designated first, and nflverse's weekly files sometimes skip the designation.

**What it means for Nacua and Sewell.** The view showed 0.0 because v1.1 stops counting an absence after three games. That is too abrupt: counting long absences helps a little out of sample. But the data's answer to "how much is a star worth once the team has played without him" is small. Two reasons:

- the team ratings absorb most of an absence within a few games;
- the availability layer values a player by snap share and position group only. A 91%-snap WR is any 91%-snap WR: about 0.5 points when fully absent, 0.8 at the WR/TE weight before the refit.

Player quality is the bigger gap. Free data can rank skill players (target share, receiving and rushing EPA) but not linemen. That would be a new pre-registered candidate, not a change made after looking.

**Decision.**

- ratings-v1.1 is unchanged and stays the shown version.
- The next version, **ratings-v1.2**, will be pre-registered before it is fitted, from the candidates that passed:
  - MS-064's memory-matched availability as registered (half-life 2, with the return credit);
  - the QB–head coach pairing;
  - MS-062's input fixes (6-hour chart lead; free news status, ADR-081).

  The play-caller pairing is left out because of Part C and its 0.74 correlation with the head-coach pairing. Its honest test is the live forward test, since 2023–24 has now been used to choose it.

- The injuries view:
  - sorts significant absences by how much the player is worth when he plays (the model's weight × his role);
  - shows that value beside what the estimate counts, so a long absence reads as "worth about 0.5 pts when he plays; mostly in the team's ratings after N games" rather than a bare 0;
  - shows the Part C return rates ("of players in his situation, x% played the next game") instead of "eligible to return".

**Consequences.** QBs: the model and the market already price a missing starter about right on average. Six candidates, two passes, and both are fragile. Absences: a small, real improvement from counting longer and crediting returns, visible in 2023–24 only. The live forward test decides v1.2.

## ADR-081 — Free news feeds between the official reports, and the injuries view, round 2 (MS-062) (2026-12-20)

**Context.** The official sources (nflverse's injury reports, weekly rosters and depth charts) update about twice a day and lagged Miami's QB news by about two days (ADR-079). Jack asked for faster news. He asked us to look at free sources before paying for the X API, and ruled out manual entry. He also asked that significant injuries be ordered by importance and that a return from injured reserve not be presented as certain.

**What we checked (2026-12-20, read-only requests):**

| Source                                                                                  | What it has                                                                                                                                          | Timing                                                                                                                                      | Terms                                                                    | Use                                     |
| --------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | --------------------------------------- |
| ESPN injuries feed (`site.api.espn.com/.../nfl/injuries`, one request for all 32 teams) | status (Out, Questionable, Injured Reserve, Active after a return…), injury, **estimated return date**, a short note that usually names the reporter | minute timestamps. On Saturday 18:40 UTC it said McCord would be QB2 after Willis was activated; nflverse's chart switched 07:01 UTC Sunday | undocumented; ESPN's site terms restrict automated access                | **built, off until Jack turns it on**   |
| Sleeper player feed (`api.sleeper.app/v1/players/nfl`)                                  | QB depth-chart order, injury status, for every rostered player                                                                                       | had Willis at QB1 on the day we checked                                                                                                     | documented, free, no key; read at most once a day                        | **daily, on**                           |
| ESPN depth charts, transactions, news                                                   | depth by position; dated transactions (activations, IR placements); headlines                                                                        | transactions are dated by day only                                                                                                          | as for ESPN                                                              | not used yet                            |
| Rotowire RSS                                                                            | five most recent items only                                                                                                                          | minutes                                                                                                                                     | public feed                                                              | rejected: too thin to poll              |
| Bluesky                                                                                 | Schefter's own account is inactive since 2024; an unofficial mirror copies his X posts                                                               | minutes                                                                                                                                     | Bluesky's API is open, but the mirror is a third-party copy of X content | rejected                                |
| X API (pay per use)                                                                     | reporters' posts                                                                                                                                     | seconds                                                                                                                                     | paid                                                                     | still Jack's decision; not needed first |

**Decision.**

- **`ingest news`** (`news.py`, workflow `news.yml`) logs each new state of a player's entry into `nfl_news_status`, with first-seen times and one row per poll in `nfl_news_polls` (migration 0024, RLS on):
  - Sleeper daily at 11:53 UTC;
  - ESPN hourly only when the repository variable `NEWS_ESPN` is `on` (one command, reversible).
  - Players are matched to gsis ids by ESPN id (nflverse players) or by team and name. In the first dry run, 799 of 800 ESPN entries and 663 of 679 Sleeper entries matched.
  - We keep only what the page shows, notes cut to 280 characters, and attribute the source.
- **Display only.** No model reads these feeds. A version that does (the planned ratings-v1.2: ESPN or Sleeper status as an input) must be pre-registered first. There is no history to backtest, so its test is forward: for example, how often each source names the actual starter, logged from now.
- **Injuries view, round 2:**
  - significant absences are sorted by value when playing (the group weight × his snap share), shown beside his term in this estimate;
  - injured reserve shows whether he has been designated to return and how often players in that spot played the next game (MS-064 Part C, 2022 on, shown when at least 20 cases), instead of "eligible to return";
  - games missed now counts the games before this one that haven't been played yet;
  - ESPN's estimated return date appears beside the rules, attributed;
  - a "News since this estimate" section lists ESPN entries first seen after the estimate;
  - each team's card warns when Sleeper's QB1 isn't the estimate's expected starter.

**Consequences.** The page can show a late ruling within the hour (once ESPN is on) and a depth-chart disagreement within a day, without changing any estimate. The news-latency studies listed as unsupported in DATA_SOURCES become possible forward. If ESPN changes or blocks the endpoint, the job fails loudly and the page falls back to the official sources.

**Alternatives rejected.**

- **Manual sourced overrides:** Jack ruled them out.
- **Feeding ESPN statuses straight into ratings-v1.1:** that would change a frozen version without a pre-registered rule.
- **Scraping X or copies of it:** terms.

## ADR-082 — Receivers valued by target share (MS-065) (2026-12-20)

**Context.** ADR-080 found that v1.1 values a missing non-QB by snap share and position group only, so a WR1 counts the same as any receiver with the same snaps. MS-065 was pre-registered in `ratings/design_ms065.py` (4af63f1) before any usage share was computed. It tests two changes against ratings-v1.1:

- **Q:** WR/TE absences measured by target share instead of snap share;
- **R:** RB absences measured by touch share (carries plus targets), added as a new factor.

Both use v1.1's three-game window, so nothing else changes. Report: `apps/football/reports/ms065-usage-shares.md`.

**Results.**

- **Q passes its rule, barely.** 2023–24 Δ margin MAE −0.006 (−0.025 to +0.012), Δ log loss −0.0004 (−0.0014 to +0.0006).
  - 2025 (seen) and 2026 (retrospective) point the same way, also within noise.
  - In-sample, target share carries a little more signal than snap share: t −1.8 against −1.5, weight −4.38 per full target share.
  - In the 54 games of 2023–24 where a receiver with at least 20% of targets was out: −0.049 (−0.191 to +0.093).
- **R fails:** t −1.4, below the |t| ≥ 2 that a new factor needs. RBs stay out, as MS-032 decided.
- **Scale (illustration, not a test).** By targets, Puka Nacua (43% of the Rams' targets) is worth about 1.9 points when he plays; by snaps (91%) 0.8. A.J. Brown is 1.1 against 0.6; Davante Adams 0.6 against 0.7. Usage separates a WR1 from a high-snap WR2, which snaps cannot do.

**Decision.**

- **ratings-v1.2's pre-registration adds Q to MS-064's memory-matched availability:** a receiver's role is his target share. It is the same procedure: fitted on 2016–22 and tested forward, since 2023–24 has now been used to choose.
- **The injuries view keeps snap-based "value when playing"** until a version that uses targets is shown. The page must not value players by a measure the estimate doesn't use.
- **OL and defense keep snap shares:** free data has no quality measure for them (PFF grades are paid).

**Consequences.** Jack's point is right in direction: a star receiver is worth about twice what snap share says. But receiver absences are rare and small next to game noise, so the accuracy gain is about 0.01 points of MAE. The large misses remain QB news and late rulings (ADR-079, ADR-081).

## ADR-083 — ESPN's injuries feed on, hourly (2026-12-20)

**Context.** ADR-081 built the ESPN poll but left it off because the endpoint is undocumented and ESPN's site terms restrict automated access. Jack pointed out that his fantasy-copilot project already relies on ESPN, and asked for the judgment call.

**What fantasy-copilot does.**

- It reads the same public, cookie-free site API (`site.api.espn.com/.../injuries`, scoreboard, summaries) as a core source (its ADR-005).
- It polls every 5 minutes on game days through its gameday cron.
- Its fantasy-API writes use Jack's own league cookies, which is a different matter and not relevant here.

**Options considered.**

1. **Hourly ESPN poll, as built.** One request an hour (24 a day), no cookies, an identifying User-Agent.
2. **Faster on game days** (every 5–20 minutes, as fantasy-copilot does). Rejected for now: no model reads the feed, the page only needs late rulings within the hour, and GitHub delays scheduled runs anyway. It can be revisited if ratings-v1.2 uses the feed and the forward measurement shows minutes matter.
3. **Share fantasy-copilot's poller.** Rejected: different sports, languages and databases. Coupling two repos for one request an hour isn't worth it.
4. **Stay off and use only Sleeper and nflverse.** Rejected: ESPN is the only free source with estimated return dates and timestamped rulings between official reports. Sleeper had Willis at QB1 but carries no return dates or notes.

**Decision.** Option 1. The repository variable `NEWS_ESPN` is set to `on`, so `news.yml` polls hourly at :23 and with Sleeper at 11:53 UTC. Limits that keep the exposure the same as fantasy-copilot's or smaller:

- read-only, public endpoint, no cookies or keys;
- at most about 25 requests a day;
- only the fields the page shows are stored, notes cut to 280 characters and attributed on an invite-only site;
- nothing is redistributed;
- the feed is display only until a pre-registered version uses it.

A failing feed no longer blocks the other one; the job logs what it got and then fails loudly. To stop: `gh variable delete NEWS_ESPN`.

**Consequences.** Late rulings and ESPN's estimated returns reach the injuries page within about an hour. Polling from now on also gives the forward record ratings-v1.2 needs: each source's lead over nflverse, and how often each names the actual starter.

## ADR-084 — Game-day timing: post-inactives estimates and ratings after every game window (2026-12-20)

**Context.** Jack, on ratings-v1.2's 6-hour chart lead: "injury news is released before kickoff ... we need to ensure this is accounted for, and the model should refresh when the final game for the day concludes."

**NFL timing (research, 2026-12-20):**

- **Final injury report** with game statuses: Friday for a Sunday game, Saturday for Monday, Wednesday for Thursday ([2015 policy](https://operations.nfl.com/media/1818/2015-injury-report-policy.pdf), [2016 update](https://operations.nfl.com/updates/football-ops/2016-nfl-injury-report-policy)). Later changes come as club updates.
- **Transactions** (activations from injured reserve, practice-squad elevations): by 4 pm ET the day before the game ([CBA Art. 33 §5](https://overthecap.com/collective-bargaining-agreement/article/33/section/5)).
- **Inactives:** announced 90 minutes before kickoff.
  - ESPN's injuries feed marks them with `details.fantasyStatus = INACTIVE` within minutes: on 2026-12-20, 80 flags were dated 16:xx UTC, T−90 for the 18:00 kickoffs.
  - nflverse's weekly rosters record them as `INA` for every game since 2016.
- **nflverse play-by-play** is rebuilt per game window, about 35 minutes after the early window ended on 2026-12-20. nflverse's [schedule](https://nflreadr.nflverse.com/articles/nflverse_data_schedule.html) says within about 15 minutes of a game. Stat corrections land by Wednesday.

**Decision.**

- **The v1.2 timing addendum** (`ratings/design_v1_2_timing.py`, 1b7a780, before any fit):
  - estimates at every run, plus a post-inactives estimate per kickoff window;
  - charts and news used up to the estimate time;
  - inactives count for v1.2: ESPN live, nflverse `INA` in history.
  - v1 and v1.1 are unchanged.
- **`kickoff.yml`** (every 10 minutes; check step `kickoff.py`, psycopg only): for games within 2 hours of kickoff that have no estimate since kickoff − 100 minutes, it
  1. polls ESPN;
  2. estimates every live version for the games that are ready: inactives out for both teams, or kickoff − 50 at the latest (`ingest predictions --games`). The database still refuses any estimate at or after kickoff.
- **`postgame.yml`** (every 15 minutes, Thursday to Tuesday UTC; check step `postgame.py`): when nflverse's `play_by_play_<season>` release timestamp is new to us, it runs schedules, team-game stats, ratings, projections and the next estimates, then records the timestamp in `nfl_ingest_runs` (`postgame:<season>:<timestamp>`).
  - A week counts game by game (`complete_slots`), so the ratings include every game whose play-by-play is in.
  - It shares the football-data concurrency group, so it never overlaps a full run.
- **Freshness on the site:** `/ratings` and `/projections` show "Updated {time} · through {last game}" (`ratingFreshness`: `rating_snapshots.computed_at`, `season_projections.computed_at`, the latest game with team-game stats).
- **`nfl_news_status.fantasy_status`** (migration 0025) keeps ESPN's flag. It joins the state hash only when set, so earlier rows keep their hashes.

**Consequences.**

- Expected latency: ratings about 30–60 minutes after each window's last game, including the day's last game.
- Every game gets a post-inactives estimate from each live version, so v1.2's gate 2 compares simultaneous estimates.
- GitHub can delay scheduled runs by 5–15 minutes. The windows (T−100 to T−50 for the estimate, every 10 minutes) absorb that.
- If delays prove worse, an external scheduler calling `workflow_dispatch` (as fantasy-copilot uses cron-job.org) needs a token secret, so it needs Jack's approval first.

## ADR-085 — ratings-v1.2 fitted: gate 1 passed, live as a candidate beside v1.1 (2026-12-21)

**Context.** ratings-v1.2 was pre-registered in `ratings/design_v1_2.py` (02a6963) and its timing addendum `design_v1_2_timing.py` (1b7a780), both before any fit. Report: `apps/football/reports/ratings-v1.2.md` (code f828012, params sha256 `dd7707d7e94b`).

**What v1.2 is:**

- **Inputs:** v1.1's starter rule R6, plus:
  - the game week's inactive lists (nflverse `INA` in history; ESPN `INACTIVE` live);
  - depth charts up to the estimate (a 75-minute lead in replays);
  - ESPN statuses and Sleeper's QB1 in live estimates (`ratings/v1_2_inputs.py`).
- **Game layer:** v1.1's filters and QB settings, with:
  - MS-064's memory-matched availability (half-life 2 games, return credit), receivers' role by target share (MS-065);
  - the QB–head coach pairing (MS-063).

  Refitted by OLS on 2016–22.

**Results.**

- **Fit:**
  - New weights: memory OL −0.52 (t −1.6), skill −2.60 per full target share (t −1.4), front seven −1.05 (t −2.7), DB −0.71 (t −2.1), QB–head coach pairing −1.59 (t −2.9).
  - The QB weight drops from 0.54 to 0.39, as the pairing takes part of a new starter's effect.
  - In-sample MAE 9.920 (v1.1 9.967).
  - The full walk-forward harness reproduces the fitted layer exactly.
- **Gate 1, passed** (2023–24, paired against v1.1): Δ margin MAE −0.096 (−0.212 to +0.018), Δ log loss −0.0060 (−0.0131 to +0.0010).
  - The check is optimistic, because the pieces were chosen on these seasons.
  - The interval includes 0.
- **What each piece adds** (2023–24, reported):
  - v1.2 without inactives (its daily-run form): −0.083;
  - v1.1 plus inactives alone: +0.004.

  So the inactive list adds little on its own; most of the gain is the availability and pairing structure.

- **Not confirmed elsewhere:** 2025 (seen) +0.002 (−0.155 to +0.158). 2026 to date (retrospective) +0.055 (−0.090 to +0.202), slightly worse.

**Decision.**

- **v1.2 runs live** from the next run beside v1 and v1.1 (`live_specs`): every daily, post-game and post-inactives run writes its estimates.
- **The site keeps showing v1.1** (`shown_spec`). `/model` lists v1.2 as a candidate, with its records paired against v1.1.
- **Gate 2** decides the switch: after 40 forward games estimated by both before kickoff, v1.2 must have Δ margin MAE ≤ +0.10 and Δ log loss ≤ +0.005.
- **Injuries breakdown:** v1.2's terms aren't broken down yet. That's needed only if it is shown; the injuries view keeps v1.1's.
- **Live inputs:** the news feed is read from `nfl_news_status` at each run, point in time (`load_news`).

**Consequences.** The honest evidence for v1.2 is forward, and 2025–26 give no sign of a gain, so expectations are modest. If gate 2 fails twice (at 40 and at 100 games), v1.2 is retired.

## ADR-086 — Player value for every position: offensive-line pass protection passes; the rest is noise (MS-066) (2026-12-21)

**Context.** Jack asked that every position be valued with advanced stats (Next Gen Stats and similar), free first, with a harder look for offensive-line data. MS-066 was pre-registered in `ratings/design_ms066.py` (4181a49) before any candidate was computed.

- Ten groups, 24 candidates, all built on ratings-v1.2's recorded matrix and fitted on 2018–22 (PFR advanced stats start in 2018).
- One candidate per group was chosen in-sample, then tested on 2023–24.
- Reports: `apps/football/reports/ms066-player-value.md` and `ms066-external-checks.md`.

**Results.**

- **Kept: OL-b, pass-protection plus-minus.**
  - What it is: each lineman's role is weighted by a ridge regression of his team's pressures allowed per dropback (PFR) on the linemen's snap shares, with opponent-defense effects, refitted weekly and point in time.
  - 2023–24: Δ margin MAE −0.028 (−0.062 to +0.006); Δ log loss −0.0021 (−0.0040 to −0.0003), an interval that excludes zero.
  - 2025 (seen) and 2026 (retrospective): −0.005 each, the same direction.
- **External check (research only).** Play-level pass-protection plus-minus from on-field lineups (participation 2020–22, NGS-sourced; FTN's 2023+ not used), 224 linemen:
  - OL-b correlates r = +0.41 (ρ +0.42);
  - the contract market prior only +0.17.

  The paid gate (PFF) stays closed: a free measure carries real signal on linemen.

- **Not kept.** Each group's choice failed its rule:
  - Front seven (stops per snap): −0.002.
  - Secondary (market prior): +0.004.
  - Receivers (target share × EPA per target): +0.019, interval above zero. Efficiency adds noise to target share.
  - RBs (touch share × market prior): t −1.2.
  - QB CPOE: the wrong sign (t −2.3) beside the EPA-based QB term.
  - Pressure-to-sack rate: t −0.6.
  - Kicker (field-goal points over expected): t +1.6.
  - Team pass-rush versus protection: t −1.4.
  - Team explosive plays: t +1.6, with −0.022 on 2023–24 but below the t bar.
- **Holm across the ten groups:** no in-sample t survives (smallest adjusted p 0.178).

**Recorded deviations** (in the code and the report, before computing):

- nflfastR has no field-goal make probability, so a logistic make-by-distance model fitted on earlier seasons is used.
- Multipliers are 1 in a source's first season.
- The OL ridge standardizes within its window.
- ESPN's win-rate tables weren't copied: they cover only the top-ranked linemen, and a hand copy isn't reproducible.

**Decision.**

- **ratings-v1.3 will be pre-registered as v1.2 plus OL-b** (linemen valued by pass-protection plus-minus), fitted on 2016–22 where possible. OL-b's inputs start in 2018, so the fit is 2018–22 and the design says so. Then gate 1 and live as a candidate.
- **License classes are in code** (`data_licenses.py`):
  - nflverse is CC-BY;
  - NGS, PFR, OverTheCap, ffverse and the news feeds are model input only: derived values may be shown, raw tables never;
  - FTN data is research only.

  A test fails if product code calls a research-only loader. Research-only scripts live in `apps/football/research_only/`, outside the package.

**Consequences.**

- The data's answer to "value every position with advanced stats" is narrow. Usage and quality measures for most positions add nothing the team ratings, the QB term and snap roles don't already carry, at least not beyond noise on 2,300 games.
- The one position where a free quality measure helps is the one Jack flagged as weakest: the offensive line.
- Next Gen Stats entered as candidates (receiver efficiency, RB rush yards over expected) and didn't pass. Its other use is display: derived values on team and player pages, later.

## ADR-087 — ratings-v1.3 fails gate 1: a published null (2026-12-21)

**Context.** ratings-v1.3 was pre-registered in `ratings/design_v1_3.py` (5b4cba9) before any fit: ratings-v1.2 plus MS-066's OL-b (linemen weighted by pass-protection plus-minus). Its game layer is fitted on 2018–22, because PFR pressures start in 2018. Report: `apps/football/reports/ratings-v1.3.md`.

**Result.** Gate 1 failed. Against ratings-v1.2 on 2023–24: Δ margin MAE +0.008 (−0.072 to +0.089), Δ log loss −0.0016 (−0.0064 to +0.0033). The full harness reproduced the fitted layer.

**Why, as far as the numbers show.** MS-066 measured OL-b against v1.2 refitted on the same 2018–22 window, and there it helped (−0.028). Against v1.2 as fitted on 2016–22, the two seasons fewer cost more than OL-b adds. The other weights move noticeably on the shorter window: pass −0.06 (v1.2 +0.055), rush +0.54 (+0.16), special teams +0.39 (+0.80).

**Decision.**

- v1.3's parameter files were removed as the design says.
- v1.3 doesn't run live. `version.py` keeps its spec, which stays off because there's no params file.
- v1.2 stays the only candidate.
- Anything that rescues OL-b would be a new pre-registered version. For example: refit only the OL weight with v1.2's other weights fixed, or wait for more seasons of PFR pressure data. Its test would again be forward.

**Consequences.** The one advanced-data measure that passed MS-066 doesn't survive being built into a full version yet. The injuries view and the site are unchanged. The OL plus-minus remains the best free lineman measure we have (r +0.41 with on-field plus-minus) and is available for display or a future version.

## ADR-084 amendment — only a post-inactives estimate closes a kickoff window (2026-12-21)

**Context.** Jack's assistant Dot found it, and the code confirms it. `kickoff.due()` treated a game as done once the shown version had any estimate made after kickoff − 100 minutes. A scheduled run, a post-game refresh or a retry that lands between T−100 and the moment ESPN shows the inactives (T−90 plus ESPN's lag) would have closed the window, and the post-inactives estimate would have been skipped. No game was affected: the workflow had not yet run in a game window. Christmas (three windows) was the first day at risk.

**Decision.**

- **`model_predictions.estimate_kind`** (migration 0026): `scheduled` (default) or `post_inactives`, checked by the database and set at insert.
- **`ingest predictions --games`** writes `post_inactives`. Within each version it skips games that already have one, so a retry after a partial run writes each version once.
- **`due()`** counts only `post_inactives` estimates.

Unchanged:

- `ready()`: both teams' ESPN inactive flags dated at or after T−100, or T−50 at the latest;
- the database's refusal of any estimate at or after kickoff;
- the scorecard, which still scores each version's last estimate before kickoff, whatever its kind.

**Tests** (synthetic fixtures, test database):

- an ordinary estimate at T−95 followed by inactives at T−90 leaves the game due and then ready;
- a partial run is completed by the retry without duplicates;
- the T−50 fallback;
- nothing is due at or after kickoff, and a write there or of an unknown kind is refused.

## ADR-089 — The market moves toward the model from the opener; profit at the opener is thin and unproven (MS-068) (2026-12-21)

**Context.** Jack's goal is to use the model to find value, for example Lions +4.5 when the model has Lions by 0.7, sized by the points of disagreement, and an ML model that predicts line movement to capture CLV.

- MS-068 was pre-registered in `research/PREREGISTRATION.md` Addendum X (61caa0d), with the rolling-origin evaluation protocol (a9d5b45).
- Model margins are out of sample: each season's layer is fitted on earlier seasons only. The opener-time margin uses ratings only.
- Openers: Sportsbook Reviews 2016–21 (all 1,622 games matched; research only, local) and Pinnacle at −6 days for 2026. Closes: nflverse.
- Report: `research/reports/ms068-model-edge.md` (code 3c3786e).

**Results.**

- **E1, edge against the close (2019–26, 2,132 games): nothing.** Slope +0.0065 (−0.024 to +0.032). Betting the model's side at the close loses 2–5% at every threshold. Jack's example, bet at the closing number, has no value: the close already knows what the model knows (as ADR-038 found).
- **E2, edge at the opener (2019–21 and 2026, 966 games): the market moves toward the model.**
  - The move from open to close is +0.38 points per point of edge (+0.16 to +0.58). It is positive in every season: 2019 +0.18, 2020 +0.24, 2021 +0.64, 2026 +0.10.
  - Closing-line value grows with the edge: +0.67 points at |edge| ≥ 1, +1.37 at ≥ 3, +3.34 at ≥ 5. Every interval excludes zero.
  - This replicates and strengthens MS-057 (+0.12 on 2026 alone).
- **Profit at the opener: only the largest edges, and thinly.**
  - Return at −110: −0.1% at |edge| ≥ 1, +6.6% at ≥ 2, +3.9% at ≥ 3, +9.2% at ≥ 4. None of these clears its interval or Holm.
  - At ≥ 5: +26.3% on 59 bets, a claim under the rule (game bootstrap +3.7% to +48.8%).
  - Caveats on that claim:
    - the season-block bootstrap has only four clusters, so its p-value isn't reliable;
    - 59 bets is a small sample;
    - 2026, with the sharpest opener (Pinnacle at −6 days), is the weakest season (−4.4% at ≥ 3).
- **E3, sizing (descriptive):** flat stakes −1.9%; stakes proportional to the edge +3.4% (max drawdown 13%); quarter-Kelly from a calibrated P(cover) +11.0% on 269 bets (drawdown 7%). Larger edges deserve larger stakes; that is consistent with E2's growing CLV.
- **D3, line-movement ML:**
  - Gradient boosting with the model edge predicts the move's direction 63.9% of the time on moves of ≥ 0.5 (market features alone: 61.8%).
  - Betting the predicted side at the opener earns CLV of +1.10 to +2.22 points (claims at all three thresholds).
  - Returns +1.8% to +4.1%, with intervals across zero: the CLV is real, the profit isn't shown.
- **D4, systems:** none of the seven passes. Fading big favorites with the model (system 7) is −14.5%. The hindsight bound (system 8: edges the line then moved toward) is +18.7%: what perfect foresight of the move would be worth.

**What it means.**

- The model's value is in the information the opening line doesn't have yet. By the close, the market has priced it.
- So Jack's strategy works, if at all, only when the number is taken early. Bigger disagreements earn more CLV and deserve bigger stakes.
- In practice openers carry low limits, the Sportsbook Reviews opener is one book's number, and the sharper 2026 opener shows the smallest effect. Retrospective returns of this size usually shrink.

**Decision.**

- **Forward test before anything else.** Paper strategies place at our collector's first quote of each game when the opener-time edge is ≥ 3 or ≥ 5, with flat and edge-proportional stakes, and record price-aware CLV and returns (D5, next PR). These are hypothetical positions, analysis only.
- **The paid gate is now justified:** The Odds API 2020–25 openers and paths (about $119, one month) would add four seasons to a result that has four. It goes to Jack.
- **Nothing on the site changes.** `/research` will get an MS-068 card with these results labeled as analysis.

**Consequences.** This is the first market study with a positive, pre-registered, multi-season result, but it's about timing, not a betting edge yet. CLV is the robust part. The forward paper test and more seasons of openers decide whether any of it is profit.

## ADR-090 — Shared quant core in two languages, held to one fixture (MS-069) (2026-12-20)

**Context.** Jack shared two quant notes from X: Jasper Bell's "How to Use Statistics to Win on Prediction Markets" and Goaty/@holyliquidd's "The Quantitative Edge in Sports Pricing". Most of their method is already in MarketScope: Shin devig, CLV, pre-registration, a single holdout, Holm, calibration and the paper portfolio. The gaps (Phase 17) are sizing and risk, power, a trials ledger, two studies and a new venue. All of them need the same arithmetic in both the Python research code and the TypeScript web app. Until now the web side had only `overround()`, and devig lived only in `fair_value.py`.

**Decision.**

- **One API in two languages:**
  - `packages/shared/src/pricing.ts` and `research/src/marketscope_research/quant.py`;
  - functions: break-even, contract decimal, overround, n-way devig (multiplicative, power, Shin, with `powerK`/`shinZ`), EV, Kelly with fraction and cap, Beta shrinkage, annualized return, closing price ratio, combo margin kept, lock sum and locked return, middle break-even, Brier, log loss, Brier skill, t statistic, trades needed.
- **The contract is a fixture.** `packages/shared/fixtures/pricing-cases.json` has 62 cases:
  - every worked example in both notes, with the published (rounded) number and its tolerance;
  - plus MarketScope's own edge cases.
  - Values were computed once by `quant.py`. Vitest and pytest must both reproduce every value to 1e-9 and every published number within its tolerance. The TypeScript test also fails if a function in the fixture has no twin.
- **The frozen engine stays the single source.** Two-way devig with a margin in `quant.py` calls `fair_value.devig`, so `fair_value_params.json` and every registered result are unchanged. The n-way solvers are tested to agree with it.
- **Naming:** the method is "multiplicative" as in the engine (the notes call it "proportional"). Power and Shin refuse a set with no margin rather than return unnormalized numbers.
- **Root finding:** TypeScript uses bisection to machine precision, Python uses `brentq`. The fixture shows they agree to 1e-9.

**Consequences.**

- Later Phase 17 milestones (evidence fields, the trials ledger, sizing overlays, the `/methods` calculator) use these functions rather than re-deriving formulas.
- MS-068's quarter-Kelly (`ms068.kelly_fraction`, ADR-089) is left as registered; `test_quant.py` checks that it equals `kelly(p, d, fraction=0.25, cap=0.02)` on a grid of probabilities.
- A deliberate change to a formula means regenerating the fixture and saying why in the PR.
- Sizing output anywhere is hypothetical analysis, never advice (ADR-051).

## ADR-088 — FTN data allowed in models and on the site, share-alike (2026-12-21)

**Context.** FTN's charting and its participation data (on-field players, 2023 on) are CC-BY-SA 4.0. CLAUDE.md rule 5 kept them local, research only. Player value for every position (MS-067) needs on-field lineups. NGS-sourced lineups end in 2022; FTN's cover 2023–25. Jack chose to allow them (2026-12-21).

**Decision.**

- **Use:** FTN data may feed models and appear on the site, attributed "FTN Data via nflverse".
- **License of derived values:** values derived from FTN data (player values) are published under CC-BY-SA 4.0, as share-alike requires, and say so where they appear.
- **Raw data:** raw FTN tables are never republished.
- **Code:** `data_licenses.py` gains a `share-alike` class, and FTN loaders are no longer forbidden in product code. ESPN's hand-copied article tables stay research only.

**Consequences.** MS-067 can build lineup plus-minus values for 2016–25 and use them in the model and on team and player pages. The site's attribution and the player-value pages must carry the CC-BY-SA notice.

## ADR-089 amendment — the forward test's first batch (2026-12-21)

The first `place-openers` run placed 13 positions using first quotes from 2026-12-09 to 12-16, before the strategy existed. The model inputs are point in time (rating snapshots usable at each quote), but the positions were placed after the fact. The forward evaluation therefore counts only positions placed within 12 hours of their quote (`placed_at − quote_observed_at ≤ 12 h`). The paper job runs after every collection, so later positions meet that easily. Live positions can't be deleted, so the first batch stays, excluded from the evaluation.

## ADR-091 — Player value for every position: values in real points, no significant gain yet (MS-067) (2026-12-21)

**Context.** Jack asked for each player's value (points and wins above replacement, win probability added) for every position, evaluated on 2016–2026. MS-067 was pre-registered in `ratings/design_ms067.py` (ef9a2ac) and scored under the rolling-origin protocol (a9d5b45). FTN lineups 2023–25 are used under ADR-088. Report: `apps/football/reports/ms067-player-value.md` (code 94d7824). Values are in a local table, `fixtures/model/local/ms067_values.parquet`.

**Results.**

- **C1, lineup plus-minus:**
  - 343,513 plays with all 22 players.
  - Ridge λ = 3000 chosen by grouped cross-validation in every window (inside the grid).
  - Points per win: 35.3.
- **C2, box-score model.** Correlation with the plus-minus on the held-out FTN seasons 2023–25:
  - QB +0.70, WR +0.42, OL +0.41, TE +0.36, RB +0.25, DL +0.22, LB +0.21, DB +0.19.
  - Year to year: OL 0.73, LB 0.66, TE 0.50, QB 0.44, DL 0.43, DB 0.42, WR 0.40, RB 0.25.
  - Offense, and the line, is measured best. Defenders' value is the least stable and the least explained by box scores.
- **Leaders look sensible.**
  - QB: Mahomes, Tagovailoa, Prescott, Love, Allen.
  - WR: Chase, Nacua, Smith-Njigba.
  - DB: Kyle Hamilton.
  - Values are conservative: the heavy shrinkage puts the best QB at about +3 points per game above replacement (1.3 WAR). Charting-based systems give elite QBs several WAR.
- **C3, the model test: passes the rule, not significant.**
  - Pooled 2019–26 (2,182 games) against ratings-v1.2 refitted the same way: Δ margin MAE −0.005 (season blocks −0.096 to +0.075), Δ log loss −0.0011.
  - The value term's fitted weight moves toward its expected −1 as training seasons accumulate: +0.17 (2019), +0.12, −0.21, −0.69, −0.72, −0.57, −0.81, −0.89 (2026).
  - So with enough seasons, a point of missing player value costs about a point of margin: the values are on the right scale.

**Decision.**

- **ratings-v1.4 to be pre-registered** from this: v1.2 with the player-value availability term in place of the four group features, its weight fitted on 2017–25.
  - Precedent (v1.3, ADR-087): a full version can lose what a component gains. So v1.4's gate 1 is the same rolling-origin comparison, and its test is forward.
- **Site (C4):**
  - team pages get a "Players by value" table;
  - a player page shows value by season (points per game above replacement, WAR, WPA per game);
  - the injuries view's "worth X pts when he plays" uses player value;
  - all carry the CC-BY-SA notice for FTN-derived values.

**Consequences.** Jack now has a points-based value for every player at every position, built from who was on the field. The data supports it as a measurement: values are on the points scale and the QB and offense values are stable. It doesn't yet support it as a forecasting gain beyond v1.2's simpler availability term.

**Amendment (2026-12-21): QB diagnostics** (`apps/football/research_only/ms067_qb_diagnostics.py`, `reports/ms067-qb-diagnostics.md`; exploratory, after Jack questioned Mahomes at 1.3 WAR and Tagovailoa among the 2025 leaders). Nothing here changes the registered result.

- **The values are forecast-scale, not descriptive.**
  - λ 3000 recovers about 17% of a planted QB effect on the real lineups.
  - Within a season, offenses that changed QB moved 3.7× the window values' difference.
  - Out of sample, using the previous season's window value, the move is about the predicted size: slope 0.93 (0.21 to 1.81). Raw EPA per dropback overstates the forecastable difference about ninefold (0.11).
  - So the shrunk values are right for the model, but they don't describe a season. Charting-based WAR (Mahomes at 3–4) is descriptive.
- **A descriptive season value exists.** A one-season plus-minus with the QB penalty that cross-validation prefers (λ 300; every other group prefers 3000) puts 2025's best QBs at 3–4 WAR: Stafford, Maye, Allen, Mahomes.
- **Replacement level is too high.** Backups are shrunk toward average, so QB replacement is about −0.006 per play. Their raw EPA per dropback is 0.15–0.18 below the starters'.
- **Tagovailoa is a window artifact.** The window weights 2023–25 equally. His 2024 was +0.221 EPA per dropback and his 2025 +0.030; by 2025 season value he ranks 18th of 42.
- **Deviation:** the pre-registration promised variant C3b (the QB term replaced by player value) as a reported result. The runner didn't compute it. It is added to MS-067b.
- **Next: MS-067b, pre-registered before it runs.** Two published values per player:
  - a season value (one season, a cross-validated penalty per group, replacement from actual backups);
  - a forecast value (the window with season weights chosen out of sample on next-season prediction).
  - C3b is computed for both. ratings-v1.4 waits for it.

## ADR-092 — Evidence levels and power on every research card (MS-070) (2026-12-21)

**Context.** One of the two quant notes (ADR-090) ranks evidence in four levels. Many `/research` results end "inconclusive" or "no claim" without saying whether the sample could ever have found the effect. The ROADMAP plan had the runners record `sd`, `n` and power fields. That means re-running every registered runner, and with the lake rebuilt since, the registered numbers could move.

**Decision.**

- **Derived, not re-run.** `apps/web/lib/evidence.ts` reads only what each card already shows:
  - status, estimate, 95% interval and threshold;
  - confirmations;
  - its sample: a new `sample` field on hand-entered cards, else the runner's recorded games or positions.

  The standard error is (high − low)/3.92. That is approximate for percentile-bootstrap intervals, and the page says so.

- **Power line.** The minimum detectable effect (80% power, two-sided 5%) = 2.80 × SE. For results whose interval contains the threshold, it adds the sample needed to detect an effect the size of the estimate: n × (2.80·SE/|estimate − threshold|)², assuming SE ∝ 1/√n. Above 100 times the sample, it says "out of reach".
- **Ladder** (`EVIDENCE_LEVELS`):
  - 0: not measured;
  - 1: no claim;
  - 2: discovery (the card's registered claim was met, t ≥ 1.96);
  - 3: strong discovery (t ≥ 3, the many-tests bar);
  - 4: confirmed out of sample (a registered confirmation met and surviving Holm).

  Levels follow the card's own status, never the interval alone. A result withdrawn after checks (A1, C2) stays at 1 even though its interval excludes zero.

- **Shared math.** `standardErrorFromInterval`, `minimumDetectableEffect` and `sampleMultiplier` join the quant core in both languages, held to the fixture (68 cases).
- **Standing rule.** Every new addendum states the effect worth finding, its noise, the sample it needs, and whether the window can reach it (`research/PREREGISTRATION.md`, after Addendum X).

**Result on today's cards:**

- level 4: S1, S2, S3; level 2: R2w;
- the rest are at 1;
- R4 would need about 9,700 games to detect an effect its size;
- R1, R5, R7, M2, I2 and W2 estimate effects too small to ever detect.

**Consequences.** The ladder is the bar a strategy must clear before any sizing in MS-072. A Kelly stake is only computed for a result at level 4.

## ADR-094 — The trials ledger: every pre-registered test, counted (MS-071) (2026-12-21)

**Context.** One of the two quant notes (ADR-090) asks for a log of every variant tested, because the best of many tries always looks like skill. MarketScope applies Holm inside each confirmation family, but nothing counted the tests across the project, so a reader can't weigh the four confirmed claims against everything else that was tried.

**Decision.**

- **`research/trials_registry.json`** lists every pre-registered rule that can produce a claim:
  - covers primaries, secondaries with their own claim rule, and members of registered families (F1–F10, MS-068's E1-k, E2-k, D3 and D4);
  - excludes exploratory and descriptive results, model selection (Addenda M, T) and corrections (R, W), each listed with the reason;
  - records, per rule, whether it ran, whether its claim rule was met where first scored, and its held-out confirmation (met, not met, pending, none registered).
- **The registry is entered by hand and checked.** `tests/test_trials.py` fails if a PREREGISTRATION.md addendum is neither counted nor explained, or if the confirmed claims differ from the confirmation family's Holm survivors (`confirmation-family.json`).
- **`trials.py`** writes `apps/web/lib/generated/trials-ledger.json`. Its `--check` mode runs in CI through the tests, so a registry edit without regeneration fails. The file holds:
  - the counts;
  - the claims expected by chance (2.5% per run test, the one-sided rate of a 95% interval excluding the threshold; before Holm, so an upper bound);
  - a best-of-N null: the median and 95th percentile of the largest of N independent zero-effect z statistics (200,000 draws, seed 2026). Overlapping systems are positively correlated, so this is also an upper bound.
- **Ratings factor gates are counted separately** (34 candidates in 10 studies, 8 kept). Their rule ("doesn't hurt out of sample") is not a 5% test, so they are kept out of the chance calculation.
- **Runners:** `provenance.run_record` takes an optional `variants_tested`, for future runners to record how many rules or variants a run scored.
- **`/research`** shows the ledger above the evidence ladder.

**Result.**

- **Tests:** 68 registered, 67 run; 13 claims, against about 1.7 expected if nothing were real.
- **Confirmed** on held-out weeks: 4 (S1, S2, S3, S2b).
- **Not confirmed:** 3 (MS-057, C2, A1).
- **Waiting:** 6 (R2w, and five MS-068 claims on its CLV and opener results).
- **Best-of-N null:** the best of 67 null tests typically reaches t ≈ 2.3, and 3.2 one time in twenty. That supports ADR-092's t ≥ 3 bar for a strong discovery.
- **Systems catalogs:** neither best system beats the null. F8 has t 1.08 against a median of 1.50 for the best of 10; MS-068's system 1 has t ≈ 1.76 against a 95th percentile of 2.44 for the best of 7.

**Consequences.**

- Every new addendum adds its rules to the registry in the same PR as the addendum.
- Every report that settles a rule updates its verdict in the PR that adds the report.
- The MS-068 claims are correlated (all are the market moving toward the model's opener-time view), so they are less than five independent results. The forward paper test decides them.

## ADR-096 — Sizing and risk as hypothetical analysis; the `/methods` calculator (MS-072) (2026-12-21)

**Context.** Both quant notes (ADR-090) end with sizing: fractional Kelly at an edge you can defend, caps, and a simulation of how bad the luck can get. MarketScope reported flat paper units and one drawdown, and had no way to show what a record would justify or how much of it could be chance. Jack chose "research plus a calculator" (2026-12-20).

**Decision.**

- **`apps/web/lib/portfolio-risk.ts`** (pure, unit-tested) computes, per paper strategy, from the same counted rows as the summaries (ADR-089's placement rule):
  - **Sizing:** quarter-Kelly capped at 2% (MS-068's E3 rule, `kelly()` from the quant core):
    - at the record, with the hit rate shrunk by Beta(2, 2);
    - at the defensible rate, the Wilson 95% lower bound (`wilsonLower`, added to both quant cores with parity cases).
    - Break-even comes from the prices actually taken.
  - **What MarketScope would size:** only strategies at evidence level 4 (ADR-092). Each strategy carries its backtest's level; none is at 4, so every size is 0, and the page says why.
  - **Luck:** a week-block bootstrap. It draws as many weeks as were played, with replacement, and replays each drawn week whole, because positions in a week share news, weather and moves. It runs 2,000 resamples, seeded (mulberry32, 2026), so the page is stable. It gives the 5th–95th range of final units, the median and 1-in-20 worst drawdown, the share ending below the start, and a fan by week beside the recorded path. It needs at least 4 weeks and 20 settled results.
- **Computed per request, not by a research runner.** The plan had proposed a Python runner and a generated file. The rows are already on the page, and 2,000 resamples take milliseconds, so the numbers stay current with each grading without a job. Nothing is written back: placements stay immutable (ADR-056).
- **`/methods`:**
  - the five-question check (price, probability, edge, evidence, size), each linked to where the site answers it;
  - the evidence ladder and the trials-ledger sentence;
  - a client calculator over the shared quant core (`lib/methods-calc.ts`): three-way devig compared side by side, EV and Kelly at a probability and at that probability less the model's error, positions needed to prove an edge, combination margin and middle break-even.
- **Guardrails:**
  - The calculator takes only numbers the reader types. It is never filled from the board, signals or models, and no game page links to it.
  - It carries a standing "educational calculator, not advice" notice and no bet language.
  - It stays behind sign-in like every page.
  - CLAUDE.md's domain rules gain one line saying so.

**Consequences.**

- On real 2026 positions (228 counted), only F1, F2 and F7 have enough weeks to resample. Their 90% ranges span roughly ±12 to ±15 units around records near −2.
- No strategy's defensible hit rate reaches break-even, so even "Kelly at the defensible rate" is 0 everywhere. Sizing at the raw record would stake up to the 2% cap on short hot streaks (F5, F10), which is the point of showing both.
- The bootstrap assumes the future looks like this season's weeks. The page says it shows luck within the record, not a forecast.

## ADR-098 — MS-073: no favorite–longshot bias detected at the NFL close; Shin stays (2026-12-21)

**Context.**

- **Origin:** one of the two quant notes behind Phase 17 (ADR-090) names the favorite–longshot bias as the commonest mispricing in betting markets, where longshots are overpriced and favorites underpriced.
- **What MarketScope assumed:** the fair-value engine devigs with Shin (MS-053). Shin assumes that margin sits more heavily on the longshot, but MarketScope had never checked whether NFL closing prices are calibrated across the range.

**Decision and result.** Addendum Y was pre-registered and merged (#135) before any price was joined to a result. The runner (`run_longshot.py`) was committed before its first run.

- **Y1 calibration slope** (logistic, home win on logit of Shin's probability; 1 means calibrated):
  - 1.030 in 2016–22 (1,895 games; season-block 0.947 to 1.118): no claim.
  - 1.035 in 2023–26 (1,075 games; week-block 0.879 to 1.215).
  - Discovery made no claim, so confirmation is a second estimate, not a test.
  - Favorites priced at 75% won about 75.5% of the time. Any bias is smaller than the study could detect (a slope change of about 0.18).
- **Descriptive results:**
  - **Devig methods:** Shin and power fit results slightly better than proportional devig in both periods, within noise. Shin stays the engine's method.
  - **Price bands:** the 2016–22 bands that looked mispriced (60–70% favorites short by 5 points, 70–80% over by 4) reversed in 2023–26.
  - **Return at the close:** backing every side priced 30% or less lost 16.6% and 6.9%, against 6.6% and 9.8% at fair prices. That is not a strategy.
  - **Ten 2026 venues** (104 games all priced):
    - slopes 1.02–1.11, each interval about ±0.5;
    - median margins: exchanges 0.5–1.0%, Pinnacle 2.7%, Circa and Bookmaker 3.5%, US retail 4.1–4.3%.
- **Reporting note on the interval:** the seven-season block interval ran narrower than the week-block one. The report notes that a few-block bootstrap tends to run narrow, and that the week-block interval is the cautious reading. The verdict is the same either way. This supports Addendum Y's rule of week-blocks below seven seasons.

**Consequences.**

- **Registry:** Y1 is recorded as run, with no claim (69 registered, 68 run, 13 claims).
- **`/research`:** a Y1 card. The page's study counts are now computed from the card lists, because the hand-written count had gone stale.
- **What it does not say:** "no bias detected" is not "no bias". A slope near 1.03 in both periods is consistent with a small bias that a decade of NFL games cannot resolve. Polymarket joins Y5 if MS-075 is approved.

## ADR-100 — MS-074: locks, middles and best-price hold, descriptive; shopping helps, middles lose (2026-12-21)

**Context.** The sports-pricing note behind Phase 17 (ADR-090) treats cross-venue locks and overlapping lines (middles) as structural mispricings. The Phase 17 plan registered a test of engine-selected middles.

**Decision.**

- **No claim rule.** Before any outcome was read, Addendum Z (#139) dropped the planned test. The frozen engine selected 11 middle pairs in 5 games, 1 of them corroborable, so no powered claim was possible. Testing every candidate would only test the margin, whose sign is known. The trials registry lists Z as not a test.
- **Runner** (`run_middles.py`), committed before its first run:
  - best-price hold on every exact line two or more books quote;
  - locks, with how long both prices stood and whether our collector saw them;
  - middles: retail pairs within 3 points of Pinnacle, each counted once, scored after the tables against results and against the sharp books' same-line close.
- **Correction before the full run.** A 6-game smoke run showed the first runner counted 0.5-point gaps, where one side can at best push. Addendum Z defines a candidate as "both can win", so the code was fixed to require a whole-number result strictly between the lines. Both the fix and the report say so. The addendum's coverage count (3,677 pair-horizons) had included these gaps.

**Result** (209 games, 2026 weeks 1–15):

- **Best-price hold:** about 4.6–4.8% at one book, but 1.9% (moneyline), 2.9% (spreads) and 3.4% (totals) after taking the best price on each side. That is below Pinnacle's own 3.1%.
- **Locks:** 18 lock-times in 13 games, all moneylines, 12 of them involving Bookmaker. Some stood for more than a day, which looks stale. The one lock between two books our collector records was never seen by it. None is verified.
- **Middles:** 814 pairs in 155 games.
  - They landed 4.1% of the time against an 8.2% mean break-even.
  - Return per unit was −2.3% (−5.0% to +0.8%), and value at the sharp same-line close −3.7% (−3.8% to −3.5%).
  - Pairs spanning a key number landed 5.4% of the time and still fell short.
  - The engine selected 13 pairs in 5 games (the dedup key now includes prices); none landed. Seven paired Caesars totals 2–3 points off the market, the dead-market pattern of MS-054.

**Consequences.**

- `/research` gains a card. The site's wording guard bans "lock", so the card says "prices adding to less than 100% across books".
- A second run after week 18 updates the tables. Game pages show "best-price hold" only if it holds then, and only descriptively.
- The teaching point: a middle is worth the sum of its two positions. Shopping for price is real value; overlapping lines are not.

## ADR-093 — Season value and forecast value; player value doesn't replace the QB term (MS-067b) (2026-12-21)

**Context.** The MS-067 QB diagnostics (ADR-091 amendment) found that MS-067's values are forecast-scale and that Tagovailoa's 2025 rank came from an equally weighted three-season window. MS-067b was pre-registered in `ratings/design_ms067b.py` (e1e3d0c) before any value was computed. It gives each player a season value (what he did) and a forecast value (what to expect), and runs the QB test (C3b) that MS-067 promised but never computed. Report: `apps/football/reports/ms067b-player-value.md` (code a55f97f).

**Results.**

- **C3, availability from forecast values: passes the rule, not significant.**
  - Δ margin MAE −0.001 (season blocks −0.094 to +0.079); Δ log loss −0.0008.
  - The weight again moves toward −1: +0.05 in 2019, −0.87 in 2026.
  - The out-of-sample selection kept equal season weights in most seasons (a decay of 0.75 only in 2023–24), so the forecast value is close to MS-067's. Weighting recent seasons more didn't predict the next season better.
- **C3b, the QB term from player value: fails.**
  - Δ margin MAE +0.005. Δ log loss +0.0020 (+0.0004 to +0.0038): worse than v1.2's EPA-based QB term.
  - Its weight has the right sign and grows toward +1 (+0.66 in 2019, +0.88 in 2026), but the existing QB term predicts better.
- **Season value:**
  - **V1, scale:** QB changes moved offenses 2.81× the values' difference (2.50 to 3.20). That's closer than MS-067's 3.69 but still compressed, so the value is published with the slope beside it (no rescaling).
  - **Penalties:** cross-validation on a single season picks unstable penalties per group, e.g. QB between 300 and 10,000 across seasons. Groups aren't comparable within a season: in 2025, tight ends got 1,000 and receivers 10,000, which likely explains tight-end leaders such as Hunter Henry at 1.8 WAR.
  - **V2, year to year:** OL +0.55, QB +0.28, WR +0.25, defense about +0.17. A single season is noisy.
  - **V3:** Mahomes ranks 4th and Tagovailoa 21st of 42 by 2025 season WAR (MS-067's window had them 1st and 2nd). Stafford, Allen, Maye and Mahomes lead at 1.8–2.2 WAR.

**Decision.**

- **ratings-v1.4:** pre-register it from C3 only (v1.2 with the forecast-value availability term; the QB term stays EPA-based), as a live candidate with its own gate. The rule passed twice (MS-067, MS-067b), but the gain is tiny; the forward test decides.
- **On the site:**
  - **Forecast value is the headline number.** It's on the points scale out of sample (ADR-091 amendment).
  - **Season value is shown as a ranking within position**, labeled "relative; compressed about 2.8× for QBs". No cross-position WAR comparisons from it.
- **Not pursued:** rescaling after the fact (not registered), and season penalties chosen one season at a time. A fixed penalty per group, chosen on pooled seasons, would be a new pre-registration if Jack wants a descriptive WAR on the points scale.

**Consequences.** The Tagovailoa artifact is explained and fixed in the season view. Mahomes's forecast value stays modest, because forecasts regress hard. The QB term in the model stays EPA-based.

## ADR-095 — MS-068 confirmed on 2022–24: the line moves toward the model, but only from early openers (Addendum AA) (2026-12-21)

**Context.** MS-068 (ADR-089) found, on 2019–21 and 2026, that the line moves toward the model from the opener and that a line-movement model captures closing-line value. Its 5+ point "edge" bucket returned +26% on 59 bets. Jack chose free opener sources before paying for The Odds API.

- **AusSportsBetting's spreadsheet:** downloaded by Jack; bet365 openers 2018 to February 2025, betr after.
- **ESPN's per-game odds:** one approved pull, about 850 requests; openers from November 2023.

Addendum AA (861b5fa) fixed the sources, a source-eligibility rule, a 2019–21 bridge and a five-claim confirmation family before any 2022–25 outcome was computed. Report: `research/reports/ms068-confirmation.md`, with its run record.

**Sources.**

- The spreadsheet's bet365 seasons 2022–24 are eligible: their closes agree with nflverse's 92–98% of the time, and every game is covered.
- 2025 fails for both sources: betr agrees 57%; ESPN BET 78%, with 68% coverage. So 2025 is left out.
- ESPN's DraftKings "open" in 2026 is about 4 points from the close, most likely its season-long lookahead line. A book's "open" is not one thing.

**Confirmation (2022–24, 854 games; week-clustered bootstrap; Holm across five).**

- **E2, the line moves toward the model:** met. Slope +0.231 (+0.154 to +0.312), positive in each season: 2022 +0.27, 2023 +0.34, 2024 +0.11.
- **D3, line-movement model CLV:** met at every threshold: +0.82 (|prediction| ≥ 0.5), +0.96 (≥ 1.0) and +1.19 points (≥ 1.5).
- **E2-5, return at |edge| ≥ 5:** not met. +7.9% (−11.6% to +27.4%) on 77 bets, underpowered as registered. All opener seasons pooled (descriptive, discovery seasons included): +15.9% (+1.3% to +31.4%) on 136 bets.
- **E1, against the close:** null again, +0.002.

**What the bridge and sensitivities add.**

- On 2019–21, the spreadsheet's bet365 opener shows no move toward the model: +0.010 (−0.050 to +0.077), where Sportsbook Reviews' opener carried MS-068's discovery.
- ESPN BET's opener (2023–25) shows little: +0.055 (−0.003 to +0.120). Its |edge| ≥ 5 return is −19%.
- betr's 2025 opener shows a strong move: +0.38.

So the move toward the model appears when the "opener" is an early, raw number. By the time a mainstream US book posts its weekly line, most of the move has happened.

D3's CLV holds on every source, including the bridge (+0.46 to +1.23). The line-movement model is the robust finding. But CLV is not profit, and early numbers usually carry low limits.

**Decision.**

- **Registry:** E2 and D3-0.5/1.0/1.5 are recorded as confirmed (`confirmed_by: "AA"`; the trials test checks them against the run record), and E2-5 as not confirmed.
- **No sizing:** nothing is called a betting system, and sizing stays off. ADR-096's level-4 rule needs a confirmed return, and E2-5 isn't one.
- **The forward paper test continues.** Its opener is our collector's first quote, which is closer to "early" than ESPN BET's weekly line.
- **The Odds API is still optional.** Pinnacle openers at a fixed lead time would settle the timing question the bridge raised: how early must the opener be for the effect to appear? Jack's call.

## ADR-097 — Season pickers follow the season; past seasons open on their final snapshot (MS-076a) (2026-12-21)

**Context.** Jack, 2026-12-21: switching `/ratings` from 2026 to an earlier season still offered only 2026's weeks. The Season and Week selects were a plain server-rendered GET form, and the week list was built for the season already loaded. Nothing changed until "Show" was pressed, and then the stale week number carried over (2020 with 2026's week 15, rather than 2020's final table). `/projections`, `/matchups` and the team pages copied the same form.

**Decision.**

- One client component, `components/season-week-picker.tsx`, on all four pages. The server passes every season's full week list (`seasonOptions` in `lib/ratings-view.ts`: preseason through the Super Bowl, week 21 before 2021 and week 22 since). Changing the season swaps in that season's weeks and navigates at once. Changing the week navigates too. Other filters (conference, sort) are kept.
- **Default week when switching season:**
  - Ratings, projections and team pages open a past season on its **final snapshot** (after the Super Bowl). This is KenPom's final table and the view the champion highlight (MS-076b) is built for. The current season opens on its latest week.
  - Matchups opens a past season on **Week 1**, because the page browses a schedule. The current season opens on the current week. `resolveMatchupWeek` used to fall back to the current 2026 week even when another season was asked for.
- **Works without JavaScript:** the form sends a hidden `from` (the season it was rendered for). `parseSeasonWeek` drops the week when `season ≠ from`, so the plain form gets the same defaults.
- The synthetic seed gains a finished prior season of rating snapshots (weeks 0–22, labeled synthetic) so e2e can switch seasons.

**Consequences.** The picker no longer offers a week that doesn't exist for the selected season, and URLs stay explicit and shareable (`?season=2020&week=21`). The full week list is ≤ 25 seasons × 23 weeks, small enough to send with every page.

**Amendment (MS-076b, 2026-12-21): the champion highlight.**

- `seasonOutcomes(db, season)` reads the season's final playoff scores from `nfl_games`. The Super Bowl winner is the champion; every other playoff team is named by the round it lost. It returns nothing until the Super Bowl is final, so the season in progress never shows results.
- `/ratings` adds a "Playoffs" column next to W-L, with a ★ Champion badge and an accent bar on the champion's row (text plus color, never color alone). `/projections` shows the same badge beside each team. Team pages say "2025 result: Won the Super Bowl", or "Missed the playoffs".
- **Shown on every week of a finished season**, so you can see where the champion ranked in week 8. A legend on each page says these are results shown for hindsight comparison, and that each table uses only games played by the week shown. Rule 1 holds: the outcome never feeds any rating; it is a label beside one.
- Playoff seeds are not shown yet. nflverse doesn't publish them, and deriving them from the tiebreakers belongs with MS-077.

**Amendment (MS-076c, 2026-12-21): the 2003–15 ratings archive.**

- `ingest ratings-archive` replays the frozen parameters of every live version (no refit) with the filter started in 2002, the first 32-team season, and writes only 2003–15. That's 9,152 snapshots per version, 32 teams every week. Play-callers before 2016 are unknown and count as unchanged, as in the 2012–15 burn-in.
- **The stored 2016+ history is not rewritten.** The daily `ingest ratings` keeps its 2012 burn-in, and `replace_rating_snapshots` now replaces only the seasons its frame covers. That way the daily rebuild never deletes the archive.
- **The seam:** the extended run's 2016+ ratings differ from the stored ones by at most 0.147 AdjEM points in 2016 (mean 0.009). The gap is 0.090 in 2017, 0.037 in 2018 and below 0.002 from 2023. It is almost all special teams, the slowest filter, still shedding the 2012 cold start. The tolerance was set at 0.05 before measuring and raised to 0.2 after. At a season boundary, reversion already moves every team by points, so a 0.15 step is invisible. Rewriting 2016+ instead would change numbers that reports and forward tests already cite.
- **Archive games are results only.** `ingest schedules --seasons 2003-2015` adds them to `nfl_games` (for the champion badges and MS-077). `ingest context` is scoped to 2016+ (`CONTEXT_FROM`), because 33 of the archive's stadiums aren't in the venue catalog and no model reads their context. Without this fix the daily job would have failed. Matchups and every research study are already season-scoped.
- Relocated franchises show under their current names (2007 "Los Angeles Rams" for St. Louis), as the 2012–15 burn-in already does.

**Amendment (MS-076d, 2026-12-21): season projections for the archive.** Jack approved it after MS-077.

- `ingest projections-archive` simulates 2003–15 (2,000 seasons before week 1 and after every regular-season week) from `archive.ArchiveRatings`: the shown version's unit filters replayed from 2002, with its game layer cut to the rating channels.
- **No QB, availability or resting-starter terms.** Snap counts start in 2012 and injury reports in 2009, and the archive's ratings are units-only too. The archive's odds therefore simulate exactly the ratings the archive shows, and `/projections` says so on those seasons. The simulation was backtested on 2016–24, not on the archive. At the end of each regular season it reproduces all 23 real playoff fields 2003–25 (MS-077 D4).
- `replace_season_projections` now replaces only the seasons in its frame, like `replace_rating_snapshots`, so the daily rebuild (2016+) and the archive leave each other alone. This must merge before the archive is written to production.
- Spot checks against MS-077's 10,000-season runs: 2007 NE 53.8% to win the Super Bowl (52.7% there), 2015 CAR 20.5% (20.4%).

## ADR-102 — Polymarket in the research lake as an add-on (MS-075a) (2026-12-21)

**Context.** Phase 17 planned Polymarket as a research-lake venue, gated on a terms check. The check (2026-12-21) read three sources: the Terms of Use (effective 2026-08-11), the developer docs and polymarket.us.

- **No license for our use:** the terms grant none for research or display elsewhere.
- **Automated collection is restricted:** "data mining tools, robots, crawlers" and collecting information "for any unauthorized purpose" are barred. One clause covers data accessed "directly or through an API", and it is aimed at professional data firms.
- **Redistribution:** barred to data distributors without written agreement.
- **US users:** a restricted jurisdiction for trading on the international site.

Jack decided to proceed anyway. More venues serve line shopping, and the lake already holds Kalshi, Novig and ProphetX. He accepts the terms risk.

**Decision.**

- **Source.** Polymarket comes through OddsPapi's free history, which serves it one outcome per call. Polymarket's own API is never called, and no billable request is made.
- **Scope.**
  - Moneylines only. Spreads and totals need one call per handicap per side.
  - Local research only: raw data stays in the gitignored lake, and committed reports carry summaries, never prices.
  - Never on the site or the odds board. Showing it there is a separate decision for Jack, since republishing is what the terms bar most clearly.
- **Storage: a lake add-on.** The files live under `addons/polymarket/`, with their own manifest, dataset ID (content-hashed, like the core) and `verify`.
  - The core files, the core dataset ID and the `entries`/`ladder` views are unchanged, so every frozen study reads the same bytes.
  - New views `entries_all`/`ladder_all` add the add-on books.
  - `lake snapshot` still archives the core only. The add-on is rebuildable from free calls.
- **Fees:** Polymarket's published sports taker fee is 0.05 × p × (1 − p) per share; makers pay nothing.

**Result** (descriptive, no outcomes read; `research/reports/polymarket-coverage.md`):

- **Coverage:** all 209 games, both sides.
- **Agreement:** within a median 0.5 points of Pinnacle's no-vig probability at every horizon, and never more than 3 points away.
- **Margin:** 1.0% before fees, 3.3% after (Kalshi 4.1%, Novig 0.5%).
- **Line shopping:** adding Polymarket left the best-price margin unchanged at 0.5%. After its fee it was the strict best price on at most 1% of sides, because Novig, with no fee, already sets it.

So, for line shopping, the new venue mostly confirms the price rather than improving it. A maker (posting orders rather than taking them) pays no fee; that is execution, which the lake cannot show.

**Consequences.**

- **MS-075b is not registered** (power check, added the same day). On decision-time prices only, a moneyline analogue of K1 finds 985 cases in 186 games. Measured after the fee against Pinnacle's no-vig price at that moment, which the rule could see, they are already worth a median −3.3%, and only 8% are above 0. K1 scores value at Pinnacle's close, which its current price forecasts closely, so the sign is known in advance. Registering the test would add a foregone result to the ledger, the reasoning Addendum Z used. No close or result was read. The runner reproduces the check.
- Polymarket can join MS-073's venue secondaries in a later run.
- If Polymarket's terms change, or it objects, the add-on directory is deleted and nothing else depends on it.

## ADR-101 — Kickoff windows run as a game-day watcher, because GitHub drops scheduled runs (2026-12-21)

**Context.** ADR-084's `kickoff.yml` ran every 10 minutes from GitHub's scheduler. On 2026-12-21 GitHub fired 3 of about 110 of those triggers in 19 hours. Every scheduled workflow lost runs:

- hourly news: 3 of about 19;
- odds collection: 2 of 4;
- postgame: 2.

At that rate most kickoff windows would get no post-inactives estimate: Monday night, four games on Christmas, and the full slate on the 27th. An external scheduler (cron-job.org or Supabase pg_cron calling `workflow_dispatch`) needs a GitHub token stored outside the repo, which is Jack's call.

**Decision.** `kickoff.yml` becomes a game-day watcher that needs no new secret or service:

- **The loop:** one run checks every 10 minutes:
  - which games are due, ready and to be estimated, as ADR-084;
  - whether nflverse has new play-by-play, starting `postgame.yml` when it does.
- **When it stops:** once no kickoff is within 12 hours (`kickoff next`).
- **Handover:** before the job's time limit (about 5.5 hours) it dispatches a fresh run of itself. `workflow_dispatch` is the one event the workflow's own token may trigger.
- **What starts it:** its own crons (twice an hour), `football-data.yml` and `news.yml` (each dispatches it at the end of every run), or a manual dispatch. One trigger firing on a game day is enough.
- **Concurrency:** one watcher at a time; a dispatch while one runs waits, then exits if nothing is near.
- **Caches:** it restores the play-by-play and ratings caches read-only, so estimates don't re-download history.

**Consequences.**

- The kickoff timing no longer depends on GitHub honoring a 10-minute cron.
- A game day now has a runner working for several hours, which is free for a public repository and used only while a kickoff is within 12 hours.
- **Still exposed:** hourly news and the 4-a-day odds collection still lose runs.
- **If GitHub stops firing triggers almost entirely,** the external scheduler (one token, Jack's approval) is the next step.

## ADR-099 — MS-077: the ratings find the champion about as well as any efficiency table; KenPom's pattern comes from counting wins (2026-12-21)

**Context.** Jack (2026-12-21): on KenPom's archive the final #1 is almost always the champion, and he wanted MarketScope Ratings tested thoroughly on the same lens. Jack decided the champion is an evaluation lens only: no rating changes because of it. The study was pre-registered as Addendum AB (#149) before any 2003–15 result, on the new ratings archive (ADR-097 amendment). By the standing power rule it is descriptive: 265 playoff games can't detect the ratings' all-games margin over Elo. Report: `apps/football/reports/champion-lens.md`.

**Results** (ratings-v1.1, 2003–25, 23 champions):

- **End of the regular season, the predictive checkpoint:** the champion ranked #1 2 times, top 3 9 times and top 5 15 times (median 4). Elo had 5 / 11 / 18, SRS 5 / 12 / 17, point differential 5 / 9 / 15. All overlap within their intervals.
- **After the Super Bowl (hindsight):** our #1 was the champion 8 of 23 times and top 5 20 times. Elo's #1 was the champion 17 of 23 times and win percentage's 12. The difference is what each table counts. Elo and records reward the four playoff wins themselves, as KenPom's final table does for six tournament wins. Our ratings measure per-play efficiency and ignore wins (ADR-029), so a champion that won close playoff games barely moves.
- **Every playoff game (265):** ratings 64.9% of winners, Elo 66.0%, SRS 63.4%, market-implied 62.6%, close 63.8%. Ratings vs Elo Δ log loss −0.006 (−0.022 to +0.008). Playoff games behave like regular-season games: no model separates, and the close is best.
- **Pre-playoff bracket odds (the MS-034 simulation; its playoff field matched reality in all 23 seasons):** the eventual champion averaged 13.5% against a uniform 8.0%. Log loss −0.23 vs uniform (−0.57 to +0.15). It was our favorite 4 times and in our top 3 in 12 of 23 seasons. Calibration is reasonable.
- **Diagnostics (exploratory):** in 7 of the 14 seasons where the champion ranked outside the top 3, its last regular-season game was started by someone other than its main QB, for example Denver 2015. Contenders resting starters, or an injured starter returning, can depress late-season ratings.

**Decision.**

- No change to any rating (Jack's rule). The site keeps showing efficiency ratings, with champion badges as hindsight labels (MS-076b).
- **Not adopted:** adding playoff wins or results to the displayed rating to make "final #1 = champion" more frequent. It would make the table descriptive of outcomes rather than predictive, the trade-off KenPom avoids by being clear that its final table includes the tournament.
- **Next candidate, if Jack wants it:** a pre-registered "rested or returning starter" factor. Down-weight a team-game whose starting QB isn't the team's main starter in the final regular-season weeks (point in time from starters), tested on all games by the factor rule. Its base rate among all contenders must be measured first: the 7 of 14 here has no comparison yet.

**Consequences.** The honest answer to "does the model find the champion?": as well as Elo, SRS and point differential before the playoffs, within noise. That's top 5 two times in three, a favorite about once in six. A single-elimination bracket of 12–14 teams keeps it from doing much better. The KenPom-style final table is a hindsight display, and the site labels it that way.

## ADR-105 — ratings-v1.4 fails gate 1: player value doesn't help the full model (2026-12-21)

**Context.** ratings-v1.4 (design_v1_4.py, f24e417) is v1.2 with its four memory-matched availability features replaced by one player-value term, MS-067b's C3. That term passed its rule twice under the rolling-origin protocol, with no significant gain (ADR-091, ADR-093).

- **Frozen values:** `ratings/player_values_v1_4.json` (MS-067b's forecast values 2017–2026, CC-BY-SA 4.0), built from code 3151521.
- **Fit:** the layer was fitted on 2017–22.
- **Report:** `apps/football/reports/ratings-v1.4.md`.

**Result: gate 1 failed.**

- **2023–24, paired against v1.2:** Δ margin MAE +0.113 (+0.016 to +0.214), Δ log loss +0.0050 (−0.0007 to +0.0106). The harness reproduces the fitted layer.
- **Reported, labeled:** 2025 +0.008 and 2026 to date +0.104.
- **The fitted value weight is −0.59,** the same as C3's 2023 weight, so the feature matches the study's.

**Why it can differ from C3 (not tested).**

- C3 refitted v1.2's other weights jointly with the value term for each test season, on seasons up to the one before. v1.4's layer is frozen on 2017–22.
- v1.4 drops 2016 from the fit, and its home weight falls from +0.27 to +0.07.
- The full model loses what the component gained, as with ratings-v1.3 (ADR-087).

**Decision.**

- ratings-v1.4 is a published null. Its params and simulation files are removed and it isn't run live. The code and the frozen values stay, as with v1.3.
- v1.2 remains the live candidate. No further player-value version is pre-registered now: two rule-passes without significance, then a failed gate, is the honest summary.
- The frozen values remain useful for the site's player-value pages (forecast value per player), which don't depend on the model using them.

## ADR-106 — Exchange line moves kept every 15 minutes; the full history archived first (MS-090) (2026-12-21)

**Context.** Production reached 452 MB of the Supabase free plan's 500 MB, growing by roughly 25 MB a week. `line_moves` was 260 MB of it, and 73% of its rows (925,806 of 1.26 million) were Novig, ProphetX and Kalshi, whose top of book changes all day. Phase 19 adds more books, so the space is needed.

**Decision.**

- **One exchange row per 15 minutes,** per game, book and market: the last change in each step, at its real time (`thinToGrid`; steps count from the Unix epoch). The nightly import applies it to new games. `thin:exchange-moves` applies the same rule to stored rows, and only reports unless `--apply` is given. Every other book keeps every change.
- **Archive before deleting.** MS-051 (ADR-060) read every exchange change from this table, and its reports can be reproduced only from those rows.
  - They are exported to a gitignored Parquet file, `line-moves-exchanges-20261221T231250Z.parquet`: 925,806 rows, sha256 `b582e7281b377b40716a56159c32a188d866032c64ff1d09550e2ca97a497ba5`.
  - `run_exchanges --exchange-moves FILE` reads it. `lake.archive_moves verify` rebuilds the confirmation input from it and gets the hash in the committed run record (604,671 rows). Discovery (232,536 rows) predates run records, so there is no recorded hash to compare.
- **Rehearsed** on a restored copy: 371 MB to 252 MB, with an identical checksum over all other books' rows.
- **`/data` shows the database size** and warns from 80% of the plan's limit.
- **Applied to production on 2026-12-22 UTC,** with Jack's approval: 712,595 rows deleted and 213,211 exchange rows kept. The archive matched production row for row first, and a checksum over all other books' rows was identical before and after. The database went from 452 MB to 284 MB.
  - The archive is also in the private `lake-snapshots` bucket, under `archives/`, checked by downloading it again.
  - `REINDEX` ran before `VACUUM FULL`. A full rewrite needs room for a second copy, and doing it first could have passed 500 MB, where Supabase makes the database read-only.

**Consequences.**

- The replay page still draws the exchanges, in 15-minute steps. Questions about exchange prices within a step need the research lake or the archive.
- Rerunning MS-051 without the archive would silently use thinned rows, so its docstring and `--exchange-moves` say so.

**Alternatives rejected.**

- **Dropping exchange rows entirely:** the replay page would lose them, for about 35 MB more.
- **Supabase Pro ($25 a month):** not needed yet; it stays the fallback.

## ADR-121 — The value finder: owner-only, and it shows exactly the rule being tested (MS-095) (2026-12-21)

**Context.** Jack wants one place that says which available prices are better than fair. ADR-108 allows that on his own account. MS-094's rule is unproven: it scored well on the history feed, but few of those prices could be confirmed.

**Decision.**

- **A third odds view, `/nfl?view=value`.** It checks `currentOwnerId()` itself. Members get no link and a "not found" page; a browser test signs in as a member to prove it.
- **The rules are Addendum AD's.** Fair price: Pinnacle's Shin no-vig price at the same exact line in the same snapshot. A price is flagged at 1% to 10% value, −200 to +200, with both books recently updated. Over 10% is shown as a probable error. The page and the forward test therefore can't drift apart. The page also shows exchanges, after fees and labeled as outside the test, and it follows the book filter.
- **Stakes** are a quarter of Kelly at half the measured value, capped at 0.5% of bankroll until the rule is confirmed. The best of many prices is partly luck, so the full measured value isn't trusted.
- **Old prices show no stake.** Past 30 minutes the page says to recheck.
- **The evidence comes first:** the warning that the rule is unproven sits above the results.
- **The bonus calculator (`/portfolio/bonuses`)** is arithmetic, not a forecast: it hedges a bonus bet, a refunded first bet or a profit boost at another of Jack's books, at the same exact line, so the profit is the same whoever wins. Books without live prices (bet365, Fanatics, Caesars) take typed prices.
- **The game brief** on `/nfl/games/[id]` gathers what the site already knows about one game: value at My books, line movement since we first saw it, the model estimate, absences, the forecast, system positions and logged bets. It adds no new claims, and it streams in separately so other accounts don't wait for it.

**Consequences.** With snapshots about six hours apart, most visits will show leads to check and no stakes. A manual refresh fixes that, but needs the Odds API key as a hosting secret, which Jack must approve.

## ADR-124 — Teasers are tracked as placeable two-leg tickets, and the reader picks the price (MS-102) (2026-12-22)

**Context.** Wong teasers were stored as single legs and paired after the fact, in kickoff order within each week, at an assumed −125. Some pairs could never have been bet: the partner's line was read hours or days after the first game had started. The page also listed each leg as if it were a bet at −125. A teaser is one bet on two legs.

**Decision.**

- **`paper_teasers` holds one row per ticket.** Both legs come from the same book's prices in the same snapshot, before the earlier game starts. Placement cannot change after it is written, as in ADR-056.
- **Pairing:** at each snapshot, legs whose games start before the next scheduled snapshot pair in kickoff order. A leg left over pairs with the week's next qualifying leg. With no partner there is no bet.
- **The price is the reader's choice** (−110 to −140, default −125), because no odds feed carries teaser prices. The page lists each Arizona book's published price with its source and date.
- **A push returns the stake,** as DraftKings, FanDuel and Hard Rock publish. The 2016–25 backtest counted a push as a loss, which is stricter; its results are unchanged.
- **Single legs stay in `paper_positions`** for the leg win rate and closing-line value, and are no longer shown as bets.

**Consequences.** Finished weeks were rebuilt once by the same rule and are labeled reconstructed. At −125 the main system stands at 12–11, −1.4 units. The price matters more than the variant: a 75.7% leg rate returns about +4% at −120 and loses about 1% at −135, the price in DraftKings' own published rules.

## ADR-125 — This week's picks: owner-only, ordered by price, never by how many systems agree (MS-104) (2026-12-22)

**Context.** Jack wants the systems, models and multi-book prices to point at value in the coming games. No system has a proven profit, and many share the same facts, so several agreeing is not independent evidence.

**Decision.**

- **`system_picks` holds what each rule selects now.** It is a preview, rewritten on every collection. The immutable record is still the position placed before kickoff.
- **The board is ordered by value:** the best price at My books against Pinnacle's no-vig price at the same line and moment, using the value finder's code. It names the systems on each side but shows no score or stake for agreement.
- **Owner only** (ADR-108), checked on the server where the data is read.
- **Every system has a plain description** (`lib/systems-guide.ts`): what it picks, why it might work and what the tests found, with numbers taken from the generated reports.

**Consequences.** Most weeks the board will say that no pick beats the fair price. That is the expected answer on main lines.

## ADR-123 — Check the history feed's prop prices with free live snapshots before paying (MS-096) (2026-12-21)

**Context.** Crossed prop prices met their registered rule on OddsPapi's history (Addendum AE), but most crossed main-line prices in that feed could not be confirmed. The $59 plan would only make sense if the prop prices are real. The free plan of The Odds API serves receptions props for one game at 1 credit.

**Decision.** The scheduled collection stores one receptions response per game within 9 hours of kickoff (`collect:props`, Addendum AF).

- **Raw only:** the response stays in `ingestion_payloads`. Nothing becomes an odds observation, so no page, signal or study can read it by accident.
- **Its own run type, `props`:** the board's freshness and the health page read only `live` runs. Credits still count toward the month.
- **The odds runs come first:** a props request is refused if it would use credits the month's remaining scheduled runs need. That leaves about 28 in a 31-day month.
- **A failure never fails the odds job.**

**Consequences.** About 16 credits a week. The check needs 30 finished games, so it can run in January. The paid plan waits for it.

## ADR-120 — Pinnacle joins the live feed as a reference, in Hard Rock Arizona's empty slot (MS-094) (2026-12-21)

**Context.** MS-094's crossed-price rule met its registered bar on the history feed (+3.3% per unit), but only 1 of 6 checkable prices also appears in our own snapshots. The next test needs prices we collect ourselves on both sides: the Arizona book and the sharp book. Our live feed had no sharp book. `hardrockbet_az` has never returned a quote, and ADR-107 named its slot the first to reuse.

**Decision.**

- **The live request swaps `hardrockbet_az` for `pinnacle`.** Still ten keys and 3 credits. A one-credit probe on 2026-12-21 found Pinnacle on 15 of 17 games and Hard Rock Arizona on none. Hard Rock's board column is unchanged: it has always shown the multi-state feed.
- **Pinnacle is a reference, never a book to bet.** It stays out of the board, Line Shop, My books and the consensus.
- **Existing definitions keep their inputs.** The v1 signals and the study loaders include Pinnacle's imported quotes, so its live quotes (source `the-odds-api`) are filtered out where they read the database.

**Consequences.** From the first run after this merges, each snapshot holds a sharp no-vig price at the same moment as the Arizona prices. That is what MS-095's +EV finder needs. Six hours between snapshots is still too slow to act on without a refresh.

## ADR-107 — More books in the live feed; the consensus stays the original five (MS-091) (2026-12-21)

**Context.** Caesars showed 0% live coverage: its feed key (`williamhill_us`) needs a paid Odds API plan, so it used a request slot and returned nothing. A request costs 3 credits for up to ten books, and we sent six. Jack wants every book he can use in Arizona for line shopping.

**Decision.**

- **Live feed:** Caesars' key is dropped. theScore Bet (`espnbet`), BetRivers, Bally Bet, Kalshi and ProphetX are added, for ten keys at the same 3 credits. A live run on 2026-12-21 returned the first three for all 17 listed games and the exchanges for 16. Caesars' history still comes from OddsPapi.
- **The consensus and signals are frozen on the five board books** (`BOARD_BOOKS`; a test pins them). The added books (`SHOPPING_BOOKS`) are for comparison and coverage only. Three places read every stored book and are now guarded:
  - `computeSignals` ignores them, per-book signals included.
  - `buildEventBoard` reads only its own feeds, also when finding the newest snapshot.
  - The research snapshot loaders are pinned to the board feeds and Pinnacle, which are all the books stored before this change. Registered studies keep their exact inputs.
- **`/data` separates "not posted yet" from "missing".** A book is judged from its first quote for a game. BetMGM's 57% average was mostly games it hadn't opened yet, not lost data. A new table shows each book by time to kickoff, for each market, and says which books the plan can't provide.
- **2026 history** for bet365, Fanatics, theScore, BetRivers, Bally Bet, BetMGM, Desert Diamond and Betfred goes into the research lake as the `arizona` add-on. The core dataset ID is unchanged.
- **Arizona status** comes from news and review sites, because the Department of Gaming's operator list couldn't be read. It is labeled as reported, never as official.

**Consequences.**

- BetRivers, Bally Bet and Desert Diamond appear to share an odds supplier. Studies must not count them as independent prices.
- Polymarket US is left out for now. Its live key works, but the ten slots are full, and one game's history is about half a gigabyte to download.
- No Hard Rock Arizona (`hardrockbet_az`) quote has been stored since October. Its slot is the first to reuse.

## ADR-103 — MS-078: the rating filters already treat backup-QB games about right (2026-12-21)

**Context.** MS-077's diagnostics (ADR-099) suggested that games started by someone other than the main QB, through rest or injury, might drag a contender's rating. Jack said yes to testing it as a factor. The exposure base rate was measured first and weakened the lead: 30% of champions and 27% of playoff teams ended the regular season with a different starter. The design was pre-registered in `ratings/design_ms078.py` (#156) before any computation. Report: `apps/football/reports/ms078-backup-qb.md`.

**Results** (rolling origin 2019–26, 2,183 games, against ratings-v1.1 refitted the same way):

- **Exposure:** 15.9% of 2016–26 team-games (K1, any start by someone other than the established QB); 2.1% in the last two regular-season weeks (K2).
- **K1:** the filters' likelihood chose no down-weighting (KAPPA 1) in all eight test seasons. A backup's game is as informative about the team as any other: injuries and QB changes often last, and the QB layer already adjusts the game estimate when the starter returns. K1 is identical to ratings-v1.1. It passes the rule only trivially, so there is nothing to carry forward.
- **K2:** KAPPA 1.5 in six of eight seasons. Δ margin MAE −0.0029 (−0.0069 to +0.0010), Δ log loss −0.0002 (−0.0005 to +0.0001). It passes the rule (both at most 0) but isn't significant (Holm p 0.30). Without 2025–26: −0.0044 (−0.0084 to −0.0008), Holm p 0.066. The effect is a tenth of the 0.035 the design could detect.
- **The champion lens:** under K2 the end-of-regular-season champion ranks barely move (2017 PHI 4 → 3, 2024 PHI 5 → 6). Top 3 goes from 4 to 5 of 10 seasons; #1 is unchanged.

**Decision.**

- No change to the displayed rating.
- K2 is eligible for a future pre-registered ratings version, as MS-064 and MS-065 were for v1.2. It should be bundled only with other changes, because on its own it is too small to see.
- The champion-lens question is closed for now: rested or backup QBs don't explain why our end-of-season #1 differs from the champion. The NFL bracket's noise and the filter's deliberately slow learning (ADR-099) do.

**Consequences.** The ledger counts MS-078 as two candidates, one kept (K2). K1 is counted as not kept even though it ties the rule, because it chose the reference itself.

## ADR-108 — An owner role, My books, and personal bet views (MS-092; amends ADR-051 and ADR-096) (2026-12-21)

**Context.** Jack wants to shop every available book, see just his own, and use the research on his own bets. ADR-051 and ADR-096 ban recommendations and real stake sizes everywhere on the site. Those rules protect a public portfolio project with invited readers. They don't need to bind Jack's own account.

**Decision** (approved by Jack with the Phase 19 plan).

- **Owner role.** `auth_users.role` is `member` or `owner`. Only the account CLI sets it (`users set-role`). Better Auth doesn't know the column, so no endpoint can write it (tested). `currentOwnerId()` reads it from the database on every call, so a change applies at once.
- **What changes for the owner only:** pages may show bets worth considering, suggested stakes and his real bets. Each one carries its evidence level, quote age and "estimate" label. A price older than 30 minutes is marked for rechecking and never shows a stake.
- **What doesn't change:** members and any public view get analysis only. ADR-051's wording rules and ADR-096's level-4 rule for published sizing still hold there. Every page, action and query with personal data checks the owner on the server.
- **`user_books`** records which books are registered, limited or not wanted. Until any is marked, My books means the five board books.
- **`/shop`** (every signed-in account) shows the best price at each exact line from the newest snapshot, with the margin the two best prices still leave. Exchanges rank after fees (`decimalAfterFees`, the Addendum K rules), assuming posted prices are before fees, because The Odds API doesn't say. The My books view is the owner's.

**Consequences.**

- `/shop` states prices, not value: the best price can still be a bad bet. Value needs a fair price, which comes with MS-095.
- The manual refresh button is deferred. The site would need the Odds API key as a new hosting secret, which needs Jack's approval. The credit cap stays at 400 until then.

## ADR-109 — The portfolio at any book's price, and a log of real bets (MS-093) (2026-12-21)

**Context.** All 244 live paper positions were at DraftKings, because the job prefers Caesars and the live feed doesn't have it. Jack wants to see what line shopping is worth, and to record his own bets.

**Decision.**

- **No new table for prices.** The plan had one row per book stored with each position. It isn't needed: a position records when its quote was observed, and every book in that snapshot is already in `odds_observations`. `listPaperPositionQuotes` reads them back. Caesars comes from `line_moves`: the line standing at that moment, or nothing while it was off the board. Positions stay immutable, nothing is stored twice, and no later price can leak in.
- **`/portfolio` price selector:** as recorded, best of any book, best of My books (owner), or one book. "Best" compares only the recorded line, after exchange fees. One book uses its own line, regraded against the final score, and CLV moves with it. The recorded view is unchanged.
- **The comparison table** gives each choice's units next to the recorded units over the same positions. Rows with different counts can't be ranked against each other.
- **Wong teasers never change.** We have no teaser prices by book; MS-094 tests that.
- **`user_bets`** (owner only, at `/portfolio/bets`): game, side, line, odds, book, stake, bonus bet and strategy. Every query takes the user's id. Results are worked out when the page loads, so nothing needs a grading job. Bonus winnings are kept apart from the return. CLV uses the nflverse close, in points.

**Fixed on the way.** ADR-089's 12-hour rule also removed all 279 reconstructed positions from the summaries, so the Reconstructed view was empty. The rule now applies to live positions only, as it was written.

**Consequences.**

- The five new books have prices only for positions placed from 2026-12-22 UTC. Their earlier history is in the research lake, and stays unread until MS-094 is registered.
- Snapshots behind paper positions must be kept: deleting old `odds_observations` would remove these comparisons.

## ADR-110 — The web app uses node-postgres; queries and requests have time limits (MS-097) (2026-12-21)

**Context.** The site hung often. In one 55-minute window of production logs, 16 of 18 error records were requests killed after 300 seconds, on pages whose normal response takes 10–500 ms.

**Cause.** postgres.js pipelines: it starts the next query on a connection before the last one has answered. Supabase's transaction pooler can hand the server connection to another client between the two, so the rest of a query reaches a connection that never saw its start, and no answer ever comes. The site ran one connection per instance, so one stuck query blocked every later request there too.

Reproduced against production with constant `SELECT`s, a query without parameters started together with queries with them:

| Setup                                            | Result                                                 |
| ------------------------------------------------ | ------------------------------------------------------ |
| postgres.js, transaction pooler, one connection  | hung on the first page load, 3 of 3 runs               |
| Same, only queries with parameters               | 60 of 60 fine                                          |
| Same, session pooler (port 5432)                 | 60 of 60 fine                                          |
| postgres.js with pipelining off (`max_pipeline`) | fine, but transactions fail (`UNSAFE_TRANSACTION`)     |
| node-postgres, transaction pooler, 4 connections | 72 of 72 page loads fine, with transactions and errors |

**Decision.**

- **The web app uses node-postgres** (`createPooledDb`, `packages/db/src/client-pooled.ts`): one query at a time per connection, four connections per instance. It returns the same `Database` type, and `execute()` still returns rows, so no query changed. The collector and scripts keep postgres.js (`createDb`) on the session pooler, where pipelining is safe.
- **Time limits:** 5 s to get a connection, 10 s for a query, 30 s for a request (Vercel's default is 300 s). A connection whose query timed out is closed, never reused.
- **Failures say so.** Timeouts show the "database didn't answer" notice, and any other page error gets a "Try again" button. If the proxy can't check the session it answers 503: never "signed out", and never through.
- **Logs:** queries over 1 s are logged by statement, without parameters. Better Auth's default logger printed the session token when a session lookup failed, so it now goes through `describeError()`.

**Rejected.** `max_pipeline: 0` (breaks transactions, undocumented). The session pooler for the site (its few connections are shared with the jobs).

**Consequences.**

- Local Postgres and CI have no pooler, so they can't catch this. Run `pnpm --filter @marketscope/db pool-check` against production after any change to the client. It only selects constants.
- The query suites run on both drivers.
- `pg` and `@types/pg` are also listed in the web app and the collector, only so that pnpm installs one copy of Drizzle.

**Amendment (MS-098, 2026-12-21): less work per page view.**

- **Links don't prefetch.** Every page is rendered on demand, so prefetching ran the target page's server code for each link that scrolled into view: `/players/[id]` got 253 requests in one minute from one visitor. Links go through `AppLink`; a lint rule blocks importing `next/link` directly. `loading.tsx` skeletons give an instant response to a click. Pages with detail pages below them keep theirs in a route group, so a missing game still returns a real 404.
- **Lookups use the primary key.** `ratingVersion` read all 50,592 snapshot rows on every football page to choose a name. `ratingFreshness` did much the same. The newest week's time is now the rebuild time, which also fixes the date shown: it had been the time the 2003–15 archive was written.
- **Caching rule.** Cache only heavy reads that hold no prices, nothing personal and no model estimates, under a key that changes when the data does. Today that is the two `/data` coverage queries, keyed by the newest import and the hour. Fast queries aren't cached.
- **The session is read once per page render** (`currentSession`). The owner role is still read from the database on every call (ADR-108).

## ADR-111 — Five tabs; the odds board and best prices are one page (MS-099) (2026-12-21)

**Context.** The header had 14 links with no grouping, and the Odds Board and Line Shop showed the same games with two near-identical filter forms.

**Decision** (Jack chose the grouping, the default view and the depth).

| Tab       | Sections                                              |
| --------- | ----------------------------------------------------- |
| Odds      | Board, Best price, Replay                             |
| Matchups  |                                                       |
| Ratings   | Ratings, Projections, Players                         |
| Portfolio |                                                       |
| Research  | Studies, Systems, Signals, ML Lab, Methods, Scorecard |

- **`lib/navigation.ts` is the one list** of tabs and sections. Detail pages say which section they belong to there, so a team page highlights Ratings. Data coverage is linked in the footer.
- **`/nfl` has two views.** It opens on the board; `?view=price` is the former Line Shop. Each view loads only its own data. Switching keeps team, market and dates. It doesn't keep books, because the board stays the original five (ADR-107) and Best price covers every book we collect.
- **No address breaks.** `/shop` redirects with its filters; every other page keeps its address.
- **Research pages stay separate** under one section bar. Nothing was rewritten.

**Consequences.** MS-095's owner-only view goes in as a third odds view, with its own `currentOwnerId()` check (ADR-108). The section bar is outside `<main>`, so "Skip to main content" skips it too.

## ADR-112 — The ratings and projections jobs write only the seasons that changed (MS-101) (2026-12-21)

**Context.** Each run rebuilt every season since 2016 and rewrote all of it, several times a day, although usually only the current season had changed. It was the largest load by total time on a small database that also serves the site.

**Decision.** The jobs still rebuild every season. Before writing, `_replace_changed_seasons` (`store.py`) reads the stored rows and rewrites only the seasons whose content differs.

- **By content, never by cause.** Asking "did the parameters change?" would miss a corrected input or changed code and leave stale rows. Comparing rows can't.
- **Numbers within 1e-9 count as equal.** Rebuilding finished seasons on another CPU moves ratings by up to 1e-13. A rank can still flip on a tie; that season is then rewritten.
- **As before:** one transaction, seasons outside the built range are kept (the 2003–15 archive), and a season inside the range that is no longer built is deleted.

**Consequences.**

- `computed_at` is now when a season's rows last changed, so "Updated" on the ratings pages is the last time the numbers changed. `rows_upserted` on `/data` is the rows really written.
- **Found while testing: nflverse has revised past play-by-play.** Files downloaded today have different EPA for nearly every play since 2012 (mean change 0.15–0.21 per play in the four seasons measured, correlation about 0.99) from those downloaded on 2026-10-18. Projections built from today's files differ from production's in every past season, by up to 1.4 points of team strength. Production still uses the October files because the Actions cache (`football-v3-…`) keeps them, and the frozen parameters were fit on them. If that cache were lost, the next run would change every rating with no code change. The likely cause is nflfastR 7.0.0 (2026-12-13), which rebuilt the expected-points model; its release notes say not to mix its data with older data. Our 2026 file, downloaded again on every run, probably already uses it (not confirmed). Whether to pin the files or adopt the revision is a ratings decision, not made here.

## ADR-122 — Pre-nflfastR 7.0 play-by-play pinned; 2026 already runs on the new EPA (2026-12-22)

**Context.** nflfastR 7.0.0 (2026-12-13) rebuilt the expected points, win probability and expected dropback models, and nflverse republished past play-by-play. Its notes ask users not to mix 7.0 data with older data.

- ratings-v1, v1.1 and v1.2 were fitted on the pre-7.0 files our cache downloaded on 2026-10-18 (ADR-112 found the difference).
- Production's past seasons still reproduce exactly, but only because GitHub's Actions cache kept those files. An eviction would have silently rebuilt history from the new EPA under parameters fitted on the old.

**Pin (done).**

- **Where:** 2012–25 are pinned by sha256 in `apps/football/src/marketscope_football/pbp_pins.json`. The files are in the private bucket (`lake-snapshots/pbp/nflfastr-pre7/`), and a restore from the bucket round-trips and verifies.
- **The guard:** `pbp.load_season` reads a pinned season only from a file with its exact hash. It never downloads or refreshes one, and stops with `PinnedSeasonError` otherwise.
- **Commands:** `python -m marketscope_football.pbp ensure|verify|restore|upload`. `football-data.yml` checks them first; `pbp-check.yml` (manual) shows what the Actions cache holds. On 2026-12-22 it held exactly the pinned files.
- **Not automatic:** restoring from the bucket inside Actions would need the storage key as a repo secret (Jack's approval). Without it, an eviction fails loudly and the restore is run by hand. _Replaced by the amendment below._

**Amendment (2026-12-27): the jobs restore the files themselves, from a public release.** Jack approved publishing them.

- **Why not the key:** it's the Supabase project's secret key, far more access than 14 files need. And a restore "by hand" couldn't have worked, because files on a laptop can't be put into the Actions cache.
- **What:** the 14 files and their checksums are attached to the GitHub release `pbp-nflfastr-pre7`. They hold only nflverse play-by-play columns, which CC BY 4.0 allows sharing with credit.
- **How:** `pbp ensure` runs first in `football-data.yml`, `postgame.yml` and `kickoff.yml`. It downloads only missing files, and checks each against its pin before writing it. A file that is there but different still stops the run.
- **Test:** `pbp-check.yml` (manual) throws the runner's copies away and restores all 14 from the release.

**2026 is already on the new EPA.** The current season is re-downloaded every run.

- **The comparison:** the 2026-10-22 backup (weeks 1–6, pre-7.0) against production now (the same 186 team-games, the same code version, identical play counts).
- **League:** EPA per play +0.013 and rushing +0.048, so runs are valued more.
- **Teams:** the team-level shift runs from −0.023 to +0.051.
- **Spread:** the sd of team EPA per play narrows from 0.101 to 0.084 (17%), while rank order holds (0.993).

So since about 2026-12-17 every live estimate combines 2026 ratings on the new EPA with filters, priors and game layers fitted on the old. Gaps between teams are likely understated.

**Decision (Jack, 2026-12-22): new versions on the new EPA, option (b).**

- **The rule:** history is never rebuilt under existing version names. The pinned files keep v1, v1.1 and v1.2 reproducible.
- **Recorded rows:** the forward-test rows already made stay as recorded (immutable). Each version's report labels 2026 estimates made after 2026-12-17 as built on mixed EPA.
- **Next:** a re-estimation on the 7.0 files, pre-registered as "same design, every parameter re-fitted". The plan is in the pre-registration.

## ADR-126 — ratings-v3: v1.2 re-fitted on the new EPA keeps its accuracy, but misses the bound against v1.1 in 2026, so it's a live candidate (2026-12-22)

**Context.** nflfastR 7.0 changed EPA for every season (ADR-122). Jack chose new versions on the new data (option b), fitted now, judged on history with retrospective 2026 as the check. The design is pre-registered in `ratings/design_v3.py` (3539d89): v1.2's design exactly, every value re-fitted by its own procedure on 2016–22. It's named v3 because ratings-v2 is MS-039's unadopted model (ADR-050).

- **Code:** af0f2cf, with refinement added in d176cd5 before any score (main's commits; the run itself cited their pre-rebase twins d93e87b and 50eb022, with identical code).
- **Report:** `apps/football/reports/ratings-v3.md`, with two validation records.

**How it was run.**

- **One build per process:** `MARKETSCOPE_PBP_BUILD=7` gives play-by-play and its derived caches their own folders (`.cache/pbp7`, `.cache/ratings7`). Each version declares its build, and `build_model` refuses a mismatch.
- **The fit (709 s):** the first maximum-likelihood pass stopped at the iteration limit on pass, rush and success. They were refined as `ratings.fit --refine` does, and the likelihoods barely moved. All six channels converged, and the harness reproduces the layer.
- **Carried over:** v1's feature set and factor names, and the margin distribution's key-number shape (fitted on closing lines, not EPA).

**Result: non-inferior in three of four comparisons.**

| Period       | Against | Δ margin MAE | Δ log loss |
| ------------ | ------- | ------------ | ---------- |
| 2023–25      | v1.2    | +0.029       | −0.0006    |
| 2023–25      | v1.1    | −0.035       | −0.0043    |
| 2026 to date | v1.2    | +0.042       | +0.0002    |
| 2026 to date | v1.1    | **+0.101**   | +0.0039    |

- **The miss:** the bound is +0.10, and 2026 against v1.1 misses it by 0.001.
- **Season by season:** v3 stays within about ±0.05 of v1.2. So the data change cost little; the 2026 gap to v1.1 is mostly v1.2's design, which trails v1.1 by about 0.06 this season.
- **Weights:** the QB weight roughly doubles (+0.39 to +0.87), plausibly because 7.0 EPA narrows team differences. The other weights are similar.

**Decision (as registered).**

- ratings-v3 is not shown. It runs live as a candidate from the next run:
  - `football-data.yml` runs a 7.0-build predictions step after the main one;
  - the kickoff watcher writes v3's post-inactives estimates beside the others;
  - the Actions cache now holds `.cache/pbp7` and `.cache/ratings7`.
- **Gate 2:** v3 is shown only if it is no worse than the shown version over its first 40 forward games (v1.2's bounds).
- v1.1 stays shown and v1.2 stays a candidate. Their 2026 estimates after about 2026-12-17 mix builds (ADR-122).
- **No exceptions:** the bound isn't relaxed after the fact, even for a 0.001 miss.

## ADR-127 — Player value 2.0: components, sample-size shrinkage and current role pass both rules; the site switches (MS-106) (2026-12-22)

**Context.** Jack reviewed `/players` and found rankings that didn't match the season:

- Jaxson Dart 6th among QBs after 2 games, and Malik Willis 7th;
- Kyren Williams 3rd among RBs after Blake Corum took his snaps;
- backup running backs near the top;
- Alec Pierce shown with 5 games when he'd played 2;
- a blocking tight end low;
- offensive-line ranks that looked like team ranks.

He asked for the same review of the defense. The diagnostics (exploratory, `apps/football/reports/ms106-diagnostics.md`) traced every case to seven defects in MS-067b's forecast value. The worst were:

- raw small-sample box-score rates;
- a blend that ignored how much evidence the old value held;
- a 365-day window for role, games and snaps;
- one EPA plus-minus spreading a quarterback's value across the linemen who always play with him.

MS-106 was pre-registered in `ratings/design_ms106.py` (f2a34e4), with the plan in `docs/PLAYER_VALUE.md` and an AP All-Pro panel 2016–25 kept for validation only.

- **Code:** c30154c (the run cited its pre-rebase twin f9c644a; identical MS-106 code).
- **Report:** `apps/football/reports/ms106-player-value.md`. It was rerun from a clean tree with fresh caches, and identical to the first run.

**Method.**

- **Three component plus-minus models on 2016–25 lineups:**
  - **pressure:** offensive QB, RB, TE and OL against every defender;
  - **passing beyond pressure:** QB, receivers, the targeted receiver, LBs and DBs. Linemen get no passing column: on pass plays they act through pressure;
  - **designed runs:** all 22 players plus the ball carrier.
- **Team-season unit columns** in every model.
- **Penalties per position and role**, chosen once by cross-validation on 2016–18.
- **Penalties charged to the player** (no-play penalties), counted rather than fitted.
- **Every box-score rate is shrunk toward its position mean** by its own split-half reliability.
- **Role and market priors:** draft pick, contract cap share, age, career snaps and last season's share.
- **Three views:** season value (what he did, ranked by WAR); forecast quality (the window value updated by this season); current value (quality × expected plays from recent games).
- **Replacement** comes from actual fill-ins, pooled over seasons.

**Results.**

- **R1, team reconstruction out of sample (rule Δ ≤ 0): passes, not significant.**
  - Pooled Δ MSE of team-game offensive EPA per play is −0.0011 (season blocks −0.0036 to +0.0008), over 3,804 team-games 2020–26.
  - Better in 2020–22 and 2024, slightly worse in 2023, 2025 and 2026.
  - The fitted offense coefficient is about 1.0 every season, against MS-067b's 1.2–1.7, so values are now on the points scale. Defense values remain compressed (coefficient about −1.7).
- **R4, All-Pro panel (rule Δ ≥ 0): passes.**
  - Mean percentile 0.858 against 0.839 (Δ +0.019, −0.001 to +0.037), 472 player-seasons.
  - Better at RB, TE, LB, DB and OL. Worse at DL, and slightly worse at QB.
- **R3, year to year:** QB 0.58 (was 0.20), TE 0.46, WR 0.40, RB 0.32; defense 0.25–0.30, all up. OL fell from 0.53 to 0.33.
- **What cross-validation said about linemen:**
  - Individual offensive linemen get the heaviest penalty in the grid on pressure (30,000) and runs (10,000), while team units stay cheap.
  - Public lineups barely separate one lineman from his linemates, so line value sits mostly in the unit, and individual OL WAR is near zero.
  - Defensive backs are similar in pressure and run defense.
- **κ, the weight on past seasons:** chosen at the grid's floor (0.25) for every position. The selection target is the season value, which leans on that season's box scores, so κ = 0.25 partly reflects that circularity. Reported, not changed.
- **Pressure flag:** the EPA cost of a pressure rises from 0.21 to 0.67 once FTN-sourced lineups (2023+) enter the window. FTN flags pressure differently from NGS, so values are comparable within a window, not across the 2022/23 seam.
- **Role:** expected plays from a 2-game half-life beat the 365-day average (mean error 10.7 against 11.1 snaps on 2016–18).
- **Jack's cases (2026 to date, before → after):**
  - Corum now ranks above Kyren Williams (season 6th against 12th).
  - Estime, Gainwell, Perine and Ray Davis drop out; Ty Johnson and Emmett Johnson fall to the middle.
  - Dart (76 plays) and Pierce (49) are unranked; Willis falls from 7th to 25th.
  - McBride, Bowers and Likely are 1st, 2nd and 4th among TEs; Kraft is 15th.
  - Darnell Washington stays low (34th): blocking isn't separable in public data.
  - Trent Williams 11th, Sewell 23rd, Nelson 47th: individual line value isn't separable either.

**Decision (as registered).**

- **The site switches to MS-106 (MS-107):**
  - the season view (2016–25 from lineups, 2026 to date from box scores) is the default, ranked by WAR;
  - a current view is ranked among players active in one of their team's last three games;
  - player pages show components.
- **The ratings model is untouched.** Any use of these values in a ratings version needs its own pre-registration (ADR-105).
- **The site says plainly** that linemen and defenders are measured least well.

**Consequences.**

- Rankings now follow role and sample size, and quarterback values are on the points scale.
- The two things Jack cared about most on the line can't be fixed with free data: individual linemen, and blocking tight ends. Unit-level line value exists in the model's team columns but isn't published yet.
- The next free lever would be an independent individual line signal. None was found (ESPN's win rates publish top 10s only, SIS's free DataHub can't be downloaded, PFF is paid).

## ADR-128 — The system factory: test every combination against luck, and store only the best (MS-108–110)

**Date:** 2026-12-22. Rules: `research/PREREGISTRATION.md` Addendum AJ. (ADR-127 is player value 2.0's.)

**Problem.** The portfolio followed 10–17 hand-picked systems. Jack asked for hundreds of thousands to be tested. Testing that many by eye guarantees false winners.

**Decision.**

- **Systems are data.** A system is a market, a price source, a time and one to three conditions, with an ID hashed from its definition. One engine (`research/src/marketscope_research/factory/`) scores them all.
- **Luck is simulated, not assumed.** Each game's result is flipped at random, the same way for every system, so overlap between systems is kept. A system passes only where luck would supply at most 10% of the passes.
- **Closing-line trends are a control group.** They should fail. If they ever pass, the engine is suspect.
- **Estimates are shrunk** toward similar systems, because the top of a long list is mostly luck.
- **Postgres keeps the best 1,000 systems per slate** and each run's funnel (`factory_runs`, `factory_systems`, about 1 MB). Every system goes to local Parquet files. Storing each system's bets would exceed the free 500 MB.
- **`/portfolio` is now the factory.** The ten hand-picked systems and the teasers moved to `/portfolio/benchmarks`, unchanged.

**Result of the first run.** 3,651,898 rules made 36,390 distinct systems with enough games. None passed, and neither did the control group. An edge of 5% planted in the real prices was found, so the engine can see one.

**Trade-offs.** The later periods were partly read by an earlier exploratory scan, so only new games can confirm a system. With one season of real prices, an edge under about 3% can't be seen yet.

## ADR-129 — Big Data Bowl data in the model, under a non-commercial license class (MS-113) (2026-12-22)

**Context.** After MS-106 (ADR-127), Jack asked what exactly limits lineman and blocking tight-end values, and how to get past it.

- **The limit is measured.** A regular starting lineman is on the field for 91% of team plays, about 100 plays a season without him (2020–25 lineups).
- **What that does to the model.** Off 100 plays, his on/off EPA has a standard error of about 0.14 per play, against a likely individual effect of 0.01–0.03. Cross-validation therefore pushed individual linemen to the heaviest penalty, and line value sat in the team column.
- **No free source fills the gap.** None attributes a pressure or a run result to a blocker, and public lineups don't say whether a tight end ran a route.

The only free per-blocker labels are the NFL Big Data Bowl releases on Kaggle:

- the 2023 edition: PFF charting on 2021 weeks 1–8 pass plays;
- the 2025 edition: route and block flags and pressure allowed on 2022 weeks 1–9.

Their rules allow non-commercial and academic use. Jack was offered validation only, skipping it, or using it in the model. He chose to **use it in the model** (2026-12-22).

**Decision.**

- **A new license class, `noncommercial`,** in `data_licenses.py` for the two BDB loaders (`bdb_2021_blocking`, `bdb_2022_player_play`).
- **What may use it.** Derived values may feed models and the values shown on the site, attributed "NFL Big Data Bowl (NGS tracking, PFF charting) via Kaggle", while the site stays non-commercial. Today it is invite-only, earns nothing and has no ads.
- **Raw files** stay in Jack's local download (`fixtures/bdb/local/`, gitignored). They are never committed, uploaded or republished; reports show aggregates only.
- **Every derived feature is listed** in `data_licenses.NONCOMMERCIAL_DERIVED`. If the site ever earns money, those features come out and the values are refitted without them.
- **The free signals MS-113 adds beside BDB:**
  - slots and run direction (`depth_slots`, `pbp_direction`), both CC-BY;
  - a Pro Bowl validation panel (`ratings/pro_bowl_2016_2025.csv`), parsed from Wikipedia by `research_only/pro_bowl_build.py`.

**Consequences.**

- MS-113 can learn individual pass protection and the tight-end route/block split from charted plays, and apply them to every season through public features.
- The BDB weeks cover 17 of about 1,000 team-weeks, so they inform priors and calibration, not season values directly.
- Monetizing the site would first require removing these features; the list in code makes that mechanical.

**Alternatives rejected.**

- **Validation only:** cleaner licensing, but Jack preferred using the only charted blocker data in the model.
- **Paid charting** (PFF, SIS): still closed.
- **Hand-copying ESPN player win rates:** top 10s only. ESPN team tables stay a local, validation-only check.

**Amendment (2026-12-22, MS-113 Amendment A): the 2027 edition replaces the withdrawn 2025 edition.**

- **What changed.** Through the Kaggle API, the 2024 and 2025 competitions now hold only a 78-byte README dated 2025-08-14. Their data, including the 2022 `player_play.csv` that MS-113 planned to use, is gone.
- **The replacement.** The 2027 edition (open now, deadline 2027-01-06) publishes Next Gen Stats per player-play for the 2023–25 rookie cohort (510 players) on every snap of the 2023–25 seasons. That includes `pressure_allowed`, `sack_allowed` and `route_ran`. Its rules are the same class: CC BY-NC 4.0, non-commercial use only, no redistribution.
- **Decision.** `bdb_2027_player_play` joins the `noncommercial` class on the same conditions. `bdb_2022_player_play` stays in the code but is no longer used. MS-113's use of it is re-registered in `ratings/design_ms113a.py` before any Big Data Bowl row was read:
  - linemen's labels come from 2021 (PFF) plus 2023–25 (NGS, rookies only);
  - cross-fitting is by source;
  - the tight-end route model uses 2023–25 rookie tight ends;
  - the charted coverage prior is dropped;
  - the protection share comes from 2021 alone.
- **Jack's action.** Accept the 2023 and 2027 competition rules on Kaggle. The downloads are scripted.

## ADR-130 — Player value 3.0 fails team reconstruction and both line rules; the site keeps MS-106 (MS-113) (2026-12-22)

**Context.** After MS-106 (ADR-127), Jack asked what exactly limits individual linemen and blocking tight ends, how to get past it, and what the model's other limits are. MS-113 was pre-registered in `ratings/design_ms113.py` (24343a3) before any value was computed. Two amendments followed, each fixed before the data it changes was used:

- **Amendment A** (`design_ms113a.py`, a018f03): Kaggle withdrew the 2022 Big Data Bowl data, so the 2027 edition replaces it. That edition has NGS charting of the 2023–25 rookie classes, every snap. The charted coverage prior was dropped.
- **Amendment B** (`design_ms113b.py`, 52211de): the 2027 edition has a tight-end row only when he ran a route. The first run gave every tight end a route rate of 1.0 and was stopped before any value was fitted. The rate is now his routes over his on-field dropbacks.

- **Code:** e859e0e.
- **Report:** `apps/football/reports/ms113-player-value.md`, rerun from a clean tree with every MS-113 cache cleared, and identical to the first complete run.

**Method (beyond MS-106).**

- **Directional run blocking:** each designed run is charged to the linemen and tight ends it was aimed at. Slots come from depth charts, and the responsibility matrix was fixed in the design.
- **Charted pass protection:**
  - split-half reliability of pressures allowed sets the individual linemen's penalty (empirical Bayes);
  - a ridge from public features (penalties, the line's pressure rate with and without him, draft, contract, age, slot) gives each lineman a prior mean.
- **Line units** are kept and allocated to linemen by snaps.
- **Tight ends:** a route-rate model splits their value into receiving and blocking.
- **New special-teams component:** kickers, punters and returners.
- **Other limits:** κ chosen against the rest of the season, calibrated forecasts, value intervals, and a garbage-time variant.

**Results.**

| Rule                                                  | MS-113                                        | MS-106 | Verdict                 |
| ----------------------------------------------------- | --------------------------------------------- | ------ | ----------------------- |
| R1 team reconstruction, Δ pooled MSE 2020–26          | +0.00002 (season blocks −0.00011 to +0.00018) | –      | fails (a tie, rule ≤ 0) |
| R4 All-Pro + Pro Bowl percentile (884 player-seasons) | 0.814                                         | 0.814  | passes (Δ +0.000)       |
| O1 OL year-to-year r                                  | 0.28                                          | 0.33   | fails                   |
| O2 OL vs held-out charted pressures, Spearman (293)   | +0.13                                         | +0.28  | fails                   |

- **R1 by season:** better in 2020–22 and 2025, worse in 2023, 2024 and 2026.
- **R4 by group:** OL up (0.763 against 0.753); TE and RB down.
- **Linemen do differ, and the charted labels show it.** Split-half reliability of pressures allowed is 0.65 over 293 lineman-seasons. That implies an individual penalty of 367, against cross-validation's 30,000.
- **The play data can't place that spread on the right linemen.** With the lighter penalty, linemen's values became less stable from year to year and tracked charted pressures worse. MS-106's heavy penalty leaves the work to the box-score and market prior, which already tracks charted protection at 0.28.
- **The limit, restated:** it is identification, not prior variance. A lineman's on-field data is too collinear with his line's to say which lineman the pressures belong to.
- **Run direction carries signal.** Cross-validation gave the directional columns light penalties (OL 100, TE 30, against 30,000 for presence). But it didn't improve team reconstruction.
- **Tight-end route model:** leave-one-out r 0.53 on 45 rookie TE-seasons.
- **Line share:** 70% of charted pressures are charged to linemen.
- **κ** chose the grid floor (0.25) in every season 2020–26 even against the rest of the season. MS-106's floor choice is therefore not an artifact of the circular target.
- **Garbage-time weights** gave R1 Δ +0.00001, so they were not adopted.

**Decision.**

- **The site keeps MS-106.** MS-113 is a published result.
- **Line changes don't ship:** directional blocking, charted protection and allocation.
- **Team line units are not published.** The design allowed them as descriptive, but in MS-113 they are mostly the sum of linemen's individual values from the model that failed O1 and O2.
- **MS-114 and ratings-v4 use MS-106's values.** `value_history.published()` already falls back to MS-106 when R1 or R4 fails.
- **Big Data Bowl data stays local and unused by the site.** `data_licenses.NONCOMMERCIAL_DERIVED` lists the four MS-113 features derived from it: the charted prior, the penalty, the route rate and the protection share.

**Deviations.**

- **Amendments A and B** (above).
- **A player who both kicked and punted** is ranked in his main role (more attempts) only. Without that, the 2026 view had duplicate players.
- **Field goals** are scored as points over MS-066's make-by-distance expectation. The design said "EPA minus expected EPA"; this is the same idea on a scale already validated.

**Consequences.**

- With free and Kaggle data, individual lineman value stays the weakest part of player value. The site's caveat stands.
- A charted per-snap source covering every lineman every season (PFF or SIS, both paid) is the only remaining route. It stays closed unless Jack decides otherwise.
- The rookie-only 2027 charting (156 lineman-seasons) is too narrow to replace it.

## ADR-131 — Absences: the market moves about a third of a point per point of player value after the open, and v1.2 under-prices absences (MS-114) (2026-12-22)

**Context.** Jack (2026-12-22): "a key player like Puka not playing affects the Rams' probability of winning / covering the spread … I believe we can explore this further." MS-114 was pre-registered in `ratings/design_ms114.py` (9d0a647) before any quantity was computed. It ran after MS-113's decision, so it uses the values the site publishes: MS-106's (ADR-130).

- **Code:** 29b4181.
- **Reports:** `research/reports/ms114-absences.md`, rerun from a clean tree with the value history rebuilt, and identical.
- **Lines:** AusSportsBetting openers and closes, with Sportsbook Reviews as a robustness check. Both are local and research only; the report shows aggregates.

**C3, the value history (the shared output).** `ratings/value_history.py` writes one row per team-game and player, 2019–26: `as_of` = kickoff, quality, expected plays, played, and value in points per game above replacement. It uses only games before kickoff and skips unplayed games. The per-team-game missing value and news go to `fixtures/model/local/` (local, values derived from FTN data). The props work can read the same file.

**Results.**

- **C1, how often absences matter.**
  - Half of games (45–62% a season) have a home-minus-away missing value of at least 1 point. 13–27% have at least 3.
  - Against v1.2's close-time margin, the residual falls 0.38 points per point of missing value (SE 0.12, 1,960 games 2019–25). The smallest slope this sample can detect is ±0.32, so the effect is detectable: the "negligible" verdict was a measurement problem, not a fact about football.
  - **Star non-QBs (top 10%):** in the first game a team plays without one, it did 0.75 (home) to 1.26 (away) points worse than v1.2 expected. The away side's interval excludes 0; the home side's doesn't. In later games the effect fades, as v1.2's memory terms catch up.
- **C2, the market's price of a player (rule; Holm over 7, discovery 2019–21, confirmation 2022–25).**
  - **Pooled:** the line moves −0.33 points per point of news after the open in confirmation (season blocks −0.54 to −0.23; games −0.44 to −0.23), and −0.21 in discovery. **Claimed.**
  - **The market's scale is about a third of ours,** and the interval excludes 1.
  - **By group:**
    - claimed for QB (0.31), WR/TE (0.26), DB (0.44) and DL/LB (1.32, where the scale of 1 is inside);
    - not claimed for OL (discovery interval crosses 0) or RB (confirmation crosses 0).
  - **Robustness:** without QBs −0.37, news capped at ±5 −0.36, and Sportsbook Reviews lines 2019–21 −0.37.
  - **2026 (forward, 192 games):** −0.09 pooled.
- **Why "a third" is a lower bound.** The opener is the first posted line, usually after the previous game, so an injury in that game is already in the opener. The study measures news after the open. Exact news times exist only in 2026 (the lake, and the paid history the other session bought), so a timed version is the natural follow-up.
- **C5, mispricing (reported).**
  - **The close:** slope of (actual − close) on missing value −0.17, with an interval that includes 0 (−0.44 to +0.07). The close prices absences about fully on our scale, as R2h found.
  - **The model:** slope of (actual − v1.2) on missing value −0.38 (−0.66 to −0.12). **v1.2 under-prices absences.** Its memory terms by group miss about 0.4 points of margin per point of missing value.
  - In the 741 games with at least 1 point of news, the line moved 0.72 points in the news's direction on average.

**Decision.**

- **The value history is the shared, point-in-time player-value output** (local; rebuild after an MS-106 run).
- **ratings-v4 goes ahead as planned.** C5b says the game model leaves absence value on the table, and the size it suggests is about 0.4 points per point of value, not 1. ratings-v4's pre-registration (`design_v4.py`) will take its prior from these numbers, then face gate 1 against v3.
- **No betting claim follows.** The close already prices absences (C5a), and the news timing isn't known before 2026.

**Accounting.**

- The C2 family (7 slopes, Holm) is pre-registered in a football design file, not in `research/PREREGISTRATION.md`, so it isn't in the trials ledger. Its claims are about the market's scale against our values, not a strategy.
- No deviations from the design. Two fixes were made before the reported run:
  - unplayed 2026 games had been counted as absences;
  - the report's table headers broke the markdown.

## ADR-132 — ratings-v4 fails gate 1: v3's memory terms already carry the absence value (2026-12-22)

**Context.** MS-114's C5b (ADR-131) found v1.2's game residual falls 0.38 points per point of missing player value. ratings-v4 was pre-registered in `ratings/design_v4.py` (f351419) before any v4 parameter was fitted. It is v3 plus one game-layer feature: AVAIL_V4 = home minus away of Σ (p − a) × MS-106 value over non-QBs, kept beside v3's memory terms (v1.4, which replaced them, failed). The layer was refitted jointly on 2016–22.

- **Report:** `apps/football/reports/ratings-v4.md`.
- **Code:** the commit named in the report.
- **Reruns:** the run was repeated twice from clean commits with identical numbers. The first attempt crashed after scoring gate 1, because the walk-forward recorder refuses the held-out 2025 season; the second was rerun to fix a report cell.

**Result: gate 1 failed.**

| Period                   | Δ margin MAE vs v3        | Δ log loss                   | Verdict |
| ------------------------ | ------------------------- | ---------------------------- | ------- |
| 2023–24 (seen by MS-114) | −0.003 (−0.019 to +0.013) | −0.0003 (−0.0012 to +0.0006) | passes  |
| 2026 (never seen)        | +0.030 (−0.004 to +0.066) | +0.0009 (−0.0011 to +0.0029) | fails   |

- **The harness reproduces the fitted layer.** 2025 (seen) is +0.001.
- **Big-absence games** (|AVAIL_V4| ≥ 2 points; 45 in 2023–24 and 2026): Δ MAE +0.05, Δ log loss −0.003. Both are noise.
- **The term's weight is −0.26 with a standard error of 0.42** (t −0.6), the expected sign but not distinguishable from 0.
- **Adding it shrank v3's receiver memory weight from −2.52 to −1.98.** The other memory weights barely moved.

**Why the study and the model disagree.** C5b regressed v1.2's residual on each game's realized missing value, which includes the part v1.2's memory terms carry imperfectly. v4's term weights each absence by its probability and subtracts what the ratings have already learned. On top of v3's memory terms, the extra value-based signal is small: a fraction of a point in a minority of games, against 13 points of noise.

So Jack's intuition holds in the data: absences move results, and an untimed market move of about a third of a point per point of value backs it. But v3 already prices most of it through its memory-matched terms, and a value term doesn't add measurable accuracy.

**Decision.**

- ratings-v4 is a published null, as registered. Its params and simulation files were removed, and it isn't run live.
- The code stays: the `value_v4` spec flag, `value_history.team_terms` and `v4.py`.
- v3 stays the live candidate. The shown version is unchanged.
- **The matchup "if he plays / if he's out" view** uses the shown version's own availability term (ADR-082: never a measure the estimate doesn't use). The player value and the market's typical move (MS-114) are shown beside it, labeled separately.

## ADR-133 — Paid price history, kept locally, with a hard credit cap (MS-115) (2026-12-22)

**Context.** No system in the factory beat luck. The audit (`research/reports/limits-audit.md`) names two main causes: one season of price history, and prices looked at too rarely. Free feeds don't reach before 2026.

**Decision.** Jack will buy one month of The Odds API's $119 plan (5M credits) once the tools are ready, then cancel it. `research/src/marketscope_research/lake/theoddsapi.py` downloads:

- spreads, totals and moneylines every 15 minutes, 2020–25;
- ten player props at six times per game, and team totals, alternates and first halves at three times, 2023–25.

**Rules.**

- **Money:** `fetch` needs an explicit `--cap` on everything ever spent. The most a call can cost is reserved before it is made. A call that costs more than expected stops the run. Jack approved up to 4.4M credits for that month; the scheduled collector's cap stays 400.
- **Cost per call:** ten named books count as one region on live calls. The history docs don't say it, so the first paid call checks it. If it's false, the run stops after that call and the plan is rescaled.
- **Storage:** raw responses and Parquet stay in `fixtures/the-odds-api/local/` (gitignored). Nothing goes to Postgres. The terms allow keeping the data and training models on it, but not republishing it.
- **The 2025 season is sealed.** `load` refuses it until the one registered final test.
- **Two providers are compared first.** A pilot buys one 2026 week that the free feed also covers.

**Update, 2026-12-22 (bought).** A call costs 30 credits, as planned. The paid history matches 99.3% of our own live quotes; the free OddsPapi feed matches 82% of DraftKings' and 93% of FanDuel's, because it is often late (Addendum AK, Amendment 1). Studies that read `line_moves` for retail prices carry that error; conclusions about a retail book's price should be checked on the paid history or our own snapshots. The paid key is separate: the scheduled collector keeps the free key (`ODDS_API_KEY`), and the live checker uses the secret `ODDS_API_KEY_PAID`, so cancelling the plan breaks nothing.

**Trade-offs.** A price that lasts under 15 minutes can be missed; the live checker (MS-117) measures those. Before 2022-09-18 the provider stored decimal odds only, so we request decimal odds for every season.

## ADR-134 — A live checker for the owner, with phone alerts (MS-117) (2026-12-22)

**Context.** Half of the prices better than Pinnacle's are gone within 5 minutes, and our 6-hourly snapshots see 18% of them. Acting on one, or learning how long they last, needs a check about once a minute.

**Decision.** `live-prices.yml` runs `watch:prices`: ten books in one call a minute, 3 credits each, about 130,000 a month. It applies Addendum AK's rule, so what alerts is what the study tests.

- **One rule, two languages.** The TypeScript version must reproduce cases written by the study's Python (`good-price-cases.json`). The line-conversion table comes from the same script; regenerate it each summer.
- **Only better prices are stored.** Every quote would add over a million rows a day to a 500 MB database.
- **Alerts wait 5 minutes.** About three in four prices that last 5 minutes also last an hour. One push per game, market and side a day, at the owner's books, none from 11 pm to 7 am in Arizona.
- **Web Push, not email or SMS.** It is free, needs no account, and the message is encrypted to the phone. iPhones require the site on the Home Screen first. `web-push` is the one new dependency: writing our own encryption would be a mistake.

**Limits on money and access.**

- **Off by default:** it runs only when the repository variable `LIVE_CHECKER` is `on`.
- **Credits:** a free call reads the balance first. It won't start below 5,000 credits, so it can't drain the free plan. It stops at 400,000 a month, and if a check costs more than 3. The collector's 400 cap is separate and unchanged.
- **Owner only:** the page, the actions and the alerts each check the role in the database. No stake is shown.
- **Four files are public:** the manifest, the icons and the service worker, which a phone fetches without cookies. They hold no data.
- **Actions logs are public**, so they carry counts only.

**Trade-offs.** GitHub Actions isn't built for constant loops: a hand-over can lose a minute or two, and a dead run waits up to 30 minutes for the schedule. After a gap of 5 minutes a price's spell is closed as `unwatched`, not assumed to have lasted.

## ADR-135 — A phone layout made with CSS on the same pages; desktop stays pixel-identical (MS-123–125) (2026-12-22)

**Context.** Pages fit a phone without scrolling sideways, but no more than that: the first game was two screens down, prices were cut off inside tables made for 640 px or more, and notes in `title` tooltips never show on an iPhone. Jack will use the site from his Home Screen and wants desktop left exactly as it is.

**Decision.** One set of pages, with phone styles that apply only under 640 px.

- **Where:** Tailwind's `max-sm:` for one-off changes, and `app/phone.css` for shared patterns. That file is one media query, so wider screens never read it.
- **Tables become one of three things:**
  - `phone-books`: the five books side by side, line over price;
  - `phone-cards`: each row is a card, and a cell prints its column name from `data-label`. Used where you act on one row;
  - `phone-sticky`: still a table, with the team or player column frozen. Used where you compare down a column, such as ratings.
- **Filters, introductions and exploratory results** fold up (`PhoneFilters`, `PhoneIntro`, `PhoneMore`), and long pages link to their sections (`PhoneJump`). Labels such as "model estimate", "hypothetical" and the age of a price are never folded away.
- **The Home Screen app** has no reload button. So it refreshes when pulled down, and by itself when reopened after 5 minutes (`components/phone-app.tsx`). A browser tab does neither.
- **Still no offline copy.** The service worker handles notifications only: an old price is worse than no page.

**Alternatives.** Separate phone pages, or choosing a layout from the browser's name, would mean two versions of every page to keep correct. A native app would need an Apple account and a public API, which the odds provider's terms forbid.

**How desktop is protected.** Before each merge, every page of the old and new builds was captured from the same synthetic data with the clock stopped, at 640, 768, 1024 and 1400 px: 144 screenshots, none different by a pixel. The desktop e2e tests passed unedited. `mobile.spec.ts` checks the phone side at 320 to 430 px: nothing cut off or behind the tab bar, controls at least 44 px, 16 px fields and no axe violations.

**Trade-offs.**

- A phone turned sideways is wider than 640 px and gets the desktop tables. That is also the way to see a whole wide table.
  - Amended 2026-12-28 after Jack's testing: a table marked `phone-side` (ratings) gets short names and tighter cells there. The rule asks for a touch screen under 31rem (496 px) tall, so tablets and desktop never match. `touch-nowrap` stops a record such as "10-5" splitting at its dash on touch screens; desktop, where it can also split at some widths, is unchanged.
- iOS reads the status bar setting when the icon is added. After changing it, remove the icon and add it again.
- Class names now carry both layouts. A new table needs one of the three patterns, and `data-label` on its cells if it becomes cards.

## ADR-136 — Good prices fail on 2023–24: no stakes, and the live checker stays off (MS-116) (2026-12-22)

**Context.** The lead behind Phase 24 was that US prices at least 1% better than Pinnacle's, still there minutes later, held about +3% at the close. It came from one season of a free feed.

**Result** (Addendum AK; reports `good-prices-build.md` and `good-prices-check.md`).

| Test                                | Build, 2020–22                        | Check, 2023–24, run once                 | Verdict |
| ----------------------------------- | ------------------------------------- | ---------------------------------------- | ------- |
| AK-1, the rule                      | +1.06% (+0.76 to +1.35), 2,480 prices | −0.43% (−0.82 to −0.05), 1,304 prices    | fails   |
| AK-2, a model that picks among them | –                                     | +0.42% better (−0.43 to +1.27), kept 24% | fails   |

**Decision.**

- **The value finder shows no stakes.** They were allowed "until it passes" (ADR-121). It stays as a price-shopping page and states the result.
- **The live checker stays off** (ADR-134). An alert would point at prices with no shown edge. It can still measure prices that last under 15 minutes, which this history can't show; turning it on is Jack's call.
- **2025 stays sealed.** A failed rule doesn't get another try on it.
- **One lead, not a finding:** prices at least 3% better were worth +1.67% (+0.71 to +2.66) on 2020–22 and +1.23% (+0.04 to +2.41) on 2023–24, about 5 a week. It was one of four cutoffs listed beforehand as never claimed. It may be registered for MS-122's final test; one season holds only about 100 of them, so that test will be weak.

**What was learned.** On 2020–22 the exact-line values disagreed with the converted ones for spreads and totals. Before 2023 there is no alternate line, so an exact price exists only when Pinnacle's own line closed on the bet's number, which selects the bets that moved the wrong way. That is why the check used 2023–24.

## ADR-137 — Player props on 2023–24: the model adds nothing, and prices better than Pinnacle's narrowly miss (MS-120) (2026-12-22)

**Context.** Two 2026 leads came from the free feed: a blend of our player model and the market (+7.2%, 558 bets), and prop prices better than the sharp books' (+2.87% at the close, −4.7% in actual results). Addendum AL tested both on paid 2023–24 prices, once, on actual profit.

**Result** (`research/reports/props-v2.md`).

| Test                                   | Result (95%)              | Sample       | Verdict                       |
| -------------------------------------- | ------------------------- | ------------ | ----------------------------- |
| AL-1, betting the blend                | +0.4% (−2.7 to +3.7)      | 4,876 bets   | inconclusive                  |
| AL-2, the model's weight beside market | +0.022 (−0.073 to +0.122) | 13,426 props | fails                         |
| AL-3, 2% better than Pinnacle's price  | +2.1% (+0.2 to +4.1)      | 7,519 bets   | fails (p 0.032, needed 0.017) |

**What it means.**

- **The player model isn't an edge.** The weight of +0.24 on 2026 did not repeat. The late free feed may have made the market look slower than it was. AG and AH still run once after the last game, unchanged.
- **Expected snaps do improve the projections** (deviance −1.0% to −9.5%), and the market already had that information.
- **AL-3 is the best lead so far, and not a claim.** It missed only because three tests share the error rate.

**Checked afterward on the same data (exploratory).** AL-3 returns +2.0% (0.0 to +4.0) when both quotes were updated within 5 minutes, and +2.1% (−0.7 to +4.9) within 1 minute, so late quotes don't explain it. Between 12 and 1.5 hours before kickoff it returned +3.0% (−0.1 to +6.1). Only 39% of the prices were still there at the next look, hours later.

**Decision.**

- **AL-3 gets one independent retest,** as a single test with its rule unchanged: 2% at Pinnacle's price, first time seen, actual profit. The data would be seasons it hasn't seen (sealed 2025, and 2026 from the paid history). It is registered in MS-122, after MS-119 and MS-121, so that 2025 is opened once for everything.
- **How this fits ADR-136.** A rule whose value was negative gets no retry. This one was positive and missed a correction for multiple tests. The retest stands alone: 2023–24 isn't pooled into it.
- **No stakes and no alerts** come from any of these.

## ADR-138 — Early lines and injury news on exact times: totals narrowly miss, and injury lag is real but rare (MS-119, MS-121) (2026-12-22)

**Context.** Two older leads had weak timing. Lines moved toward our ratings after an opener with no exact time (Addendum AA), and 33 retail prices that lagged injury news in 2026 were worth +5.1% (Addendum I). The paid history has exact times. Addenda AM and AN fixed the rules first, and each test ran once on 2020–24.

**Results** (`research/reports/early-lines.md`, `research/reports/injury-lag.md`). Value is at Pinnacle's close.

| Test                                    | Value (95%)          | Actual profit (95%)    | Bets | Verdict                       |
| --------------------------------------- | -------------------- | ---------------------- | ---- | ----------------------------- |
| AM-1, Monday spreads                    | −0.2% (−1.8 to +1.3) | −4.2% (−18.2 to +10.0) | 173  | fails                         |
| AM-2, Monday totals                     | +1.3% (+0.0 to +2.4) | +0.5% (−10.5 to +11.4) | 290  | fails (p 0.046, needed 0.025) |
| AN-1, a lagging price after injury news | +2.3% (+0.3 to +4.9) | +9.5% (−28.3 to +48.2) | 31   | passes                        |
| AN-2, betting at once on the news       | −2.2% (−2.8 to −1.5) | +1.1% (−9.1 to +11.3)  | 325  | fails                         |

**What it means.**

- **The early-spread lead is mostly gone.** The slope was +0.23 with untimed openers and is +0.01 to +0.06 on Monday at 12:00 UTC. This is the timing problem Jack raised in December: much of the older result was probably movement we couldn't have bet.
- **Our totals carry some information the market lacks on Monday** (slopes +0.15 to +0.30; 1 deal in 100 of the ratings to the wrong games did as well). The size is about the book's cut, so it isn't a system by itself.
- **AN-1 passes its registered rule,** which makes it a finalist for the sealed test and nothing more. At six bets a season, one more season can't confirm it.
- **The injury report isn't news by the time it is filed.** The spread moves 0.03 to 0.05 points in the 6 hours after. Inactives move it 0.15 to 0.18 points within an hour, at US books and Pinnacle alike.

**Checked afterward on the same data (exploratory).** The best Monday under was worth +2.3% (+1.0 to +3.6) in the games the rule chose and −2.7% (−3.4 to −2.0) in the rest, so AM-2 isn't only a tilt toward unders. Assuming last week's quarterback adds nothing to Monday estimates.

**Decision.** AN-1 goes to MS-122. AM-1 and AN-2 are closed. AM-2 can return only as an input to a new registered model, never as the same rule on the same seasons. No stakes and no alerts come from any of these.

## ADR-139 — Phase 26: price gaps in player props first, 2026 sealed too, and a higher cap for the paid month (MS-126) (2026-12-22)

**Context.** Phase 24 found no edge in our models alone and none in game-line price gaps. Prop prices 2% better than Pinnacle's
returned +2.1% (+0.2 to +4.1) and missed a three-test bar (ADR-137). Exploring the same data, Jack's five registered books alone gave
+4.0% (+1.8 to +6.2) over 6,177 bets. Jack approved a plan built around that lead (2026-12-22).

**Decision.**

- **One main test, alone.** MS-132 tests one frozen props rule on Jack's five books, on 2025 and 2026 together. Other ideas are tested in a
  fixed order, each only if the one before it passes, so they can't cost the main test its error limit.
- **2026 is sealed like 2025.** `lake.theoddsapi.load` refuses both seasons except the pilot week, which was already read.
- **Cap:** 7.0M credits in total for the paid month, approved with the plan, at no extra charge. Credits reset on January 1; the balance is
  checked before anything is spent on that assumption. The collector's 400 cap is unchanged.
- **What is bought:** 2026 main lines hourly, 2026 props and smaller markets, and hourly props over the last 24 hours for 2023–26. More looks
  mean more bets, and a true 2% edge needs roughly 15,000 of them.
- **A six-game probe (840 credits) decided the new prop types.** Pinnacle prices kicking points, interceptions and longest completion. It
  doesn't price tackles, sacks, combined yards or alternate player lines, so those aren't bought: the rule has no fair price there.

## ADR-140 — Smaller markets are inconclusive; only touchdowns go on (MS-127) (2026-12-22)

**Context.** Addendum AO tested the props rule on five groups of markets bought but never studied.

**Result.** AO-1: −0.2% (−5.7 to +5.5) over 2,410 bets, **inconclusive**. All five groups were worth more than they cost at Pinnacle's last price (+0.6% to
+2.1%), but actual profit was positive only for touchdowns: +3.1% (−4.9 to +11.3) over 1,438 bets.

**Decision.** Touchdowns go to the final test, after the main props rule and its short list. Team totals, first halves, alternate lines and longest
receptions stop here. A check on settlement found no error: final scores match the plays in all 570 games, and results track Pinnacle's prices.

## ADR-141 — The plain props rule is frozen for the final test; models and hourly looks don't help (MS-128) (2026-12-22)

**Context.** Addendum AP fixed how one props rule is chosen on 2023–24. Each model was fitted on one season and bet the other.

**Result.**

- **Hourly looks don't help.** They add 2,079 bets that lost: −3.4% in 2023 and −1.5% in 2024, and worth less than they cost at Pinnacle's last price. Gaps that show up
  only between the six looks are mostly noise.
- **No model beats the plain rule** (+3.9%, +1.6 to +6.1, 6,168 bets): corrected price +2.3%, ridge +3.0%, boosted trees +2.0%. None was better in both seasons.
- **Pinnacle's lean toward overs isn't stable** by stat, except rushing yards (about 2 points in both seasons).
- **Who closes a gap:** the book moves 26% of it, Pinnacle 31%, and 43% is still there at the last look. So a gap is as often Pinnacle's lag as the book's.

**A caution.** Counting bets whose line later moved, the rule is worth +0.6% (+0.3 to +0.8) at Pinnacle's last price, not the +1.5% measured on unchanged lines (ADR-137).
The conversion to another line tracks results near even odds and overshoots on large moves, so the true edge is probably 1–2%, not the +3.9% these bets returned.

**Decision.**

- `prop_rule.json` freezes the plain rule: AL-3 on Jack's five books, at six looks. MS-132 tests it once.
- **Short list** (second in MS-132's order): a 5.5% gap or better, at most two bets a game, about 15 a week. +6.3% (−1.2 to +13.6) here, with a cutoff chosen on the same data.
- **The final test is weaker than planned.** Without hourly looks it should have about 4,000 bets (2024 had 2,078), so it needs about +2.8% to pass. It would pass about 30% of the time if
  the true edge is 2%, 56% at 3% and 80% at 4%. A miss will be reported as "not proven", and the rule can then be paper-traded in 2027.
- No more hourly history is bought.

## ADR-142 — The bonus calculator becomes a boost and bonus finder (MS-133, first part) (2026-12-22)

**Context.** Boosts and offers are the one value that doesn't depend on beating the market. The calculator only hedged them, and couldn't value a boosted price on a named bet.

**Decision.** `/portfolio/bonuses` (owner only, ADR-108) now shows each offer two ways: hedged, for the same profit either way; and not hedged, ranked by average profit at Pinnacle's
no-vig price for the same exact line. The second is labeled an estimate and always shows what is won and lost.

- Pinnacle's price must be in the newest snapshot and under an hour old, the value finder's rule; both use the same function, `pinnacleFair`.
- **Boosted prices** on one named bet, props included, are typed in. The chance comes from the bet's two normal prices, never from the boosted one.
- A minimum-odds field leaves out prices an offer doesn't allow. Parlays aren't valued: their legs' chances aren't independent.

## ADR-143 — First-touchdown prices are a lead; 2+ touchdowns are not (MS-134) (2026-12-23)

**Context.** Jack asked whether first-touchdown and 2+ touchdown prices can be beaten. Pinnacle prices the first touchdown for about six players a game and never prices 2+. In
a six-game probe the best price looked like +9%, −19% or −41% depending only on how Pinnacle's margin was removed, so the fair price had to be tested first (Addendum AQ).

**Result, 2023–24, each season scored with the other's fit** (`research/reports/touchdown-prices.md`).

| Question                                  | First touchdown, built from Pinnacle's anytime price and total | 2+ touchdowns                   |
| ----------------------------------------- | -------------------------------------------------------------- | ------------------------------- |
| Touchdowns ÷ expected                     | 0.99 (0.96 to 1.02), usable                                    | 1.08 (0.93 to 1.23), not usable |
| Bets worth 5% to 30% on Jack's five books | 1,456                                                          | 444                             |
| Value at the last look                    | +8.9% (+8.2 to +9.7)                                           | +8.6%                           |
| Profit per unit                           | +18.0% (−1.0 to +36.8)                                         | −0.6% (−32.5 to +32.3)          |

**Checks run afterwards, exploratory:**

- Pinnacle's own first-touchdown price at the last look, which doesn't choose the bets, values 890 of them at +12.8% (+11.4 to +14.2). That interval leaves out the
  uncertainty in how Pinnacle's margin is removed, about ±7 points.
- The estimate adds to the US books' own prices: weight 0.50 (0.03 to 1.04) beside theirs, on 9,404 players.
- Prices the estimate calls bad lose about what it says: −49.5% where −44.5% was expected, and −25.4% where −22.0% was.
- 62% to 70% of the prices were as good or better at the next look, 1 to 18 hours later.
- **Against it:** the same bets at the second-best price are worth −1.2%, so the value sits in one book's outlying price. Ten games gave 217 of the 262 units won. Betting every listed player at the best price loses 22.4%.

**Decision.** The first-touchdown rule is frozen in `touchdown_rule.json` (fitted on both seasons) and joins MS-132's list after the tests already there. 2+ is dropped. `live_props`
now lists first touchdowns too, 11 credits a game. Nothing is claimed, and nothing goes on the betting pages before the sealed seasons are tested.

**What it can't show.** Limits on these bets are usually low. Profit alone can't settle it: 1,400 bets leave about ±19% of uncertainty.

## ADR-144 — The final test judges price, not only profit, and first touchdowns get their own (MS-135) (2026-12-23)

**Context.** An independent review reproduced the props result exactly (6,168 bets) and found the planned test too weak: judged on profit alone it would pass about 3 times in 10 at a true 2% edge. Jack approved a new design
before any 2025 price, or any 2026 paid prop or touchdown price, was compared with a result.

**Decision** (Addendum AR; `run_final_test`):

- **Two tests at 2.5% each.** Player props pass if their value at Pinnacle's last price is clearly above +0.5% and profit is above zero. First touchdowns pass if their value at Pinnacle's own first-touchdown price, checked against
  results, is clearly above zero and profit is above zero.
- **Props are bet from 12 hours on.** The 48- and 24-hour looks were worth nothing at Pinnacle's last price. This replaces the looks in ADR-141; `prop_rule.json` stays as the record of what MS-128 chose, and the live list is run inside 12 hours.
- **A price over the 10% limit gives way to the next best,** as the live list already did. MS-128's code dropped the bet (9 bets of 6,177).
- **Names on no roster count as unmatched, not void,** and more than 1% of them stops the test. Team tags such as "(BAL)" are removed.
- The run refuses to start before the last regular-season game, with old player files, or twice.

**Rehearsal on 2023–24** (`research/reports/final-test-rehearsal.md`): props +1.0% (+0.7 to +1.3) at the last price, profit +4.9%, 5,062 bets; first touchdowns +15.4% (+6.6 to +24.0), profit +13.8%, 1,423 bets.
Both rules were chosen on these seasons, so this only shows that the code works.

**Correction to ADR-143.** The check of first touchdowns against Pinnacle's own price depends on how its margin is split. With the split fitted on 2023–24 the bets made before the last look are worth +11.4%; with an even split, +1.1%. An even
split fits results worse (1.12 first touchdowns per expected one, 1.05 to 1.20), and AR-2 includes this uncertainty instead of assuming a split.

**Backup.** `scripts/history-backup.sh` packs the paid history into one verified archive per pull and season, outside the project's disk folder. Rerun it after each purchase.

## ADR-145 — Odds near kickoff, a daily check that fails loudly, and no paper bets after kickoff (MS-136, MS-137) (2026-12-23)

**Context.** The review of 2026-12-23 counted 150 of 252 scheduled odds collections stored between October 19 and December 14. GitHub drops scheduled runs without an error, so in some weeks two thirds of the games had
no price within six hours of kickoff. It also found three live paper positions placed after kickoff.

**Decision.**

- **The game-day watcher starts odds collections itself** (`kickoff.yml` → `collect-odds.yml`): about 90 minutes before each kickoff window if the last collection is over four hours old, and about 20 minutes before. Kickoffs within
  25 minutes share them. Each has its own job key, so nothing runs twice.
- **They spend only credits the month's scheduled runs won't need** (`--reserve`, the rule the prop snapshots use). The 400-credit budget is unchanged.
- **`data-health.yml` checks every day and fails,** which sends an email, when odds are over 20 hours old, fewer than 9 of the last 28 slots ran, injury news is over 36 hours old, a finished game lacks a score or line history,
  or the database passes 400 of its 500 MB.
- **Paper positions use the earlier of the schedule's and the odds feed's start times, and a quote at most 6.5 hours old.** In `2026_11_PIT_PHI` the schedule said 21:25 and the game began at 18:00, so F1, F4 and F10 were placed at 19:29 on a 13-hour-old quote.
  The table keeps them, because placement is immutable. The site never counted them: a position placed over 12 hours after its quote is listed as "not counted".
- **The paper job also follows the watcher's collections (added 2026-12-26).** GitHub sends no `workflow_run` event for a run its own token started, so nothing was placed after the watcher's collections on December 24 and 25. `collect-odds.yml` now starts `paper-portfolio.yml` itself when it was given a job key.

## ADR-146 — Record corrections from the review: home field, inactive lists, ESPN's limit and MS-068 (MS-137) (2026-12-23)

**Checked and corrected.**

- **Home field on game pages was understated.** The breakdown showed the margin model's intercept (0.16 to 0.54 points by version), but each unit's rating also has a home edge, which was counted under "Team ratings". The full edge is 1.63 points (1.64 in v3).
  New estimates show it under "Home field". The margin itself doesn't change. Stored estimates are immutable, so games estimated before today keep the old split.
- **nflverse has no inactive lists for 2016–18.** `design_v1_2_timing.py` says they exist for every game since 2016; the rosters' INA status starts in 2019. So ratings-v1.2's 2016–22 fit used inactives in four of its seven seasons. The frozen file and parameters stay, and any refit should start inactives in 2019.
- **ESPN's feed lists 25 players a team, newest first,** and every team is at that limit. No estimate was wrong: the feed only adds to the official report, and a player who isn't in it is never read as healthy. The rule is now written in `news.py`.
- **MS-068's result now carries ADR-138's correction** on the research page and in the trials ledger: at exact Monday times and real prices, the spread's move toward the model is almost gone.

## ADR-147 — A better Monday total, and a thin case for betting it (MS-138) (2026-12-23)

**Context.** Our total used pace and points per drive and ignored the roof and the quarterback. AM-2 narrowly missed with it (ADR-138). Addendum AS fixed four estimates, how to choose one without prices, and the bar for the final test.

**The estimate is clearly better.** Average error against actual totals, as of Monday, 1,408 games in 2020–24:

| Estimate                    | Error  | Against the plain total (95%) |
| --------------------------- | ------ | ----------------------------- |
| T0, the plain total         | 10.607 | –                             |
| T1, with the roof           | 10.540 | −0.067 (−0.134 to −0.000)     |
| T2, and the quarterbacks    | 10.521 | −0.086 (−0.178 to +0.010)     |
| T3, and past closing totals | 10.454 | −0.153 (−0.262 to −0.040)     |

**The betting result is thin** (`research/reports/monday-totals.md`; 2021–24, already seen, never a claim). T3's rule made 321 bets on Jack's five books, worth **+1.1% (+0.1 to +2.2)** at Pinnacle's close. The bar was +1.0%, so it enters the final test. Reasons for doubt:

- **Our totals dealt to the wrong games still averaged +0.6%, and 13% of the deals did as well.** Some of the value comes from shopping and from Monday totals drifting down, not from knowing the game.
- All of it is in unders (+2.6%); overs lost 1.3%. AM-2 showed the same split.
- Actual profit was +11.0% (+0.9 to +21.3), ten times what the closing price supports. That is mostly luck.
- Two seasons give about 160 bets. If the true value is +1.1%, the test passes about 3 times in 10.

**Decision.** `monday_totals_rule.json` is frozen and takes the game-line place in Addendum AR's order. MS-129 closes: Monday spreads had nothing of ours to combine. T3 uses market inputs, so it stays in research.
The roof (T1) uses none and is the one candidate for the site's total. It would need its own model version and the usual 2023–24 check (domain rule 8), at the next ratings version.

## ADR-148 — Our touchdown model adds nothing to Pinnacle's price (MS-139) (2026-12-23)

**Context.** First touchdowns are the best lead so far (ADR-143), and they rest on Pinnacle's anytime price alone. MS-139 built a second opinion from free play-by-play, and Addendum AT asked one question before any price was read: does it know anything the price doesn't?

**Result** (`research/reports/scoring-model.md`, run once, 9,106 player-games, 2023–24). Below zero would mean better.

| Test          | Change in log loss from adding the model | Verdict      |
| ------------- | ---------------------------------------- | ------------ |
| AT-1, anytime | −0.00002 (−0.00030 to +0.00026)          | doesn't pass |
| AT-2, first   | +0.00022 (−0.00003 to +0.00046)          | doesn't pass |

- **The model is sound by itself.** On 2022–24 results, the players it gave 41% scored 43% of the time.
- **Pinnacle is better.** The model alone is worse than the price for both markets, clear of zero. This matches the yardage models (ADR-137): predictions from public data don't beat a sharp price.
- **One exploratory difference.** The first-touchdown rule's bets returned +52.5% (+6.6 to +101.7) where the model agreed (358 bets) and +0.3% where it didn't (1,024). One split among several, on long prices and seasons already seen,
  and it disagrees with AT-2. It changes nothing now.

**Decision.** The model isn't used, the live list keeps Pinnacle alone and MS-139 closes. The final test's first-touchdown rule is unchanged; its report adds the same split on 2025–26, never claimed.
**The direction this confirms:** the value we find comes from comparing prices, so work goes to more books, faster checks and knowing which prices can really be bet, not to more player models.

## ADR-149 — Monday totals run right after the props test, on their own branch (2026-12-23)

**Context.** ADR-147 put Monday totals fourth in the final test, behind two player-prop tests that say nothing about them. Jack prefers game lines and left the order to Claude.

**Decision** (Addendum AU). If the props test (AR-1) passes, two branches run at 2.5% each: Monday totals, and the short list, anytime touchdowns and injury news in their old order. A miss in one doesn't stop the other. This replaces ADR-147's "takes the game-line place in Addendum AR's order".

**Alternatives.** Totals second in one chain at 5%: a likely miss would block the rest. Both branches at 5%: easier to pass, but it doubles the chance of a false one.

**Cost.** Totals pass about 2 times in 10, not 3, if the true value is +1.1%. No sealed price had been read.

## ADR-150 — What OddsJam does that we don't, and what we took from it (MS-141–143) (2026-12-23)

**Context.** Jack asked for a comparison with OddsJam and for the factors we overlook or weigh wrongly. Five reviews ran on opened seasons only, and the main numbers were recalculated with separate code. No sealed price was read. Everything below is exploratory.

**What the comparison found.**

- **The method is the same:** take the margin out of sharp prices and flag softer books that pay more. No audited result for any of these tools' users was found. OddsJam's own site refused automated reads, so some of its details are unconfirmed.
- **Pinnacle alone is the right fair price for yardage and catch props.** Fitted weights on other books changed log loss by −0.3 per 10,000 (−0.7 to +0.0). Bets the other books disagreed with did better, so their disagreement is no reason to skip one.
- **The props rule is thin.** +1.0% (+0.8 to +1.3) as listed, 0.0% at a price 0.02 worse in decimal odds, −1.1% at 0.04 worse, −2.3% at the second-best book. Actual profit of +4.9% flatters it.
- **Books differ.** By Pinnacle's last price the rule's bets at BetMGM and Hard Rock were worth +2.1% each; DraftKings +0.2%, Caesars +0.3%, FanDuel +0.7%.
- **Why a gap opens matters.** Where Pinnacle moved and the book stood still, gaps were worth 1.0 point more (+0.4 to +1.6) than where the book moved alone.
- **Faster checks find more prop gaps, not better ones,** and do nothing for spreads and totals.
- **Of about 700 factor tests, only wind on totals** looked mispriced at the close, and 2024 doesn't show it.

**Decisions.**

1. **The live list (MS-141)** shows the lowest price that still fits the rule and what moved when the gap opened. It puts BetMGM and Hard Rock first, and `--record` keeps what Jack finds in the app. Which prices are listed doesn't change.
   "What moved" compares looks already saved, so it costs nothing extra but needs a second run of the list.
2. **The bet log (MS-142)** measures closing value in price, for moneylines too, and takes props. The reference is Pinnacle's last quote we saw within 6.5 hours of kickoff, moved to the bet's own line with Addendum AK's conversion.
   It is the last quote observed, not the true close. A prop's result is typed in, because no player results are stored; its last price costs one credit per game and stat, within the usual budget guard. If Pinnacle's prop line moved, the page shows the move and no value.
   This brings forward the bet-log part of MS-140.
3. **Three separate tests are registered (MS-143, Addendum AV):** bigger gaps at BetMGM and Hard Rock at a worse price, wind the day before, and anytime touchdowns priced by both. The final test doesn't change.
4. **No faster or wider data is bought** unless the props rule passes. If it does, looks every 15 minutes in the last three hours need about 10,000 credits a month, which fits The Odds API's $30 plan.

**Alternatives.** Copying the multi-book fair price and the disagreement filter: tested, no gain. Changing the final test to the better-looking books: refused, because that choice was made after seeing 2023–24. AV-1 on its own is already weaker than the cut that suggested it (+0.6%, not +1.0%, at 0.04 worse).

## ADR-151 — Rain unders pass on 26 seasons and start a forward test; wind doesn't (MS-144) (2026-12-24)

**Context.** The wind test (AV-2) would have waited until after the 2028 season. Jack pointed out that the history already exists, and to a public claim that unders won 59.7% when rain was forecast. Forecasts issued before each game are archived since 2000, so Addendum AW registered both tests on them.

**Results** (`research/reports/rain-totals.md`, 5,230 open-air US games, forecast from the day before).

- **Rain (AW-1) passes:** 503 games, +11.2% (+1.8 to +20.1) on the under at the closing total, and 2.1 points fewer than other games against the total. The total closed only 0.6 points lower than in other games, and scoring was 2.7 points lower.
- **Wind (AW-2) isn't proven:** scoring is 1.2 points lower against the total (−2.0 to −0.4), but profit is +4.2% (−0.3 to +8.9).

**Reasons for caution**, seen after the run and never claimed:

- These are largely the games the idea came from, and 105 tests have been registered, so some would pass by luck.
- 2024–26 returned +2.8% on 68 bets. 2023 alone supplied 15 of the 56 units.
- A second copy of the forecasts with other definitions gives +5.6% (−3.2 to +14.6) on 2008–26, against +10.2% from ours. Games only that copy flags lost 7.2%.
- Forecasts of 60–69% did nothing (+0.2% on 101 bets), so profit doesn't rise smoothly with the chance of rain.
- At a total half a point worse the profit is +7.9%, one point worse +5.0%. Totals of 37 or lower broke even.

**Decisions.**

1. **Forward test `rain-under`** (Addendum AW, Amendment 2): the paper job places one unit on the highest total at Jack's five books before each game that fits, starting 2026-12-24. It is read after 40 and 80 bets; about 20 games fit in a season, so that takes two to four seasons.
2. **It is evidence level 2,** so no page suggests a stake. The owner's "This week" lists coming games that fit; the rule and its caveats are on `/systems`.
3. **The live rule runs the study's own code** (`rain_under.py` calls `run_rain_totals`), on the same forecast archive: one small request per airport and run after each collection. If the archive is down, nothing is placed and the step shows as failed.
4. **AV-2 and its code are withdrawn.**

**Missed games** (counted, never filled in as live bets):

- Houston at Philadelphia, 2026-12-24: the rule fit, but its code was merged the next day. The game had 30 points and the under 35.5 won.

**Addition, 2026-12-26: the forecast step has a time limit.** Three paper runs that evening waited on the archive until their 15-minute job limit, so grading was skipped. Nothing was lost: grading caught up in its daily run, and no game fit the rule.

- A connection that hung was retried after 15 minutes, a wait meant for the one-time download. Live requests now get 20 seconds each and two minutes together; the download is unchanged.
- An airport that can't be reached leaves only its own games without a forecast, and the step still shows as failed. If an earlier look the same day got that forecast, its answer stands.
- Grading now runs before the rain rule, which has its own five-minute limit.

**Alternatives.** Cutting low totals or requiring wind as well: refused, because both were chosen after seeing the results. Open-Meteo's forecasts, already stored: rejected, because the rule was tested on the National Weather Service's.

## ADR-152 — The final test's follow-ups are written and rehearsed; the injury-news test is dropped (MS-132) (2026-12-26)

**Context.** Addenda AR and AU named four follow-ups to the main props test, and none had code. Writing it in January, with the sealed prices open, would invite choices made after seeing results.

**Decision.** Addendum AX settles the details that were open (which looks the short list uses, names, order), committed before the code ran on any season. `run_follow_ups` runs once, after `run_final_test --final`.

**Rehearsal** (`research/reports/follow-ups-rehearsal.md`). The rules were chosen on these seasons, so the figures flatter them, and nothing is claimed.

| Branch    | Test                           | Value at Pinnacle's last price (97.5%) | Bets  |
| --------- | ------------------------------ | -------------------------------------- | ----- |
| 1         | Monday totals, 2021–24         | +1.9% (+0.5 to +3.2)                   | 257   |
| 2, first  | Props, the short list, 2023–24 | +2.4% (+1.4 to +3.4)                   | 589   |
| 2, second | Anytime touchdowns, 2023–24    | +1.7% (+1.2 to +2.3)                   | 1,439 |

- **Monday totals are the most flattered:** fitted on earlier seasons only, the same rule was worth +1.1% on 321 bets (ADR-147). On two seasons alone (2023–24, 148 bets) it misses its bar even here.
- The whole January procedure was also run with 2023–24 standing in for the sealed seasons, once with the main test passing and once failing. No 2025 or 2026 price was read.

**Slow books after injury news (AN-1) is dropped.** nflverse's injury reports from 2025 on carry no publication time, and the rule starts at that time. Our own times begin in week 6 of 2026, when the paid prices are hourly, too coarse for a rule that looks 20 minutes ahead.
It was last in its branch, so no other test's level changes.

**Alternatives.** Assuming a usual release hour for injury reports: refused, because a guessed time could come before the news. Buying 15-minute 2026 prices for it in January: not worth it, at about three bets a season.

## ADR-153 — A public first-touchdown bettor's picks: no repeatable edge found; his next picks are logged against fair prices (MS-145) (2026-12-26)

**Context.** Jack follows a public account that posts first-touchdown picks and claims a very good season. All 382 finished picks since 2022 were graded against play-by-play.

**Findings** (exploratory; 2025 and 2026 used only the prices he posted and public results)

- **2026 is real:** 24 wins in 102 picks, where the same odds on 2023–24 won about 10 times.
- **2022–25 shows no skill:** 21 wins in 280 picks, about 23 expected. All five seasons together would happen by luck about once in 50 tries, and many people post picks.
- His 2023–24 prices averaged 9% worse than the fair price from Pinnacle.
- **His stated rules don't work by themselves** at the best price on Jack's five books, 2023–24: soft matchups −16%, a player after a quiet game −36%, a backup whose teammate is out −57%, a backup at twice a similar teammate's price −2%. Eleven such rules were tried and none is claimed.

**Decision.** `pick_log` records each new pick with the fair price at the moment of the post, taken from the paid history, and again 15 minutes before kickoff. Good prices show up in far fewer bets than profit does.

- **How it is read, set before the first pick:** the average value of the posted prices, after the Super Bowl. Above zero with its whole 95% range, the prices are good; below zero, they aren't; otherwise it isn't settled. With 15 to 20 picks the range will be about ±7 points.
- **Fair price:** Pinnacle's through the frozen formula of `touchdown_rule.json`. Where Pinnacle has none, the middle of the other books' chances with their margins removed; on 2023–24 that was as accurate (log loss 0.1887 against 0.1886).
- Picks posted before 2026-12-27 are refused, because their results are known.
- It looks up only the games he picks, and the final test's first-touchdown rule (AR-2) stays unchanged.

**Limits.** The history needs the paid plan, so picks must be logged before it ends on 2027-01-22. Later ones need another source.

**Alternatives.** Copying his picks or building a system on his rules: refused on the figures above. Looking up his 2026 picks so far in the paid history: refused, because those prices are sealed and the results are known.

## ADR-154 — The two missing data checks are written before their data is complete (MS-146) (2026-12-26)

**Context.** Two registered checks had no code: whether the free feed's prop prices are real (Addendum AF, due in early January) and AD-1, prices better than Pinnacle's in our own snapshots (due after the Super Bowl). Code written later could be shaped by what the data shows.

**Decision.** `prop_check` and `own_prices` are written now, tested on made-up prices with known answers, and refuse to run early or twice. `--counts` says how far along each is without comparing anything. Addendum AY settles the points the rules left open.

**Found on the way.**

- The free history rounds four books' prices to two decimals, so an exact comparison of American odds would call real prices false. Both checks allow for it. The earlier AC-1 comparison gives the same answer either way (1 of 6).
- AC, AE, AG and AH wait for the Super Bowl, while the final test runs a month earlier, after the regular season.

**Trade-off.** `prop_check` looks only at receptions and at books both feeds have. If it fails, AE-1 is unusable; if it passes, that says nothing about the other three stats.

## ADR-155 — How a data plan's cost is weighed against the rules, fixed before the final test (MS-147) (2026-12-26)

**Context.** Jack decides on a paid plan for next season after the final test. Working out what counts as "worth it" once the results are in would invite a flattering method.

**Decision.** `plan_costs` compares each plan with each rule on flat stakes. It uses the value at Pinnacle's last price, not profit, because profit is far noisier. It shows the smallest flat stake that pays for the plan, and what one season in six is worse than.

**Found on the way.** The test's four looks a game cost about 3,500 credits in the busiest month, which fits the **$30** plan (20,000), about $150 a season. Only looking every 15 minutes needs the $59 plan. Our notes had assumed $59. Prices were read from the provider's page on 2026-12-26.

**What it can't show.** It assumes every listed price can be bet, at any stake. Limits, prices gone before the bet, and accounts restricted for winning all lower the real figure. The rehearsal numbers flatter the rules.

## ADR-156 — The final test also asks whether the props edge holds if you take the listed price or pass (MS-148) (2026-12-26)

**Context.** AR-1 bets each price the moment it is seen. Jack looks later and bets only if the listed price is still there. If the good prices vanish first, AR-1 could pass on an edge he wouldn't get, and what to do then would be decided after seeing the result.

**Decision** (Addendum AZ; `run_final_test`).

- **AZ-1:** AR-1's bets whose price is still up at the next look, 1 to 6 hours later. It counts only if AR-1 passes, and AR-1 and AR-2 are unchanged.
- **The consequences are fixed now.** MS-133's page and MS-140 go ahead only if both pass. If only AR-1 does, no page suggests a stake on the rule.
- **A check on the yardstick:** how often the bets won against what Pinnacle's last price said. On 2023–24 it was +1.6 points (0.0 to +3.1), within chance. It is reported and decides nothing.

**What 2023–24 shows.** An hour later 79% of the prices were still up, worth +0.9% (+0.6 to +1.2). At the next look 58% were, worth +0.4% (+0.2 to +0.7), and those that had gone were worth +1.9%. So waiting costs value but doesn't erase it.

**Trade-off.** The next look is hours away and Jack would look within minutes, so a miss could be too harsh. It needs no new data, and it is the stricter question.

**Alternatives.** Paying 0.02 less on every bet: the first draft, dropped because Jack passes instead of paying a worse price. It failed on 2023–24 and this rule doesn't, which Addendum AZ states. Buying prices from an hour later for both seasons: closer to real use, but ADR-141 stopped buying hourly history.

## ADR-157 — S1 and S2 carry a late-feed caveat until they are retested on the paid history (MS-149) (2026-12-27)

**Context.** "Pinnacle moves first" (S1) and "stale retail numbers" (S2) are shown as confirmed. Both read retail prices from the free feed, which was later found to be often late (Addendum AK, Amendment 1). A late feed could produce both results, and the held-out weeks used the same feed. ADR-133 said such conclusions carry that error, but the cards didn't.

**Decision.**

- **Both cards say so now, and so does S3 (steam),** which times moves on the same feed. Statuses and evidence levels don't change on suspicion alone. S3 has no retest: its ten-minute window is shorter than the paid snapshots.
- **One retest, on paid prices for 2020–24** (Addendum BA): who moves first (BA-1), and whether an old number is worth anything at its price (BA-2). What each outcome does to the cards is fixed before any count is made.

**Trade-off.** The paid snapshots are 10 to 20 minutes apart, so quick follows show as ties. BA-1 can confirm slow follows, not fast ones.

**Alternatives.** Downgrading both cards now: the cause is plausible, not shown. Retesting S2 in points: an old number starts half a point ahead, so it would pass on any feed. Buying 5-minute history: more credits, for a study that supports no rule.

**Outcome, 2026-12-27.** The retest ran once.

- **S1 is withdrawn.** On paid prices Pinnacle was first in 26.9% (24.1 to 30.1) of 1,579 matched changes, where S1 found 74%. The card says "no claim", and the trials ledger lists it as withdrawn.
- **S2 stays in points only.** Old numbers were worth +0.50 points, less than the +0.62 they begin with, and −2.0% (−2.6 to −1.3) at their price.
- **The cause is mostly a definition, not lateness.** The free feed's main line is the one closest to even (our `pickMain` rule). The paid history keeps the line it names and moves the price. In week 5 of 2026 the two showed the same Pinnacle line 62% of the time, yet their prices agreed to within 0.2 points of probability on average.
- **Consequence for other studies:** anything that counts or times line _changes_ depends on that choice, S3 (steam) included. Anything that compares prices at the same line doesn't, so the final props test isn't affected by this.
- **A rule for new studies:** measure movement as the change in the fair price at a fixed line, not as a change of main line.

## ADR-158 — Situations on player props don't beat luck (MS-150) (2026-12-27)

**Context.** Jack shared two posts by Carson Szeder (@carsonszeder), who runs a betting product. One searches 4,592 situations on a season of NBA props and compares the survivors with seasons where no edge exists. We did that for game lines (ADR-128), but for props only on nine weeks of free prices. The other outlines an AI betting tool and has no results.

**Decision** (Addendum BB; `prop_situations`). His search was run on the paid 2023–24 prices with the factory's engine, and his three published survivors were tested directly.

- **Nothing passed.** 3,027 rules had enough games. In 2023, 6 had a t of 2 or more, against about 65 from luck alone. The best 1% made +11.5% then and −2.9% in 2024.
- **His three survivors lose in the NFL:** −9.0%, −6.4% and −2.8%.
- Situational rules on props are closed. The live leads stay the price gaps against Pinnacle, and the final test doesn't change.

**The rest of the posts.**

- _Already done:_ sealed seasons, luck worlds, real prices, blending the model with the market, and slow books after news.
- _Not adopted:_ letting a language model set probabilities, which the author also advises against, or place orders.
- _Still open:_ coaches' words turned into data. We have no archive of them with times, so it can't be tested on past seasons.

**Trade-off.** With one season on each side, an edge under about 5% would usually be missed. The sealed seasons aren't spent on this, because nothing earned a second look.

## ADR-159 — Limit orders on exchanges lose, and automatic watching isn't built (MS-151) (2026-12-27)

**Context.** Jack asked about leaving limit orders on exchanges, accepting partial fills, and automatic watching and betting. Until now only taking a shown price had been tested (ADR-060). He also downloaded Kalshi's developer agreement and shared a list of 20 prediction-market rules (@jasperbellx).

**Decision** (Addendum BC; `exchange_orders`). Tested on every 2026 price change at Novig, ProphetX and Kalshi, after fees, against Pinnacle's last price.

- **Limit orders fail:** −2.4% (−3.0 to −1.9) on 1,062 fills. An order asking for 2% more fills when the market falls to it, and then the 2% is gone. The history has no trades, so better fills can't be seen: this is a floor. If every order had filled it would be +2.3%, and the truth lies between.
- **Partial fills aren't the problem.** The median size shown was $213, and $86 at ProphetX.
- **Automatic watching passes its rule but earns nothing here:** +0.7% (+0.3 to +1.0) if taken within five seconds, inside noise after 30 and nothing after five minutes. The gain comes only right after Pinnacle moves, which a feed a few seconds late would also produce. No watcher is built.
- **No automatic betting.** Sportsbooks forbid it, and an exchange account, an API key and every order are Jack's to decide.

**Kalshi's API stays unused.** Its developer agreement (v1.1) limits the API to a member's own trading, forbids storing its data for other purposes and forbids monitoring or benchmarking. Research like MS-130 doesn't fit, so MS-130 is closed. We hold Kalshi prices from another source.

**The 20 rules.** Most are habits this project already has: count costs, blend with the market, score by the close, shrink small samples, treat bets in one game as one. Three could be checked here:

- _Trade against a price moved by size, not news:_ when the exchange moved and Pinnacle didn't, +0.2% (−0.3 to +0.7).
- _Ladder logic and baskets:_ contradictory prices on one exchange were worth about half a percent on $8 to $47, for seconds. Kalshi had none.

**Opposite sides on two exchanges** (looked at afterward, prompted by @ol_onX's guide to trading agents; no claim). After fees, the same line on two of the three exchanges cost less than it must pay 10,657 times in 209 games, for a median of 6 seconds. The 2,886 gaps that lasted a minute were worth 0.19% on about $93, or 15 cents. Taking every one of them perfectly would have made about $4,100 on $1.7 million staked. The rest of the guide is process this project already follows.

**What would change this.** Trade records, or our own live snapshots seconds apart. Papers agree that posting is close to break-even: Whelan (2025) finds makers on Betfair near zero on match results.

## ADR-160 — Coaches' words are free to collect and too thin to use (MS-152) (2026-12-27)

**Context.** ADR-158 left one idea open: turning coaches' words into data. It needed an archive with times. Team and league transcript pages forbid systematic copying, so they aren't used.

**Source.** The GDELT Project's Global Quotation Graph holds quotes from online news with the minute each article was seen, since 2020. It is free for any use with a citation, and it keeps growing, so no collector of our own is needed. Quote texts stay in a gitignored folder.

**Decision** (Addendum BD; `coach_quotes`). Fixed word lists, no language model: one may already know how the games ended.

- **Few quotes say anything about a role.** 23,404 quotes over two seasons gave 197 player-weeks with a direction, under the 200 set as the minimum for a meaningful miss.
- **Playing time: inconclusive,** +2.7 points of snap share (−8.5 to +14.5).
- **Prices: nothing to use.** −0.1% (−12.1 to +11.4) per unit on 552 bets, and −5.2% (−6.3 to −4.1) at Pinnacle's last price. Pinnacle didn't move toward what the coach said.
- **No rule, no page and no regular pull.** The archive can be read back at any time.

**Trade-off.** By eye, a third to a half of the matched quotes aren't really about the player's role. Better reading could sharpen the first result, but prices give no sign that it would pay.

**What would change this.** Quotes tagged by hand or by a model as they appear, before the games, for a season.

## ADR-161 — Rain unders for passing and rushing get one test on the sealed seasons (MS-153) (2026-12-27)

**Context.** Beside the rain test on game totals (ADR-151), passing and rushing unders in rain made +16% on 2023–24. They were the best two of nine cuts.

**Decision** (Addendum BE; `run_rain_unders`). One test on 2025–26, run once after the final test: both groups together, the same forecast rule and the same prices. The rehearsal reproduces the earlier counts exactly (415 bets, 45 games).

**A warning, written down first.** Pinnacle's last price values the same bets at −3.0% (−3.7 to −2.2). Either Pinnacle ignores rain in player props, or 2023–24 was luck. With about 50 rain games, a miss will say little.

## ADR-162 — Recent shortfall against the spread isn't underpriced in the NFL (MS-154) (2026-12-27)

**Context.** Jack asked for a wider look at betting papers, any sport. The search found one idea that could be tested at once on data we hold: in 20 soccer leagues, teams that had recently done worse than their odds were underpriced (Wheatcroft 2020).

**Decision** (Addendum BF; `run_shortfall`). Tested on 26 seasons of closing spreads: −0.3% (−4.4 to +4.1) on 2,522 bets. Closed.

**What the papers say about our plan.** Judge a model by what it adds to the market price (Benter 1994), which our tests do. Recheck the largest wins by hand before believing a result: one wrong price created most of a published tennis profit (Clegg and Cartlidge). Beating the close is what gets accounts limited (a 2025 Massachusetts regulator memo), so the largest stake each book accepts is worth recording.

## ADR-163 — Changing a page's settings keeps the reader's place (MS-155) (2026-12-27)

**Context.** Jack sorted the ratings by another column while scrolled down, and the page went back to the top. Every filter on the site did it, for one of three reasons:

- **Links** (sorts, positions, model versions): the Next.js router scrolls to the top after a link unless told not to.
- **Filter forms:** plain GET forms, so the browser loaded the whole page again.
- **Saves** (My Bets, My books): each ended in a redirect, and the router scrolls after a redirect.

**Decision.** One rule in shared components, so new pages follow it without thinking about it:

- **`AppLink`** keeps the place when only the search params change. A link to another page, or to a `#section`, scrolls as before. `scroll` overrides it: the tabs, the logo and the footer always open at the top, and so does one game's signals, because the page becomes about that game.
- **`FilterForm`** (`components/filter-form.tsx`) replaces `<form method="get">`. It asks for the same address through the router and dims while it waits. Without JavaScript it's still a GET form.
- **`SaveForm`** (`components/save-form.tsx`) shows the server's answer beside the button. Actions return a result and call `revalidatePath` instead of redirecting.
- **Next page** in the systems list goes to the top of the list, not of the page.
- **Table rows are never scroll anchors** (`overflow-anchor: none` on `tbody`). Chrome holds on to the row at the top of the window, so after a sort it scrolled the page to that row's new rank. The first version (#244) missed this; it was found on the live site.

**Trade-off.** A form no longer resets itself by reloading. Each field needs a `key` with its current value, or it won't follow the back button or a Reset link. `e2e/scroll.spec.ts` checks both, along with the control's place on the screen.

**Limit.** If the new results are shorter than the place you were at, the browser stops at the bottom of the page.

## ADR-164 — Starting quarterbacks: no rule claims, but the close prices a QB change about 1.6 times as heavily as the model (MS-157) (2026-12-27)

**Context.** Jack (2026-12-27): "who the starting quarterback is strongly affects the results … Will Howard started his first game today and threw 4 picks!" The model's QB term is the league's dropbacks per game × (the expected starter's rating − the team's QB baseline) × a fitted weight: 0.54 in v1.1 and 0.87 in v3. A first start is rated at replacement level, so Howard for Mason Rudolph was worth about −1 point.

MS-157 was pre-registered in `ratings/design_ms157.py` (c1fee67) before any quantity was computed.

- **Report:** `research/reports/ms157-starting-qbs.md`, from the code it names.
- **Exports:** `ratings.ms157`, once per play-by-play build, with v1.1 and v3 walk-forward 2016–26.

**Results (Holm over four, game bootstrap).**

| Rule                                                                  | v1.1                               | v3                                 |
| --------------------------------------------------------------------- | ---------------------------------- | ---------------------------------- |
| Q1: slope of the residual on the QB term, 2023–26 anticipated changes | +1.36 (−0.13 to +2.60), 155 games  | +1.42 (−0.32 to +3.16), 189 games  |
| Q2: the debuting team's mean residual, 2016–26 first starts           | −2.00 (−4.42 to +0.48), 122 debuts | −1.63 (−4.10 to +0.84), 122 debuts |

- **No rule claims.** Both point Jack's way:
  - QB changes look to matter about 2.4 times as much as the term says (slope 1.4);
  - first starts look about 2 points over-rated.
- **The samples are too small to settle either.** Q1 can detect a slope of about ±1.8 to ±2.3, and Q2 a mean of about ±3.5 points.
- **The market (reported).** For the same anticipated change, the close moves away from the model by +0.54 (v1.1) and +0.71 (v3) points per point of QB term. Both intervals exclude 0, so the close prices a QB change about 1.5–1.7 times as heavily as the model does. The close's own residual on the term is flat within noise. It shows no debut bias (+0.17, −2.18 to +2.55).
- **Who starts (reported).** In team-games where the starter changed, the model had expected someone else 39–48% of the time. Those games' errors are no larger than the rest.
- **The largest swings** (v3): Mahomes to Chad Henne −5.2 and to Matt Moore −4.7; Purdy to Brandon Allen −4.0. The model's biggest QB terms are 3–5 points.

**A bug found before the result.** The first scoring cut the starter table to 2016+ before marking first starts. That made 55 veterans' first 2016 starts look like debuts, and Q2 then claimed (−2.8 and −2.3). The design says to use every start since 2012. The corrected run is the result, and the first run's numbers are not.

**Decision.**

- **No change to any version.** The rules didn't claim. A version that only copied the market's scale would also break rule 7: the shown rating uses no market inputs.
- **A heavier QB weight can be pre-registered as its own version if Jack wants it** (gate 1 against the shown version, then 40 forward games). The evidence for it is directional, not decisive: Q1's slope, plus the close agreeing.
- **The matchup view already shows the QB term** in points. Its "in this estimate" label stays accurate.

## ADR-165 — Values relative to the team: linemen's shared value is partly real, DBs' isn't; the site keeps MS-106 (MS-156) (2026-12-27)

**Context.** Jack (2026-12-27) wanted to be sure team performance isn't inflating individual linemen. An exploratory check (`research_only/ol_team_check.py`) found:

- **Team-season explains far more of the spread than chance.** Linemen 0.61 against 0.21, DBs 0.62 against 0.20, LBs 0.62 against 0.36, DLs 0.53 against 0.36.
- **The cause for linemen** is on-field team measures in the box-score prior.

MS-156 was pre-registered in `ratings/design_ms156.py` (14ac50b) before any MS-156 quantity was computed. The fix, F, removes each team-season's shared component: an empirical-Bayes share of the team mean, beyond what chance gives. It applies to OL, DL, LB and DB values and shows that component as the team's unit value.

- **Report:** `apps/football/reports/ms156-team-relative.md`, from the code it names.

**Results.**

- **U1 passes.** Movers' year-to-year is +0.234 with F against +0.160 (570 pairs).
- **U2 fails.** Linemen against charted pass protection give a Spearman of +0.174 with F against +0.239 (293 lineman-seasons).
- **U3 passes, and over-corrects.** Linemen go to 0.10 against 0.23 by chance, DBs to 0.06 against 0.20.
- **T1, does the shared part travel?** For movers, next season's value at the new team on their own part and on their old team's part:

  | Group | Own part | Old team's part        |
  | ----- | -------- | ---------------------- |
  | OL    | +0.24    | +0.22 (+0.04 to +0.38) |
  | LB    | +0.17    | +0.27 (+0.05 to +0.46) |
  | DB    | +0.19    | +0.02 (−0.16 to +0.22) |
  | DL    | +0.13    | +0.06                  |

  So a lineman's team-shared value partly follows him to a new team: good lines are partly good blockers. A DB's doesn't.

- **Reported:** the All-Pro + Pro Bowl panel 0.815 against 0.814. With F, OL falls (0.752 to 0.718), and DB, DL and LB rise. Derek Stingley Jr. goes from 2nd to 18th among DBs and Sauce Gardner from 108th to 28th.

**Decision.**

- **The site keeps MS-106.** U2 fails, and the rule switches all four groups or none.
- **Linemen's values are inflated by their team, but not purely.** Removing the shared part also removes real skill (T1, U2). The site's caveat stays: linemen are the least well measured.
- **Defensive backs** look like a case where the shared part is the team's. A DB-only version would be a new pre-registration, fixed now that this result is known, if Jack wants it. These groups can't be chosen after the fact under this one.

## ADR-166 — Timed on the paid history, the line moves about a quarter of a point per point of player value after the open, mostly before Friday's report (MS-158) (2026-12-27)

**Context.** MS-114 (ADR-131) measured the line's move after the open at about ⅓ point per point of our player value, using AusSportsBetting openers that have no time. MS-158 was pre-registered in `ratings/design_ms158.py` (0a07bbf) and amended (Amendment A, `design_ms158a.py`, 4c055d1) before any move was computed.

- **Why the amendment.** The paid history has one line per book per snapshot. Pinnacle keeps its opening line to the close in only 14–25% of games, so the registered fixed-line rule would have dropped about 80% of games, mostly the ones with news.
- **Fair margin under the amendment:** each snapshot's own line and no-vig price, through v1.1's margin distribution. A main-line change is never counted as movement by itself (ADR-157).

**Report:** `research/reports/ms158-timed-player-price.md`, from the code it names. It shows slopes and counts only, no prices.

**Results (Pinnacle; discovery 2020–22, confirmation 2023–24; game bootstrap; Holm over two).**

- **M1 claims.** The open-to-close move against MS-114's news gives b = −0.32 (−0.45 to −0.22) in discovery and −0.18 (−0.26 to −0.11) in confirmation. Pooled 2020–24 it's −0.27 at Pinnacle and −0.35 at DraftKings. Our full value, 1, is outside every interval.
- **M2 doesn't claim.** The last 100 minutes against the inactive list's surprise gives −0.10 in discovery and −0.01 in confirmation. By kickoff, the market has mostly priced which questionable players sit.
- **Where the week's news is priced:**
  - 71% between the Sunday-evening open and the Friday injury report;
  - 6% around the report itself;
  - 27% over the weekend;
  - 9% in the last 100 minutes.
- **Robustness:** without QBs −0.35, news capped −0.36, and both snapshot spacings −0.25 to −0.28.
- **The registered fixed-line version** keeps only 318 games, the ones whose line didn't move, and gives −0.01. That's the bias the amendment was written to avoid.

**What it means.** With the opener's time known, the market moves about a quarter of a point per point of our player value, most of it before Friday. Two explanations remain, and this study can't separate them:

- our values (MS-106) overstate how much a player's absence moves a game;
- news from the previous game is already in Sunday evening's opener, the market's opening price for the week's game.

MS-114's C5a, that the close prices absences fully on our scale, points to the second. So does MS-157's finding that the market prices QB changes more heavily than the model. Either way this is a description, not a betting rule: the timing is known, but the close already holds the news.

**Decision.** No change to any model or value.

## ADR-167 — Two public first-touchdown bettors compared: short prices get one sealed test, and a team's first touchdown gets a fair price (MS-159) (2026-12-27)

**Context.** Jack asked for a second public account to be studied like the first (ADR-153), the two compared, and anything useful taken from both. Its public sheet holds 2,073 bets since 2021. Two dated copies from this season show nothing removed or changed since.

**Findings** (exploratory; 2025 and 2026 used only posted prices and public results)

- **The second account's profit comes from two places.** Its first-touchdown bets made about 336 units in 2021–22 and lost about 142 since, 121 of them in 2026.
- **All of its 2026 profit comes from another market:** the first touchdown of the player's own team. 40 such bets, 7 wins, +146 units, 66 of them from one bet. The rest of the season is about −105. The lists were posted the day before, and all seven wins match the play-by-play.
- **By our own estimate, about half of those team bets were priced better than fair.** Those 20 won 6 times where 1.4 was expected; the 16 at or below fair won none. That is encouraging, and far too few to prove anything.
- **Prices on 2023–24, against Pinnacle's last look:** −1.6% (−4.0 to +0.9) for the second account, −7.2% for the first. Simply taking the best price on every player costs about 15%. The second account shops well, but not above fair.
- **Neither account's choice of player is proven to add to Pinnacle's price, and the sample can't rule it out.** On 2023–24 the second account's players won 42 times where Pinnacle's last price implied 34; the first's 8 against 10.7. An advantage smaller than about 35% would not show. Where both agreed (28 bets), 4 won against 2.7 expected.
- **The records aren't simply luck.** Against bets at the same odds bought at a typical best price, the second account's first-touchdown profit has a 0.4% chance of being luck, nearly all from 2021–22. Against break-even prices, 2021–22 alone has a 1.2% chance and 2023–26 shows nothing. The first account's full record has about a 5% and a 10% chance.
- **A copy of each account's picking pattern,** fitted on one season and run on the other, on every listed player: the copy of the second account found prices worth +1.8% to +3.0% at Pinnacle's last price, but its actual profit ranged from about −40% to +60%. The copy of the first was worth −3% to −4%. Neither is claimed.
- **What they share:** short prices and running backs did best for both. On all players, only prices of +1000 or shorter came near break-even (−0.3% to −1.7%); longer than +2500 lost 46%.

**Decision.**

- **BG-1:** AR-2's bets at +1000 or shorter get one test on the sealed seasons, after the final test (`run_short_firsts --final`). The final test doesn't change. The rehearsal made +35.0% (+8.4 to +63.0) on 452 bets, which flatters the rule: its cutoff was chosen on those seasons, among about 60 looks.
- **BG-2:** the chance of scoring a team's first touchdown, from Pinnacle's anytime price, total and spread, is usable: 1.00 touchdowns for each expected (0.97 to 1.03) on 8,936 players. It is frozen in `team_first_rule.json`.
- **BG-3:** our feeds don't carry that market, so `team_first` prints fair prices (3 credits a game) and keeps the ones Jack reads in an app. They are read after the Super Bowl.

**Limits.** The formula was checked on opened seasons only. It is right on average, not for a given player: a longshot's chance can easily be off by a third. Addendum BG says longer prices made about +9%; the final test's own code gives +3.9%.

**Where the market's prices can be found** (checked 2026-12-27). The Odds API and OddsPapi don't list it. The Rundown does ("First Touchdown Scorer of the Team", market 292), with every price change kept, but how far back depends on the plan: 7 days at $69 a month ($19.10 a week), 90 days at $599 ($165.87 a week), 6 months at $999 ($276.64 a week). Weekly plans bill overage automatically, and raw data must be deleted after cancelling; derived results may stay. Which books it has for this market isn't stated. SportsDataIO's business product lists it too; its personal plan has only average game odds. Nothing has been bought.

**Alternatives.** Copying either account: refused, because their advantage since 2023 isn't proven. Changing AR-2 to short prices only: refused, because it was fixed before this look.

## ADR-168 — Next Gen Stats are shown as context on the player and game pages, and stay out of the forecasts (MS-160) (2026-12-27)

**Context.** Jack asked for more of the NFL's Next Gen Stats wherever they help, and for a public account's anytime-touchdown videos to be studied like the first-touchdown accounts (ADR-153, ADR-167).

**Findings** (exploratory; no 2025 or 2026 paid price was matched to a result)

- **The stats don't improve our forecasts.** Separation, cushion, rushing yards over expected, stacked boxes, yards after contact and the like were added to simple player forecasts and tested season by season on 2022–26. Errors: touchdowns and receptions unchanged, receiving yards 0.3% larger, rushing yards 1.2% larger. Beside Pinnacle's touchdown price they add nothing either. MS-066 found the same for player value.
- **The account's touchdown picks are about break-even.** 180 of 495 named players scored (36.4%), against 163.5 expected by our touchdown model (5.7% chance of luck). Similar players it didn't name also beat the model, by 1.7 points. Its matchup, "due" and coverage ideas add nothing beyond the price.
- **Estimated return at 2023–24 price levels:** −5% at one book, about +4% at the best of seven, with ranges from about −18% to +19%. Its long shots and tight ends did best, but those are two of several groups looked at. They are priced properly after the final test.

**Decision.**

- **A new table, `nfl_advanced_stats`** (migration 0037): one row per player, regular season and role since 2016, about 2,400 rows and 1.6 MB. `ingest advanced-stats` runs daily, replaces the current season and fills any season the table lacks.
- **Shown on `/players/[id]`** (this season, the position's average, a rank, last season) **and on a game's page** (each team's passer, two rushers and four receivers) until the game is final. Afterwards the season totals would include the game itself.
- **A rank appears only where more is better.** Cushion, stacked boxes, time to throw and depth describe a player's use, not his quality. A position with fewer than 10 listed players gets no average or rank.
- **The pages say it is context, not a forecast.** No model reads the table. MS-106's player values keep the Next Gen inputs they already had.

**License.** Next Gen Stats (NFL terms: personal, non-commercial) and Pro Football Reference are "model input" in `data_licenses.SITE_DISPLAY`: season values are shown with credit, behind the site's sign-in, and the weekly tables are neither stored nor republished.

**Alternatives.** Adding the stats to the props or ratings models: refused, because they didn't help. Weekly rows: refused for size, and because Next Gen lists a player only in weeks with enough plays, which would flatter a "recent form" figure.

## ADR-169 — Player value stays as it is after a full Next Gen Stats test, and TruMedia-style stats are rebuilt from free data (MS-161) (2026-12-29)

**Context.** Jack sees accounts on X post TruMedia tables and asked whether we can get that data or rebuild it, starting with past seasons. He also asked that the player value models use Next Gen Stats to the fullest.

**Where that data can be had** (checked 2026-12-28)

- **TruMedia** sells to teams and media only, by demo; no price is published.
- **ESPN's receiver scores and SumerSports** show routes and yards per route free of charge, but both sites' terms forbid automated copying and model training. We read them by eye at most, and nothing is imported.
- **PFF+** ($99.99 a year) and **Fantasy Points Data** ($200) sell routes to individuals for personal use. PFF forbids showing its numbers publicly. Nothing is bought; that is Jack's decision.

**Findings on player value** (`design_ms161.py`, report `ms161-player-value.md`)

- **MS-106 has three input errors:** averages estimated on seasons without data, two quarterback stats that were never used, and charting stats that were dropped.
- **Repairing them, or adding every public Next Gen field and routes, doesn't help.** Team-offense error rises slightly in both cases (B +0.00009, C +0.00015, both ranges above zero). The extended version does place All-Pros and Pro Bowlers a little higher.

**Decision.**

- **The site keeps MS-106's player values,** by the rule fixed in advance. Repairing the averages alone is neutral for prediction and mainly moves defensive backs; it can be registered as its own version when the values are rebuilt for 2027.
- **`play_stats.py` rebuilds the stats** from nflverse play-by-play, lineups and FTN charting, regular seasons since 2016: expected points, success and explosive rates, routes, yards and targets per route, route and target share, sack, drop, catchable and turnover-worthy rates. They go into `nfl_advanced_stats.metrics`, so no migration is needed.
- **Routes are labeled an estimate.** Finished seasons use who was on the field for each dropback; the season in progress uses snap counts through the frozen `ratings/route_rates.json`, which is fitted on earlier seasons and rebuilt once a year. If it is out of date, routes are missing, not guessed.
- **A new page, `/players/stats`,** lists everyone by role, season, position and volume, sorted by any column. Anyone with about 6 attempts, 3 carries or 2 targets a week is listed, even when Next Gen Stats leaves him out.
- **Still context, not a forecast.** No model reads the table.

**License.** Lineups since 2023 and the charting flags are FTN's (CC-BY-SA 4.0), so the rates derived from them and `route_rates.json` carry that license. The route rates by position come from the Big Data Bowl (non-commercial) and are listed in `data_licenses.NONCOMMERCIAL_DERIVED`: remove them if the site ever earns money.

**Alternatives.** Importing ESPN's or SumerSports' numbers: refused, their terms forbid it. Counting on-field dropbacks as routes for everyone: refused, it overstates tight ends by about 15% and backs by about 23%. Shipping the extended values because they rank stars better: refused, the rule was fixed first.

## ADR-170 — ratings-v5 failed gate 1: QB weights fitted on results don't help; the market's heavier QB scale stays research (MS-162) (2026-12-29)

**Context.** Jack asked for a version that values the starting QB more heavily and rates first starts lower (MS-157, ADR-164). `design_v5.py` was merged (711522d) before any v5 number was computed. It keeps ratings-v3 and changes only the QB part of its game layer:

- v3's QB feature is split into an **expected change** of starter (the expected starter isn't last game's) and the **same starter's** drift, each with its own weight;
- a **first-start** term is added;
- everything is fitted on 2016–22 results.

The idea behind the split: v3's single weight is pulled toward 0 by games where the model didn't know who would start. MS-157's slope of +1.4 used only games where it did know, so that slope alone doesn't justify a heavier weight everywhere.

A version learning its QB weights from the closing line (ratings-v5m) was scored beside it as research only. Football rule 7 keeps market inputs out of the model.

**Results** (`apps/football/reports/ratings-v5.md`, code b505b1d)

- **Fitted on results, the weights barely moved.**
  - An expected change was worth 1.04, the same starter's drift 0.87; v3 has 0.87 for both.
  - The first-start term came out **+1.47 points** per first start (t 0.9). That is the opposite of the hypothesis, and it is noise from about 70 debuts in 2016–22.
- **Gate 1 failed** (rule: Δ margin MAE ≤ 0 and Δ log loss ≤ 0 against v3 in both periods; the harness reproduced the fitted layer).
  - 2023–24: Δ MAE +0.008 (−0.011 to +0.028), Δ log loss +0.0006.
  - 2026 to date: Δ MAE +0.037 (+0.005 to +0.074), Δ log loss +0.0026 (+0.0007 to +0.0047).
- **Where it lost:** expected changes (137 games, Δ MAE +0.11) and first starts (26 games, +0.45). The wrong-signed first-start weight did most of the damage.
- **MS-157's slope fell** from +1.42 (v3) to +0.29 (−1.30 to +1.87) on the same 189 anticipated changes. That fall comes only from the reweighting, which is too small to move the scores.
- **The market's scale (ratings-v5m, research only).**
  - Learned from the close on 2016–22, an expected change is worth 1.97 (SE 0.17), about twice v3's weight. The same starter's drift is worth 1.00, and a first start −0.81 points (SE 0.41).
  - 2023–24: Δ MAE −0.012 (−0.068 to +0.042), Δ log loss −0.0016 (−0.0047 to +0.0015).
  - 2026 to date: Δ MAE +0.056 (−0.033 to +0.152), Δ log loss +0.0016.
  - In expected changes: Δ log loss −0.0042; in first starts: −0.021, on 26 games.
  - All of its intervals include 0.

**Decision.**

- **ratings-v5 is a published null.** Its params and simulation files were removed by the runner, as with v1.3, v1.4 and v4. The code and the report stay as the record.
- **No QB change to any live version.** Outcome data can't size a QB term more finely than v3 already does: about 260 expected-change team-games and 70 debuts in 2016–22.
- **What the market says is still useful.** The close values an expected change of starter about twice as heavily as v3, and first starts about 0.8 points lower; MS-157 found the same (+0.54 to +0.71 points further per point). Reading the market's line beside the model estimate on a QB-change game is the right way to use it. It isn't put into the model.

**Alternatives.**

- Adopting v5m as a candidate: refused (football rule 7). It also isn't better than v3 in 2026.
- A fixed heavier weight without a fit: refused. It would be chosen on the seen seasons, and v5's own results show that a heavier weight on expected changes didn't help.
- Dropping the first-start term and refitting: refused. It would be a second look at the same gate; a new version needs its own pre-registration.

## ADR-173 — Quarterbacks get their own line, and a stored estimate is restated when its starter is out (MS-165) (2026-12-29)

**Context.** Before week 17 the site showed New England favored with a quarterback ESPN had ruled out the day before, and did the same for New Orleans. The shown model (ratings-v1.1) reads the official injury report and rosters, not news, and the week's first report comes on Wednesday. A backup who was about to start could also appear under "Significant absences". Stored estimates are append-only and stay as they are.

**Decision.**

- **Quarterbacks leave "Significant absences".** The week card, the matchup page, the owner's brief and the injuries page show one line per team: who starts, what is reported about him, from which source and when.
- **The site restates the estimate; no model changes.** In v1 and v1.1 the margin is linear in the starter's rating, so with another quarterback entered it is the stored margin plus `qbPoints` × the difference in ratings (`qbPoints` = the QB weight × the pass-play count, exported to `margin-distributions.json`). The total doesn't depend on the quarterback. The win chance comes from the same margin distribution. `test_qb_restatement.py` checks this against the model itself, and the site's test reads the same cases. Versions with a coach-pairing term (v1.2 on) have no `qbPoints`, so they are never restated.
- **Doubtful counts as out,** from ESPN (dated after the team's last game) or the official report: fewer than 1 in 100 Doubtful players play, and the model's own rule already treats the report's Doubtful that way. ratings-v1.5 doesn't read ESPN's Doubtful, by its registered design, so the page restates its estimate until ESPN says Out or the report comes.
- **In doubt: both results.** The stored estimate still leads, labeled with the quarterback it assumes.
- **Out: the replacement's result leads,** including beside the consensus. The stored estimate stays below it, labeled with the quarterback it was made with. If the replacement is unclear or his rating isn't stored, no number is shown beside the market.
- **What counts as news.** Only entries published and polled before the page's time, and never after kickoff. ESPN outranks the injury report; Sleeper counts only when ESPN has nothing on the player. An entry older than the team's last game is dropped if he started that game. Finished games keep their stored estimate.
- **Who replaces him,** in order: the backup ESPN says will start; the healthy backup who started most recently for this team; the depth chart. If the evidence conflicts, both are named and the page says it is unclear. The evidence used is always shown.
- **`nfl_game_availability` now has every rostered quarterback with his rating** (`backup` is a new `qb_role`), so a replacement can be restated before the model itself doubts the starter. No migration.
- **ESPN is polled right before the estimates** in `football-data.yml` and `postgame.yml`, with news.yml's hourly key and the `NEWS_ESPN` switch. ratings-v1.2 and v3 read news up to six hours old, and GitHub often drops hourly runs. A failed poll doesn't stop the estimates.

**Limits.** Reading who an ESPN note names is pattern matching on English sentences; an unusual sentence is ignored, not guessed. The scorecard still scores the stored estimates, so the forward test is unchanged.

**Alternatives.** Feeding news to v1.1: refused, that is a model change and needs its own test. Writing a corrected estimate row: refused, predictions are immutable. Hiding the estimate when a quarterback is out: refused, the model can answer the question.

## ADR-174 — ratings-v1.5: a better rule for who starts at quarterback, now the shown version (MS-166) (2026-12-29)

**Context.** Before week 17 the shown model still expected Drake Maye and Tyler Shough, who had both missed week 16 hurt, because the depth charts listed them first and the week's first report was a day away. It also gave Geno Smith a 100% chance after he left week 16 hurt. ADR-173 corrected the page; the model kept its starter rule (R6).

**Decision.** ratings-v1.5 is ratings-v1.1 with rule R7 and nothing else: same parameters, same ratings.

1. A quarterback who was inactive and hurt last week needs evidence of a return (practice, or a final report that doesn't rule him out).
2. ESPN's Out and Injured Reserve count as out. An expected return date is used only with those statuses.
3. A starter who left his last game hurt gets a measured chance, not 100%, until his status is known: 26% (32 of 122 started the next game, 2016–25).
4. The replacement is the healthy backup who started most recently for the team.

**Test.** Design, measures and decision rule were committed before the code or any result (`ratings/design_v1_5.py`), and the test ran once (`reports/ratings-v1.5.md`). Every input was cut to what was public 6, 4, 2 and 1 days before kickoff; a test changes everything dated later and checks that no estimate moves.

| Days before kickoff | Team-games | Misses, v1.1 → v1.5 | Net starters (95% interval) |
| ------------------- | ---------- | ------------------- | --------------------------- |
| 6                   | 4,372      | 454 → 421           | +33 (+13 to +53)            |
| 4                   | 5,442      | 549 → 511           | +38 (+13 to +64)            |
| 2                   | 5,648      | 514 → 485           | +29 (+5 to +54)             |
| 1                   | 5,648      | 414 → 414           | 0 (−8 to +9)                |

Margin error, all leads pooled without 2025: −0.0055 points (−0.0159 to +0.0045). Both halves of the rule were met: at least as many starters at every lead, and a margin error that isn't worse. With this week's roster visible, the net was +22 at 2 days and 0 at 1 day.

**What it doesn't show.** The margin gain is indistinguishable from zero; 2023–24 and 2026 alone are slightly worse (+0.007 and +0.009, both well inside noise). Nearly all the starter gain comes from the third change. The fourth, alone, didn't help. It stays because the rule was tested as a whole and isn't adjusted after seeing results. ESPN's part is untested: its history starts on 2026-12-20, so it can only be judged forward. 2025 counts toward starters (no weight is fitted on it) and is left out of the margin decision; without it the starter result holds (+26, +31, +21 and +1).

**Going live.**

- `ratings-v1.5` is `shown_spec()` and `DEFAULT_MODEL_VERSION`. v1.1 keeps running unchanged, because gate 2 of v1.2 and v3 is judged against it. Stored estimates never change; a game without a v1.5 estimate shows v1.1's, then v1's, labeled.
- The site switches by itself when v1.5's first daily run is complete (ratings and season projections). Until then it shows v1.1.
- v1.5's rating rows are v1.1's, and its 2003–15 archive is copied from v1.1's (it has no quarterback term). No migration; about 20 MB more in the database.
- v1.5 runs last in its build, so a failure in it can't stop the other versions' estimates.
- ADR-173's restatement works for it (`qbPoints` is v1.1's). When it weighs a hurt starter's chance, the page shows both results, labeled "weighing both quarterbacks".

**Review.** After the season's last game: if v1.5's last estimates before kickoff named fewer starters than v1.1's for the same games, v1.1 is shown again.

**Alternatives.** Changing v1.1's rule in place: refused, versions are frozen. Keeping only the change that helped: refused, that would be choosing after seeing the result.

## ADR-171 — Profit boosts are read from screenshots, and each gets the bet with the highest average (MS-163) (2026-12-29)

**Context.** DraftKings and FanDuel give Jack several percentage boosts most weeks, and which bet a boost goes on decides what it is worth. The bonus page needed each offer typed in. Jack wants to send screenshots and see the best bets, for the NFL only.

**Decision.**

- **The value of a boost.** It multiplies what a bet wins, never the stake: a win pays `S(d − 1) + min(b·S(d − 1), cap)`. The chance comes only from Pinnacle's own two-sided price at the same exact line, without its margin. A bet Pinnacle doesn't price both ways, such as a first touchdown, gets no value.
- **Which bets.** At least a 10% chance, since the highest averages belong to longshots that almost never win. A price more than 10% better than fair before the boost (20% for touchdowns) is left out as a likely error. Single-bet boosts are assigned together for the highest total, and no result is used twice. Parlay boosts take legs from different games only. Same-game parlays aren't valued: their legs affect each other.
- **Touchdown chances are lowered by 4%.** On 2023–24 prices the finder's top choices scored 0.96 times as often as Pinnacle's price said (0.85 to 1.07; Addendum BI). Simulated returns with a 25% boost were +12.9% per dollar (−3.0 to +29.8, hypothetical), so this is no claim, and other markets haven't been checked.
- **Claude reads the pictures** (`claude-opus-5-6`, official SDK, a closed schema). Every term may be null, so a missing one is shown as missing and not guessed. A missing maximum bet is taken as $50 at DraftKings and $25 at FanDuel, labeled "assumed". The picture is shrunk in the browser, sent one per request and stored nowhere here. If a safety check declines a picture, the API may retry it on another Claude model.
- **A new screenshot updates a boost instead of adding a copy.** We keep what was read beside what is used, so a correction by hand survives the same misreading, and a real change still comes through.
- **Its own key and limits.** 90 credits a check and 400 a month, 60 screenshots a month, booked in `boost_price_checks` before the request at full price. A crash can then only overcount. None of it touches the collector's budget.
- **Owner only** (ADR-108), checked in every action. No stake or profit on a price older than 30 minutes; an open page hides them when the time comes.
- **Without the keys** the page still works, and `collector boosts` does the same from a file.

**Limits.** Reading was tested against a stand-in, not real pictures: check each value against its picture. The price feed doesn't say which team a player is on, so the page asks when an offer names a team. Pinnacle posts player prices about a day ahead.

**Alternatives.** Text recognition with rules: refused, because the layouts change and the terms are sentences. Storing the pictures: refused, nothing needs them. Sharing the collector's key: refused, a busy Sunday could stop collection.

## ADR-175 — The site opens on Ratings, and Odds is the middle tab (MS-167) (2026-12-29)

**Context.** ADR-111 ordered the tabs Odds, Matchups, Ratings, Portfolio, Research and opened the site on the odds board. Jack asked for Ratings first and Odds in the middle, where a thumb reaches it on a phone.

**Decision.**

- The order is Ratings, Matchups, Odds, Portfolio, Research, on phones and computers.
- `HOME` in `lib/navigation.ts` is `/ratings`. The site's name, `/`, a sign-in without a page to return to, and the Home Screen app all use it.
- Page addresses don't change. A phone alert still opens the odds page, because it is about a price.

**Consequence.** A phone may keep the start page it had when the site was added to its Home Screen. An older icon that still opens the odds board must be removed and added again.

## ADR-172 — The live checker comes back for prices 3% better than fair, every 5 minutes (MS-164) (2026-12-29)

**Superseded by ADR-176 before it shipped.** The 15-minute wait, the exact-line rule and the raw 3% value are gone. Kept as the record of what was tried.

**Context.** ADR-136 turned the checker off because prices 1% better than Pinnacle's have no shown edge. That stands. On 2026-12-29 Jack asked about the rarer 3% prices and chose to turn the checker back on for those. **It is Jack's choice, not a proven edge.**

**Evidence** (exploratory, 2020–24, five books, value at Pinnacle's exact close; `reports/three-percent-rehearsal.md`)

| Prices 3% or more better than fair                                  | Exact closes | Value (95% range)    |
| ------------------------------------------------------------------- | ------------ | -------------------- |
| All that lasted to the next 15-minute snapshot                      | 373          | +1.2% (+0.4 to +2.1) |
| Found 3 to 7 days before kickoff                                    | 263          | +0.4% (−0.6 to +1.5) |
| Lasted, Pinnacle's exact line, within 3 days (**the alert's kind**) | 66           | +4.4% (+2.6 to +6.4) |
| The same, gone by the next snapshot                                 | 100          | +1.6% (+0.0 to +3.1) |
| Lasted, and Pinnacle's move made the gap                            | 213          | +1.6% (+0.5 to +2.7) |
| Lasted, and the book's move made the gap                            | 49           | −1.2% (−3.2 to +0.8) |

The +4.4% was picked after seeing the results, so expect less. Actual results are too noisy to check it: −3.8% (−25 to +18).

**Decision.**

- **Every 5 minutes.** Four stored collections a day see about 15% of these prices. Every minute would cost five times as much to catch prices that vanish, which are the weaker ones.
- **An alert needs all of this:** 3% to 10% better than fair, on Pinnacle's exact line (a moneyline always is), at a book the owner marked as registered, kickoff within 3 days, and there for 15 minutes at that value, including the latest check.
  - The 15 minutes start again when an unchanged price first reaches 3%, or Pinnacle's line comes to it. The price then has to prove itself like any other new one: more than half of them are gone by the next snapshot. The old spell ends as `stronger`.
  - A price first seen earlier can alert once kickoff is 3 days away.
- **Once per bet:** one alert for each side of a game's spread, total or moneyline, ever.
- **Quiet from 11 pm to 7 am Arizona time.** A price still there at 7 is sent then; one that went is not.
- **The message** gives the bet, book, price, value, "Estimate, unproven" and when it was last seen. No stake.
- **Exchanges are left out,** because the checker doesn't count their fees.
- **The value finder** opens with a "3% and up" group: price, age, how long it lasted, and its kind. Early and off-line prices are listed there without an alert. With no check in 12 minutes the page says the checker is off and uses the last stored prices, with their age.
- **Prices from 1% are still tracked** for the page. They cost nothing extra and never alert.
- **One test, Addendum BH:** all lasting 3% prices of the sealed 2025 season, once, after the existing final tests. About 90 prices, so "not proven" is likely.

**Cost.** 3 credits a check: 864 a day, 26,784 in a 31-day month. The checker's own cap falls from 400,000 to 30,000 a month. It still stops when fewer than 5,000 credits remain, and still needs the repository variable `LIVE_CHECKER`.

**When the paid plan ends (2027-01-22).** The free plan never has 5,000 credits, so the checker stops by itself and the page falls back to stored prices. To keep it, the $30 plan (20,000 credits) covers `--every 600`, about 13,400 a month. Jack decides near that date; otherwise set `LIVE_CHECKER` to `off`.

**Trade-offs.** GitHub Actions can drop a run, and the next may start up to 30 minutes later. A gap over 12 minutes ends every spell as `unwatched`, so a price then has to last another 15 minutes. "Every few weeks" is the expected pace: 17 alerts' worth in all of 2023–24.

**Alternatives.** Alerting at once: refused, vanished prices were worth less. Alerting on early or off-line prices: refused, they showed about nothing. A new column for when a price reached 3%: not needed, because a new spell records it without a migration.

## ADR-176 — Alerts use a corrected value that passed a sealed test, and go out at once (MS-168) (2026-12-29)

**Context.** Jack's most important feature: be told of real value in time to bet it. Jack objected, rightly, that ADR-172's alerts waited 15 minutes and that a "3%" nobody had proven was misleading.

**What was wrong**

- **The wait.** "Gone within 15 minutes" mixed two opposites. In the last 3 days of 2023–24, 3% prices whose book then changed its price were worth +3.0%; those Pinnacle moved toward were worth −1.6%. Waiting threw away the best ones.
- **The number.** Pinnacle isn't a perfect fair price. On 2020–24, prices 3% better than Pinnacle's were worth +0.1% at the close when first seen.

**Decision**

- **A corrected value** (`packages/shared/src/real-value.ts`, twin of `research/.../real_value.py`). Two frozen linear steps: where Pinnacle will close, given BetOnline, the other sportsbooks, the book itself and who just moved; then what prices this good turned out to be worth. Linear, so the live version can match the tested one to nine decimals (`fixtures/real-value-cases.json`).
- **Tested once, on the sealed 2025 season** (Addendum BJ): **+1.58% per unit (+0.49 to +2.66), 128 prices, +1.51% predicted.** It passed. Jack approved opening 2025's game prices ahead of the January tests, whose rules were already frozen.
- **An alert goes out at the first check** that predicts 1% or more, from 3 days to 1 hour before kickoff, at the five tested books the owner has marked. Once for each side of a game's spread, total or moneyline. Quiet from midnight to 4 am Arizona time (Jack, 2026-12-30; first set to 11 pm to 7 am).
- **Every 5 minutes, and every minute in a game's last 6 hours,** when value was highest (+2.2% in both 2023–24 and 2025).
- **The page shows only the corrected value,** and the price at which it is gone. The older list, by gap to Pinnacle, stays for comparing prices and is no longer called value.
- **Every alert is scored** at Pinnacle's price 15 to 40 minutes before kickoff, and the page shows the running average beside the prediction.
- **Prices 3 to 7 days out don't alert.** They were worth about nothing in 2023–24.
- **No stake is shown.** That is Jack's decision.

**Storage.** `live_snapshots` keeps 30 hours of what the checker saw, one row about every 5 minutes, because the value depends on prices 15 minutes, an hour and a day ago. It is read once per run, then kept in memory, to save database transfer.

**Cost.** About 9,600 credits in a full week (864 a day, plus 180 for each fast hour), roughly 25,000 from January 1 to 22, under the existing cap of 30,000 a month. Bally Bet and Fanatics leave the request and BetOnline joins, so a check still costs 3 credits.

**What it doesn't prove**

- Closing value is a strong sign of profit, not profit. 2025's actual results were +8.2% (−8.4 to +26.3): consistent with the estimate and with much else.
- It is one season, and small: about six alerts a week at about 1.5% is roughly $50 a season at $25 a bet.
- Books can limit accounts that beat the close, and a price can be gone before the app opens. The "In the app?" buttons measure that.
- The test looked every 15 minutes and the live checker looks more often, so it will catch more brief prices. Their average may differ from the test's.
- FanDuel's prices were weaker than predicted in 2023–24 (+0.5%) and 2025 (−1.9%, −4.6 to +0.6). The tested rule includes it, so it stays; the live record will show whether it should.

**When to stop.** If the average closing value of the first 100 scored alerts is below zero, the alerts are turned off and the rule is reviewed.

**Alternatives.** Boosted trees: about as good in 2023–24, but harder to match exactly in the live checker. Refitting with 2025 included: refused, because that rule would be untested.

## ADR-178 — A bankroll on the account page, and bet sizes on the tested prices (MS-170) (2026-12-30)

**Context.** ADR-176 showed no stake, because sizing was Jack's separate decision. He has now asked for it: a bankroll in the account settings, and a size for each suggested bet that follows its value.

**Decision.**

- **`user_bankrolls`**: one whole-dollar amount per account, row security on, read and written only after the owner check. Clearing the field deletes the row.
- **Half Kelly, at most 2% of the bankroll** (`betSizes`, `packages/shared/src/bet-size.ts`): predicted value ÷ (decimal odds − 1) ÷ 2. So more value means a bigger bet, and longer odds a smaller one. Whole dollars, in fives from $20.
- **One stake for one result:** a game's spread and moneyline split a stake, because they win and lose together. A total is separate, and one side at two books is one bet.
- **Only the tested list gets sizes**, on the page and in the phone alert. The comparison with Pinnacle below it gets none: those gaps aren't proven value. Earlier prices and prices marked gone get none either, and the list is empty when the checker stops, so no size stands on an old price (ADR-108).

**Why half.** Full Kelly is best only if the value is exactly right. In 20,000 simulated seasons (`research/reports/bet-size.md`), half Kelly earned about as much as a flat $100 on $10,000 with smaller typical losses, and full Kelly's worst drop in five seasons was typically 38% against 20%. If the true value is half of what we predict, half Kelly is exactly the right size.

**Also decided.** Addendum BL tests longer odds, early prices and four more Arizona sportsbooks on 2026, the last season this rule hasn't seen. The page doesn't change unless it passes. Its prices go into two new pulls, `quarter` and `arizona`, so `main` stays exactly what the final test reads.

**Consequences.** Migration 0040. The bankroll is typed in, not worked out from logged bets, so it goes stale unless Jack updates it.

## ADR-177 — Alerts keep the last 3 days and odds of −200 to +200 (MS-169) (2026-12-30)

**Context.** Jack asked whether the 3-day window misses value, such as the Colts at +215 four days out, and whether only large values (3% or 5%) should count earlier.

**What was tried.** About 50 versions on 2020–24, then one, with BJ-1's rule unchanged, locked in Addendum BK and run once on 2025 prices it had never been scored on. Jack approved that run.

| Prices the alerts now ignore                              | 2023–24 (chosen there) | 2025 (the test)          |
| --------------------------------------------------------- | ---------------------- | ------------------------ |
| Both kinds together                                       | +1.3% (+0.0 to +2.6)   | **−0.1% (−2.1 to +1.9)** |
| Last 3 days, odds from ±200 to ±400, predicted 1% or more | +2.4% (+0.1 to +4.8)   | −2.9% (−7.2 to +0.6)     |
| 3 to 7 days out, predicted 2% or more                     | +0.8% (−0.8 to +2.2)   | +1.4% (−0.7 to +3.6)     |

**Decision**

- **The alerts don't change.** Neither kind is proven. Longer odds stay out.
- **Early prices stay a lead.** They were above zero in both periods, but never clearly. They go into the 2026 test after the final test, registered first and counting this look. 2025 isn't searched again.
- **A bigger early gap isn't a better one.** On 2023–24, early prices 5% better than Pinnacle's were worth −1.9% (−4.0 to +0.1) at the close: a large gap that early is more often a price about to be proven right.
- **The cutoff stays at 1%.** At 0.5% there are more alerts, but over five seasons no more total profit.
- **The value finder says why a price isn't an alert:** when its alerts open, or that the book or the odds are outside the rule. One short reason per price, in the column that held notes.

**How long alerts last** (2023–24, 242 alerts): the same price or better was still there 15 minutes later for 67% and an hour later for 44%; in the last 6 hours, 51% and 19%. Snapshots 15 minutes apart miss the briefest ones.

**Trade-offs.** The test was small. If early prices are truly worth +1.2%, it had about a 3 in 10 chance to show it, so good early prices may be passing by. An alert the evidence doesn't support would cost more trust than those are worth.

**Next lead.** The same rule at BetRivers and ESPN BET was worth +1.6% (+1.0 to +2.2) on 2023–24 with the five books, with about 17% more alerts. Jack has no account at either, so it isn't built.

## ADR-179 — Every Arizona book we have a feed for is valued live (MS-171) (2026-12-30)

**Context.** The top list covered only Jack's five books, and the odds pages read snapshots taken four times a day on the free plan, which has no Caesars or Fanatics. Jack asked for all books, for Caesars everywhere, and about bet365, Desert Diamond and BetCris.

**What we found** (`research/reports/book-prices-2026.md`, 209 games, prices only)

- **Caesars and Fanatics** are in the paid feed for every game, seconds old. Only the pages were missing them.
- **theScore Bet adds the most** to Jack's five: the best price on 15% more sides. It has or ties the best price on 21% of all sides, the most of any book.
- **bet365 adds almost nothing:** it has the best price on 3% of sides, and improves the best of nine by 0.02%. The cheapest feeds that list it cost about $10 to $100 a month. Not bought.
- **Desert Diamond posts Bally Bet's and BetRivers' odds.** Read once from its public page, 91 of 92 prices at the same line were the same as Bally Bet's. So its price is known without a feed. We don't copy its page on a schedule.
- **BetCris is unknown.** Its Arizona site shows odds only after a login, and no feed we found lists it. OddsPapi sells Bookmaker.eu's odds under its name; if the Arizona app matches those, it would add the best price on 11% of sides.

**Decision**

- **One request for thirteen feeds, six credits instead of three.** The live checker's monthly cap goes from 30,000 to 100,000 credits, out of the plan's 5 million, and it still stops with 5,000 left. Merging this is Jack's approval of that cap.
- **The frozen rule is untouched** (ADR-176). It judges every price from the same nine feeds (`RULE_FEEDS`); Bally Bet, Fanatics, Kalshi and ProphetX are valued but never move another book's answer. Exchange prices are valued after fees.
- **Proven or not is shown, not hidden.** The list has one line per side, at its best price. A side is proven if one of the five tested books has it too: a better price on the same bet can't be worth less. When only an untested book has it, the line says "Not proven yet" and gets no bet size and no alert, until Addendum BL's test (BL-4).
- **Phone alerts** still cover only books marked Registered, now including a better price at an untested book on a proven side.
- **`live_quotes`** keeps each game's newest prices, replaced at every check. The board, best price, value finder, game and bonus pages use it when it is newer than the last snapshot. History, signals and every registered study still read `odds_observations`, where nothing changes.

**Consequences.** Migration 0041. Pages are at most 5 minutes old while a game is within 3 days, and fall back to snapshots when the checker is off, as it will be if the paid plan ends. Alerts at the added books before Addendum BL's test are recorded but not read as evidence; BL's rule was locked first.

## ADR-186 — nflreadpy 0.2.1, and one snap-count loader for both nflverse sources (MS-178) (2026-12-31)

**Context.** We loaded nflverse data with `nflreadpy` 0.1.5. Version 0.2.0 (Dec 22) and 0.2.1 (Dec 29) change some defaults. At the same time nflverse changed some of the data itself, and in the offseason it changes where snap counts come from.

**What the new version changes for us.** We loaded every table we use with both versions at the same moment, 183 loads in all: 177 are the same in rows, columns, types, order and values. The other six:

| Load                                                | 0.1.5                         | 0.2.1                             | What we do                                                                                                                               |
| --------------------------------------------------- | ----------------------------- | --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `load_teams()`                                      | 36 rows                       | 32: OAK, SD, STL and LAR are gone | Ask for `current=False`, which is exactly the old table. Without it, an empty database rejects every game before a move (we saw it fail) |
| `load_teams(current=False)`                         | not available                 | 36 rows                           | as above                                                                                                                                 |
| `load_nextgen_stats()` with no season (three types) | this season                   | every season since 2016           | Nothing: every call names its seasons, and a test keeps it so                                                                            |
| `load_participation([2026])`                        | refused until the season ends | the same refusal                  | Nothing. It now also downloads the schedule, to see whether the season is over                                                           |

Smaller changes that don't touch our numbers: a failed download is tried three times, a new season starts on the Wednesday after Labor Day instead of the Thursday, and a stadium's roof can now read `retractable` instead of being empty. No game has that value today. `nfl_games.roof` keeps it empty, as before.

**What nflverse changed in the data, whichever version reads it.** These were already live on the site.

- **Next Gen Stats say `LA` for the Rams** in every season; `LAR` is gone. The Super Bowl now has nflverse's week number. This happened on December 16. We already turned `LAR` into `LA` everywhere we read them, so no join changes, and production holds no `LAR` row. Our cached copies are from December 20 and later, so they already had it: 2016–25's 5,551 weekly rushing rows are the same today.
- **Player ids were filled in.** Every snap-count row since 2013 now matches an NFL id, except one in 2024. In our October copy of the starters' snap shares, 224 rows across 2013–25 didn't. Of these, 223 match now, and three wrong matches were corrected.

**Nothing published moves.** We ran the daily job's commands with each version into its own empty database and compared every stored number: 1.7 million in the ratings alone. (Weather was only a dry run; it doesn't use nflverse files. The one-time 2003–15 archives weren't rebuilt.)

- Player values, advanced stats, games, context, injuries and snap counts are identical.
- Ratings, estimates and season odds differ by less than 0.00000000000001, the rounding noise of adding numbers in a different order. Running the old version twice gives the same noise. It also swaps two tied teams' schedule-strength ranks now and then, with either version.
- Two estimates first differed by half a point. That was news, not the version: a Washington safety was ruled out between the two runs. With the same news they agree.
- `pbp_pins.json` and every frozen parameter file are unchanged.

**The new snap counts.** nflverse now builds them from the NFL's official game books and publishes them beside the Pro Football Reference (PFR) ones, as `snap_counts_new_<season>`. It switches in the offseason.

| Season         | Players in both | Only PFR | Only game books | All three counts equal |
| -------------- | --------------- | -------- | --------------- | ---------------------- |
| 2025           | 26,610          | 3        | 8               | 99.8%                  |
| 2026, to wk 16 | 22,411          | 2        | 5               | 99.99%                 |

- **The game books are better.** PFR leaves out players such as Sauce Gardner (63 snaps), gives one player's 19 snaps to his brother, and has one garbled game (Chargers at Dolphins, 2025) that accounts for most differences. Ids, teams and weeks agree on every shared row.
- **Older seasons differ more:** 8% of rows in 2015, 4% in 2016, and 10–11% in 2019 and 2020 have some count that differs, mostly by one or two snaps. PFR's 2020 positions are also messier.
- **Three things about the file change:** it has the player's NFL id, a PFR id can be missing (9 rows, all in 2012), and names follow the NFL ("Michael Penix Jr.").
- **What the switch will do to the site.** We ran everything as if it had happened, for all seasons. The shown version's (v1.5's) game estimates don't move; v1.2's move by at most 0.02 points (v3 wasn't run). This season's odds move by less than 0.01 wins; the most in any season is 0.03 wins (2020). In advanced stats one player's numbers change visibly (Lynn Bowden, 2020: 214 routes become 175). Player values change visibly only where a count was wrong, most for Joe Fagnano (57 plays become 97). Three quarterbacks' names gain or lose a suffix.

**Decision**

- **Pin 0.2.1.** 0.1.5 would keep working today, but not follow nflverse's later changes.
- **One loader** (`snap_source.py`) for the five places that read snap counts. It takes either file and gives the same table, preferring the file's own NFL id. A player without a PFR id gets `gsis:<NFL id>` in its place, so the table's key still works.
- **It stops on a file it doesn't know:** a missing column, an unknown team, a row without any id, or more than 5% of rows with an unknown position, no NFL id, or a share above 1. A failed job is better than quietly missing players.
- **It also notices silence.** nflverse may leave the old file in place and stop updating it. `ingest snaps --check` fails when a final game has waited 7 days and none came after it. It is the daily job's last data step, so it turns the run red without stopping the ratings.
- **PFR's files are kept** as they were on 2026-12-31 (2012–26, local, not committed), because our parameters and studies were fitted on them.

**Trade-offs.** The daily job keeps past seasons' files in a cache. If that cache is ever rebuilt, the newly matched ids move 2026 values of offensive linemen by at most 0.01 points a game, and after the switch older seasons would come from the game books. We accept both rather than pin another dataset: the effects above are small, and the newer files are more correct.

**When nflverse switches.** Read one `ingest snaps --seasons 2025-2026 --dry-run`: it names the source it found. Then change the site's credit from "Pro Football Reference" to the NFL's game books for snap counts (PFR stays for yards after contact), and update this record.

## ADR-180 — Times in the reader's own zone (MS-172) (2026-12-31)

**Context.** Every time on the site was Eastern, set in one line of `lib/time.ts`. Jack wants each time in the zone they are in: MST in Arizona, PST in California.

**Decision**

- **The browser says where it is.** A small script in the page's head keeps its zone in a cookie (`tz`), and the server formats every time with it. Formatting on the server keeps times in the first HTML, with no script needed to read them.
- **No wrong time is ever drawn.** On a first visit the server guesses: Vercel's `x-vercel-ip-timezone` header, then Eastern. If the guess was wrong, or the reader has traveled, the script hides the page and loads it once more before anything is painted. That costs one extra load per move. The alternatives were worse: times that change after the page appears, or every time in its own browser component.
- **An open app follows the phone.** When the page comes back into view in a new zone, it saves the zone and renders again.
- **The cookie is not trusted.** Only a real IANA zone counts (`isTimeZone` in `packages/shared`), so a bad one falls back to the guess. Fixed offsets such as `-07:00` are refused: they ignore daylight saving.
- **The zone is an argument everywhere.** `formatKickoff(iso, zone)` doesn't compile without it. On the server, `await viewerZone()`; in a client component, `useZone()`. A test fails if any other file names a zone.
- **One reader's page never reaches another.** Reading the cookie makes a page render per request. No page was static, because the layout already reads the session.
- **Day headings use the same zone,** so a Sunday night game is under Monday in London.
- **Phone alerts use the owner's last saved zone** (`auth_users.time_zone`), for the time in the message and the quiet hours from midnight to 4 am. It is written after an owner's page is sent, only from the browser's own answer, never from a guess. Arizona until then.

**Still Eastern, on purpose:** NFL game days (a boost's "games on", and ESPN's return date compared with a game's day) and rules defined in Eastern time, such as the systems' "7 pm Eastern or later".

**Also in this migration.** `user_bets.max_stake`, an optional note of the most a book would take on a bet. Jack's limits differ by book and type of bet, and MS-174 needs them to say what a good price is worth in dollars.

**Consequences.** Migration 0042 adds two nullable columns. It must run before this code is deployed: the bet log and the alert sender both read them.

## ADR-181 — Tables fit at every window size (MS-173) (2026-12-31)

**Context.** Tables had a fixed minimum width and an `overflow-x-auto` box, which hides whatever doesn't fit. On the projections page that cut off the Super Bowl column at the usual desktop widths, and a record such as 13-4 broke onto two lines. Jack wants nothing cut off at any window size, and prefers one full-width column to two half-width ones.

**Decision**

- **Projections are one column:** AFC, then NFC, with the same column widths in every division, so the page reads as one long table. The conferences sit side by side only where both fit whole, and there the page is wider than the usual cap. That is from 1,536 px, or 1,680 px for a finished season, whose playoff badges need room beside the team's name.
- **Names give way first.** A narrow box shows "Commanders" for "Washington Commanders", then "WAS". Projections ask the box for its width (a container query), not the window, because two columns in a wide window are narrower than one in a laptop's.
- **From 640 to 1,023 px a table takes the width it has** (`app/tables.css`): no minimum, smaller text, tighter cells. Numbers never wrap at 640 px or wider. Short text cells say `whitespace-nowrap` themselves.
- **A few tables can't fit a tablet** (player stats, data coverage, the bet log). They are marked `wide-scroll`: under 1,280 px they scroll beside a fixed first column, with a shadow that shows there is more. From 1,280 px everything fits.
- **Phones keep their patterns** (ADR-135).

**The check.** `e2e/tables.spec.ts` opens every page at 390, 768, 1024, 1280, 1440, 1536, 1728 and 1920 px. It fails if a table is wider than its box, a short value wraps, a time or a record splits, or the page scrolls sideways. Long notes and labels may wrap. It failed on the old pages at 768 px. The boost and bet log tests run the same check on tables that are empty elsewhere (`e2e/table-check.ts`).

**In two fonts.** The site uses each computer's own font, and Linux's is about 8% wider than the Mac's. The first version fit on a Mac and failed in CI on Linux. The check now runs every width in the default font and again in a wide one (`Verdana, "DejaVu Sans"`), and lists every problem instead of stopping at the first. Every time in a table is first swapped for the widest one, so the result does not depend on the hour the test data was made. A failed check is fixed in the layout, never by choosing a font for the test. The bet log also keeps room for a profit from the start: in the wide font, saving a prop's result used to put the row on two lines and move the page 24 px.

**Consequences.** A new page goes in `e2e/pages.ts`, and its tables are checked from then on. A new table gets a phone pattern as before, which also gives it the tablet rules. Use `wide-scroll` only when a table truly can't fit.

## ADR-194 — Book limits, opposite moves and the coin toss (MS-187) (2027-01-02)

**Context.** Jack asked which of the posts they shared deserve a closer look, and whether anything delays being limited by a sportsbook. Addendum BW tested four ideas on opened seasons (`research/reports/limits-and-kickoff.md`). All of it is exploratory.

**What we found**

- **The coin toss is the best lead.** The team that received the opening kickoff scored the first touchdown 56.7% of the time in an even game (54.8 to 58.7, 2016–24). Against fair prices from 15 minutes before kickoff, its players scored first 1.17 times as often as expected and the other team's players 0.81 times. A team's past can't predict who receives: the forecast did worse than a coin toss.
- **Whether it can be bet is unknown.** Our history stops 15 minutes before kickoff and the toss comes about three minutes before it. Books may close the bet or move the price. `toss_watch` records real prices through those minutes, for Jack to approve.
- **Losing one book costs up to a quarter of the value rule's total.** On 2023–24, without BetMGM or DraftKings it fell 25 to 26%; without FanDuel, 2%. Prices found at FanDuel alone were worth +0.2% (−1.2 to +1.6). A second book had the same side only 7% of the time, so one alert can rarely be split between books.
- **Beating the close is the value itself,** so it can't be hidden. 63% of alerts beat Pinnacle's last price.
- **A book moving against Pinnacle** added +0.70 points beyond what the rule predicts (−0.01 to +1.42) on 316 prices. Pinnacle moving while the book stood still added +0.43 (+0.03 to +0.82), and a move by the book alone took away 0.40 (−0.75 to −0.04). Addendum BQ already tests nearly this on January 5, so nothing new is registered.
- **Second backs and third receivers aren't underpriced to score.** Betting every one listed lost 25% and 22%.

**Decision.** No rule, alert or sealed test changes. Accounts are protected only by honest means: one account per person, in that person's own name, at the book's posted limits. MarketScope won't suggest using another person's account or hiding a location.

## ADR-193 — Pinnacle stays the yardstick for player stats, and ProphetX's new fee (MS-186) (2027-01-02)

**Context.** Jack shared fifteen posts and asked what they could add. Two touched something this project assumes: a chart that says FanDuel moves before Pinnacle on player props, and a table of exchange fees.

**Decision**

- **Pinnacle stays the yardstick for player stats** (Addendum BV, `research/reports/prop-yardstick.md`). On 2023–24, at the same lines, its chances were closer to what happened than each of eight other books', FanDuel's included. The best mix of the two gave FanDuel 0 to 5% of the weight. By the addendum's own rule the question is closed, and no registered test changes.
- **What that doesn't say.** The differences are small. The chart covers three days, mostly basketball and hockey, so it may be right about those. Over hours, Pinnacle moved toward DraftKings, FanDuel, Caesars and BetOnline more than they moved toward it, so they do carry news its earlier price lacks. Prices that Pinnacle and FanDuel both called good returned +6.9% (−4.2 to +18.3) on 362 bets, nearly all of it in 2023: too few to act on.
- **ProphetX's fee is now 2.5% × price × (1 − price) for a taker,** as its schedule says for orders placed from 2026-12-09. The site used 2% of net winnings. An even-money price now costs 1.25% of the stake rather than about 1%. `fees.ts` has the new fee; `research/exchanges.py` keeps the old one, because the prices it studies came mostly before the change. **The January 5 run's ProphetX row therefore flatters prices after December 9 slightly.**
- **Novig now charges takers before games too** (3% × price × (1 − price)). It isn't open in Arizona and the site doesn't rank it. Earlier studies call it free of fees, which was true of the prices they used as far as we know; a new one must check.

## ADR-192 — The sealed tests stop at week 17, and the fantasy test's conversion is frozen (MS-183, MS-132) (2027-01-02)

**Context.** Every test on the sealed 2025–26 player prices waited for week 18, which ends January 10. Jack asked whether they could run sooner.

**Decision**

- **They stop at week 17** (Addendum BU, approved by Jack 2027-01-02) and may run from about January 5. Week 18 is 16 of 557 games. Skipping it widens the ranges by about 1.5% and gives the answers before that week's games and the playoffs. The date was moved before any sealed result was seen, no rule changed, and each test still runs once.
- **One place sets it:** `run_final_test.LAST_WEEK`. The gate and the list of games both read it, so the other runners no longer filter for themselves.
- **Not today:** running now would lose 15 more games for three days' gain, and running now and again later would give luck two chances.
- **`fantasy_rule.json` is frozen** (Addendum BS, Amendment A). It moves Pinnacle's chance to an app's line with the shape that did best on 2023: a count for pass attempts, a normal spread for the other six stats. On 2024 none was dropped. Pinnacle hardly priced rush attempts in 2023–24, so they count only on its own line.
- **PrizePicks lines offered one way only are left out.** They were about a third of its 2024 lines, and on January 1 such lines carried their own payouts, which the feed doesn't show.

**On 2024,** PrizePicks picks at 55% or more won 56.9% (50.9 to 62.8) of 225, and Underdog's 54.6% (47.8 to 61.5) of 183. That season has been used before, so it proves nothing. Pinnacle's last look gave those picks about 54.6%, close to the 54.3% break-even: **expect a close result.**

## ADR-191 — Fantasy picks are judged as whole entries, and recorded in the cloud (MS-185) (2027-01-01)

**Context.** The apps sell entries of two or more picks, never one. Jack asked to hear about picks only when the entry is worth more than it costs.

**Decision**

- **The entry decides, not the count of good picks.** Two picks need 57.7% each, three need 55.0%, and five or six flexible ones about 54.2%. So two picks at 56% lose, and six at 55% gain. `fantasy_live` now prints the best entry at each app, or says there is none.
- **One pick per game,** so picks are close to independent and the app doesn't change the payout for picks that go together. Never across apps.
- **`fantasy-picks.yml` records good picks** hourly from 48 hours before kickoff and every 10 minutes from 6, in one table, `fantasy_looks`. Lasting time, entries and results are worked out from that log later, so nothing else is stored.
- **At most 75,000 credits, January 2027 only.** Each look is written at full price before it is paid for.
- **No alerts, and nothing is read before Addendum BS has run.** Choosing the best of hundreds of estimates overstates them: on 2024 results, PrizePicks picks that several books put at 54% or more won 52.6% of 430.

## ADR-190 — A finder for fantasy-app picks, valued against several sharp books (MS-184) (2027-01-01)

**Context.** Jack wants the fantasy apps searched for value, the way a public account does it: compare each line with every sharp source, and act when the app lags.

**Decision**

- **`fantasy_live`** reads PrizePicks, Underdog and Pick6 in about 20 stats, touchdowns included, and compares each side with Pinnacle, Circa, Novig, ProphetX and BetOnline. It needs at least two of them and uses the middle one.
- **Why several:** Pinnacle alone flagged four quarterback lines on 2027-01-01 that other books posted exactly as PrizePicks did. On 2024 results, Pinnacle and the other books were about equally accurate, and only 13 picks had them disagree, so neither side can be called right.
- **Longshots are left out.** The first run listed 414 "good" sides, nearly all long shots priced by one exchange. With the margin taken out by the power method, two sources needed and a 30% floor, 8 of 3,480 were left, the best +4.5%.
- **Multipliers count.** Underdog's and Pick6's are in the feed. PrizePicks' aren't, so a line it offers one way only is skipped.

**Addendum BS doesn't change.** It tests Pinnacle alone, as registered. Nothing from this finder is claimed, sized or shown on the site.

## ADR-189 — Fantasy apps get one fuller test, on sealed seasons (MS-183) (2027-01-01)

**Context.** Jack asked whether a public account's claim that fantasy apps are the easiest to beat had been explored properly. It hadn't: Addendum BR left out lines that differ from Pinnacle's, which is most of that method. Counting them on 2024 gave 56.5% on 329 picks, a lead with a wide range.

**Decision**

- **One registered test on 2025–26 (Addendum BS),** in all eight stats Pinnacle prices. 2024 was looked at first, so it only helps build the rule.
- **Every app the source has is bought,** because up to ten cost the same as one.
- **Sides with a payout other than standard are dropped** when the files are built, and counted.
- **It waits for the final test,** which needs the same Pinnacle prices to stay unread.
- **Longest receptions were planned and dropped:** Pinnacle has none in 2025–26. Rush attempts take their place.

**"No touchdown" picks aren't in it.** They have no history in our source. On PrizePicks they now pay less than a standard pick, and the three seen on 2027-01-01 would lose about 8% a pick at Pinnacle's and Circa's fair prices.

## ADR-188 — Jobs leave the chat session: posted picks move to GitHub Actions (MS-181, MS-182) (2027-01-01)

**Context.** Jack asked that no automation depend on an open Claude session, and whether Docker would help. Everything that collects, checks and alerts already ran in GitHub Actions. What didn't: reading two public accounts' touchdown picks (Jack's signed-in browser), two price lists for checking by hand, and the one-time test on January 5.

**Decision**

- **Posted picks: `posted-picks.yml`.** X's official API replaces the browser. It costs $0.005 a post and nothing when there is nothing new. The two accounts wrote about 97 posts a month this season, so that is well under $5 a month even with replies, and a pick is seen within minutes instead of 40 minutes before kickoff. **A browser robot (Playwright in a container) was considered and rejected:** X's developer rules ban browser automation and name permanent suspension as the penalty, it would need Jack's login stored on a server, and X's bot checks would stop it without warning.
- **No AI reads the posts.** Both accounts write picks in a steady form. The parser finds 90 of one account's 94 graded picks of 2026 (three of the others are team defenses) and 36 of the other's 38 team bets. What it can't place is counted, never guessed.
- **The fair price is the one already tested:** `pick_log.fair` for a game's first touchdown, `team_first.fair` for a team's. A pick is priced again until kickoff, every 2 hours and then every 15 minutes, because Pinnacle posts late.
- **An alert needs a price 5% better than fair** at the owner's books, after cutting the chance by 17% for prices longer than +1000. For a team's first touchdown no feed has prices, so the posted price is used and the alert says so. It always says "not proven yet" and gives no stake.
- **Stored in `posted_picks`** with the closing chance and the result, so the accounts can be judged later. The accounts are numbers there, and their names are a repository secret, because the repo is public.
- **The January 5 test runs on Jack's Mac through launchd** (`scripts/mac`). The paid history may not leave private storage, and one run doesn't justify moving it. The script buys the rest of week 17 inside the approved cap, needs the rehearsal to match, and can't run the test twice.
- **Boost questions stay in chat** (MS-181): `parlays` answers from stored prices, free.

**Docker: not for the scheduled jobs.** Each GitHub Actions run already starts in a clean, throwaway machine with pinned versions. Docker earns its place when something must run without stopping on a server we choose, which is what a trading program would need: a container with a fixed version, one command to start or stop it, and the same image tested first with pretend money. That is when it will be added.

**Trade-offs.** GitHub can start a scheduled run late, so runs hand over to each other while games are near. The watcher needs a paid odds plan: after January 22 it must be switched off or given fewer looks.

## ADR-187 — Two follow-up tests, registered before their data (MS-179, MS-180) (2026-12-31)

**Context.** Following Pinnacle's move by itself failed (Addendum BN), but Jack asked whether it helps when the price is already good, and whether PrizePicks' lines can be beaten.

**Decision**

- **Pinnacle's move joins the 2026 run as its own test (Addendum BQ).** Addendum BL and the live rule don't change. A first look on 2020–24 suggested a large gain. A fuller one, with every season priced from the other four, cut it to +0.3 points, and alerting only on those sides would have earned fewer units. It is registered as it stands, with the low chance of passing written down.
- **PrizePicks is tested on 2024 (Addendum BR)** against Pinnacle's chance at its own line, only where that line is the same or harder. Nothing is converted, so the chance can only be understated.

**Consequences.** No code reads the move to choose an alert. A PrizePicks result on 2024 would be a lead that needs unopened seasons.

## ADR-183 — Pinnacle's move is shown as context, because following it was worth nothing (MS-175) (2026-12-31)

**Context.** A public account lists, around noon Eastern, the sides Pinnacle has moved toward since opening. Jack asked what to use from it. We tested its rule once, as it describes it (Addendum BN), on 2020–24.

**What we found** (`research/reports/pinnacle-leans.md`; expected profit per unit at Pinnacle's last pregame price, best price at Jack's five books)

| Steady leans at noon                           | Prices | Value (95% range)    | Actual profit (95% range) |
| ---------------------------------------------- | ------ | -------------------- | ------------------------- |
| All (the test)                                 | 1,328  | −3.2% (−3.4 to −3.0) | −2.5% (−8.4 to +3.3)      |
| 4 or more other books followed                 | 1,174  | −3.1% (−3.4 to −2.9) | −2.2% (−8.4 to +4.3)      |
| The best price also beat Pinnacle's fair price | 79     | −0.1% (−0.9 to +0.7) | +0.4% (−20.5 to +22.1)    |
| The other side of the same games               | 1,328  | −3.1% (−3.3 to −2.9) | −3.5% (−9.8 to +3.1)      |

- The leaned side was worth no more than the other side, or than leans dealt to the wrong games (−3.3%). By noon the move is already in the price.
- Circa agreeing couldn't be tested: there is no Circa price for those seasons. Neither could the account's public-betting labels or its strength labels.

**Decision**

- **No alert, filter, order or stake uses the move.** The live rule already reads Pinnacle's last 24 hours, together with the price, and that is unchanged (ADR-176).
- **The game page gets a "Why this price" panel** that shows the move and says what the test found. It explains a price; it doesn't recommend a side.
- **One calculation, `pinnacleMove`** (`packages/shared/src/pinnacle-move.ts`), measures it as the study did: every price becomes a no-vig chance at Pinnacle's line now, so a line move and a price move are in the same unit.

**The panel**

- **For each market:** the side Pinnacle moved toward and by how many points of chance; its first line we saw and its line now; the biggest step and the two looks it lies between; whether the side ever switched; and how many of the other books followed, naming those that haven't, moved the other way or have no price at Pinnacle's latest look. A book first seen after the move is named as that, not as one that stayed put.
- **Under 0.05 points of chance is no move.** It would print as 0.0, and the live checker's memory is rounded.
- **Books are measured from Pinnacle's first price we saw**, not from their own earlier ones. Exchanges aren't compared, and no book here enters the consensus or a signal (ADR-107).
- **Data the site already stores, no new table.** Upcoming games: `odds_observations` (Pinnacle since 2026-12-22, a few looks a day), `live_snapshots` (every few minutes for the last 30 hours) and the prices on the page. A price its book hadn't updated for 20 minutes is left out. Finished games: `line_moves`, to the minute, once imported; until then the same looks as before kickoff.
- **Circa only on finished games.** Its moves are imported after the game, and we have no live source for it: the paid feed returned no Circa price when we asked for 2023–24. Upcoming games say so.
- **Words:** "the first price we saw", never "opening line"; "at all 18 looks" beside "yes, it held", since looks a few hours apart can miss a switch.
- **The synthetic data has one finished game**, so the browser tests cover that version of the panel too.

**Trade-offs.** The panel can make a move look like a reason to act, so it carries the test's result in one line. An early week game may have only a few looks, and then "never flipped" says little; the number of looks is shown.

## ADR-184 — Live betting isn't pursued on game lines (MS-176) (2026-12-31)

**Context.** Jack asked whether betting during games could add value. It had never been tested, because the research lake drops every price from kickoff on. OddsPapi's free history has them.

**Decision.** No live betting alerts, page or paper record for game lines, and weeks 10–17 of the in-play history stay unopened. Study: Addendum BO, `research/reports/live-betting.md`.

- **The headline passed and isn't accepted.** Prices 2% or more better than Pinnacle's that lasted 30 seconds were worth +3.6% (+1.8 to +5.4) by Pinnacle's price five minutes later. But the same bets "won" as much with other games' final scores, which the registered check forbids.
- **Judge a price by a source that didn't create the gap.** The other sportsbooks valued the same prices at +0.1% when they appeared, and at +1.8% five minutes later against Pinnacle's own +4.4%. A gap measured by Pinnacle and graded by Pinnacle flatters itself.
- **The feed can't tell a slow book from a late feed.** Its times are when the collector heard a price. Some prices stay marked open long after the book has moved.

**What was built.** `lake/in_play.py` keeps the in-play part of the history in `fixtures/oddspapi/local/inplay/` (gitignored), apart from the lake, so the lake's dataset ID doesn't change. It costs no billable request for weeks 1–9 and about 47 seconds a game. `in_play.py` holds the rules for suspended lines, silent feeds, counting once and judging.

**Also found.** Before kickoff, the average of Pinnacle, Novig and Kalshi was slightly closer than Pinnacle alone to where nine other books ended (a typical miss of 0.87 points against 0.95). One half-season, so no rule changes.

**What would reopen it.** Our own record of in-play prices from a paid feed, with our receipt times, checked against what an app shows. That needs credits and Jack's yes.

## ADR-185 — Boosted parlays: what a set of bets is worth, and which same-game slips we can judge (MS-177) (2026-12-31)

**Context.** Jack asked which 1 to 4 bets a profit boost is worth the most on, and whether a same-game parlay's price is fair. The bonuses page valued parlays with Pinnacle's plain price at the exact number of legs the offer needs, and couldn't value same-game slips.

**What we found** (Addendum BP, registered first; 2018–24 only)

- **The finder's estimate holds.** On 104 days of 2020–24, at five books with a 25% boost, the best three bets in different games were predicted to average +17.2% and averaged **+17.3% (+15.9 to +18.6)** at Pinnacle's close. The bets themselves were worth −1.2% each, so nearly all of it is the boost. Without a boost, the best three averaged −3.3% (−4.3 to −2.3).
- **More legs help less than they seem to.** One, two, three and four legs averaged +12.1%, +16.0%, +17.3% and +16.9%, and won about 43%, 23%, 13% and 7% of the time.
- **Bets in one game move together in ways we can measure.** One number per pair of kinds, fitted on 2018–21, was checked on 2022–24. Seven of eight families passed, and so did slips of three. **Two touchdown scorers together, and slips of four, didn't.**

**Decision**

- **`leg-chances.ts` values every live game-line price** with the frozen rule's two steps and keeps the lower answer. The rule itself (`real-value.ts`) isn't touched, and a fixture test fails if the two ever differ. No correction is taken off: the check found none to make.
- **`parlay-finder.ts` tries every combination** of 1 to 4 bets, one a game, at one book. It shows the best set for each number of legs with its chance, average and swing, and says when fewer legs would be better. It handles minimum odds and legs, a limit on extra winnings, pushes and prices older than 30 minutes. It works at any book with live prices, but only the five tested books count as checked.
- **Outside 1 hour to 3 days before kickoff it says nothing,** instead of falling back to the plain gap.
- **`same-game.ts` gives a slip a fair price and a cautious one,** or says why it can't. A slip is good value only at the cautious price. Quarterback runs, whole-number lines, two scorers and slips of four or more are "can't judge".
- **The bonuses page shows both, to the owner only.** Each saved boost, and the offer typed by hand, gets its best parlay from prices the live checker already stored, so it costs no credits. The checker adds each price's value and chances to `live_quotes`; the query behind members' pages and the API leaves them out. Two parlay boosts never use the same result, and neither do a parlay boost and another boost's best single bet.
- **The slip check reads a screenshot or typed bets.** The reader has a second closed schema, shares the monthly limit of 60 pictures, and stores nothing. The owner corrects the bets first. Game bets use stored prices. Player bets ask for Pinnacle's price of that one game, 1 credit for each kind of bet, inside the page's 400 a month, and only after everything free has passed. A player line must be exactly Pinnacle's. Team points can't be judged, because we have no fair price for them.
- **No stake outlives its prices.** Both answers go away once their oldest price is 30 minutes old.
- **Fantasy apps: research only** (`research/reports/fantasy-apps.md`). Fliff and ReBet exclude Arizona.

**Trade-offs.** The links were measured with our own estimates of each player, which know less than a sportsbook, so they may be a little too high: a same-game slip could look slightly better than it is. No past same-game price is free, so what books charge for them is untested. Actual parlay results are too noisy to confirm anything (+11%, −22 to +49, for three legs); the close is the evidence.

## ADR-182 — Crossed prices against Pinnacle: registered, rebuilt twice on 2023–24, tested once on 2025–26 (MS-174) (2026-12-31)

**Context.** A price is _crossed_ when betting it and Pinnacle's opposite side would lock in a profit. A public teacher of this kind of betting bets the softer side of such prices. A scratch exploration on 2023–24 found it the strongest lead on player props so far. Addendum BM fixes the rule and the one test; this records what the proper code found first.

**What we found on 2023–24** (`research/reports/crossed-prices-rehearsal.md`, `crossed-prices-checks.md`). The rule was chosen on these seasons, so these figures flatter it.

| Jack's five books                      | Settled bets | Value at Pinnacle's last price | Actual profit          |
| -------------------------------------- | ------------ | ------------------------------ | ---------------------- |
| The rule, six looks                    | 877          | +2.9% (+2.3 to +3.4)           | +7.9% (+0.8 to +14.9)  |
| Without the last look                  | 593          | +2.9% (+2.3 to +3.4)           | +11.0% (+2.4 to +19.1) |
| Found at the last look                 | 284          | can't be judged                | +1.5% (−10.7 to +14.4) |
| Pinnacle's prices dealt to other games | 18,204       | −7.5%                          | −7.9%                  |

- **A second calculation found the same 881 bets** from the raw answers, with no shared code: the same look, book, line, price, result and value for each.
- **Against the exploration:** its 878 bets are all there. Three more appear because team tags in names are now removed. Completions and passing touchdowns are now scored (62 bets), and lines that moved now have a value (122 bets, +2.2%), which is why the value is +2.9% and not +3.1%. No earlier result changed.
- **Not a stale price at Pinnacle.** Both quotes were read within a minute of each other for 64% of bets, with the same value. Pinnacle changed its price later on 96% of the bets whose line still stood, mostly against the bet, and +1.4% was left even then.
- **Not a few games or players.** At most nine bets in a game and 14 on a player. One bet per game is worth +2.7% (+2.0 to +3.4). Profit is fragile, though: without the ten most profitable players it is +2.4% (−4.6 to +9.1).
- **Rounding matters.** The history keeps prices at two decimals. With the exact American odds behind them, about a quarter of the bets were not quite crossed. The others were worth +3.0%.
- **Most last a while.** Of player stats crossed at 12 or 6 hours out, 80% were still up an hour later, and those were worth as much.
- **Exchanges, 2026 weeks 1–9** (`crossed-exchanges.md`, exploratory): crossed player stats were worth more when an exchange with at least $100 waiting agreed (+8.4% on 19 prices, against +4.8% on 13 where it didn't; gap +3.6 points, +0.6 to +7.2). At $250 the gap is +3.0 (−0.8 to +7.4). That is too few prices, and more than one amount was tried, so it is a lead for its own later test. Addendum BM doesn't change. Game lines had too few to compare.

**Decision**

- **One test, once,** on 2025 and 2026 through week 18: `run_crossed --final`, after the final test and every test behind it. Value must have a lower limit above +0.5%, and profit must be above zero.
- **Until then nothing is claimed.** No size, no alert, and "Not proven yet" wherever it shows.
- **The live rule is the tested rule.** `crossedPrices` in `packages/shared/src/crossed.ts` finds exactly the same crossed prices as the research code on 1,140 stored answers. It reuses the bet log's `pinnaclePropIn` for Pinnacle's chance.
- **`small_markets.quotes` takes its markets as arguments** instead of a copy being made. Its defaults are unchanged, and the frozen final test and its anytime-touchdown follow-up give identical output before and after.

**The live list, switched off.** Each game gets 30 looks from 48 hours out, the study's six among them: every 4 hours, then every 2, every 30 minutes from 6 hours and every 15 from 90 minutes. That is one request for the 16 markets at Pinnacle and the five books, at most 16 credits. `crossed-prices.yml` runs only when the repository variable `CROSSED_PRICES` is `on`, with its own cap of 40,000 credits a month.

- **Its own ledger,** `crossed_checks`, written before each request. Sharing the live checker's would have let either use up the other's cap, and a restart could have paid twice.
- **Shown only on the owner's value page:** the price's age, when we first saw it, and the other side at another of the owner's books when both together return 1% or more. A price leaves 20 minutes after the feed last read it, so the list is mostly empty between the early looks. That is better than showing prices nobody has checked.
- **Pinnacle's chance now isn't shown as a value.** The study measured value at Pinnacle's last price, and the two would be confused.
- **The usual limit** is the middle of at least five limits noted in the bet log at that book, for player props and touchdowns apart. The log has no type for alternate lines, halves or team totals, and a main spread's limit would mislead, so those show none.
- **One unusable price no longer empties an answer.** Books now and then post decimal 1.00, which has no American price. `eventPrices` skips that outcome and keeps the rest.

**Trade-offs.** The last look makes a third of the bets and can't be judged by a later price, so it counts in the profit only. Crossed prices overlap the final test's own props rule, so a pass of both isn't two pieces of evidence.
