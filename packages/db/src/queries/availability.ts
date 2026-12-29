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
  /** Points he is worth when he plays (group weight x role); null for QBs and unmodeled groups. */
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
  /** ESPN: INACTIVE marks the game-day inactive list. */
  fantasyStatus: string | null;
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

/** The significant absences and every listed quarterback for several games (matchup cards), keyed by game id.
 *  A game with a stored breakdown but nobody to show maps to an empty list; a game without one is absent. */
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
    WHERE (a.game_id, a.model_version) IN (${keys})
      AND (a.significant OR a.unit = 'qb' OR a.position = 'QB')
    ORDER BY a.game_id, a.team, (a.qb_role IS NULL), coalesce(a.value_when_playing, abs(a.impact)) DESC,
      a.player_name`);
  for (const { gameId, ...r } of rows) out.get(gameId)!.push(r);
  return out;
}

/** The entries two teams' news sources showed at `at`: each source's latest poll by then. */
export type NewsRequest = { gameId: string; teams: string[]; at: string };

/** News for several games, each as of its own time (the page's now, or kickoff once it has passed), keyed by
 *  game id: ESPN's injury list and Sleeper's rostered QBs and injured players. `position` limits it to one. */
export async function gameNews(
  db: Database,
  requests: NewsRequest[],
  { position }: { position?: string } = {},
): Promise<Map<string, NewsRow[]>> {
  const out = new Map<string, NewsRow[]>(requests.map((r) => [r.gameId, []]));
  if (requests.length === 0) return out;
  const wanted = sql.join(
    requests.flatMap((r) => r.teams.map((t) => sql`(${r.gameId}, ${t}, ${r.at}::timestamptz)`)),
    sql`, `,
  );
  const rows = await db.execute<NewsRow & { gameId: string }>(sql`
    WITH wanted (game_id, team, at) AS (VALUES ${wanted}),
    polls AS (
      SELECT w.game_id, w.team, s.source, (SELECT max(p.polled_at) FROM nfl_news_polls p
        WHERE p.source = s.source AND p.polled_at <= w.at) AS at
      FROM wanted w CROSS JOIN (VALUES ('espn'), ('sleeper')) s (source)),
    -- A state that came back (Questionable, Active, Questionable) spans the one between: the latest to appear wins.
    entries AS (
      SELECT DISTINCT ON (p.game_id, n.source, n.player_key) p.game_id, p.at, n.*
      FROM polls p JOIN nfl_news_status n
        ON n.source = p.source AND n.team = p.team AND n.first_seen_at <= p.at AND n.last_seen_at >= p.at
      ${position ? sql`WHERE n.position = ${position}` : sql``}
      ORDER BY p.game_id, n.source, n.player_key, n.first_seen_at DESC)
    SELECT n.game_id AS "gameId", n.source, n.gsis_id AS "gsisId", n.player_name AS "playerName", n.team,
      n.position, n.status, n.depth_order AS "depthOrder", n.injury, n.return_date::text AS "returnDate", n.note,
      n.fantasy_status AS "fantasyStatus", ${iso("n.source_updated_at")} AS "sourceUpdatedAt",
      ${iso("n.first_seen_at")} AS "firstSeenAt", ${iso("n.at")} AS "polledAt"
    FROM entries n
    ORDER BY n.team, n.source, n.source_updated_at DESC NULLS LAST, n.player_name`);
  for (const { gameId, ...r } of rows) out.get(gameId)!.push(r);
  return out;
}

/** An earlier game of a team's season, for who has been leading it at quarterback. */
export type QbGame = {
  team: string;
  kickoffUtc: string;
  /** The QB who took the first dropback; null until the game's play-by-play is in. */
  starterId: string | null;
  /** The QB with the most snaps; null until the snap counts are in. */
  mostSnapsId: string | null;
};

/** Both teams' earlier games that season, newest first, for each of `gameIds` (keyed by game id). */
export async function earlierQbGames(
  db: Database,
  gameIds: string[],
): Promise<Map<string, QbGame[]>> {
  const out = new Map<string, QbGame[]>(gameIds.map((id) => [id, []]));
  if (gameIds.length === 0) return out;
  const ids = sql.join(
    gameIds.map((id) => sql`${id}`),
    sql`, `,
  );
  const rows = await db.execute<QbGame & { gameId: string }>(sql`
    SELECT g.game_id AS "gameId", t.team, ${iso("e.kickoff_utc")} AS "kickoffUtc",
      CASE WHEN e.home_team = t.team THEN e.home_starter_qb_id ELSE e.away_starter_qb_id END AS "starterId",
      s.gsis_id AS "mostSnapsId"
    FROM nfl_games g
    CROSS JOIN LATERAL (VALUES (g.home_team), (g.away_team)) t (team)
    JOIN nfl_games e ON e.season = g.season AND e.kickoff_utc < g.kickoff_utc
      AND t.team IN (e.home_team, e.away_team)
    LEFT JOIN LATERAL (
      SELECT p.gsis_id FROM nfl_player_game_snaps p
      WHERE p.game_id = e.game_id AND p.team = t.team AND p.position = 'QB' AND p.offense_snaps > 0
      ORDER BY p.offense_snaps DESC LIMIT 1
    ) s ON true
    WHERE g.game_id IN (${ids})
    ORDER BY g.game_id, t.team, e.kickoff_utc DESC`);
  for (const { gameId, ...r } of rows) out.get(gameId)!.push(r);
  return out;
}
