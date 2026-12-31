// Synthetic live prices for the demo and browser tests (MS-117). Made up: never real quotes.

import {
  crossedChecks,
  crossedPrices,
  events,
  liveCheckDays,
  priceAlerts,
  type Database,
} from "@marketscope/db";
import { asc, eq, gt } from "drizzle-orm";

export async function seedSyntheticLivePrices(db: Database, now: Date): Promise<number> {
  const ago = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString();
  const [game] = await db
    .select({ id: events.id })
    .from(events)
    .where(gt(events.commenceTimeUtc, now.toISOString()))
    .orderBy(asc(events.commenceTimeUtc))
    .limit(1);
  if (!game) return 0;
  const base = {
    eventId: game.id,
    marketType: "spreads" as const,
    fairProbability: 0.5,
    firstValue: 0.024,
    lastValue: 0.021,
    bookUpdatedAt: ago(13),
    pinnacleUpdatedAt: ago(13),
    lastSeenAt: ago(0),
  };
  await db.insert(priceAlerts).values([
    {
      ...base,
      bookId: "draftkings",
      selection: "HOME",
      point: -2.5,
      pinnaclePoint: -3,
      americanPrice: 102,
      firstSeenAt: ago(12),
      checks: 13,
    },
    {
      ...base,
      bookId: "caesars",
      marketType: "totals",
      selection: "UNDER",
      point: 45.5,
      pinnaclePoint: 44.5,
      americanPrice: -105,
      firstSeenAt: ago(180),
      lastSeenAt: ago(173),
      checks: 8,
      endedAt: ago(172),
      endReason: "price",
      notifiedAt: ago(180),
      closeValue: 0.012,
      closePinnaclePoint: 44.5,
      closeAt: ago(172),
    },
    {
      ...base,
      bookId: "betmgm",
      marketType: "h2h",
      selection: "AWAY",
      point: null,
      pinnaclePoint: null,
      americanPrice: 120,
      fairProbability: 0.47,
      firstValue: 0.032,
      lastValue: 0.034,
      firstSeenAt: ago(20),
      notifiedAt: ago(20),
      checks: 5,
    },
    {
      ...base,
      bookId: "betmgm",
      selection: "AWAY",
      point: 3.5,
      pinnaclePoint: 3,
      americanPrice: 100,
      fairProbability: 0.52,
      firstValue: 0.041,
      lastValue: 0.041,
      firstSeenAt: ago(95),
      checks: 20,
    },
    {
      ...base,
      bookId: "thescore",
      selection: "AWAY",
      point: 3.5,
      pinnaclePoint: 3,
      americanPrice: 103,
      fairProbability: 0.52,
      firstValue: 0.048,
      lastValue: 0.048,
      firstSeenAt: ago(15),
      checks: 4,
    },
    {
      ...base,
      bookId: "ballybet",
      marketType: "totals",
      selection: "OVER",
      point: 44.5,
      pinnaclePoint: 44.5,
      americanPrice: 104,
      firstSeenAt: ago(6),
      checks: 2,
    },
  ]);
  await seedCrossed(db, game.id, ago);
  await db.insert(liveCheckDays).values({
    day: now.toISOString().slice(0, 10),
    checks: 36,
    creditsUsed: 108,
    creditsRemaining: 4_000_000,
    lastCheckAt: ago(0),
  });
  return 6;
}

/** Crossed prices (MS-174): three standing, one gone, and one read too long ago to show. */
async function seedCrossed(db: Database, eventId: string, ago: (minutes: number) => string) {
  const [event] = await db.select().from(events).where(eq(events.id, eventId));
  const base = {
    eventId,
    market: "player_receptions",
    who: "Synthetic Receiver",
    outcome: "Over",
    line: 4.5,
    bookId: "draftkings",
    americanPrice: 110,
    oppositePrice: 100,
    locked: 0.024,
    quotesUpdatedAt: ago(0),
    firstSeenAt: ago(60),
    lastSeenAt: ago(0),
  };
  await db.insert(crossedPrices).values([
    { ...base, betKey: "1", otherBookId: "fanduel", otherPrice: -102, otherLocked: 0.019 },
    {
      ...base,
      betKey: "2",
      bookId: "hardrock",
      market: "alternate_spreads",
      who: null,
      outcome: event!.awayTeam,
      line: 7.5,
      americanPrice: -150,
      oppositePrice: 155,
      locked: 0.008,
      firstSeenAt: ago(0),
    },
    {
      ...base,
      betKey: "3",
      bookId: "betmgm",
      market: "player_anytime_td",
      who: "Synthetic Runner With-Longname",
      outcome: "Yes",
      line: null,
      americanPrice: 160,
      oppositePrice: -155,
      locked: 0.007,
    },
    { ...base, betKey: "4", who: "Synthetic Gone", lastSeenAt: ago(30) },
    { ...base, betKey: "5", who: "Synthetic Stale", quotesUpdatedAt: ago(21) },
  ]);
  await db
    .insert(crossedChecks)
    .values({ eventId, look: 60, checkedAt: ago(0), creditsUsed: 16, found: 4 });
}
