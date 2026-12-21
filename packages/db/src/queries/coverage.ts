// Data-coverage queries (MS-023): how much pregame history each game has, per book and
// source. Counts only, never prices, so this is safe to show anywhere.

import { sql } from "drizzle-orm";
import type { Database } from "../client";
import type { marketType } from "../schema";

type Market = (typeof marketType.enumValues)[number];

export interface GameCoverageRow {
  eventId: string;
  homeTeam: string;
  awayTeam: string;
  commenceTime: string;
  /** Distinct sources for this game (the importer guarantees at most one real source). */
  sources: string[];
  /** Distinct pregame snapshot times with any home-spread quote. */
  snapshots: number;
  firstObservedAt: string;
  lastObservedAt: string;
  /** Column key → number of those snapshots in which that column had a spread quote. */
  snapshotsByColumn: Record<string, number>;
  /** Column key → snapshots from that column's first quote on. Earlier ones were before it posted. */
  snapshotsSincePosted: Record<string, number>;
  /** Columns with minute-level line moves stored for this game. */
  minuteColumns: string[];
  signals: number;
}

const feedColumnTable = (feedColumns: Readonly<Record<string, string>>) => {
  const mapping = Object.entries(feedColumns);
  return mapping.length > 0
    ? sql`(VALUES ${sql.join(
        mapping.map(([feed, column]) => sql`(${feed}::text, ${column}::text)`),
        sql`, `,
      )}) AS feed(feed_key, column_key)`
    : sql`(SELECT NULL::text AS feed_key, NULL::text AS column_key WHERE false) AS feed`;
};

/**
 * Per-game pregame coverage for games kicking off in [from, to), newest kickoff first.
 *
 * Coverage is measured on the home spread (every book that posts a game posts it), which
 * keeps the scan to one sixth of the rows. `feedColumns` maps feed keys to display
 * columns (e.g. both Hard Rock feeds → "hardrock"); unmapped feeds keep their own key.
 * A snapshot counts once per column even when two of its feeds both reported.
 */
export async function gameCoverage(
  db: Database,
  {
    from,
    to,
    feedColumns,
    limit,
  }: { from: string; to: string; feedColumns: Readonly<Record<string, string>>; limit: number },
): Promise<GameCoverageRow[]> {
  const feedTable = feedColumnTable(feedColumns);

  // Every aggregate is computed once and joined; correlated per-game subqueries made
  // Postgres re-aggregate the inlined CTE once per game (MS-023: 575 ms → see PERFORMANCE.md).
  const rows = await db.execute<{
    event_id: string;
    home_team: string;
    away_team: string;
    commence_time: string;
    sources: string[];
    snapshots: number;
    first_observed_at: string;
    last_observed_at: string;
    by_column: Record<string, number>;
    since_posted: Record<string, number>;
    minute_columns: string[] | null;
    signals: number;
  }>(sql`
    WITH games AS (
      SELECT id, home_team, away_team, commence_time_utc
      FROM events
      WHERE commence_time_utc >= ${from} AND commence_time_utc < ${to}
    ),
    obs AS (
      SELECT o.event_id, coalesce(feed.column_key, o.bookmaker_key) AS column_key,
             o.observed_at, o.source,
             dense_rank() OVER (PARTITION BY o.event_id ORDER BY o.observed_at)::int AS snapshot_no
      FROM odds_observations o
      JOIN games g ON g.id = o.event_id
      LEFT JOIN ${feedTable} ON feed.feed_key = o.bookmaker_key
      WHERE o.market_type = 'spreads' AND o.selection = 'HOME'
        AND o.observed_at < g.commence_time_utc
    ),
    per_column AS (
      SELECT event_id, jsonb_object_agg(column_key, n) AS by_column,
             jsonb_object_agg(column_key, first_no) AS first_no
      FROM (
        SELECT event_id, column_key, count(DISTINCT observed_at)::int AS n,
               min(snapshot_no) AS first_no
        FROM obs GROUP BY event_id, column_key
      ) c
      GROUP BY event_id
    ),
    minute AS (
      SELECT g.id AS event_id,
             array_agg(DISTINCT coalesce(feed.column_key, b.key)) AS columns
      FROM games g
      CROSS JOIN bookmakers b
      -- LIMIT keeps this a primary-key probe per game and book; EXISTS became a scan of every move.
      CROSS JOIN LATERAL (
        SELECT 1 FROM line_moves m WHERE m.event_id = g.id AND m.bookmaker_key = b.key LIMIT 1
      ) stored
      LEFT JOIN ${feedTable} ON feed.feed_key = b.key
      GROUP BY g.id
    ),
    signal_counts AS (
      SELECT s.event_id, count(*)::int AS n
      FROM market_signals s JOIN games g ON g.id = s.event_id
      GROUP BY s.event_id
    ),
    per_game AS (
      SELECT event_id,
             array_agg(DISTINCT source ORDER BY source) AS sources,
             count(DISTINCT observed_at)::int AS snapshots,
             min(observed_at) AS first_observed_at,
             max(observed_at) AS last_observed_at
      FROM obs GROUP BY event_id
    )
    SELECT g.id AS event_id, g.home_team, g.away_team,
           to_char(g.commence_time_utc AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS commence_time,
           p.sources, p.snapshots,
           to_char(p.first_observed_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS first_observed_at,
           to_char(p.last_observed_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS last_observed_at,
           c.by_column,
           (SELECT jsonb_object_agg(k, p.snapshots - v::int + 1)
            FROM jsonb_each_text(c.first_no) AS f(k, v)) AS since_posted,
           mi.columns AS minute_columns, coalesce(sc.n, 0) AS signals
    FROM games g
    JOIN per_game p ON p.event_id = g.id
    JOIN per_column c ON c.event_id = g.id
    LEFT JOIN minute mi ON mi.event_id = g.id
    LEFT JOIN signal_counts sc ON sc.event_id = g.id
    ORDER BY g.commence_time_utc DESC, g.id
    LIMIT ${limit}
  `);

  return rows.map((r) => ({
    eventId: r.event_id,
    homeTeam: r.home_team,
    awayTeam: r.away_team,
    commenceTime: r.commence_time,
    sources: r.sources,
    snapshots: r.snapshots,
    firstObservedAt: r.first_observed_at,
    lastObservedAt: r.last_observed_at,
    snapshotsByColumn: r.by_column ?? {},
    snapshotsSincePosted: r.since_posted ?? {},
    minuteColumns: r.minute_columns ?? [],
    signals: r.signals,
  }));
}

