// Season stats from Next Gen Stats, Pro Football Reference, play-by-play, lineups and charting (MS-160, MS-161,
// ADR-168 and 169): context for the player, game and player-stats pages,
// written by apps/football (`ingest advanced-stats`). No model reads them.

import { sql } from "drizzle-orm";
import type { Database } from "../client";
import type { AdvancedStat } from "../schema";

export type AdvancedRole = "passing" | "rushing" | "receiving";

export type AdvancedStatsRow = {
  gsisId: string;
  season: number;
  role: AdvancedRole;
  playerName: string;
  position: string;
  team: string | null;
  games: number;
  /** Pass attempts, carries or targets. */
  volume: number;
  metrics: Record<string, AdvancedStat>;
  asOf: string;
};

const COLUMNS =
  sql.raw(`gsis_id AS "gsisId", season, role, player_name AS "playerName", position, team, games,
  volume, metrics, to_char(as_of AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS "asOf"`);

/** Every season we hold for one player, newest first. */
export async function playerAdvancedStats(
  db: Database,
  gsisId: string,
): Promise<AdvancedStatsRow[]> {
  return db.execute<AdvancedStatsRow>(sql`SELECT ${COLUMNS} FROM nfl_advanced_stats
    WHERE gsis_id = ${gsisId} ORDER BY season DESC, role`);
}

/** The busiest listed players of two teams in a season: one passer, two rushers and four receivers a team. */
export async function gameAdvancedStats(
  db: Database,
  opts: { season: number; teams: [string, string] },
): Promise<AdvancedStatsRow[]> {
  return db.execute<AdvancedStatsRow>(sql`SELECT ${COLUMNS} FROM (
      SELECT *, row_number() OVER (PARTITION BY team, role ORDER BY volume DESC, gsis_id) AS n
      FROM nfl_advanced_stats
      WHERE season = ${opts.season} AND team IN (${opts.teams[0]}, ${opts.teams[1]})
    ) s
    WHERE n <= CASE role WHEN 'passing' THEN 1 WHEN 'rushing' THEN 2 ELSE 4 END
    ORDER BY team, role, volume DESC, gsis_id`);
}

/** The seasons we hold, newest first. */
export async function advancedStatSeasons(db: Database): Promise<number[]> {
  const rows = await db.execute<{ season: number }>(
    sql`SELECT DISTINCT season FROM nfl_advanced_stats ORDER BY season DESC`,
  );
  return rows.map((r) => r.season);
}

/** Everyone listed in a role and season, busiest first; the page sorts by the reader's column. */
export async function advancedStatBoard(
  db: Database,
  opts: { season: number; role: AdvancedRole; position: string | null; minVolume: number },
): Promise<AdvancedStatsRow[]> {
  return db.execute<AdvancedStatsRow>(sql`SELECT ${COLUMNS} FROM nfl_advanced_stats
    WHERE season = ${opts.season} AND role = ${opts.role} AND volume >= ${opts.minVolume}
      AND (${opts.position}::text IS NULL OR position = ${opts.position})
    ORDER BY volume DESC, gsis_id`);
}
