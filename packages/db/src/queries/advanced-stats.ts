// Next Gen Stats and Pro Football Reference season stats (MS-160, ADR-168): context for the player and game pages,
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
