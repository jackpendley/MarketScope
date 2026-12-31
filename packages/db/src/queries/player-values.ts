// Player value (MS-106, ADR-127): points per game above replacement for every player, written by apps/football
// (`ingest player-values`) into nfl_player_values. Two kinds: "season" (what he did; 2016-25 from lineups, the
// current season to date from box scores) and "current" (what he is worth next game: forecast quality x expected
// plays, recomputed daily). Derived from FTN Data via nflverse: CC-BY-SA 4.0.

import { sql } from "drizzle-orm";
import type { Database } from "../client";

export type PlayerValueKind = "season" | "current";

export type PlayerValueRow = {
  gsisId: string;
  season: number;
  kind: PlayerValueKind;
  playerName: string;
  /** QB, RB, WR, TE, OL, DL, LB or DB. */
  positionGroup: string;
  team: string | null;
  plays: number;
  games: number;
  /** Points per game above replacement. */
  pointsPerGame: number;
  /** Wins above replacement over the season (season values only). */
  war: number | null;
  /** Rank within the position group (season: by WAR, 200+ plays; current: players active in one of their
   *  team's last three games), else null. */
  rankInGroup: number | null;
  /** Points per play above replacement (season value, or current forecast quality). */
  qualityPerPlay: number | null;
  /** Expected plays next game (current only). */
  expectedPlays: number | null;
  /** Season points by component (season only), keyed like "PE:tgt". */
  components: Record<string, number> | null;
  asOf: string;
};

const COLUMNS = sql.raw(`gsis_id AS "gsisId", season, kind, player_name AS "playerName",
  position_group AS "positionGroup", team, plays, games, points_per_game AS "pointsPerGame", war,
  rank_in_group AS "rankInGroup", quality_per_play AS "qualityPerPlay", expected_plays AS "expectedPlays",
  components,
  to_char(as_of AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS "asOf"`);

/** Seasons with values of `kind`, newest first. */
export async function playerValueSeasons(db: Database, kind: PlayerValueKind): Promise<number[]> {
  const rows = await db.execute<{ season: number }>(
    sql`SELECT DISTINCT season FROM nfl_player_values WHERE kind = ${kind} ORDER BY season DESC`,
  );
  return rows.map((r) => Number(r.season));
}

/** A position group's ranked players for a season and kind, best first. */
export async function playerValueBoard(
  db: Database,
  opts: { season: number; kind: PlayerValueKind; group: string; limit?: number },
): Promise<PlayerValueRow[]> {
  return db.execute<PlayerValueRow>(sql`SELECT ${COLUMNS} FROM nfl_player_values
    WHERE season = ${opts.season} AND kind = ${opts.kind} AND position_group = ${opts.group}
      AND rank_in_group IS NOT NULL
    ORDER BY rank_in_group, player_name LIMIT ${opts.limit ?? 50}`);
}

/** Who can be on a same-game slip: the skill players of two teams, by the odds feed's team names (ADR-185). */
export async function skillPlayers(db: Database, teams: readonly [string, string]) {
  return db.execute<{ name: string; position: "QB" | "RB" | "WR" | "TE"; team: string }>(sql`
    SELECT DISTINCT ON (v.gsis_id) v.player_name AS name, v.position_group AS position, t.odds_api_name AS team
    FROM nfl_player_values v JOIN nfl_teams t ON t.abbr = v.team
    WHERE v.season = (SELECT max(season) FROM nfl_player_values)
      AND v.kind IN ('current', 'season') AND v.position_group IN ('QB', 'RB', 'WR', 'TE')
      AND t.odds_api_name IN (${teams[0]}, ${teams[1]})
    ORDER BY v.gsis_id, v.kind`);
}

/** Every value we hold for one player, newest season first (current before season within a season). */
export async function playerValueHistory(db: Database, gsisId: string): Promise<PlayerValueRow[]> {
  return db.execute<PlayerValueRow>(sql`SELECT ${COLUMNS} FROM nfl_player_values WHERE gsis_id = ${gsisId}
    ORDER BY season DESC, kind`);
}

/** A team's players for a season and kind (current values for the current season), best first within a group. */
export async function teamPlayerValues(
  db: Database,
  opts: { team: string; season: number; kind: PlayerValueKind },
): Promise<PlayerValueRow[]> {
  return db.execute<PlayerValueRow>(sql`SELECT ${COLUMNS} FROM nfl_player_values
    WHERE team = ${opts.team} AND season = ${opts.season} AND kind = ${opts.kind}
    ORDER BY position_group, points_per_game DESC`);
}
