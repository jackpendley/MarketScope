// Minute-level line moves (MS-042, ADR-052): one game's main-line changes per book, and one game's stored looks
// since Pinnacle was first seen (MS-175, ADR-183).

import { and, asc, eq, gte, inArray, lt, sql } from "drizzle-orm";
import type { Database } from "../client";
import {
  lineMoveFixes,
  lineMoves,
  liveSnapshots,
  oddsObservations,
  type marketType,
} from "../schema";

export interface LineMoveRow {
  bookmakerKey: string;
  changedAt: string;
  /** Home spread or total; null for moneylines and suspensions. */
  point: number | null;
  /** HOME/OVER price; null while suspended. */
  price1: number | null;
  /** AWAY/UNDER price; null while suspended. */
  price2: number | null;
  limit1: number | null;
  limit2: number | null;
}

/**
 * Every stored move for one game and market, by book and oldest first, with ghost-market
 * corrections applied (ADR-065): a book with rows in line_move_fixes shows those instead.
 */
export async function lineMoveHistory(
  db: Database,
  eventId: string,
  market: (typeof marketType.enumValues)[number],
): Promise<LineMoveRow[]> {
  const read = (t: typeof lineMoves | typeof lineMoveFixes) =>
    db
      .select({
        bookmakerKey: t.bookmakerKey,
        changedAt: t.changedAt,
        point: t.point,
        price1: t.price1,
        price2: t.price2,
        limit1: t.limit1,
        limit2: t.limit2,
      })
      .from(t)
      .where(and(eq(t.eventId, eventId), eq(t.marketType, market)))
      .orderBy(asc(t.bookmakerKey), asc(t.changedAt));
  const [moves, fixes] = await Promise.all([read(lineMoves), read(lineMoveFixes)]);
  const fixed = new Set(fixes.map((r) => r.bookmakerKey));
  return [...moves.filter((r) => !fixed.has(r.bookmakerKey)), ...fixes].sort(
    (a, b) =>
      a.bookmakerKey.localeCompare(b.bookmakerKey) ||
      Date.parse(a.changedAt) - Date.parse(b.changedAt),
  );
}

const isoUtc = (column: typeof oddsObservations.observedAt | typeof liveSnapshots.at) =>
  sql<string>`to_char(${column} AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')`;

/** One game's stored prices from Pinnacle's first one to kickoff, at the given books. Empty without Pinnacle. */
export async function quotesSincePinnacle(
  db: Database,
  { eventId, kickoff, books }: { eventId: string; kickoff: string; books: readonly string[] },
) {
  const o = oddsObservations;
  const first = db
    .select({ at: sql`min(${o.observedAt})` })
    .from(o)
    .where(and(eq(o.eventId, eventId), eq(o.bookmakerKey, "pinnacle"), eq(o.isLive, false)));
  return db
    .select({
      bookmakerKey: o.bookmakerKey,
      market: o.marketType,
      selection: o.selection,
      point: o.point,
      americanPrice: o.americanPrice,
      bookmakerUpdatedAt: o.bookmakerUpdatedAt,
      observedAt: isoUtc(o.observedAt),
    })
    .from(o)
    .where(
      and(
        eq(o.eventId, eventId),
        eq(o.isLive, false),
        inArray(o.bookmakerKey, ["pinnacle", ...books]),
        gte(o.observedAt, first),
        lt(o.observedAt, kickoff),
      ),
    )
    .orderBy(asc(o.observedAt));
}

/** What the live checker remembers of one game before kickoff: about 30 hours, every few minutes. */
export async function rememberedChecks(db: Database, eventId: string, kickoff: string) {
  type Game = (typeof liveSnapshots.$inferSelect)["games"][string];
  const rows = await db
    .select({
      at: isoUtc(liveSnapshots.at),
      game: sql<Game | null>`${liveSnapshots.games} -> ${eventId}::text`,
    })
    .from(liveSnapshots)
    .where(lt(liveSnapshots.at, kickoff))
    .orderBy(asc(liveSnapshots.at));
  return rows.flatMap(({ at, game }) => (game ? [{ at, game }] : []));
}
