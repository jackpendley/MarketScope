// The owner's saved boosts and what the boost page has spent (MS-163, ADR-171). Every query takes the user's
// id, so one account can never reach another's; callers get it from currentOwnerId().

import { and, asc, desc, eq, isNotNull, ne, sql } from "drizzle-orm";
import type { Database } from "../client";
import { boostPriceChecks, userBoosts, type BoostCheckKind } from "../schema";

export async function listUserBoosts(db: Database, userId: string) {
  return db
    .select({
      id: userBoosts.id,
      matchKey: userBoosts.matchKey,
      asRead: userBoosts.asRead,
      terms: userBoosts.terms,
    })
    .from(userBoosts)
    .where(eq(userBoosts.userId, userId))
    .orderBy(asc(userBoosts.id));
}
export type UserBoostRow = Awaited<ReturnType<typeof listUserBoosts>>[number];

export async function saveUserBoosts(
  db: Database,
  userId: string,
  boosts: readonly Pick<UserBoostRow, "matchKey" | "asRead" | "terms">[],
): Promise<void> {
  if (boosts.length === 0) return;
  await db
    .insert(userBoosts)
    .values(boosts.map(({ matchKey, asRead, terms }) => ({ userId, matchKey, asRead, terms })))
    .onConflictDoUpdate({
      target: [userBoosts.userId, userBoosts.matchKey],
      set: {
        asRead: sql`excluded.as_read`,
        terms: sql`excluded.terms`,
        updatedAt: sql`now()`,
      },
    });
}

/** Saves a correction by hand. The reading stays as it was. */
export async function correctUserBoost(
  db: Database,
  userId: string,
  id: number,
  terms: unknown,
): Promise<void> {
  await db
    .update(userBoosts)
    .set({ terms, updatedAt: sql`now()` })
    .where(and(eq(userBoosts.id, id), eq(userBoosts.userId, userId)));
}

export async function deleteUserBoost(db: Database, userId: string, id: number): Promise<void> {
  await db.delete(userBoosts).where(and(eq(userBoosts.id, id), eq(userBoosts.userId, userId)));
}

const THIS_MONTH = sql`${boostPriceChecks.startedAt} >= date_trunc('month', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'`;

/** This UTC month's use by every account: they share one key each for odds and for Claude. */
export async function boostUsage(db: Pick<Database, "select">) {
  const [row] = await db
    .select({
      credits: sql<number>`coalesce(sum(${boostPriceChecks.creditsUsed}), 0)::int`,
      reads: sql<number>`(count(*) FILTER (WHERE ${boostPriceChecks.kind} = 'screenshot'))::int`,
    })
    .from(boostPriceChecks)
    .where(THIS_MONTH);
  return row!;
}

/**
 * Books a request before it is made, at its full price. Null when that would pass the month's cap. The lock
 * makes two requests at once count each other.
 */
export async function claimBoostCheck(
  db: Database,
  userId: string,
  claim: { kind: BoostCheckKind; credits: number; monthlyCredits: number; monthlyReads: number },
): Promise<number | null> {
  return db.transaction(async (tx) => {
    await tx.execute(sql`SELECT pg_advisory_xact_lock(hashtext('boost_price_checks'))`);
    const used = await boostUsage(tx);
    const over =
      claim.kind === "prices"
        ? used.credits + claim.credits > claim.monthlyCredits
        : used.reads + 1 > claim.monthlyReads;
    if (over) return null;
    const [row] = await tx
      .insert(boostPriceChecks)
      .values({ userId, kind: claim.kind, creditsUsed: claim.credits })
      .returning({ id: boostPriceChecks.id });
    return row!.id;
  });
}

/** Records what a booked request really cost. New prices replace the account's older ones. */
export async function finishBoostCheck(
  db: Database,
  userId: string,
  id: number,
  result: {
    outcome: string;
    creditsUsed?: number;
    creditsRemaining?: number | null;
    prices?: unknown[];
  },
): Promise<void> {
  await db.transaction(async (tx) => {
    await tx
      .update(boostPriceChecks)
      .set({ ...result, finishedAt: sql`now()` })
      .where(and(eq(boostPriceChecks.id, id), eq(boostPriceChecks.userId, userId)));
    if (result.prices)
      await tx
        .update(boostPriceChecks)
        .set({ prices: null })
        .where(
          and(
            eq(boostPriceChecks.userId, userId),
            ne(boostPriceChecks.id, id),
            isNotNull(boostPriceChecks.prices),
          ),
        );
  });
}

/** The newest prices the account fetched, or null. */
export async function latestBoostPrices(db: Database, userId: string) {
  const [row] = await db
    .select({ prices: boostPriceChecks.prices, checkedAt: boostPriceChecks.finishedAt })
    .from(boostPriceChecks)
    .where(and(eq(boostPriceChecks.userId, userId), isNotNull(boostPriceChecks.prices)))
    .orderBy(desc(boostPriceChecks.startedAt))
    .limit(1);
  return row ?? null;
}
