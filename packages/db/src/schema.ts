// MarketScope relational schema (PostgreSQL 17, Drizzle ORM).
//
// Design principles (see docs/DATA_DICTIONARY.md):
// - odds_observations is APPEND-ONLY. We never update a price; each collection run
//   adds a new observation, which is what makes historical replay possible.
// - Invariants that must never be violated are enforced by the database itself
//   (CHECK / UNIQUE / FK), not only by application code.
// - TypeScript keys are camelCase; columns are snake_case (drizzle `casing`).
// - Every table has Row-Level Security ENABLED with NO policies. On Supabase, tables in
//   `public` are reachable through the REST Data API with the (public) publishable key;
//   RLS without policies denies those roles everything. Our own connections use the
//   table owner, which bypasses RLS (ADR-018).

import { sql } from "drizzle-orm";
import {
  bigint,
  boolean,
  check,
  date,
  doublePrecision,
  index,
  integer,
  jsonb,
  numeric,
  pgEnum,
  pgTable,
  primaryKey,
  text,
  timestamp,
  unique,
  uniqueIndex,
  uuid,
} from "drizzle-orm/pg-core";

const tstz = () => timestamp({ withTimezone: true, mode: "string" });

export const marketType = pgEnum("market_type", ["h2h", "spreads", "totals"]);
export const selection = pgEnum("selection", ["HOME", "AWAY", "OVER", "UNDER"]);
export const requestType = pgEnum("request_type", ["live", "historical", "props"]);
export const ingestionStatus = pgEnum("ingestion_status", [
  "started",
  "completed",
  "failed",
  "skipped",
  // Finished, but some requested data is missing (e.g. a book's history too large to parse). Never
  // reported as completed, so the gap stays visible and can be retried (ADR-071).
  "partial",
]);

/** One NFL game. Team orientation comes from the provider's home/away fields, never alphabetical. */
export const events = pgTable(
  "events",
  {
    id: uuid().primaryKey().defaultRandom(),
    providerEventId: text().notNull().unique(),
    sportKey: text().notNull(),
    /** NFL season year (games in Jan/Feb belong to the previous year's season). */
    season: integer().notNull(),
    /** Not provided by the odds feed; filled later from a schedule source (ADR-009). */
    week: integer(),
    homeTeam: text().notNull(),
    awayTeam: text().notNull(),
    /** Updated on every upsert: the provider moves it for flexed games and actual kickoffs. */
    commenceTimeUtc: tstz().notNull(),
    createdAt: tstz().notNull().defaultNow(),
    updatedAt: tstz().notNull().defaultNow(),
  },
  (t) => [index("events_commence_time_idx").on(t.commenceTimeUtc)],
).enableRLS();

/** Provider feeds (bookmaker keys). Kept in sync by the collector from COLLECTED_BOOKMAKERS. */
export const bookmakers = pgTable("bookmakers", {
  key: text().primaryKey(),
  displayName: text().notNull(),
  regionHint: text(),
  /** True for a board column's preferred feed; false for fallbacks like `hardrockbet`. */
  isPrimary: boolean().notNull().default(false),
  enabled: boolean().notNull().default(true),
}).enableRLS();

/** One attempt-tracked collection job. Makes ingestion observable and idempotent. */
export const ingestionRuns = pgTable(
  "ingestion_runs",
  {
    id: uuid().primaryKey().defaultRandom(),
    /** Idempotency key: `live:nfl:<slot>` for scheduled runs, `manual:<uuid>` otherwise. */
    jobKey: text().notNull().unique(),
    provider: text().notNull(),
    requestType: requestType().notNull(),
    requestedSnapshotAt: tstz(),
    providerSnapshotAt: tstz(),
    startedAt: tstz().notNull().defaultNow(),
    finishedAt: tstz(),
    status: ingestionStatus().notNull().default("started"),
    attempt: integer().notNull().default(1),
    httpStatus: integer(),
    durationMs: integer(),
    creditsUsed: integer(),
    creditsRemaining: integer(),
    eventsSeen: integer().notNull().default(0),
    quotesSeen: integer().notNull().default(0),
    /** Normalization issue counts by code, e.g. {"BOOKMAKER_MISSING": 61}. */
    issueCounts: jsonb().$type<Record<string, number>>(),
    errorCode: text(),
    /** Sanitized: never contains request URLs or credentials. */
    errorMessage: text(),
  },
  (t) => [index("ingestion_runs_started_at_idx").on(t.startedAt.desc().nullsFirst())],
).enableRLS();

/** Raw provider response per run, so normalizer fixes can be re-applied without re-buying data. */
export const ingestionPayloads = pgTable("ingestion_payloads", {
  ingestionRunId: uuid()
    .primaryKey()
    .references(() => ingestionRuns.id, { onDelete: "cascade" }),
  receivedAt: tstz().notNull(),
  payload: jsonb().notNull(),
}).enableRLS();

/** Append-only: one bookmaker price for one selection, as observed by one ingestion run. */
export const oddsObservations = pgTable(
  "odds_observations",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    ingestionRunId: uuid()
      .notNull()
      .references(() => ingestionRuns.id),
    eventId: uuid()
      .notNull()
      .references(() => events.id),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    marketType: marketType().notNull(),
    selection: selection().notNull(),
    /** Spread/total line; NULL for moneylines. numeric (not float) so −3.5 is stored exactly. */
    point: numeric({ precision: 5, scale: 1, mode: "number" }),
    americanPrice: integer().notNull(),
    /** Provider-reported market last_update. */
    bookmakerUpdatedAt: tstz(),
    /** When our collector received the response (or the historical snapshot time). */
    observedAt: tstz().notNull(),
    isLive: boolean().notNull(),
    source: text().notNull().default("the-odds-api"),
  },
  (t) => [
    // One observation per selection per run per observed_at (featured markets have one
    // line each). Live runs have a single observed_at; historical imports derive many
    // snapshot times within one run. Leading with ingestion_run_id also makes this the
    // index for "rows of run X".
    unique("odds_observations_run_selection_time_uq").on(
      t.ingestionRunId,
      t.eventId,
      t.bookmakerKey,
      t.marketType,
      t.selection,
      t.observedAt,
    ),
    // Serves "history of one selection at one book, newest first" and latest-quote lookups.
    index("odds_observations_history_idx").on(
      t.eventId,
      t.marketType,
      t.selection,
      t.bookmakerKey,
      // NULLS FIRST matches "ORDER BY observed_at DESC" (see market_signals_recent_idx).
      t.observedAt.desc().nullsFirst(),
    ),
    check(
      "odds_observations_point_matches_market",
      sql`(${t.marketType} = 'h2h') = (${t.point} IS NULL)`,
    ),
    check(
      "odds_observations_selection_matches_market",
      sql`(${t.marketType} IN ('h2h', 'spreads') AND ${t.selection} IN ('HOME', 'AWAY'))
        OR (${t.marketType} = 'totals' AND ${t.selection} IN ('OVER', 'UNDER'))`,
    ),
    check(
      "odds_observations_valid_american_price",
      sql`${t.americanPrice} <= -100 OR ${t.americanPrice} >= 100`,
    ),
  ],
).enableRLS();

/**
 * Derived market signals (Signal Lab). Recomputed from odds_observations by versioned,
 * pure definitions in @marketscope/shared; each row cites the observations it came from.
 * Recompute replaces rows per (event, signal_type, algorithm_version) in one transaction.
 */
export const marketSignals = pgTable(
  "market_signals",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    /** e.g. line_move, book_divergence (text: new types don't need a migration). */
    signalType: text().notNull(),
    algorithmVersion: integer().notNull(),
    marketType: marketType().notNull(),
    selection: selection(),
    bookmakerKey: text().references(() => bookmakers.key),
    /** When the signal became observable (end of its evidence window). */
    detectedAt: tstz().notNull(),
    windowStart: tstz().notNull(),
    windowEnd: tstz().notNull(),
    /** Points, cents, or a signed key number, depending on signal_type. */
    value: doublePrecision().notNull(),
    details: jsonb().$type<Record<string, unknown>>().notNull(),
    evidenceObservationIds: bigint({ mode: "number" }).array().notNull(),
    computedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    // Matches listSignals' ORDER BY (detected_at DESC, id) so LIMIT stops early instead of
    // sorting every row in the window (MS-023 EXPLAIN review, docs/PERFORMANCE.md).
    // NULLS FIRST is what a plain "ORDER BY … DESC" means; the planner won't match an index
    // with different null ordering, even on a NOT NULL column.
    index("market_signals_recent_idx").on(t.detectedAt.desc().nullsFirst(), t.id),
    index("market_signals_event_idx").on(t.eventId, t.signalType, t.algorithmVersion),
    check("market_signals_window_order", sql`${t.windowStart} <= ${t.windowEnd}`),
  ],
).enableRLS();

/**
 * Minute-level main-line history (MS-042, ADR-052): one row each time a book's main line
 * changed, from provider change logs (OddsPapi). Separate from odds_observations, whose rows
 * are snapshots on our collection cadence. Both sides travel together so a no-vig price can
 * be computed from any row. Side 1 = HOME (spreads, h2h) or OVER (totals). A row with no
 * prices records a suspension (the main line was off the board for at least a minute).
 */
