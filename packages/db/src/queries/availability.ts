// The matchup injuries view (MS-061, ADR-079): every listed player behind a game's latest estimate and
// his term in it. Written by apps/football beside each estimate (nfl_game_availability); read here.

import { sql } from "drizzle-orm";
import type { Database } from "../client";

const iso = (col: string) =>
  sql.raw(`to_char(${col} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')`);

export type AvailabilityRow = {
  team: string;
  playerId: string;
  playerName: string;
  position: string | null;
  /** qb, ol, skill, rb, front7, db, st or other. */
  unit: string;
  reportStatus: string | null;
  practiceStatus: string | null;
  /** The injury on the latest report row we hold for him that week (nfl_injury_reports). */
  injury: string | null;
  rosterStatus: string | null;
  rosterCode: string | null;
  reserveLabel: string | null;
  reserveSinceWeek: number | null;
  gamesMissed: number | null;
  gamesUntilEligible: number | null;
  pastRegularSeason: boolean | null;
  recentShare: number | null;
  starterShare: number | null;
  /** Probability he misses the game (a QB: that he doesn't start). */
  pMiss: number;
  /** Points of his own team's margin in the estimate. */
  impact: number;
  inModel: boolean;
  source: string | null;
  qbRole: string | null;
  qbRating: number | null;
  significant: boolean;
  /** Points he is worth when he plays (group weight x role); null for QBs and unmodelled groups. */
  valueWhenPlaying: number | null;
  /** Injured reserve: share of players in his situation (2022 on) who played the next game, and n. */
  returnRate: number | null;
  returnRateN: number | null;
  predictedAt: string;
};

/** A player's entry in a free news feed (MS-062, ADR-081), as of that source's latest poll. */
export type NewsRow = {
  source: "espn" | "sleeper";
  gsisId: string | null;
  playerName: string;
  team: string;
  position: string | null;
  status: string | null;
  /** Sleeper's QB depth-chart order. */
  depthOrder: number | null;
  injury: string | null;
  /** ESPN's estimated return date (YYYY-MM-DD): the source's estimate. */
  returnDate: string | null;
  note: string | null;
  sourceUpdatedAt: string | null;
  /** When we first saw this state of the entry. */
  firstSeenAt: string;
  /** The source's latest poll. */
  polledAt: string;
};

const columns = sql`
  a.team, a.player_id AS "playerId", a.player_name AS "playerName", a.position, a.unit,
  a.report_status AS "reportStatus", a.practice_status AS "practiceStatus", r.injury,
  a.roster_status AS "rosterStatus", a.roster_code AS "rosterCode", a.reserve_label AS "reserveLabel",
  a.reserve_since_week AS "reserveSinceWeek", a.games_missed AS "gamesMissed",
  a.games_until_eligible AS "gamesUntilEligible", a.past_regular_season AS "pastRegularSeason",
  a.recent_share AS "recentShare", a.starter_share AS "starterShare", a.p_miss AS "pMiss", a.impact,
  a.in_model AS "inModel", a.source, a.qb_role AS "qbRole", a.qb_rating AS "qbRating", a.significant,
  a.value_when_playing AS "valueWhenPlaying", a.return_rate AS "returnRate", a.return_rate_n AS "returnRateN",
  ${iso("a.predicted_at")} AS "predictedAt"`;

const injury = sql`
  LEFT JOIN LATERAL (
    SELECT coalesce(i.report_primary_injury, i.practice_primary_injury) AS injury
    FROM nfl_injury_reports i
    WHERE i.season = g.season AND i.week = g.week AND i.team = a.team AND i.gsis_id = a.player_id
    ORDER BY i.first_seen_at DESC NULLS LAST, i.id DESC
    LIMIT 1
  ) r ON true`;

/** Every listed player for one game under one model version, most significant and largest terms first. */
export async function gameAvailability(
  db: Database,
  { gameId, version }: { gameId: string; version: string },
): Promise<AvailabilityRow[]> {
  return db.execute<AvailabilityRow>(sql`
    SELECT ${columns}
    FROM nfl_game_availability a
    JOIN nfl_games g ON g.game_id = a.game_id
    ${injury}
    WHERE a.game_id = ${gameId} AND a.model_version = ${version}
    ORDER BY a.team, a.significant DESC, coalesce(a.value_when_playing, abs(a.impact)) DESC, a.player_name`);
}

/** The significant absences for several games (matchup cards), keyed by game id. A game with a stored
 *  breakdown but nobody significant maps to an empty list; a game without one is absent. */
export async function significantAbsences(
  db: Database,
  games: { gameId: string; version: string }[],
): Promise<Map<string, AvailabilityRow[]>> {
  const out = new Map<string, AvailabilityRow[]>();
  if (games.length === 0) return out;
  const keys = sql.join(
    games.map((g) => sql`(${g.gameId}, ${g.version})`),
    sql`, `,
  );
  const stored = await db.execute<{ gameId: string }>(sql`
    SELECT DISTINCT game_id AS "gameId" FROM nfl_game_availability
    WHERE (game_id, model_version) IN (${keys})`);
  for (const { gameId } of stored) out.set(gameId, []);
  const rows = await db.execute<AvailabilityRow & { gameId: string }>(sql`
    SELECT a.game_id AS "gameId", ${columns}
    FROM nfl_game_availability a
    JOIN nfl_games g ON g.game_id = a.game_id
    ${injury}
    WHERE (a.game_id, a.model_version) IN (${keys}) AND a.significant
    ORDER BY a.game_id, a.team, (a.qb_role IS NULL), coalesce(a.value_when_playing, abs(a.impact)) DESC,
      a.player_name`);
  for (const { gameId, ...r } of rows) out.get(gameId)!.push(r);
  return out;
}

/** Each news source's current entries (its latest poll) for the given teams: ESPN's injury list and
 *  Sleeper's rostered QBs and injured players. */
export async function teamNews(db: Database, teams: string[]): Promise<NewsRow[]> {
  if (teams.length === 0) return [];
  const list = sql.join(
    teams.map((t) => sql`${t}`),
    sql`, `,
  );
  return db.execute<NewsRow>(sql`
    WITH polls AS (SELECT source, max(polled_at) AS at FROM nfl_news_polls GROUP BY source)
    SELECT n.source, n.gsis_id AS "gsisId", n.player_name AS "playerName", n.team, n.position, n.status,
      n.depth_order AS "depthOrder", n.injury, n.return_date::text AS "returnDate", n.note,
      ${iso("n.source_updated_at")} AS "sourceUpdatedAt", ${iso("n.first_seen_at")} AS "firstSeenAt",
      ${iso("p.at")} AS "polledAt"
    FROM nfl_news_status n
    JOIN polls p ON p.source = n.source AND n.last_seen_at = p.at
    WHERE n.team IN (${list})
    ORDER BY n.team, n.source, n.source_updated_at DESC NULLS LAST, n.player_name`);
}
