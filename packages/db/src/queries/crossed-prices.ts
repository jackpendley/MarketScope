// Prices crossed against Pinnacle (MS-174, ADR-182). Only the owner's page reads them, and callers must have
// checked currentOwnerId() first.

import { and, asc, desc, eq, gt, gte, isNotNull, sql } from "drizzle-orm";
import type { Database } from "../client";
import { crossedChecks, crossedPrices, events } from "../schema";

/**
 * Prices the newest check of each upcoming game saw, read by the provider since `freshSince`: soonest game first,
 * then the widest gap.
 */
export async function listCrossedPrices(db: Database, now: string, freshSince: string) {
  return db
    .select({
      id: crossedPrices.id,
      eventId: crossedPrices.eventId,
      homeTeam: events.homeTeam,
      awayTeam: events.awayTeam,
      kickoff: events.commenceTimeUtc,
      bookId: crossedPrices.bookId,
      market: crossedPrices.market,
      who: crossedPrices.who,
      outcome: crossedPrices.outcome,
      line: crossedPrices.line,
      americanPrice: crossedPrices.americanPrice,
      oppositePrice: crossedPrices.oppositePrice,
      locked: crossedPrices.locked,
      otherBookId: crossedPrices.otherBookId,
      otherPrice: crossedPrices.otherPrice,
      otherLocked: crossedPrices.otherLocked,
      quotesUpdatedAt: crossedPrices.quotesUpdatedAt,
      firstSeenAt: crossedPrices.firstSeenAt,
    })
    .from(crossedPrices)
    .innerJoin(events, eq(events.id, crossedPrices.eventId))
    .where(
      and(
        gt(events.commenceTimeUtc, now),
        gte(crossedPrices.quotesUpdatedAt, freshSince),
        sql`${crossedPrices.lastSeenAt} = (
          SELECT max(c.checked_at) FROM crossed_checks c
          WHERE c.event_id = ${crossedPrices.eventId} AND c.found IS NOT NULL)`,
      ),
    )
    .orderBy(asc(events.commenceTimeUtc), desc(crossedPrices.locked), asc(crossedPrices.id));
}
export type CrossedPriceRow = Awaited<ReturnType<typeof listCrossedPrices>>[number];

/** When any game was last checked, or null if none has been. */
export async function lastCrossedCheck(db: Database): Promise<string | null> {
  const [row] = await db
    .select({ at: crossedChecks.checkedAt })
    .from(crossedChecks)
    .where(isNotNull(crossedChecks.found))
    .orderBy(desc(crossedChecks.checkedAt))
    .limit(1);
  return row?.at ?? null;
}