export const lineMoves = pgTable(
  "line_moves",
  {
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    marketType: marketType().notNull(),
    /** Provider time of the change. */
    changedAt: tstz().notNull(),
    /** Home team's spread or the total; NULL for moneylines and suspensions. */
    point: numeric({ precision: 5, scale: 1, mode: "number" }),
    price1: integer(),
    price2: integer(),
    /** Maximum stake per side, kept for the reference books only (Pinnacle, Bookmaker.eu). */
    limit1: integer(),
    limit2: integer(),
    source: text().notNull(),
    ingestedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    // Also the index for "one book's history in one game, in time order".
    primaryKey({ columns: [t.eventId, t.bookmakerKey, t.marketType, t.changedAt] }),
    check("line_moves_prices_paired", sql`(${t.price1} IS NULL) = (${t.price2} IS NULL)`),
    check(
      "line_moves_point_matches_market",
      sql`CASE WHEN ${t.price1} IS NULL OR ${t.marketType} = 'h2h' THEN ${t.point} IS NULL
        ELSE ${t.point} IS NOT NULL END`,
    ),
    check(
      "line_moves_valid_american_prices",
      sql`${t.price1} IS NULL OR ((${t.price1} <= -100 OR ${t.price1} >= 100)
        AND (${t.price2} <= -100 OR ${t.price2} >= 100))`,
    ),
  ],
).enableRLS();

/**
 * Ghost-market corrections to line_moves (MS-058, ADR-065): for a book and market whose main line
 * the feed's dead markets distorted, the whole corrected timeline. line_moves stays as derived
 * (pre-registered studies read it); the replay page reads line_moves with these applied.
 */
export const lineMoveFixes = pgTable(
  "line_move_fixes",
  {
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    marketType: marketType().notNull(),
    changedAt: tstz().notNull(),
    point: numeric({ precision: 5, scale: 1, mode: "number" }),
    price1: integer(),
    price2: integer(),
    limit1: integer(),
    limit2: integer(),
    source: text().notNull(),
    ingestedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.eventId, t.bookmakerKey, t.marketType, t.changedAt] }),
    check("line_move_fixes_prices_paired", sql`(${t.price1} IS NULL) = (${t.price2} IS NULL)`),
    check(
      "line_move_fixes_point_matches_market",
      sql`CASE WHEN ${t.price1} IS NULL OR ${t.marketType} = 'h2h' THEN ${t.point} IS NULL
        ELSE ${t.point} IS NOT NULL END`,
    ),
    check(
      "line_move_fixes_valid_american_prices",
      sql`${t.price1} IS NULL OR ((${t.price1} <= -100 OR ${t.price1} >= 100)
        AND (${t.price2} <= -100 OR ${t.price2} >= 100))`,
    ),
  ],
).enableRLS();

/**
 * Paper portfolio (MS-045b, ADR-056): hypothetical positions from pre-registered systems, placed
 * before kickoff at a real book's posted line and graded after the game. Hypothetical only: nothing
 * here is a wager. Placement columns are immutable (trigger in migration 0018); only the grading
 * columns change. mode: live (placed before kickoff by the scheduled job), reconstructed (from
 * snapshots stored before kickoff, created afterward) or synthetic (demo/e2e databases only).
 */
export const paperPositions = pgTable(
  "paper_positions",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    /** e.g. wong-V0, F1 … F10 (definitions: research/PREREGISTRATION.md Addenda E and F). */
    strategy: text().notNull(),
    mode: text().notNull(),
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId),
    season: integer().notNull(),
    week: integer().notNull(),
    kickoffUtc: tstz().notNull(),
    /** spread, total or teaser_leg (a teaser leg's price applies when legs are paired). */
    market: text().notNull(),
    /** nflverse team abbreviation, or over/under. */
    side: text().notNull(),
    /** The book's line from the side's perspective (team spread) or the total. */
    line: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    teasedLine: numeric({ precision: 5, scale: 1, mode: "number" }),
    price: integer(),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    /** When the quote used was observed (a snapshot before kickoff). */
    quoteObservedAt: tstz().notNull(),
    placedAt: tstz().notNull().defaultNow(),
    /** Units risked (1 unless the strategy sizes by edge, e.g. model-edge-open-prop; ADR-089). */
    stake: doublePrecision().notNull().default(1),
    result: text(),
    /** Pinnacle's closing line for the same side (or the nflverse close), and CLV in points. */
    closeLine: numeric({ precision: 5, scale: 1, mode: "number" }),
    closeSource: text(),
    clv: doublePrecision(),
    gradedAt: tstz(),
  },
  (t) => [
    unique("paper_positions_strategy_game_mode_uq").on(t.strategy, t.gameId, t.mode),
    index("paper_positions_season_idx").on(t.season, t.strategy),
    check("paper_positions_mode", sql`${t.mode} IN ('live', 'reconstructed', 'synthetic')`),
    check("paper_positions_stake", sql`${t.stake} > 0`),
    check("paper_positions_market", sql`${t.market} IN ('spread', 'total', 'teaser_leg')`),
    check(
      "paper_positions_result",
      sql`${t.result} IS NULL OR ${t.result} IN ('win', 'loss', 'push')`,
    ),
    check("paper_positions_quote_before_kickoff", sql`${t.quoteObservedAt} < ${t.kickoffUtc}`),
    check(
      "paper_positions_live_before_kickoff",
      sql`${t.mode} <> 'live' OR ${t.placedAt} < ${t.kickoffUtc}`,
    ),
    check(
      "paper_positions_teaser_shape",
      sql`(${t.market} = 'teaser_leg') = (${t.teasedLine} IS NOT NULL)
        AND (${t.market} = 'teaser_leg' OR ${t.price} IS NOT NULL)`,
    ),
  ],
).enableRLS();

/**
 * Two-leg teasers as they could really have been placed (MS-102, ADR-124): both legs from one book's
 * lines in one snapshot, before the first kickoff. No price is stored: no feed carries teaser prices, so
 * the site applies a published one. Placement is immutable; only the two results may be filled in.
 */
export const paperTeasers = pgTable(
  "paper_teasers",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    /** wong-V0, wong-V1, wong-V2 or wong-model, as in paper_positions. */
    strategy: text().notNull(),
    mode: text().notNull(),
    season: integer().notNull(),
    week: integer().notNull(),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    quoteObservedAt: tstz().notNull(),
    placedAt: tstz().notNull().defaultNow(),
    /** Leg 1 kicks off first (ties by team). Lines are from the leg's team's perspective. */
    game1: text()
      .notNull()
      .references(() => nflGames.gameId),
    kickoff1: tstz().notNull(),
    side1: text().notNull(),
    line1: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    teased1: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    result1: text(),
    game2: text()
      .notNull()
      .references(() => nflGames.gameId),
    kickoff2: tstz().notNull(),
    side2: text().notNull(),
    line2: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    teased2: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    result2: text(),
    gradedAt: tstz(),
  },
  (t) => [
    unique("paper_teasers_leg1_uq").on(t.strategy, t.mode, t.game1),
    unique("paper_teasers_leg2_uq").on(t.strategy, t.mode, t.game2),
    index("paper_teasers_season_idx").on(t.season, t.strategy),
    check("paper_teasers_mode", sql`${t.mode} IN ('live', 'reconstructed', 'synthetic')`),
    check("paper_teasers_two_games", sql`${t.game1} <> ${t.game2}`),
    check(
      "paper_teasers_order",
      sql`${t.kickoff1} <= ${t.kickoff2} AND ${t.quoteObservedAt} < ${t.kickoff1}`,
    ),
    check(
      "paper_teasers_live_before_kickoff",
      sql`${t.mode} <> 'live' OR ${t.placedAt} < ${t.kickoff1}`,
    ),
    check(
      "paper_teasers_results",
      sql`(${t.result1} IS NULL OR ${t.result1} IN ('win', 'loss', 'push'))
        AND (${t.result2} IS NULL OR ${t.result2} IN ('win', 'loss', 'push'))`,
    ),
  ],
).enableRLS();

/**
 * What each system picks in the coming games at the latest snapshot (MS-104): rewritten after every odds
 * collection, so it is a preview, not a record. The record is paper_positions.
 */
export const systemPicks = pgTable(
  "system_picks",
  {
    strategy: text().notNull(),
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId),
    /** spread, total or teaser_leg, with side and line as in paper_positions. */
    market: text().notNull(),
    side: text().notNull(),
    line: numeric({ precision: 5, scale: 1, mode: "number" }).notNull(),
    teasedLine: numeric({ precision: 5, scale: 1, mode: "number" }),
    bookmakerKey: text()
      .notNull()
      .references(() => bookmakers.key),
    quoteObservedAt: tstz().notNull(),
    /** The system's own probability or model margin, where it has one. */
    estimate: doublePrecision(),
    computedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.strategy, t.gameId] }),
    check("system_picks_market", sql`${t.market} IN ('spread', 'total', 'teaser_leg')`),
  ],
).enableRLS();

/**
 * One run of the system factory on one slate of bets (MS-109, Addendum AJ), written by the nightly research job.
 * `info` holds the funnel: rules generated, systems scored, how many passed and how many luck would pass.
 */
export const factoryRuns = pgTable(
  "factory_runs",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    /** prices, openers or closing (the control group). */
    slate: text().notNull(),
    ranAt: tstz().notNull().defaultNow(),
    gitCommit: text().notNull(),
    /** Kickoff of the latest game included. */
    through: tstz().notNull(),
    info: jsonb().notNull(),
  },
  (t) => [
    index("factory_runs_slate_idx").on(t.slate, t.ranAt.desc()),
    check("factory_runs_slate", sql`${t.slate} IN ('prices', 'openers', 'closing')`),
  ],
).enableRLS();

/**
 * The best systems of each slate's latest run, replaced by the next run: at most a thousand a slate, plus every
 * system that passed. All of them would not fit the free database; the full results are Parquet files.
 */
