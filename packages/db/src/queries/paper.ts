// Paper portfolio (MS-045b, ADR-056): hypothetical positions from pre-registered systems.

import { and, asc, eq, inArray, sql } from "drizzle-orm";
import type { Database } from "../client";
import { nflGames, paperPositions } from "../schema";

export interface PaperPositionRow {
  id: number;
  strategy: string;
  mode: string;
  gameId: string;
  season: number;
  week: number;
  kickoffUtc: string;
  homeTeam: string;
  awayTeam: string;
  /** Final score; null until the game is over. */
  homeScore: number | null;
  awayScore: number | null;
  market: string;
  side: string;
  line: number;
  teasedLine: number | null;
  price: number | null;
  bookmakerKey: string;
  quoteObservedAt: string;
  placedAt: string;
  /** Units risked (1 unless the strategy sizes by edge). */
  stake: number;
  result: string | null;
  closeLine: number | null;
  closeSource: string | null;
  clv: number | null;
}

/** A season's positions in the given modes, in kickoff order; one game's when `gameId` is given. */
export async function listPaperPositions(
  db: Database,
  { season, modes, gameId }: { season: number; modes: readonly string[]; gameId?: string },
): Promise<PaperPositionRow[]> {
  return db
    .select({
      id: paperPositions.id,
      strategy: paperPositions.strategy,
      mode: paperPositions.mode,
      gameId: paperPositions.gameId,
      season: paperPositions.season,
      week: paperPositions.week,
      kickoffUtc: paperPositions.kickoffUtc,
      homeTeam: nflGames.homeTeam,
      awayTeam: nflGames.awayTeam,
      homeScore: nflGames.homeScore,
      awayScore: nflGames.awayScore,
      market: paperPositions.market,
      side: paperPositions.side,
      line: paperPositions.line,
      teasedLine: paperPositions.teasedLine,
      price: paperPositions.price,
      bookmakerKey: paperPositions.bookmakerKey,
      quoteObservedAt: paperPositions.quoteObservedAt,
      placedAt: paperPositions.placedAt,
      stake: paperPositions.stake,
      result: paperPositions.result,
      closeLine: paperPositions.closeLine,
      closeSource: paperPositions.closeSource,
      clv: paperPositions.clv,
    })
    .from(paperPositions)
    .innerJoin(nflGames, eq(nflGames.gameId, paperPositions.gameId))
    .where(
      and(
        eq(paperPositions.season, season),
        inArray(paperPositions.mode, [...modes]),
        gameId ? eq(paperPositions.gameId, gameId) : undefined,
      ),
    )
    .orderBy(asc(paperPositions.kickoffUtc), asc(paperPositions.strategy), asc(paperPositions.id));
}

/** Seasons that have any paper positions, newest first. */
export async function paperSeasons(db: Database): Promise<number[]> {
  const rows = await db.execute<{ season: number }>(
    sql`SELECT DISTINCT season FROM paper_positions ORDER BY season DESC`,
  );
  return rows.map((r) => r.season);
}

export interface PaperPositionQuote {
  positionId: number;
  bookmakerKey: string;
  /** From the position's side, like the position's own line. */
  line: number;
  price: number;
}

/**
 * What every book was offering on a position's side at the moment its quote was observed. Snapshots hold
 * all our feeds at one time; Caesars, which the live feed lacks, comes from its minute history (the line
 * standing then, or nothing while it was off the board). Teaser legs have no price of their own.
 */
export async function listPaperPositionQuotes(
  db: Database,
  { season, modes }: { season: number; modes: readonly string[] },
): Promise<PaperPositionQuote[]> {
  const modeList = sql.join(
    modes.map((m) => sql`${m}`),
    sql`, `,
  );
  const rows = await db.execute<{ id: number; book: string; line: number; price: number }>(sql`
    WITH p AS (
      SELECT pp.id, g.event_id, pp.quote_observed_at AS at,
        (CASE pp.market WHEN 'total' THEN 'totals' ELSE 'spreads' END)::market_type AS market,
        (CASE WHEN pp.market = 'total' THEN upper(pp.side)
              WHEN pp.side = g.home_team THEN 'HOME' ELSE 'AWAY' END)::selection AS selection
      FROM paper_positions pp JOIN nfl_games g USING (game_id)
      WHERE pp.season = ${season} AND pp.mode IN (${modeList})
        AND pp.market <> 'teaser_leg' AND g.event_id IS NOT NULL
    ), moments AS (SELECT DISTINCT event_id, at, market FROM p)
    , quotes AS (
      SELECT m.*, o.bookmaker_key, o.selection, o.point, o.american_price AS price
      FROM moments m JOIN odds_observations o
        ON o.event_id = m.event_id AND o.market_type = m.market AND o.observed_at = m.at
      WHERE NOT o.is_live
      UNION ALL
      SELECT m.*, l.bookmaker_key, s.selection::selection, s.point, s.price
      FROM moments m
      CROSS JOIN LATERAL (
        SELECT * FROM line_moves x
        WHERE x.event_id = m.event_id AND x.bookmaker_key = 'williamhill_us'
          AND x.market_type = m.market AND x.changed_at <= m.at
        ORDER BY x.changed_at DESC LIMIT 1
      ) l
      CROSS JOIN LATERAL (VALUES
        (CASE m.market WHEN 'totals' THEN 'OVER' ELSE 'HOME' END, l.point, l.price1),
        (CASE m.market WHEN 'totals' THEN 'UNDER' ELSE 'AWAY' END,
         CASE m.market WHEN 'totals' THEN l.point ELSE -l.point END, l.price2)
      ) AS s(selection, point, price)
      WHERE l.price1 IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM odds_observations o
        WHERE o.event_id = m.event_id AND o.market_type = m.market AND o.observed_at = m.at
          AND o.bookmaker_key = 'williamhill_us')
    )
    SELECT p.id::int AS id, q.bookmaker_key AS book, q.point::float8 AS line, q.price
    FROM p JOIN quotes q USING (event_id, at, market, selection)
    ORDER BY p.id, q.bookmaker_key`);
  return rows.map((r) => ({
    positionId: r.id,
    bookmakerKey: r.book,
    line: r.line,
    price: r.price,
  }));
}