/** Hours before kickoff at which each lead-time bucket starts; the last one is open-ended. */
export const LEAD_BUCKET_HOURS = [0, 24, 72, 144, 192] as const;

export interface LeadTimeCoverageRow {
  column: string;
  market: Market;
  /** Index into LEAD_BUCKET_HOURS. */
  bucket: number;
  /** Game-snapshots with a quote. */
  posted: number;
  /** Without one, before the book's first quote for that game and market: it hadn't posted yet. */
  notYet: number;
  /** Without one after it had posted, or the game kicked off without the book ever posting it. */
  missing: number;
}

/**
 * How often each collected book had a price in our own snapshots, by time to kickoff. "Not posted yet"
 * is kept apart from "missing": books open games at different times, which is not a gap in our data.
 * A book is only judged from its first snapshot on, so a newly added one isn't blamed for the past.
 * Imported history is left out: its snapshots are derived from the books' own change logs.
 */
export async function leadTimeCoverage(
  db: Database,
  {
    from,
    to,
    now,
    feedColumns,
  }: { from: string; to: string; now: string; feedColumns: Readonly<Record<string, string>> },
): Promise<LeadTimeCoverageRow[]> {
  const bounds = sql.join(
    LEAD_BUCKET_HOURS.map((h) => sql`${h}::float8`),
    sql`, `,
  );
  const rows = await db.execute<{
    column_key: string;
    market: Market;
    bucket: number;
    posted: number;
    not_yet: number;
    missing: number;
  }>(sql`
    WITH obs AS MATERIALIZED (
      SELECT DISTINCT o.event_id, coalesce(feed.column_key, o.bookmaker_key) AS column_key,
             o.market_type, o.observed_at, e.commence_time_utc AS kickoff
      FROM odds_observations o
      JOIN events e ON e.id = o.event_id
      LEFT JOIN ${feedColumnTable(feedColumns)} ON feed.feed_key = o.bookmaker_key
      WHERE e.commence_time_utc >= ${from} AND e.commence_time_utc < ${to}
        AND o.selection IN ('HOME', 'OVER') AND o.source <> 'oddspapi'
        AND o.observed_at < e.commence_time_utc
    ),
    snaps AS (
      SELECT DISTINCT event_id, observed_at, kickoff,
             width_bucket(extract(epoch FROM kickoff - observed_at)::float8 / 3600,
                          ARRAY[${bounds}]) - 1 AS bucket
      FROM obs
    ),
    collected AS (
      SELECT c.column_key, c.since, m.market_type
      FROM (SELECT column_key, min(observed_at) AS since FROM obs GROUP BY 1) c
      CROSS JOIN (SELECT DISTINCT market_type FROM obs) m
    ),
    first_posted AS (
      SELECT event_id, column_key, market_type, min(observed_at) AS at FROM obs GROUP BY 1, 2, 3
    )
    SELECT c.column_key, c.market_type AS market, s.bucket,
           count(o.event_id)::int AS posted,
           count(*) FILTER (WHERE o.event_id IS NULL AND
             CASE WHEN f.at IS NULL THEN s.kickoff > ${now} ELSE s.observed_at < f.at END)::int AS not_yet,
           count(*) FILTER (WHERE o.event_id IS NULL AND
             CASE WHEN f.at IS NULL THEN s.kickoff <= ${now} ELSE s.observed_at > f.at END)::int AS missing
    FROM snaps s
    JOIN collected c ON s.observed_at >= c.since
    LEFT JOIN obs o ON o.event_id = s.event_id AND o.observed_at = s.observed_at
      AND o.column_key = c.column_key AND o.market_type = c.market_type
    LEFT JOIN first_posted f ON f.event_id = s.event_id
      AND f.column_key = c.column_key AND f.market_type = c.market_type
    GROUP BY 1, 2, 3
    ORDER BY 1, 2, 3
  `);
  return rows.map((r) => ({
    column: r.column_key,
    market: r.market,
    bucket: r.bucket,
    posted: r.posted,
    notYet: r.not_yet,
    missing: r.missing,
  }));
}