export const factorySystems = pgTable(
  "factory_systems",
  {
    /** Hash of the system's definition, the same in every run. */
    id: text().primaryKey(),
    runId: bigint({ mode: "number" })
      .notNull()
      .references(() => factoryRuns.id, { onDelete: "cascade" }),
    /** model, movement, price or situation: the most specific information the system uses. */
    family: text().notNull(),
    market: text().notNull(),
    /** A retail book, `best` of them, or `standard` (-110). */
    source: text().notNull(),
    hours: integer(),
    conditions: text().array().notNull(),
    gamesEarly: integer().notNull(),
    early: doublePrecision().notNull(),
    gamesLater: integer().notNull(),
    later: doublePrecision().notNull(),
    bets: integer().notNull(),
    /** Raw average value per unit over both periods, and its standard error. */
    mean: doublePrecision().notNull(),
    se: doublePrecision().notNull(),
    /** The average shrunk toward similar systems: what to expect next. */
    estimate: doublePrecision().notNull(),
    /** scored, passed (more than luck explains), or validated (held up in the later period too). */
    stage: text().notNull(),
  },
  (t) => [
    index("factory_systems_run_idx").on(t.runId, t.estimate.desc()),
    check("factory_systems_stage", sql`${t.stage} IN ('scored', 'passed', 'validated')`),
    check(
      "factory_systems_family",
      sql`${t.family} IN ('model', 'movement', 'price', 'situation')`,
    ),
    check("factory_systems_market", sql`${t.market} IN ('spreads', 'totals')`),
  ],
).enableRLS();

// ---- Football context (ADR-028) -------------------------------------------------------------
// Written only by the Python app `apps/football` (nflverse ingest). The schema lives here so
// there is one migration history, one drift check, and RLS on every table.

/** NFL teams by nflverse abbreviation. Relocated teams keep their historical abbreviation
 *  (OAK, SD, STL) and point at the current franchise, so ratings follow the franchise. */
export const nflTeams = pgTable("nfl_teams", {
  abbr: text().primaryKey(),
  /** Current franchise abbreviation (OAK -> LV, SD -> LAC, STL -> LA; otherwise itself). */
  franchise: text().notNull(),
  fullName: text().notNull(),
  nickname: text().notNull(),
  conference: text().notNull(),
  division: text().notNull(),
  /** Exact `home_team`/`away_team` string used by the odds feeds, for linking events. */
  oddsApiName: text(),
}).enableRLS();

/** One-attempt-tracked football ingest job (same claim/idempotency pattern as ingestion_runs). */
export const nflIngestRuns = pgTable(
  "nfl_ingest_runs",
  {
    id: uuid().primaryKey().defaultRandom(),
    /** e.g. `schedules:2016-2026:<utc date>` or `manual:<uuid>`. */
    jobKey: text().notNull().unique(),
    dataset: text().notNull(),
    startedAt: tstz().notNull().defaultNow(),
    finishedAt: tstz(),
    status: ingestionStatus().notNull().default("started"),
    attempt: integer().notNull().default(1),
    rowsUpserted: integer().notNull().default(0),
    /** nflverse release tag / file checksum, so a dataset version is reproducible. */
    sourceVersion: text(),
    errorMessage: text(),
  },
  (t) => [index("nfl_ingest_runs_started_at_idx").on(t.startedAt.desc().nullsFirst())],
).enableRLS();

/** One NFL game from the nflverse schedule. Results and observed weather are POST-HOC: they
 *  never feed features for the same game (CLAUDE.md football rules 1-2). */
export const nflGames = pgTable(
  "nfl_games",
  {
    /** nflverse game_id, e.g. `2026_01_NE_SEA`. */
    gameId: text().primaryKey(),
    season: integer().notNull(),
    /** REG, WC, DIV, CON, SB. */
    gameType: text().notNull(),
    week: integer().notNull(),
    kickoffUtc: tstz().notNull(),
    homeTeam: text()
      .notNull()
      .references(() => nflTeams.abbr),
    awayTeam: text()
      .notNull()
      .references(() => nflTeams.abbr),
    neutralSite: boolean().notNull(),
    divisionGame: boolean().notNull(),
    homeRestDays: integer(),
    awayRestDays: integer(),
    homeScore: integer(),
    awayScore: integer(),
    overtime: boolean(),
    /** When our ingest first saw the final score. Null for games already final at backfill:
     *  the import time is never assigned to historical data. */
    finalObservedAt: tstz(),
    stadiumId: text(),
    stadium: text(),
    /** dome, outdoors, open, closed (as played; retractable status is unknown pre-game). */
    roof: text(),
    surface: text(),
    observedTempF: integer(),
    observedWindMph: integer(),
    referee: text(),
    homeCoach: text(),
    awayCoach: text(),
    /** nflverse's schedule QB fields: a projected starter before the game, not always corrected after it
     *  (6.5% of 2024 team-games name a QB who didn't start; ADR-077). Prefer the *StarterQbId columns. */
    homeQbId: text(),
    awayQbId: text(),
    /** The QB who took his team's first dropback (play-by-play; filled by the team-stats job, ADR-077).
     *  Post-hoc: null until the game's play-by-play is in. */
    homeStarterQbId: text(),
    awayStarterQbId: text(),
    /** nflverse closing line, converted to OUR home orientation (negative = home favored).
     *  A labeled benchmark: never copied into odds_observations (no observation timestamp). */
    nflverseCloseHomeSpread: numeric({ precision: 4, scale: 1, mode: "number" }),
    nflverseCloseTotal: numeric({ precision: 4, scale: 1, mode: "number" }),
    nflverseCloseHomeMoneyline: integer(),
    nflverseCloseAwayMoneyline: integer(),
    /** Link to the odds event for the same game (teams + kickoff within 36 h). */
    eventId: uuid()
      .unique()
      .references(() => events.id, { onDelete: "set null" }),
    updatedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    index("nfl_games_season_week_idx").on(t.season, t.week),
    index("nfl_games_kickoff_idx").on(t.kickoffUtc),
    check("nfl_games_teams_differ", sql`${t.homeTeam} <> ${t.awayTeam}`),
    check("nfl_games_scores_together", sql`(${t.homeScore} IS NULL) = (${t.awayScore} IS NULL)`),
  ],
).enableRLS();

/** One team's offense (and own special teams) in one final game, aggregated from nflverse
 *  play-by-play (`apps/football/.../team_stats.py`). A team's defense is its opponent's row.
 *  Rates are NULL when they have no denominator. Rebuilt whole per season, so a definition
 *  change is a new `stats_version`, never a silent mix. */
export const nflTeamGameStats = pgTable(
  "nfl_team_game_stats",
  {
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    opponent: text()
      .notNull()
      .references(() => nflTeams.abbr),
    season: integer().notNull(),
    /** REG or POST. */
    seasonType: text().notNull(),
    week: integer().notNull(),
    isHome: boolean().notNull(),
    /** Scrimmage plays with EPA: passes (incl. sacks, scrambles) and runs, incl. penalty-nullified ones. */
    plays: integer().notNull(),
    dropbacks: integer().notNull(),
    rushes: integer().notNull(),
    earlyDownPlays: integer().notNull(),
    /** Win probability 20-80%, quarters 1-4, not the last 2 minutes of a half. */
    neutralPlays: integer().notNull(),
    /** Raw EPA per play. */
    epaPerPlay: doublePrecision(),
    epaPerDropback: doublePrecision(),
    epaPerRush: doublePrecision(),
    earlyDownEpaPerPlay: doublePrecision(),
    /** Model channel: luck-adjusted, capped (±4.5), WP-weighted EPA per play (design.py). */
    adjEpaPerPlay: doublePrecision(),
    adjEpaPerDropback: doublePrecision(),
    adjEpaPerRush: doublePrecision(),
    /** Sum of WP weights (effective plays) behind adj_epa_per_play. */
    adjWeight: doublePrecision().notNull(),
    successRate: doublePrecision(),
    dropbackSuccessRate: doublePrecision(),
    rushSuccessRate: doublePrecision(),
    /** Passes of 20+ and runs of 10+ yards, per play. */
    explosiveRate: doublePrecision(),
    /** Explosiveness: mean EPA on successful plays. */
    epaPerSuccess: doublePrecision(),
    /** Completion % over expected, in percentage points. */
    cpoe: doublePrecision(),
    sacks: integer().notNull(),
    sackRate: doublePrecision(),
    neutralPassRate: doublePrecision(),
    /** Pass rate over expected (pass - xpass) on neutral plays, as a fraction. */
    proe: doublePrecision(),
    /** Pace: seconds between consecutive neutral snaps of one drive (gaps over 60 s excluded). */
    neutralSecondsPerPlay: doublePrecision(),
    shotgunRate: doublePrecision(),
    noHuddleRate: doublePrecision(),
    interceptions: integer().notNull(),
    /** Passes defensed by the opponent, interceptions included. */
    passesDefensed: integer().notNull(),
    /** Own fumbles on scrimmage plays. */
    fumbles: integer().notNull(),
    fumblesLost: integer().notNull(),
    /** Actual minus expected EPA from fumble recoveries (positive = lucky). */
    fumbleLuckEpa: doublePrecision().notNull(),
    /** Actual minus expected EPA from interceptions given passes defensed (positive = lucky). */
    intLuckEpa: doublePrecision().notNull(),
    fourthDownAttempts: integer().notNull(),
    fourthDownConversions: integer().notNull(),
    drives: integer().notNull(),
    /** Points scored by the offense on its drives (TDs incl. tries, FGs). */
    drivePoints: integer().notNull(),
    /** Average drive start, own yard line (1-99). */
    avgStartYardline: doublePrecision(),
    /** Drives that reached the opponent 40. */
    scoringOpps: integer().notNull(),
    scoringOppPoints: integer().notNull(),
    stPlays: integer().notNull(),
    /** Net special-teams EPA from this team's perspective (both teams sum to 0). */
    stEpa: doublePrecision().notNull(),
    fgAttempts: integer().notNull(),
    fgMade: integer().notNull(),
    /** Expected FGs made from a distance-only make model (2016-22 fit). */
    fgExpected: doublePrecision().notNull(),
    xpAttempts: integer().notNull(),
    xpMade: integer().notNull(),
    /** Kick and punt return TDs scored. */
    returnTds: integer().notNull(),
    /** Interception and fumble return TDs scored by this team on defense. */
    defensiveTds: integer().notNull(),
    /** Flags against the team (incl. declined/offsetting, as nflverse counts). */
    penalties: integer().notNull(),
    penaltyYards: integer().notNull(),
    statsVersion: text().notNull(),
    updatedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.gameId, t.team] }),
    index("nfl_team_game_stats_team_season_idx").on(t.team, t.season, t.week),
  ],
).enableRLS();

