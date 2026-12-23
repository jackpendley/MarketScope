import { sql } from "drizzle-orm";
import type { Database } from "../client";

/**
 * Freshness by dataset, judged by gaps rather than by whether a job ran (ADR-071). A job can succeed
 * and still leave data missing: an import that skipped a book, or a nightly window that a long outage
 * outran. So each dataset is checked against what should exist by now:
 *   - line moves: final games of the current season with no moves at all, and `partial` imports;
 *   - results: games that kicked off long enough ago to be final but have no score.
 * `graceHours` allows for the nightly schedules before a missing row counts as a gap.
 */
export interface DatasetFreshness {
  lineMoves: {
    status: "ok" | "gaps";
    latestImportAt: string | null;
    partialImports: number;
    finalsWithoutMoves: number;
    oldestMissingKickoff: string | null;
  };
  results: {
    status: "ok" | "gaps";
    latestFinalAt: string | null;
    pastKickoffWithoutScore: number;
  };
}

const iso = (col: string) =>
  sql.raw(`to_char(${col} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')`);

export async function datasetFreshness(
  db: Database,
  now: Date,
  graceHours = 36,
): Promise<DatasetFreshness> {
  const cutoff = new Date(now.getTime() - graceHours * 3_600_000).toISOString();
  const [moves] = await db.execute<{
    latest: string | null;
    partial: number;
    missing: number;
    oldest: string | null;
  }>(sql`
    WITH season AS (SELECT max(season) AS s FROM nfl_games),
    missing AS (
      SELECT g.kickoff_utc FROM nfl_games g, season
      WHERE g.season = season.s AND g.home_score IS NOT NULL AND g.event_id IS NOT NULL
        AND g.kickoff_utc < ${cutoff}
        AND NOT EXISTS (SELECT 1 FROM line_moves m WHERE m.event_id = g.event_id)
    )
    SELECT
      (SELECT ${iso("max(finished_at)")} FROM ingestion_runs
        WHERE job_key LIKE 'oddspapi-moves%' AND status IN ('completed', 'partial')) AS latest,
      (SELECT count(*)::int FROM ingestion_runs
        WHERE job_key LIKE 'oddspapi-moves%'
          AND (status = 'partial'
               -- runs before ADR-071 recorded a skipped book as completed with a too_large_* issue
               OR (status = 'completed' AND EXISTS (
                     SELECT 1 FROM jsonb_object_keys(coalesce(issue_counts, '{}'::jsonb)) k
                     WHERE k LIKE 'too_large_%')))) AS partial,
      (SELECT count(*)::int FROM missing) AS missing,
      (SELECT ${iso("min(kickoff_utc)")} FROM missing) AS oldest
  `);
  const [results] = await db.execute<{ latest: string | null; unscored: number }>(sql`
    WITH season AS (SELECT max(season) AS s FROM nfl_games)
    SELECT
      (SELECT ${iso("max(final_observed_at)")} FROM nfl_games) AS latest,
      (SELECT count(*)::int FROM nfl_games g, season
        WHERE g.season = season.s AND g.home_score IS NULL AND g.kickoff_utc < ${cutoff}) AS unscored
  `);
  return {
    lineMoves: {
      status: moves!.partial || moves!.missing ? "gaps" : "ok",
      latestImportAt: moves!.latest,
      partialImports: moves!.partial,
      finalsWithoutMoves: moves!.missing,
      oldestMissingKickoff: moves!.oldest,
    },
    results: {
      status: results!.unscored ? "gaps" : "ok",
      latestFinalAt: results!.latest,
      pastKickoffWithoutScore: results!.unscored,
    },
  };
}

/** Size of the whole database on disk, in bytes (the number a hosting plan's limit applies to). */
export async function databaseBytes(db: Database): Promise<number> {
  const [row] = await db.execute<{ bytes: string }>(
    sql`SELECT pg_database_size(current_database())::text AS bytes`,
  );
  return Number(row!.bytes);
}

export interface CollectionHealth {
  /** Hours since the last completed odds collection; null if there is none. */
  oddsAgeHours: number | null;
  /** Of the last 28 six-hour slots, how many were collected on schedule. */
  slotsCollected: number;
  /** Hours since the last injury-news poll; null if there is none. */
  newsAgeHours: number | null;
  /** Whether a game kicks off in the next 8 days (nothing is expected to run otherwise). */
  inSeason: boolean;
  bytes: number;
}

/** What should have run by now (MS-136). Dropped scheduled runs leave no error, so they are counted. */
export async function collectionHealth(db: Database, now: Date): Promise<CollectionHealth> {
  const at = now.toISOString();
  const [row] = await db.execute<{
    odds: number | null;
    slots: number;
    news: number | null;
    season: boolean;
  }>(sql`
    SELECT
      (SELECT extract(epoch FROM ${at}::timestamptz - max(started_at))::float8 / 3600 FROM ingestion_runs
        WHERE provider = 'the-odds-api' AND request_type = 'live' AND status = 'completed') AS odds,
      (SELECT count(*)::int FROM ingestion_runs
        WHERE job_key LIKE 'live:nfl:%' AND status = 'completed'
          AND started_at > ${at}::timestamptz - interval '7 days') AS slots,
      (SELECT extract(epoch FROM ${at}::timestamptz - max(polled_at))::float8 / 3600 FROM nfl_news_polls) AS news,
      EXISTS (SELECT 1 FROM nfl_games WHERE kickoff_utc BETWEEN ${at}::timestamptz AND ${at}::timestamptz + interval '8 days') AS season
  `);
  return {
    oddsAgeHours: row!.odds,
    slotsCollected: row!.slots,
    newsAgeHours: row!.news,
    inSeason: row!.season,
    bytes: await databaseBytes(db),
  };
}

export const HEALTH_LIMITS = {
  oddsAgeHours: 20,
  /** GitHub normally starts 14 to 20 of 28. */
  slotsCollected: 9,
  newsAgeHours: 36,
  /** The hosting plan stops accepting writes at 500 MB. */
  bytes: 400_000_000,
} as const;

/** The problems worth an email, in plain words; empty when all is well. */
export function healthProblems(c: CollectionHealth, d: DatasetFreshness): string[] {
  const old = (h: number | null, most: number) => h === null || h > most;
  const ago = (h: number | null) => (h === null ? "never" : `${Math.round(h)} hours ago`);
  const out: string[] = [];
  if (c.inSeason) {
    if (old(c.oddsAgeHours, HEALTH_LIMITS.oddsAgeHours))
      out.push(`Odds were last collected ${ago(c.oddsAgeHours)}.`);
    if (c.slotsCollected < HEALTH_LIMITS.slotsCollected)
      out.push(`Only ${c.slotsCollected} of the last 28 scheduled odds collections ran.`);
    if (old(c.newsAgeHours, HEALTH_LIMITS.newsAgeHours))
      out.push(`Injury news was last checked ${ago(c.newsAgeHours)}.`);
  }
  if (c.bytes > HEALTH_LIMITS.bytes)
    out.push(`The database is ${Math.round(c.bytes / 1e6)} MB; the plan's limit is 500 MB.`);
  if (d.lineMoves.finalsWithoutMoves)
    out.push(`${d.lineMoves.finalsWithoutMoves} finished games have no line history.`);
  if (d.results.pastKickoffWithoutScore)
    out.push(`${d.results.pastKickoffWithoutScore} games that should be over have no score.`);
  return out;
}
