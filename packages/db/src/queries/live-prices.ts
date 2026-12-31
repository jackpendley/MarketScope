// The live checker's prices and phone alerts (MS-117, ADR-134). The checker writes them; only the owner's
// pages read them, and callers must have checked currentOwnerId() first.

import { and, desc, eq, gte, inArray, isNotNull, isNull, or, sql } from "drizzle-orm";
import type { Database } from "../client";
import {
  authUsers,
  events,
  liveCheckDays,
  priceAlerts,
  pushSubscriptions,
  userBankrolls,
  userBooks,
} from "../schema";

/** Prices still standing, best value first, then those first seen since `since`, newest first. */
export async function listPriceAlerts(db: Database, since: string, limit = 300) {
  return db
    .select({
      id: priceAlerts.id,
      eventId: priceAlerts.eventId,
      homeTeam: events.homeTeam,
      awayTeam: events.awayTeam,
      kickoff: events.commenceTimeUtc,
      bookId: priceAlerts.bookId,
      market: priceAlerts.marketType,
      selection: priceAlerts.selection,
      point: priceAlerts.point,
      americanPrice: priceAlerts.americanPrice,
      pinnaclePoint: priceAlerts.pinnaclePoint,
      fairProbability: priceAlerts.fairProbability,
      firstValue: priceAlerts.firstValue,
      lastValue: priceAlerts.lastValue,
      firstSeenAt: priceAlerts.firstSeenAt,
      lastSeenAt: priceAlerts.lastSeenAt,
      endedAt: priceAlerts.endedAt,
      endReason: priceAlerts.endReason,
      notifiedAt: priceAlerts.notifiedAt,
      appCheck: priceAlerts.appCheck,
    })
    .from(priceAlerts)
    .innerJoin(events, eq(events.id, priceAlerts.eventId))
    .where(or(isNull(priceAlerts.endedAt), gte(priceAlerts.firstSeenAt, since)))
    .orderBy(
      sql`CASE WHEN ${priceAlerts.endedAt} IS NULL THEN ${priceAlerts.lastValue} END DESC NULLS LAST`,
      desc(priceAlerts.firstSeenAt),
      desc(priceAlerts.id),
    )
    .limit(limit);
}
export type PriceAlertRow = Awaited<ReturnType<typeof listPriceAlerts>>[number];

/** How the alerts sent so far turned out at Pinnacle's price just before kickoff. */
export async function alertRecord(db: Database) {
  const [row] = await db
    .select({
      sent: sql<number>`count(*)::int`,
      closed: sql<number>`count(${priceAlerts.closeValue})::int`,
      predicted: sql<
        number | null
      >`avg(${priceAlerts.firstValue}) FILTER (WHERE ${priceAlerts.closeValue} IS NOT NULL)`,
      value: sql<number | null>`avg(${priceAlerts.closeValue})`,
      spread: sql<number | null>`stddev_samp(${priceAlerts.closeValue})`,
    })
    .from(priceAlerts)
    .where(isNotNull(priceAlerts.notifiedAt));
  return row!;
}

/** When the checker last looked, or null if it never has. */
export async function lastLiveCheck(db: Database): Promise<string | null> {
  const [row] = await db
    .select({ at: liveCheckDays.lastCheckAt })
    .from(liveCheckDays)
    .orderBy(desc(liveCheckDays.day))
    .limit(1);
  return row?.at ?? null;
}

export async function markPriceAlert(
  db: Database,
  id: number,
  seen: "there" | "gone",
): Promise<void> {
  await db
    .update(priceAlerts)
    .set({ appCheck: seen, appCheckedAt: sql`now()` })
    .where(eq(priceAlerts.id, id));
}

export interface PushTarget {
  endpoint: string;
  p256dh: string;
  auth: string;
}

export async function savePushSubscription(
  db: Database,
  userId: string,
  { endpoint, p256dh, auth }: PushTarget,
): Promise<void> {
  await db
    .insert(pushSubscriptions)
    .values({ endpoint, userId, p256dh, auth })
    .onConflictDoUpdate({ target: pushSubscriptions.endpoint, set: { userId, p256dh, auth } });
}

export async function deletePushSubscriptions(
  db: Database,
  endpoints: readonly string[],
  userId?: string,
): Promise<void> {
  if (endpoints.length === 0) return;
  await db
    .delete(pushSubscriptions)
    .where(
      and(
        inArray(pushSubscriptions.endpoint, [...endpoints]),
        userId === undefined ? undefined : eq(pushSubscriptions.userId, userId),
      ),
    );
}

/** Each current owner's devices and marked books. The role is checked now, so a former owner gets nothing. */
export async function listPushOwners(db: Database) {
  const devices = await db
    .select({
      userId: pushSubscriptions.userId,
      endpoint: pushSubscriptions.endpoint,
      p256dh: pushSubscriptions.p256dh,
      auth: pushSubscriptions.auth,
      bankroll: userBankrolls.dollars,
      timeZone: authUsers.timeZone,
    })
    .from(pushSubscriptions)
    .innerJoin(authUsers, eq(authUsers.id, pushSubscriptions.userId))
    .leftJoin(userBankrolls, eq(userBankrolls.userId, pushSubscriptions.userId))
    .where(eq(authUsers.role, "owner"));
  const users = [...new Set(devices.map((d) => d.userId))];
  if (users.length === 0) return [];
  const books = await db.select().from(userBooks).where(inArray(userBooks.userId, users));
  return users.map((userId) => ({
    userId,
    timeZone: devices.find((d) => d.userId === userId)!.timeZone,
    books: Object.fromEntries(
      books.filter((b) => b.userId === userId).map((b) => [b.bookId, b.status as string]),
    ),
    bankroll: devices.find((d) => d.userId === userId)!.bankroll,
    devices: devices
      .filter((d) => d.userId === userId)
      .map(({ endpoint, p256dh, auth }): PushTarget => ({ endpoint, p256dh, auth })),
  }));
}