/** Snap counts per player per game (PFR via nflverse), current and previous season only;
 *  older seasons are read from nflverse directly for modeling (ADR-030). */
export const nflPlayerGameSnaps = pgTable(
  "nfl_player_game_snaps",
  {
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    season: integer().notNull(),
    week: integer().notNull(),
    pfrPlayerId: text().notNull(),
    /** nflverse/NFL id (joins injury reports and play-by-play); NULL when PFR id is unmapped. */
    gsisId: text(),
    player: text().notNull(),
    position: text(),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    offenseSnaps: integer().notNull(),
    offensePct: doublePrecision(),
    defenseSnaps: integer().notNull(),
    defensePct: doublePrecision(),
    stSnaps: integer().notNull(),
    stPct: doublePrecision(),
  },
  (t) => [
    primaryKey({ columns: [t.gameId, t.pfrPlayerId] }),
    index("nfl_player_game_snaps_gsis_idx").on(t.gsisId, t.season, t.week),
  ],
).enableRLS();

/** Injury-report history (nflverse), current and previous season. Append-only before kickoff:
 *  each status change seen before the team's kickoff is a new row with `first_seen_at` = when
 *  our daily job first saw it (live). Rows first seen after kickoff, and all history, are
 *  backfill rows with `first_seen_at` NULL: the final report, assumed known pre-game (ADR-030). */
export const nflInjuryReports = pgTable(
  "nfl_injury_reports",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    season: integer().notNull(),
    week: integer().notNull(),
    gameType: text().notNull(),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    /** The team's game that week (NULL if not in nfl_games). */
    gameId: text().references(() => nflGames.gameId, { onDelete: "set null" }),
    gsisId: text().notNull(),
    fullName: text().notNull(),
    position: text(),
    /** Out, Doubtful, Questionable, or NULL (practice report only). */
    reportStatus: text(),
    reportPrimaryInjury: text(),
    reportSecondaryInjury: text(),
    practiceStatus: text(),
    practicePrimaryInjury: text(),
    contentHash: text().notNull(),
    firstSeenAt: tstz(),
    lastSeenAt: tstz(),
  },
  (t) => [
    index("nfl_injury_reports_week_idx").on(t.season, t.week, t.team),
    index("nfl_injury_reports_player_idx").on(t.gsisId),
    unique("nfl_injury_reports_live_key").on(t.season, t.week, t.team, t.gsisId, t.firstSeenAt),
    uniqueIndex("nfl_injury_reports_backfill_key")
      .on(t.season, t.week, t.team, t.gsisId)
      .where(sql`${t.firstSeenAt} IS NULL`),
  ],
).enableRLS();

/** Coaching staff and play-callers by team-week span (ADR-031), loaded from the curated
 *  `apps/football/data/coaching_staff.csv`. Exactly one head coach, one offensive and one
 *  defensive play-caller cover every week of every team-season (validated before load).
 *  role: HC, OC, DC, STC, or PC (called plays without one of those titles). */
export const nflCoachingStaff = pgTable(
  "nfl_coaching_staff",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    season: integer().notNull(),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    role: text().notNull(),
    /** Stable across teams: the Wikipedia article title when one exists, else `name:<slug>`. */
    coachId: text().notNull(),
    coachName: text().notNull(),
    fromWeek: integer().notNull(),
    toWeek: integer().notNull(),
    offensePlaycaller: boolean().notNull(),
    defensePlaycaller: boolean().notNull(),
    /** Where the title comes from (nflverse schedules, a Wikipedia revision, or a news source). */
    sourceUrl: text(),
    /** list | direct | bracketed | stint | rule (see DATA_DICTIONARY); NULL when not a play-caller. */
    playcallerBasis: text(),
    playcallerSourceUrl: text(),
  },
  (t) => [
    unique("nfl_coaching_staff_span_key").on(t.season, t.team, t.role, t.coachId, t.fromWeek),
    index("nfl_coaching_staff_coach_idx").on(t.coachId),
    check("nfl_coaching_staff_weeks", sql`${t.fromWeek} <= ${t.toWeek}`),
    check("nfl_coaching_staff_role", sql`${t.role} IN ('HC', 'OC', 'DC', 'STC', 'PC')`),
  ],
).enableRLS();

/** Point-in-time weather forecasts for a game's window (kickoff hour + 3), from Open-Meteo's
 *  Previous Runs API (ADR-032): lead_days N = predicted at least N x 24 h before the hour.
 *  Lead 0 = the latest run before kickoff. Outdoor and retractable-roof venues only. */
export const nflWeatherForecasts = pgTable(
  "nfl_weather_forecasts",
  {
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    leadDays: integer().notNull(),
    forecastHourUtc: tstz().notNull(),
    temperatureF: doublePrecision().notNull(),
    windMph: doublePrecision().notNull(),
    gustMph: doublePrecision().notNull(),
    precipIn: doublePrecision().notNull(),
    source: text().notNull(),
    fetchedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.gameId, t.leadDays] }),
    check("nfl_weather_forecasts_lead", sql`${t.leadDays} BETWEEN 0 AND 7`),
  ],
).enableRLS();

/** Pre-game context per team per game (ADR-032): rest, travel, time zones, altitude, road
 *  streaks, coaching tenure. All known before kickoff. */
export const nflGameContext = pgTable(
  "nfl_game_context",
  {
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    opponent: text()
      .notNull()
      .references(() => nflTeams.abbr),
    season: integer().notNull(),
    week: integer().notNull(),
    /** False for both teams at a neutral site. */
    isHome: boolean().notNull(),
    neutralSite: boolean().notNull(),
    divisionGame: boolean().notNull(),
    venueKey: text().notNull(),
    /** outdoor, dome, retractable (open/closed unknown before the game). */
    roofType: text().notNull(),
    restDays: integer(),
    restDiff: integer(),
    byeBefore: boolean(),
    shortWeek: boolean(),
    homeVenueKey: text().notNull(),
    travelKm: doublePrecision().notNull(),
    /** Venue UTC offset minus the team's home UTC offset at kickoff. */
    tzShiftHours: doublePrecision().notNull(),
    /** Kickoff in the team's home time zone (e.g. 10.0 for a Pacific team at 1 pm ET). */
    bodyClockKickoffHour: doublePrecision().notNull(),
    venueLocalKickoffHour: doublePrecision().notNull(),
    altitudeM: integer().notNull(),
    altitudeChangeM: integer().notNull(),
    /** Consecutive games away from home (neutral counts), this one included; 0 at home. */
    roadStreak: integer().notNull(),
    hcCoach: text(),
    offPlaycaller: text(),
    defPlaycaller: text(),
    /** Consecutive prior games with the franchise; NULL when the run began before our data. */
    hcTenureGames: integer(),
    offPlaycallerTenureGames: integer(),
    defPlaycallerTenureGames: integer(),
    newOffPlaycaller: boolean(),
    newDefPlaycaller: boolean(),
  },
  (t) => [
    primaryKey({ columns: [t.gameId, t.team] }),
    index("nfl_game_context_team_season_idx").on(t.team, t.season, t.week),
  ],
).enableRLS();

/**
 * MarketScope Ratings snapshots (MS-030b, ADR-035): the KenPom contract for every team after every
 * week (week 0 = preseason prior), filtered = point-in-time. Written by apps/football; one row per
 * (model_version, season, week, team). See docs/DATA_DICTIONARY.md and docs/RATINGS.md.
 */
export const ratingSnapshots = pgTable(
  "rating_snapshots",
  {
    modelVersion: text().notNull(),
    season: integer().notNull(),
    /** Ratings after all games through this week; 0 = preseason (after season reversion). */
    week: integer().notNull(),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    /** Expected margin vs an average team on a neutral field, points per game. */
    adjEm: doublePrecision().notNull(),
    adjEmSe: doublePrecision().notNull(),
    adjEmRank: integer().notNull(),
    /** Points per drive vs an average defense (higher is better). */
    adjO: doublePrecision().notNull(),
    adjOSe: doublePrecision().notNull(),
    adjORank: integer().notNull(),
    /** Points per drive allowed vs an average offense (lower is better; rank 1 = best). */
    adjD: doublePrecision().notNull(),
    adjDSe: doublePrecision().notNull(),
    adjDRank: integer().notNull(),
    /** Special-teams points per game vs average. */
    adjSt: doublePrecision().notNull(),
    adjStSe: doublePrecision().notNull(),
    adjStRank: integer().notNull(),
    /** Drives per team-game vs an average opponent (rank 1 = fastest). */
    adjPace: doublePrecision().notNull(),
    adjPaceSe: doublePrecision().notNull(),
    adjPaceRank: integer().notNull(),
    /** ≈ share of the rating still carried by the preseason prior (variance now / variance at week 0). */
    priorWeight: doublePrecision().notNull(),
    /** Unit ratings, EPA/play (success: rate; ppd: points per drive) above average; defense = allowed. */
    passOff: doublePrecision().notNull(),
    passDef: doublePrecision().notNull(),
    rushOff: doublePrecision().notNull(),
    rushDef: doublePrecision().notNull(),
    succOff: doublePrecision().notNull(),
    succDef: doublePrecision().notNull(),
    ppdOff: doublePrecision().notNull(),
    ppdDef: doublePrecision().notNull(),
    games: integer().notNull(),
    wins: integer().notNull(),
    losses: integer().notNull(),
    ties: integer().notNull(),
    pointsFor: integer().notNull(),
    pointsAgainst: integer().notNull(),
    /** Sum over games of P(win | that game's net adjusted EPA, venue). */
    expectedWins: doublePrecision().notNull(),
    pythagWins: doublePrecision().notNull(),
    /** Wins (+ half ties) minus expected wins. */
    luck: doublePrecision().notNull(),
    luckRank: integer().notNull(),
    /** Luck decomposition: one-score games (wins), fumble and INT luck (EPA), FG luck (points), return/defensive TDs. */
    oneScoreLuck: doublePrecision().notNull(),
    fumbleLuck: doublePrecision().notNull(),
    intLuck: doublePrecision().notNull(),
    fgLuck: doublePrecision().notNull(),
    returnTdDiff: integer().notNull(),
    /** Venue-adjusted mean current AdjEM of opponents played; NULL before a team's first game. */
    sos: doublePrecision(),
    sosRank: integer(),
    oppAdjO: doublePrecision(),
    oppAdjD: doublePrecision(),
    nondivSos: doublePrecision(),
    /** Remaining regular-season opponents (NULL when none remain). */
    remainingSos: doublePrecision(),
    remainingGames: integer().notNull(),
    /** Five Factors, season to date (raw): success rate, EPA per successful play, average start yard line, points per trip inside the 40, turnovers per game. */
    offSuccessRate: doublePrecision(),
    defSuccessRate: doublePrecision(),
    offExplosiveness: doublePrecision(),
    defExplosiveness: doublePrecision(),
    offStartYardline: doublePrecision(),
    defStartYardline: doublePrecision(),
    offPointsPerOpp: doublePrecision(),
    defPointsPerOpp: doublePrecision(),
    offTurnovers: doublePrecision(),
    defTurnovers: doublePrecision(),
    computedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.modelVersion, t.season, t.week, t.team] }),
    index("rating_snapshots_team_idx").on(t.team, t.season, t.week),
  ],
).enableRLS();

