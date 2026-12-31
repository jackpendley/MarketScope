import "server-only";
import {
  lineMoveHistory,
  quotesSincePinnacle,
  rememberedChecks,
  type Database,
} from "@marketscope/db";
import {
  LIVE_BOOKS,
  looksFromMemory,
  looksFromMoves,
  looksFromQuotes,
  MARKETS,
  pinnacleMove,
  type Market,
  type PinnacleMove,
} from "@marketscope/shared";
import type { GameWithQuotes } from "@/lib/server/games";

/** Exchange prices carry fees and thin early markets, so they aren't books that "follow". */
const EXCHANGES = ["kalshi", "prophetx"];
const SPORTSBOOKS = LIVE_BOOKS.map((b) => b.feed).filter((f) => !EXCHANGES.includes(f));
/** The live checker starts remembering a game this long before kickoff, and forgets after 30 hours. */
const REMEMBERED = { fromHours: 102, forHours: 30 };
const HOUR = 3_600_000;

export interface GameMoves {
  /** From minute-level moves, imported after the game, or from our own looks. */
  finished: boolean;
  /** Books this kind of data carries. */
  books: readonly string[];
  markets: { market: Market; move: PinnacleMove | null }[];
}

/**
 * How Pinnacle moved on one game since our first price of it. A finished game uses its line moves once they are
 * imported, with Circa; before that, and for an upcoming game, our snapshots and what the live checker remembers.
 */
export async function loadPinnacleMoves(
  db: Database,
  { game, quotes }: GameWithQuotes,
  now: Date,
): Promise<GameMoves> {
  const kickoff = game.commenceTime;
  const lead = Date.parse(kickoff) - now.getTime();
  if (lead <= 0) {
    const moves = await Promise.all(MARKETS.map((m) => lineMoveHistory(db, game.id, m)));
    if (moves.some((rows) => rows.some((r) => r.bookmakerKey === "pinnacle"))) {
      const books = SPORTSBOOKS.filter((b) =>
        moves.some((rows) => rows.some((r) => r.bookmakerKey === b)),
      );
      return {
        finished: true,
        books,
        markets: MARKETS.map((market, i) => ({
          market,
          move: pinnacleMove(market, looksFromMoves(market, moves[i]!, kickoff), [
            ...books,
            "circa",
          ]),
        })),
      };
    }
  }
  const [stored, checks] = await Promise.all([
    quotesSincePinnacle(db, { eventId: game.id, kickoff, books: SPORTSBOOKS }),
    lead <= REMEMBERED.fromHours * HOUR && lead > -REMEMBERED.forHours * HOUR
      ? rememberedChecks(db, game.id, kickoff)
      : [],
  ]);
  // The page's own prices may be newer than both.
  const current = quotes.filter((q) => !q.isLive && q.observedAt < kickoff);
  return {
    finished: false,
    books: SPORTSBOOKS,
    markets: MARKETS.map((market) => ({
      market,
      move: pinnacleMove(
        market,
        [...looksFromQuotes(market, [...stored, ...current]), ...looksFromMemory(market, checks)],
        SPORTSBOOKS,
      ),
    })),
  };
}
