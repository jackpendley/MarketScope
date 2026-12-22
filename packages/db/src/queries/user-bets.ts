// The owner's real bets (ADR-109). Every query takes the user's id, so one account can never reach
// another's bets; callers get that id from currentOwnerId().

import { and, asc, desc, eq, gte, lte } from "drizzle-orm";
import type { Database } from "../client";
import { nflGames, userBets } from "../schema";

export type NewUserBet = Omit<typeof userBets.$inferInsert, "id" | "userId" | "createdAt">;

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
      bonusBet: userBets.bonusBet,
      strategy: userBets.strategy,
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

/** Games kicking off in a window, for choosing what a bet was on. */
export async function listGamesBetween(db: Database, from: string, to: string) {
  return db
    .select({ gameId: nflGames.gameId, ...game })
    .from(nflGames)
    .where(and(gte(nflGames.kickoffUtc, from), lte(nflGames.kickoffUtc, to)))
    .orderBy(asc(nflGames.kickoffUtc), asc(nflGames.gameId));
}