/**
 * Season projections (MS-034, ADR-042): simulated rest-of-season odds for every team before week 1
 * (week 0) and after every regular-season week, from the same point-in-time state as
 * rating_snapshots. Written by apps/football (`ingest projections`); replaced per model version.
 */
export const seasonProjections = pgTable(
  "season_projections",
  {
    modelVersion: text().notNull(),
    season: integer().notNull(),
    /** Projection after all games through this week (matches rating_snapshots.week); 0 = preseason. */
    week: integer().notNull(),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    /** Simulated seasons behind the probabilities. */
    sims: integer().notNull(),
    /** Regular-season games whose results were fixed (not simulated). */
    gamesPlayed: integer().notNull(),
    /** Team strength used for playoff games: points vs average on a neutral field, incl. its QB term. */
    strength: doublePrecision().notNull(),
    /** Mean regular-season wins and P(exactly k wins) for k = 0..17. */
    meanWins: doublePrecision().notNull(),
    winDist: jsonb().$type<number[]>().notNull(),
    playoffP: doublePrecision().notNull(),
    divisionP: doublePrecision().notNull(),
    seed1P: doublePrecision().notNull(),
    /** Wins the conference (reaches the Super Bowl) / wins the Super Bowl. */
    confP: doublePrecision().notNull(),
    sbP: doublePrecision().notNull(),
    computedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.modelVersion, t.season, t.week, t.team] }),
    index("season_projections_team_idx").on(t.team, t.season, t.week),
    check(
      "season_projections_p_range",
      sql`${t.playoffP} BETWEEN 0 AND 1 AND ${t.divisionP} BETWEEN 0 AND 1 AND ${t.seed1P} BETWEEN 0 AND 1 AND ${t.confP} BETWEEN 0 AND 1 AND ${t.sbP} BETWEEN 0 AND 1`,
    ),
  ],
).enableRLS();

/**
 * Model evaluation runs (MS-032b, ADR-039): one row per scored run of a frozen model version, e.g. the
 * one-time 2025 test. A version can have only one "test" run.
 */
export const modelRuns = pgTable(
  "model_runs",
  {
    id: uuid().primaryKey().defaultRandom(),
    modelVersion: text().notNull(),
    /** validation, test (the untouched season, once), forward (live scorecard snapshots). */
    runKind: text().notNull(),
    seasons: text().notNull(),
    games: integer().notNull(),
    /** Per-model metrics with CIs, as written by the report generator. */
    metrics: jsonb().$type<Record<string, unknown>>().notNull(),
    /** sha256 of the canonical params JSON the run used. */
    paramsSha256: text().notNull(),
    codeSha: text().notNull(),
    notes: text(),
    ranAt: tstz().notNull(),
    createdAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    check("model_runs_kind", sql`${t.runKind} IN ('validation', 'test', 'forward')`),
    uniqueIndex("model_runs_one_test_per_version")
      .on(t.modelVersion)
      .where(sql`${t.runKind} = 'test'`),
  ],
).enableRLS();

/**
 * Live forward test (MS-032b, ADR-039): append-only model estimates made before kickoff. Each daily run
 * adds a row per upcoming game; rows are never updated. The scorecard uses the last row before kickoff.
 */
export const modelPredictions = pgTable(
  "model_predictions",
  {
    modelVersion: text().notNull(),
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    predictedAt: tstz().notNull(),
    kickoffUtc: tstz().notNull(),
    homeTeam: text().notNull(),
    awayTeam: text().notNull(),
    /** Expected home margin (points) and the model's total. */
    expectedMargin: doublePrecision().notNull(),
    expectedTotal: doublePrecision(),
    homeScore: doublePrecision(),
    awayScore: doublePrecision(),
    pHome: doublePrecision().notNull(),
    /** Expected starting QBs (gsis ids) and the probability each plays. */
    homeQb: text(),
    awayQb: text(),
    homeQbP: doublePrecision(),
    awayQbP: doublePrecision(),
    /** Additive contributions to the margin, e.g. {"ratings": 3.1, "home": 0.3, "qb": -1.2, "absences": -0.4}. */
    contributions: jsonb().$type<Record<string, number>>().notNull(),
    /**
     * Provenance (ADR-074): the frozen parameters, feature schema, code commit and a content hash of
     * the inputs (results, play-by-play channels, expected starters) behind this estimate. Null for
     * rows written before it was recorded.
     */
    paramsSha256: text(),
    featureSchemaSha256: text(),
    codeSha: text(),
    inputSha256: text(),
    /** scheduled (daily, post-game) or post_inactives: the estimate made after a kickoff window's
     *  inactive lists (kickoff.py, ADR-084). A window is done only once a post_inactives estimate exists. */
    estimateKind: text().notNull().default("scheduled"),
  },
  (t) => [
    primaryKey({ columns: [t.modelVersion, t.gameId, t.predictedAt] }),
    check("model_predictions_before_kickoff", sql`${t.predictedAt} < ${t.kickoffUtc}`),
    check("model_predictions_p_range", sql`${t.pHome} >= 0 AND ${t.pHome} <= 1`),
    check(
      "model_predictions_estimate_kind",
      sql`${t.estimateKind} IN ('scheduled', 'post_inactives')`,
    ),
    index("model_predictions_game_idx").on(t.gameId),
  ],
).enableRLS();

/**
 * The matchup injuries view (MS-061, ADR-079): every listed player behind a game's latest estimate per
 * model version, with the inputs the estimate used and his term in it. `impact` is points of his own
 * team's margin; the non-QB terms add up to the estimate's "absences" contribution and the expected
 * QB's to "qb". Replaced on every run until kickoff (the estimate itself is in model_predictions).
 */
export const nflGameAvailability = pgTable(
  "nfl_game_availability",
  {
    modelVersion: text().notNull(),
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId, { onDelete: "cascade" }),
    team: text()
      .notNull()
      .references(() => nflTeams.abbr),
    /** gsis id, or "pfr:<id>" for a player without one. */
    playerId: text().notNull(),
    playerName: text().notNull(),
    position: text(),
    /** qb, ol, skill, rb, front7, db, st or other. */
    unit: text().notNull(),
    /** Final injury report: Out, Doubtful, Questionable, or NULL; practice participation. */
    reportStatus: text(),
    practiceStatus: text(),
    /** nflverse weekly roster status (ACT, RES, ...; ABSENT = no longer on the team's roster) and NFL code. */
    rosterStatus: text(),
    rosterCode: text(),
    reserveLabel: text(),
    reserveSinceWeek: integer(),
    gamesMissed: integer(),
    /** Injured reserve only: games he must still miss under the four-game minimum, and whether that
     *  covers the rest of the regular season. Rules, not a prediction. */
    gamesUntilEligible: integer(),
    pastRegularSeason: boolean(),
    /** Share of snaps over the team's last three games (the availability layer's), and over his own
     *  last three games played (who counts as a starter). */
    recentShare: doublePrecision(),
    starterShare: doublePrecision(),
    /** Probability he misses the game (for a QB: that he doesn't start). */
    pMiss: doublePrecision().notNull(),
    impact: doublePrecision().notNull(),
    inModel: boolean().notNull(),
    /** report, reserve or departed: why the availability layer counted him. */
    source: text(),
    /** expected, previous starter or alternate. */
    qbRole: text(),
    qbRating: doublePrecision(),
    significant: boolean().notNull(),
    /** Points of margin he is worth when he plays: the availability weight of his group x his role
     *  (starter share). Non-QBs in a modeled group only (ADR-080). */
    valueWhenPlaying: doublePrecision(),
    /** Injured reserve only: share of players in his situation (eligibility, designation, role; 2022 on)
     *  who played the next game, and how many player-weeks that rests on (MS-064 Part C). */
    returnRate: doublePrecision(),
    returnRateN: integer(),
    /** The estimate this explains (model_predictions.predicted_at). */
    predictedAt: tstz().notNull(),
  },
  (t) => [
    primaryKey({ columns: [t.modelVersion, t.gameId, t.team, t.playerId] }),
    index("nfl_game_availability_game_idx").on(t.gameId),
    check("nfl_game_availability_p_range", sql`${t.pMiss} >= 0 AND ${t.pMiss} <= 1`),
  ],
).enableRLS();

