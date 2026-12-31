// The owner's real bets (ADR-109). Every query takes the user's id, so one account can never reach
// another's bets; callers get that id from currentOwnerId().

import { and, asc, desc, eq, gt, gte, isNull, lte, sql } from "drizzle-orm";
import type { Database } from "../client";
import { events, nflGames, userBets } from "../schema";

export type NewUserBet = Pick<
  typeof userBets.$inferInsert,
  | "gameId"
  | "market"
  | "side"
  | "line"
  | "price"
  | "bookId"
  | "stake"
  | "maxStake"
  | "bonusBet"
  | "strategy"
  | "player"
  | "stat"
>;
export type PropResult = NonNullable<typeof userBets.$inferSelect.result>;

const game = {
  kickoffUtc: nflGames.kickoffUtc,
  homeTeam: nflGames.homeTeam,
  awayTeam: nflGames.awayTeam,
};

export async function listUserBets(db: Database, userId: string) {
  return db
    .select({
      id: userBets.id,
      gameId: userBets.gameId,
      market: userBets.market,
      side: userBets.side,
      line: userBets.line,
      price: userBets.price,
      bookId: userBets.bookId,
      stake: userBets.stake,
      maxStake: userBets.maxStake,
      bonusBet: userBets.bonusBet,
      strategy: userBets.strategy,
      player: userBets.player,
      stat: userBets.stat,
      typedResult: userBets.result,
      closeLine: userBets.closeLine,
      closeChance: userBets.closeChance,
      closeSeenAt: userBets.closeSeenAt,
      ...game,
      homeScore: nflGames.homeScore,
      awayScore: nflGames.awayScore,
      closeHomeSpread: nflGames.nflverseCloseHomeSpread,
      closeTotal: nflGames.nflverseCloseTotal,
    })
    .from(userBets)
    .innerJoin(nflGames, eq(nflGames.gameId, userBets.gameId))
    .where(eq(userBets.userId, userId))
    .orderBy(desc(nflGames.kickoffUtc), desc(userBets.id));
}
export type UserBetRow = Awaited<ReturnType<typeof listUserBets>>[number];

export async function addUserBet(db: Database, userId: string, bet: NewUserBet): Promise<void> {
  await db.insert(userBets).values({ ...bet, userId });
}

export async function deleteUserBet(db: Database, userId: string, id: number): Promise<void> {
  await db.delete(userBets).where(and(eq(userBets.id, id), eq(userBets.userId, userId)));
}

/** A prop's result as the owner typed it; null clears it. Game bets are graded from the score instead. */
export async function setPropResult(
  db: Database,
  userId: string,
  id: number,
  result: PropResult | null,
): Promise<void> {
  await db
    .update(userBets)
    .set({ result })
    .where(and(eq(userBets.id, id), eq(userBets.userId, userId), eq(userBets.market, "prop")));
}

/** Hours before kickoff after which Pinnacle's last quote is too old to stand for the closing price. */
const CLOSE_HOURS = 6.5;

/**
 * Pinnacle's last quote we saw before kickoff on each market of the account's games. It is the last one
 * observed, not the true closing price; `observedAt` says how late it was.
 */
export async function listLastPinnacle(db: Database, userId: string) {
  const rows = await db.execute<{
    gameId: string;
    market: "spreads" | "totals" | "h2h";
    selection: "HOME" | "AWAY" | "OVER" | "UNDER";
    point: number | null;
    price: number;
    observedAt: string;
  }>(sql`
    WITH game AS (
      SELECT g.game_id, g.event_id, LEAST(g.kickoff_utc, e.commence_time_utc) AS start
      FROM nfl_games g JOIN events e ON e.id = g.event_id
      WHERE g.game_id IN (SELECT game_id FROM user_bets WHERE user_id = ${userId} AND market <> 'prop')
        AND LEAST(g.kickoff_utc, e.commence_time_utc) <= now()
    ),
    last AS (
      SELECT game.game_id, game.event_id, m.market, l.observed_at
      FROM game
      CROSS JOIN (VALUES ('spreads', 'HOME'), ('totals', 'OVER'), ('h2h', 'HOME')) AS m(market, one)
      CROSS JOIN LATERAL (
        SELECT o.observed_at FROM odds_observations o
        WHERE o.event_id = game.event_id AND o.market_type = m.market::market_type
          AND o.selection = m.one::selection AND o.bookmaker_key = 'pinnacle' AND NOT o.is_live
          AND o.observed_at < game.start
          AND o.observed_at >= game.start - ${CLOSE_HOURS} * interval '1 hour'
        ORDER BY o.observed_at DESC NULLS FIRST LIMIT 1
      ) l
    )
    SELECT last.game_id AS "gameId", last.market, o.selection, o.point::float8 AS point,
           o.american_price AS price,
           to_char(o.observed_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"') AS "observedAt"
    FROM last JOIN odds_observations o
      ON o.event_id = last.event_id AND o.market_type = last.market::market_type
     AND o.bookmaker_key = 'pinnacle' AND o.observed_at = last.observed_at AND NOT o.is_live`);
  return [...rows];
}
export type LastPinnacleRow = Awaited<ReturnType<typeof listLastPinnacle>>[number];

/** Props on games about to start that have no last price yet: what the collector must still look up. */
export async function listPropsClosingBy(db: Database, now: string, until: string) {
  return db
    .select({
      id: userBets.id,
      providerEventId: events.providerEventId,
      player: sql<string>`${userBets.player}`,
      stat: sql<string>`${userBets.stat}`,
      side: sql<"over" | "under" | "yes">`${userBets.side}`,
      line: userBets.line,
    })
    .from(userBets)
    .innerJoin(nflGames, eq(nflGames.gameId, userBets.gameId))
    .innerJoin(events, eq(events.id, nflGames.eventId))
    .where(
      and(
        eq(userBets.market, "prop"),
        isNull(userBets.closeChance),
        gt(nflGames.kickoffUtc, now),
        lte(nflGames.kickoffUtc, until),
      ),
    )
    .orderBy(asc(userBets.id));
}

export async function savePropClose(
  db: Pick<Database, "update">,
  id: number,
  close: { line: number | null; chance: number; seenAt: string },
): Promise<void> {
  await db
    .update(userBets)
    .set({ closeLine: close.line, closeChance: close.chance, closeSeenAt: close.seenAt })
    .where(eq(userBets.id, id));
}

/** Games kicking off in a window, for choosing what a bet was on. */
export async function listGamesBetween(db: Database, from: string, to: string) {
  return db
    .select({ gameId: nflGames.gameId, ...game })
    .from(nflGames)
    .where(and(gte(nflGames.kickoffUtc, from), lte(nflGames.kickoffUtc, to)))
    .orderBy(asc(nflGames.kickoffUtc), asc(nflGames.gameId));
}