/** Free news feeds between the official reports (MS-062, ADR-081): ESPN's public injuries feed (hourly)
 *  and Sleeper's player feed (daily), logged forward. One row per distinct state of a player's entry;
 *  an unchanged entry only moves last_seen_at. A source's current view is the rows seen in its latest
 *  poll (nfl_news_polls). Display only: no model reads these until a version that does is
 *  pre-registered. */
export const nflNewsStatus = pgTable(
  "nfl_news_status",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    /** espn or sleeper. */
    source: text().notNull(),
    /** The source's player id. */
    playerKey: text().notNull(),
    contentHash: text().notNull(),
    /** Matched by ESPN id (nflverse players) or team and name (nflverse rosters); NULL if unmatched. */
    gsisId: text(),
    playerName: text().notNull(),
    team: text().notNull(),
    position: text(),
    /** ESPN: Out, Questionable, Doubtful, Injured Reserve, Suspension, Active... Sleeper: injury status
     *  (Out, IR, Questionable...) or roster status. */
    status: text(),
    /** Sleeper's QB depth-chart order (1 = starter). */
    depthOrder: integer(),
    injury: text(),
    /** ESPN's estimated return date: the source's estimate, not ours. */
    returnDate: date({ mode: "string" }),
    /** ESPN's short note (at most 280 characters), which usually names the reporter. */
    note: text(),
    /** ESPN's fantasy status (INACTIVE marks the game-day inactive list, announced 90 minutes before
     *  kickoff; also IR, OUT, QUESTIONABLE...). */
    fantasyStatus: text(),
    /** When the source dated the entry (ESPN). */
    sourceUpdatedAt: tstz(),
    firstSeenAt: tstz().notNull(),
    lastSeenAt: tstz().notNull(),
  },
  (t) => [
    unique("nfl_news_status_state_key").on(t.source, t.playerKey, t.contentHash),
    index("nfl_news_status_player_idx").on(t.gsisId, t.source, t.lastSeenAt),
    index("nfl_news_status_seen_idx").on(t.source, t.lastSeenAt),
    check("nfl_news_status_source", sql`${t.source} IN ('espn', 'sleeper')`),
  ],
).enableRLS();

/** One row per poll of a news feed: its time and how many entries it returned. */
export const nflNewsPolls = pgTable(
  "nfl_news_polls",
  {
    source: text().notNull(),
    polledAt: tstz().notNull(),
    entries: integer().notNull(),
  },
  (t) => [primaryKey({ columns: [t.source, t.polledAt] })],
).enableRLS();

// ---- Site accounts (MS-038, ADR-049) ------------------------------------------------------------
// Better Auth's core tables (user, session, account, verification) plus its username plugin fields
// and database-backed rate limiting. Invite-only: there is no sign-up endpoint; accounts are
// created by `pnpm --filter @marketscope/web user:create`. Passwords live hashed (scrypt) in
// auth_accounts.password, never in auth_users. Better Auth works with Date objects, so these
// tables use mode "date" timestamps.
const authTs = () => timestamp({ withTimezone: true, mode: "date" });

/** "owner" sees the personal pages (ADR-108); every other account is a "member" of the research site. */
export const ACCOUNT_ROLES = ["member", "owner"] as const;
export type AccountRole = (typeof ACCOUNT_ROLES)[number];

export const authUsers = pgTable(
  "auth_users",
  {
    id: text().primaryKey(),
    name: text().notNull(),
    email: text().notNull().unique(),
    emailVerified: boolean().notNull().default(false),
    image: text(),
    /** Login name (lower-cased by Better Auth); displayUsername keeps the original casing. */
    username: text().unique(),
    displayUsername: text(),
    /** Set only by the account CLI. Better Auth doesn't know this column, so no endpoint can write it. */
    role: text({ enum: ACCOUNT_ROLES }).notNull().default("member"),
    /**
     * The owner's time zone when they last opened the site (IANA name), for phone alerts (ADR-180). Null until
     * then. Like the role, no Better Auth endpoint can write it.
     */
    timeZone: text(),
    createdAt: authTs().notNull().defaultNow(),
    updatedAt: authTs().notNull().defaultNow(),
  },
  (t) => [
    check("auth_users_valid_role", sql`${t.role} IN ('member', 'owner')`),
    check("auth_users_time_zone_length", sql`char_length(${t.timeZone}) <= 64`),
  ],
).enableRLS();

export const USER_BOOK_STATUSES = ["registered", "limited", "not_interested"] as const;
export type UserBookStatus = (typeof USER_BOOK_STATUSES)[number];

/** Which books an account holder can bet at (ADR-108). A book without a row is simply available. */
export const userBooks = pgTable(
  "user_books",
  {
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    /** A MY_BOOK_OPTIONS id (packages/shared): one per book, not per feed. */
    bookId: text().notNull(),
    status: text({ enum: USER_BOOK_STATUSES }).notNull(),
    updatedAt: authTs().notNull().defaultNow(),
  },
  (t) => [
    primaryKey({ columns: [t.userId, t.bookId] }),
    check(
      "user_books_valid_status",
      sql`${t.status} IN ('registered', 'limited', 'not_interested')`,
    ),
  ],
).enableRLS();

/** The owner's bankroll, typed in on the account page and used only to size bets (ADR-178). Personal, like the bets. */
export const userBankrolls = pgTable(
  "user_bankrolls",
  {
    userId: text()
      .primaryKey()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    dollars: integer().notNull(),
    updatedAt: authTs().notNull().defaultNow(),
  },
  (t) => [check("user_bankrolls_dollars", sql`${t.dollars} BETWEEN 1 AND 10000000`)],
).enableRLS();

/**
 * The owner's real bets, typed in by hand (ADR-109). Personal: read and written only through queries that
 * take the user's id. Nothing is graded here; results are worked out from the game's final score.
 */
export const userBets = pgTable(
  "user_bets",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    gameId: text()
      .notNull()
      .references(() => nflGames.gameId),
    market: text({ enum: ["spread", "total", "moneyline", "prop"] }).notNull(),
    /** "yes" is a touchdown scorer. */
    side: text({ enum: ["home", "away", "over", "under", "yes"] }).notNull(),
    /** Props only (MS-142): the player as typed, and a PROP_STATS id (packages/shared). */
    player: text(),
    stat: text(),
    /** The side's own spread, the total or the prop's line. Null for moneylines and touchdown scorers. */
    line: numeric({ precision: 5, scale: 1, mode: "number" }),
    /** American odds as taken, including any boost. */
    price: integer().notNull(),
    /** A MY_BOOK_OPTIONS id (packages/shared). */
    bookId: text().notNull(),
    /** Dollars. */
    stake: numeric({ precision: 10, scale: 2, mode: "number" }).notNull(),
    /** Dollars: the most the book would take on this bet, if the owner noted it (MS-172). Never a target. */
    maxStake: numeric({ precision: 10, scale: 2, mode: "number" }),
    /** Staked with a bonus bet: a win pays the profit only, a loss costs nothing. */
    bonusBet: boolean().notNull().default(false),
    /** A paper strategy id this bet followed, if any. */
    strategy: text(),
    /** Props only: typed in by the owner, because no player results are stored. */
    result: text({ enum: ["win", "loss", "push", "void"] }),
    /**
     * Props only: Pinnacle's last price we saw before kickoff, as this side's chance without the margin, and
     * the line it was for, which may have moved from the bet's own. Game bets read odds_observations.
     */
    closeLine: numeric({ precision: 5, scale: 1, mode: "number" }),
    closeChance: doublePrecision(),
    closeSeenAt: tstz(),
    createdAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    index("user_bets_user_idx").on(t.userId, t.gameId),
    index("user_bets_game_idx").on(t.gameId),
    check("user_bets_valid_price", sql`${t.price} <= -100 OR ${t.price} >= 100`),
    check("user_bets_positive_stake", sql`${t.stake} > 0`),
    check("user_bets_positive_max_stake", sql`${t.maxStake} > 0`),
    check(
      "user_bets_shape",
      sql`CASE ${t.market}
        WHEN 'spread' THEN ${t.side} IN ('home', 'away') AND ${t.line} IS NOT NULL
        WHEN 'total' THEN ${t.side} IN ('over', 'under') AND ${t.line} IS NOT NULL
        WHEN 'moneyline' THEN ${t.side} IN ('home', 'away') AND ${t.line} IS NULL
        WHEN 'prop' THEN ${t.player} IS NOT NULL AND ${t.stat} IS NOT NULL
          AND ((${t.side} IN ('over', 'under') AND ${t.line} IS NOT NULL) OR (${t.side} = 'yes' AND ${t.line} IS NULL))
        ELSE false END`,
    ),
    check(
      "user_bets_prop_only",
      sql`${t.market} = 'prop' OR (${t.player} IS NULL AND ${t.stat} IS NULL AND ${t.result} IS NULL AND ${t.closeChance} IS NULL)`,
    ),
    check("user_bets_valid_result", sql`${t.result} IN ('win', 'loss', 'push', 'void')`),
    check("user_bets_valid_close", sql`${t.closeChance} > 0 AND ${t.closeChance} < 1`),
  ],
).enableRLS();

export const ALERT_END_REASONS = ["price", "value", "missing", "unwatched"] as const;
export type AlertEndReason = (typeof ALERT_END_REASONS)[number];

/**
 * One spell of a price better than Pinnacle's, from the live checker (MS-117, ADR-134). Only such prices
 * are stored, never every quote. The price stood at least from `first_seen_at` to `last_seen_at`.
 */
export const priceAlerts = pgTable(
  "price_alerts",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    eventId: uuid()
      .notNull()
      .references(() => events.id),
    /** A LIVE_BOOKS id (packages/shared). */
    bookId: text().notNull(),
    marketType: marketType().notNull(),
    selection: selection().notNull(),
    /** The line as this side sees it. Null for moneylines. */
    point: numeric({ precision: 5, scale: 1, mode: "number" }),
    americanPrice: integer().notNull(),
    /** Pinnacle's main line from this side, and this side's fair chance (pushes aside), when last seen. */
    pinnaclePoint: numeric({ precision: 5, scale: 1, mode: "number" }),
    fairProbability: doublePrecision().notNull(),
    /** Predicted profit per unit at Pinnacle's close, when first and last seen (MS-168). */
    firstValue: doublePrecision().notNull(),
    lastValue: doublePrecision().notNull(),
    /** Provider update times when first seen, to measure how late the feed is. */
    bookUpdatedAt: tstz().notNull(),
    pinnacleUpdatedAt: tstz().notNull(),
    firstSeenAt: tstz().notNull(),
    lastSeenAt: tstz().notNull(),
    /** Checks that saw it. */
    checks: integer().notNull().default(1),
    endedAt: tstz(),
    /** price: the book moved. value: no longer good, or kickoff is under an hour away. missing: a quote left the feed. unwatched: checks stopped. */
    endReason: text({ enum: ALERT_END_REASONS }),
    notifiedAt: tstz(),
    /** What the price was worth at Pinnacle's last price 15 to 40 minutes before kickoff, and its line then. */
    closeValue: doublePrecision(),
    closePinnaclePoint: numeric({ precision: 5, scale: 1, mode: "number" }),
    closeAt: tstz(),
    /** What the owner saw in the book's own app. */
    appCheck: text({ enum: ["there", "gone"] }),
    appCheckedAt: tstz(),
  },
  (t) => [
    uniqueIndex("price_alerts_open_uq")
      .on(t.eventId, t.bookId, t.marketType, t.selection)
      .where(sql`${t.endedAt} IS NULL`),
    index("price_alerts_first_seen_idx").on(t.firstSeenAt.desc().nullsFirst()),
    check("price_alerts_seen_order", sql`${t.lastSeenAt} >= ${t.firstSeenAt}`),
    check("price_alerts_end", sql`(${t.endedAt} IS NULL) = (${t.endReason} IS NULL)`),
    check("price_alerts_point", sql`(${t.marketType} = 'h2h') = (${t.point} IS NULL)`),
  ],
).enableRLS();

/**
 * What the live checker saw of each game near kickoff, about every 5 minutes for the last 30 hours: Pinnacle's
 * line and fair chance, and the other books' chances at that line. A price's value depends on who just moved (MS-168).
 */
export const liveSnapshots = pgTable("live_snapshots", {
  at: tstz().primaryKey(),
  games: jsonb()
    .$type<
      Record<
        string,
        Partial<
          Record<
            "h2h" | "spreads" | "totals",
            { line: number; p: number; own: Record<string, number> }
          >
        >
      >
    >()
    .notNull(),
}).enableRLS();

/**
 * Each game's prices at the live checker's newest look, replaced every time (ADR-179). For display only: history,
 * the consensus studies and signals read odds_observations, so nothing registered depends on this table.
 */
export const liveQuotes = pgTable("live_quotes", {
  eventId: uuid()
    .primaryKey()
    .references(() => events.id, { onDelete: "cascade" }),
  observedAt: tstz().notNull(),
  quotes: jsonb().$type<LiveQuote[]>().notNull(),
}).enableRLS();

export interface LiveQuote {
  bookmakerKey: string;
  market: "h2h" | "spreads" | "totals";
  selection: "HOME" | "AWAY" | "OVER" | "UNDER";
  point: number | null;
  americanPrice: number;
  bookmakerUpdatedAt: string | null;
  /**
   * What the price is worth per dollar without a boost, and its chances to win and to push (`legChances`, ADR-185).
   * For the owner's parlay finder only. Absent when the price can't be judged.
   */
  value?: number;
  win?: number;
  push?: number;
}

/**
 * Prices crossed against Pinnacle's other side, for the owner's page only (MS-174, ADR-182). Not proven: no size,
 * no alert. One row for each spell of one price; it stands while `last_seen_at` is its game's newest check.
 */
export const crossedPrices = pgTable(
  "crossed_prices",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    /** crossedKey() in packages/shared: market, player or team, side, line and book. */
    betKey: text().notNull(),
    /** A LIVE_BOOKS id (packages/shared). */
    bookId: text().notNull(),
    /** The provider's market, one of CROSSED_MARKETS. */
    market: text().notNull(),
    /** The player or team, as the book spells it. Null for the game itself. */
    who: text(),
    /** "Over", "Under", "Yes", "No" or a team's full name. */
    outcome: text().notNull(),
    /** As the book posts it. Null for moneylines and touchdowns. */
    line: numeric({ precision: 6, scale: 2, mode: "number" }),
    americanPrice: integer().notNull(),
    /** Pinnacle's price on the other side, when last seen. */
    oppositePrice: integer().notNull(),
    /** What both bets together would return above their cost, per unit, when last seen. */
    locked: doublePrecision().notNull(),
    /** The best other side at another of the study's five books, if both would return 1% or more. */
    otherBookId: text(),
    otherPrice: integer(),
    otherLocked: doublePrecision(),
    /** When the provider last read the older of the two prices, when last seen. */
    quotesUpdatedAt: tstz().notNull(),
    firstSeenAt: tstz().notNull(),
    lastSeenAt: tstz().notNull(),
    /** Checks that saw it. */
    checks: integer().notNull().default(1),
  },
  (t) => [
    uniqueIndex("crossed_prices_spell_uq").on(t.eventId, t.betKey, t.firstSeenAt),
    check("crossed_prices_seen_order", sql`${t.lastSeenAt} >= ${t.firstSeenAt}`),
    check(
      "crossed_prices_other",
      sql`(${t.otherBookId} IS NULL) = (${t.otherPrice} IS NULL) AND (${t.otherBookId} IS NULL) = (${t.otherLocked} IS NULL)`,
    ),
  ],
).enableRLS();

/**
 * Every paid look for crossed prices. The row is written at full price before the request, so a look is never paid
 * for twice and the monthly cap holds after a crash. Apart from the live checker's credits, which have their own cap.
 */
export const crossedChecks = pgTable(
  "crossed_checks",
  {
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    /** Which of CROSSED_LOOKS (packages/shared): planned minutes before kickoff. */
    look: integer().notNull(),
    checkedAt: tstz().notNull(),
    creditsUsed: integer().notNull(),
    /** Crossed prices found. Null when the check failed. */
    found: integer(),
  },
  (t) => [
    primaryKey({ columns: [t.eventId, t.look] }),
    index("crossed_checks_at_idx").on(t.checkedAt),
  ],
).enableRLS();

/** One pick as `fantasy_watch.py` stored it at one look. Short, because the table is a log. */
export interface FantasyLookPick {
  app: string;
  market: string;
  key: string;
  side: "more" | "less";
  line: number;
  multiplier: number | null;
  /** The middle of the sharp books' chances, a model estimate. Null when fewer than two priced it. */
  chance: number | null;
  lowest: number | null;
  sharps: number;
  same: number;
  offered: boolean;
}

/**
 * Every paid look for fantasy picks (MS-185, ADR-191, Addendum BT), written at full price before the request so a look
 * is never paid for twice and the month's limit holds after a crash. Not read by the site. Unread until BS has run.
 */
export const fantasyLooks = pgTable(
  "fantasy_looks",
  {
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    /** Planned minutes before kickoff. */
    look: integer().notNull(),
    checkedAt: tstz().notNull(),
    creditsUsed: integer().notNull(),
    /** Sides two or more sharp books priced. Null when the look failed. */
    sides: integer(),
    picks: jsonb().$type<FantasyLookPick[]>(),
  },
  (t) => [
    primaryKey({ columns: [t.eventId, t.look] }),
    index("fantasy_looks_at_idx").on(t.checkedAt),
  ],
).enableRLS();

/** The live checker's work and credits, one row per UTC day. Its cap is separate from the collector's (ADR-134). */
export const liveCheckDays = pgTable("live_check_days", {
  day: date({ mode: "string" }).primaryKey(),
  checks: integer().notNull().default(0),
  failures: integer().notNull().default(0),
  creditsUsed: integer().notNull().default(0),
  creditsRemaining: integer(),
  /** Prices left out because they looked too good to be true. */
  errorPrices: integer().notNull().default(0),
  lastCheckAt: tstz(),
}).enableRLS();

/** A browser or phone the owner asked to be alerted on. Personal: the endpoint and keys can reach that device. */
export const pushSubscriptions = pgTable(
  "push_subscriptions",
  {
    endpoint: text().primaryKey(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    p256dh: text().notNull(),
    auth: text().notNull(),
    createdAt: tstz().notNull().defaultNow(),
  },
  (t) => [index("push_subscriptions_user_idx").on(t.userId)],
).enableRLS();

/**
 * Profit boosts read from the owner's screenshots (MS-163, ADR-171). The picture itself is never stored. Both
 * JSON columns hold `boostSchema` (packages/shared/src/boosts.ts), checked on the way in and out.
 */
export const userBoosts = pgTable(
  "user_boosts",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    /** Built from what the picture showed, so a new screenshot of the same boost updates its row. */
    matchKey: text().notNull(),
    /** As last read. Compared with the next reading, so a correction by hand isn't undone by the same misreading. */
    asRead: jsonb().notNull(),
    /** What is used: the reading plus corrections. */
    terms: jsonb().notNull(),
    createdAt: tstz().notNull().defaultNow(),
    updatedAt: tstz().notNull().defaultNow(),
  },
  (t) => [
    unique("user_boosts_match_uq").on(t.userId, t.matchKey),
    check(
      "user_boosts_objects",
      sql`jsonb_typeof(${t.asRead}) = 'object' AND jsonb_typeof(${t.terms}) = 'object'`,
    ),
  ],
).enableRLS();

export const BOOST_CHECK_KINDS = ["prices", "screenshot"] as const;
export type BoostCheckKind = (typeof BOOST_CHECK_KINDS)[number];

/**
 * Every paid request the boost page makes: a price check (odds credits) or a screenshot read (Claude API).
 * A row is written before the request, at its full price, so the monthly caps hold even if it crashes.
 * Neither counts against the collector's budget.
 */
export const boostPriceChecks = pgTable(
  "boost_price_checks",
  {
    id: bigint({ mode: "number" }).primaryKey().generatedAlwaysAsIdentity(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    kind: text({ enum: BOOST_CHECK_KINDS }).notNull(),
    startedAt: tstz().notNull().defaultNow(),
    finishedAt: tstz(),
    /** Odds credits. Zero for a screenshot, which is counted by row. */
    creditsUsed: integer().notNull(),
    creditsRemaining: integer(),
    /** "ok", or a short code for what went wrong. Never a message, which could quote a picture or a key. */
    outcome: text(),
    /** Price checks: the prices found (`BoostLeg[]`). Kept for the account's newest check only. */
    prices: jsonb(),
  },
  (t) => [
    index("boost_price_checks_user_idx").on(t.userId, t.startedAt.desc().nullsFirst()),
    check("boost_price_checks_kind", sql`${t.kind} IN ('prices', 'screenshot')`),
    check("boost_price_checks_credits", sql`${t.creditsUsed} >= 0`),
  ],
).enableRLS();

export const authSessions = pgTable(
  "auth_sessions",
  {
    id: text().primaryKey(),
    /** Random session token; the browser holds it in a signed, httpOnly cookie. */
    token: text().notNull().unique(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    expiresAt: authTs().notNull(),
    ipAddress: text(),
    userAgent: text(),
    createdAt: authTs().notNull().defaultNow(),
    updatedAt: authTs().notNull().defaultNow(),
  },
  (t) => [index("auth_sessions_user_idx").on(t.userId)],
).enableRLS();

export const authAccounts = pgTable(
  "auth_accounts",
  {
    id: text().primaryKey(),
    /** "credential" for username/email + password; OAuth providers would add rows here. */
    providerId: text().notNull(),
    accountId: text().notNull(),
    userId: text()
      .notNull()
      .references(() => authUsers.id, { onDelete: "cascade" }),
    password: text(),
    accessToken: text(),
    refreshToken: text(),
    idToken: text(),
    accessTokenExpiresAt: authTs(),
    refreshTokenExpiresAt: authTs(),
    scope: text(),
    createdAt: authTs().notNull().defaultNow(),
    updatedAt: authTs().notNull().defaultNow(),
  },
  (t) => [index("auth_accounts_user_idx").on(t.userId)],
).enableRLS();

export const authVerifications = pgTable("auth_verifications", {
  id: text().primaryKey(),
  identifier: text().notNull(),
  value: text().notNull(),
  expiresAt: authTs().notNull(),
  createdAt: authTs().notNull().defaultNow(),
  updatedAt: authTs().notNull().defaultNow(),
}).enableRLS();

/** Login rate limiting shared by every serverless instance (in-memory counters would not be). */
export const authRateLimits = pgTable("auth_rate_limits", {
  id: text().primaryKey(),
  key: text().notNull().unique(),
  count: integer().notNull(),
  lastRequest: bigint({ mode: "number" }).notNull(),
}).enableRLS();

/** Player value (MS-106, ADR-127; MS-067b, ADR-093, before it): points per game above replacement for every
 *  player, two kinds.
 *  - season: what he did. 2016-25 from one-season lineup values (season_values_ms106.json); the current season to
 *    date from the box-score model (no lineups until after the season), recomputed daily. Ranked by WAR.
 *  - current: what he is worth next game: forecast quality per play above replacement x expected plays (recent
 *    games). Ranked among players who played in one of their team's last three games.
 *  'forecast' rows (MS-067b) are no longer written. Derived from FTN Data via nflverse (2023-25 lineups), so
 *  published under CC-BY-SA 4.0 (ADR-088). Model estimates, written by apps/football (`ingest player-values`). */
export const nflPlayerValues = pgTable(
  "nfl_player_values",
  {
    gsisId: text().notNull(),
    season: integer().notNull(),
    kind: text().notNull(),
    playerName: text().notNull(),
    /** QB, RB, WR, TE, OL, DL, LB or DB. */
    positionGroup: text().notNull(),
    /** The team he played most for that season (forecast: his latest team). */
    team: text(),
    /** Plays on the field (season) or snaps in the previous 365 days (forecast). */
    plays: integer().notNull(),
    games: integer().notNull(),
    pointsPerGame: doublePrecision().notNull(),
    /** Wins above replacement over the season (season values only). */
    war: doublePrecision(),
    /** Rank within his position group that season and kind, among players with enough plays (else NULL). */
    rankInGroup: integer(),
    /** Points per play above replacement (season: that season's value; current: forecast quality). */
    qualityPerPlay: doublePrecision(),
    /** Expected plays next game (current only). */
    expectedPlays: doublePrecision(),
    /** Season points by component (season only): PR:off pass protection, PR:def pass rush, PE:off passing and
     *  routes, PE:tgt receiving, PE:def coverage, RU:off run game, RU:car rushing, RU:def run defense, PEN. */
    components: jsonb().$type<Record<string, number>>(),
    /** Which study produced the row (MS-106; MS-067b before ADR-127). */
    model: text().notNull().default("MS-067b"),
    asOf: tstz().notNull(),
  },
  (t) => [
    primaryKey({ columns: [t.gsisId, t.season, t.kind] }),
    index("nfl_player_values_board_idx").on(t.season, t.kind, t.positionGroup, t.rankInGroup),
    index("nfl_player_values_team_idx").on(t.team, t.season, t.kind),
    check("nfl_player_values_kind", sql`${t.kind} IN ('season', 'forecast', 'current')`),
    check(
      "nfl_player_values_group",
      sql`${t.positionGroup} IN ('QB', 'RB', 'WR', 'TE', 'OL', 'DL', 'LB', 'DB')`,
    ),
  ],
).enableRLS();

/** One season stat: the value, the average of the listed players at his position, and (where more is better)
 *  his rank among them. */
export type AdvancedStat = { v: number; avg?: number; rank?: number; of?: number };

/** Season stats from Next Gen Stats and Pro Football Reference via nflverse (MS-160, ADR-168): what happened, shown
 *  as context; no model reads this table. One row per player, season and role; only players with enough plays to be listed.
 *  Replaced season by season by apps/football (`ingest advanced-stats`). */
export const nflAdvancedStats = pgTable(
  "nfl_advanced_stats",
  {
    gsisId: text().notNull(),
    season: integer().notNull(),
    role: text().notNull(),
    playerName: text().notNull(),
    /** nflverse position (QB, RB, WR, TE, ...): the group his average and rank are taken in. */
    position: text().notNull(),
    team: text(),
    games: integer().notNull(),
    /** Pass attempts, carries or targets. */
    volume: integer().notNull(),
    metrics: jsonb().$type<Record<string, AdvancedStat>>().notNull(),
    asOf: tstz().notNull(),
  },
  (t) => [
    primaryKey({ columns: [t.gsisId, t.season, t.role] }),
    index("nfl_advanced_stats_team_idx").on(t.team, t.season),
    check("nfl_advanced_stats_role", sql`${t.role} IN ('passing', 'rushing', 'receiving')`),
  ],
).enableRLS();

/**
 * Touchdown picks two public accounts posted, with the fair price at the time (MS-182, ADR-188). Owner only.
 * Written by research/…/pick_watch.py. The accounts are numbered: the repo is public and doesn't name them.
 */
export const postedPicks = pgTable(
  "posted_picks",
  {
    id: integer().primaryKey().generatedAlwaysAsIdentity(),
    account: integer().notNull(),
    postId: text().notNull(),
    postedAt: tstz().notNull(),
    eventId: uuid()
      .notNull()
      .references(() => events.id, { onDelete: "cascade" }),
    player: text().notNull(),
    playerKey: text().notNull(),
    /** The game's first touchdown, or the player's own team's. */
    market: text().notNull(),
    /** As posted. Prices are decimal odds. */
    book: text(),
    price: doublePrecision().notNull(),
    units: doublePrecision().notNull(),
    /** The estimated chance when first priced, at the latest look, and about 15 minutes before kickoff. */
    fair: doublePrecision(),
    fairNow: doublePrecision(),
    closeFair: doublePrecision(),
    /** The latest look. The prices below are from it. */
    checkedAt: tstz().notNull(),
    /** The best price at the owner's books. Null for a team's first touchdown, which no feed carries. */
    bestPrice: doublePrecision(),
    bestBook: text(),
    /** The lowest price still worth an alert. */
    lowestPrice: doublePrecision(),
    worthAlert: boolean().notNull().default(false),
    notifiedAt: tstz(),
    result: text(),
  },
  (t) => [
    uniqueIndex("posted_picks_uq").on(t.account, t.postId, t.playerKey, t.market),
    index("posted_picks_event_idx").on(t.eventId),
    check("posted_picks_market", sql`${t.market} IN ('first', 'team_first')`),
    check("posted_picks_result", sql`${t.result} IN ('won', 'lost', 'void')`),
    check("posted_picks_price", sql`${t.price} > 1`),
  ],
).enableRLS();

/** Where reading each account stopped, so no post is paid for twice, and the odds credits spent this month. */
export const pickWatchState = pgTable("pick_watch_state", {
  account: integer().primaryKey(),
  lastPostId: text(),
  checkedAt: tstz().notNull(),
  /** The month the credits belong to, such as 2027-01 (UTC). */
  month: text().notNull(),
  credits: integer().notNull().default(0),
}).enableRLS();
