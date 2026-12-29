// The live checker (MS-117, ADR-134): one look at every book, the prices better than Pinnacle's, and how
// long each lasts. Every check reads what was standing from the database, so a restart or a hand-over
// between runs loses nothing. Quotes themselves are not stored.

import { events, liveCheckDays, priceAlerts, type Database } from "@marketscope/db";
import {
  findGoodPrices,
  LIVE_BOOKS,
  LIVE_FEED_KEYS,
  LIVE_GAP_MINUTES,
  MARKETS,
  normalizeEventOdds,
  parseOddsResponse,
  STRONG_PRICE,
  type GoodPrice,
  type NormalizedQuote,
} from "@marketscope/shared";
import { gte, inArray, isNull, sql } from "drizzle-orm";
import { NFL_SPORT_KEY } from "./collect";
import type { CollectorConfig } from "./config";
import { silentLogger, type Logger } from "./log";
import {
  estimateOddsCost,
  type ProviderUsage,
  type TheOddsApiClient,
} from "./providers/the-odds-api/client";

export const CHECK_COST = estimateOddsCost(MARKETS, LIVE_FEED_KEYS);

export interface LiveDeps {
  db: Database;
  client: Pick<TheOddsApiClient, "fetchOdds" | "fetchEvents">;
  config: Pick<CollectorConfig, "LIVE_CREDIT_CAP" | "LIVE_MIN_REMAINING">;
  log?: Logger;
}

type OpenAlert = typeof priceAlerts.$inferSelect;
type Seen = GoodPrice & { eventId: string };
type EndReason = NonNullable<OpenAlert["endReason"]>;

const key = (x: { eventId: string; bookId: string; market: string; selection: string }) =>
  [x.eventId, x.bookId, x.market, x.selection].join("|");

/**
 * An alert needs 15 minutes at 3% or more on Pinnacle's own line. So the clock restarts when an unchanged
 * price first gets there: Pinnacle has just moved, and more than half of new 3% prices are soon gone.
 */
function becameStronger(a: OpenAlert, g: Seen): boolean {
  if (g.value < STRONG_PRICE.minValue) return false;
  const newLine = g.point === g.pinnaclePoint && a.point !== a.pinnaclePoint;
  return a.lastValue < STRONG_PRICE.minValue || newLine;
}

/** What this check changes: spells that go on, spells that ended and why, and new ones. */
export function reconcile(
  open: readonly OpenAlert[],
  good: readonly Seen[],
  isQuoted: (alert: OpenAlert) => "same" | "changed" | "missing",
  now: string,
) {
  const seen = new Map(good.map((g) => [key(g), g]));
  const standing: { id: number; price: Seen }[] = [];
  const ended: { id: number; reason: EndReason }[] = [];
  for (const a of open) {
    const k = key({ ...a, market: a.marketType });
    const g = seen.get(k);
    if (Date.parse(now) - Date.parse(a.lastSeenAt) > LIVE_GAP_MINUTES * 60_000) {
      ended.push({ id: a.id, reason: "unwatched" });
    } else if (g && g.point === a.point && g.americanPrice === a.americanPrice) {
      if (becameStronger(a, g)) ended.push({ id: a.id, reason: "stronger" });
      else {
        standing.push({ id: a.id, price: g });
        seen.delete(k);
      }
    } else {
      const quoted = isQuoted(a);
      ended.push({
        id: a.id,
        reason: quoted === "missing" ? "missing" : quoted === "changed" ? "price" : "value",
      });
    }
  }
  return { standing, ended, started: [...seen.values()] };
}

/** Why the checker may not spend another check, or null. */
export async function liveRefusal(
  db: Database,
  config: LiveDeps["config"],
  remaining: number | null,
): Promise<string | null> {
  if (remaining === null) return "the provider didn't say how many credits remain";
  if (remaining - CHECK_COST < config.LIVE_MIN_REMAINING)
    return `only ${remaining} credits remain (floor ${config.LIVE_MIN_REMAINING})`;
  const [used] = await db
    .select({ credits: sql<number>`coalesce(sum(${liveCheckDays.creditsUsed}), 0)::int` })
    .from(liveCheckDays)
    .where(gte(liveCheckDays.day, sql`date_trunc('month', now() at time zone 'UTC')::date`));
  if (used!.credits + CHECK_COST > config.LIVE_CREDIT_CAP)
    return `${used!.credits} of ${config.LIVE_CREDIT_CAP} live credits used this month`;
  return null;
}

async function record(
  db: Pick<Database, "insert">,
  now: string,
  { usage, failed, errors }: { usage: ProviderUsage | null; failed: boolean; errors: number },
) {
  // An unknown cost (a timeout may still be charged) counts in full: the cap must never undercount.
  const credits = usage?.requestsLast ?? CHECK_COST;
  await db
    .insert(liveCheckDays)
    .values({
      day: now.slice(0, 10),
      checks: failed ? 0 : 1,
      failures: failed ? 1 : 0,
      creditsUsed: credits,
      creditsRemaining: usage?.requestsRemaining ?? null,
      errorPrices: errors,
      lastCheckAt: failed ? null : now,
    })
    .onConflictDoUpdate({
      target: liveCheckDays.day,
      set: {
        checks: sql`${liveCheckDays.checks} + excluded.checks`,
        failures: sql`${liveCheckDays.failures} + excluded.failures`,
        creditsUsed: sql`${liveCheckDays.creditsUsed} + excluded.credits_used`,
        creditsRemaining: sql`coalesce(excluded.credits_remaining, ${liveCheckDays.creditsRemaining})`,
        errorPrices: sql`${liveCheckDays.errorPrices} + excluded.error_prices`,
        lastCheckAt: sql`coalesce(excluded.last_check_at, ${liveCheckDays.lastCheckAt})`,
      },
    });
}

export class LiveCostError extends Error {
  override name = "LiveCostError";
}

export interface CheckResult {
  now: string;
  remaining: number | null;
  started: number;
  standing: number;
  ended: number;
}

/** One check. The caller has already asked liveRefusal(). Throws on a provider or database failure. */
export async function checkPrices(deps: LiveDeps): Promise<CheckResult> {
  const { db, client } = deps;
  const log = deps.log ?? silentLogger;
  let response;
  try {
    response = await client.fetchOdds({
      sportKey: NFL_SPORT_KEY,
      bookmakers: LIVE_FEED_KEYS,
      markets: MARKETS,
    });
  } catch (err) {
    const usage = (err as { usage?: ProviderUsage | null }).usage ?? null;
    await record(db, new Date().toISOString(), { usage, failed: true, errors: 0 });
    throw err;
  }
  const now = response.receivedAt;
  const { usage } = response;

  const games = parseOddsResponse(response.data).events.map((e) =>
    normalizeEventOdds(e, { observedAt: now, targetBookmakers: LIVE_FEED_KEYS }),
  );
  const result = await db.transaction(async (tx) => {
    const ids = games.map((g) => g.event.providerEventId);
    const stored = ids.length
      ? await tx
          .select({ id: events.id, provider: events.providerEventId, home: events.homeTeam })
          .from(events)
          .where(inArray(events.providerEventId, ids))
      : [];
    const good: Seen[] = [];
    const quotes = new Map<string, NormalizedQuote[]>();
    let errors = 0;
    for (const g of games) {
      // The scheduled collector creates events; a game it hasn't seen yet waits for it. A game whose
      // home team changed is skipped, as the collector does: its sides would be swapped.
      const event = stored.find((s) => s.provider === g.event.providerEventId);
      if (!event || event.home !== g.event.homeTeam) continue;
      quotes.set(event.id, g.quotes);
      const found = findGoodPrices(g.quotes, g.event.commenceTime);
      errors += found.errors;
      good.push(...found.good.map((x) => ({ ...x, eventId: event.id })));
    }

    const open = await tx.select().from(priceAlerts).where(isNull(priceAlerts.endedAt));
    const changes = reconcile(open, good, (a) => quoted(quotes.get(a.eventId) ?? [], a), now);
    for (const s of changes.standing)
      await tx
        .update(priceAlerts)
        .set({
          lastSeenAt: now,
          lastValue: s.price.value,
          pinnaclePoint: s.price.pinnaclePoint,
          fairProbability: s.price.fairProbability,
          checks: sql`${priceAlerts.checks} + 1`,
        })
        .where(sql`${priceAlerts.id} = ${s.id}`);
    for (const e of changes.ended)
      await tx
        .update(priceAlerts)
        .set({ endedAt: now, endReason: e.reason })
        .where(sql`${priceAlerts.id} = ${e.id}`);
    if (changes.started.length > 0)
      await tx.insert(priceAlerts).values(
        changes.started.map((g) => ({
          eventId: g.eventId,
          bookId: g.bookId,
          marketType: g.market,
          selection: g.selection,
          point: g.point,
          americanPrice: g.americanPrice,
          pinnaclePoint: g.pinnaclePoint,
          fairProbability: g.fairProbability,
          firstValue: g.value,
          lastValue: g.value,
          bookUpdatedAt: g.bookUpdatedAt,
          pinnacleUpdatedAt: g.pinnacleUpdatedAt,
          firstSeenAt: now,
          lastSeenAt: now,
        })),
      );
    await record(tx, now, { usage, failed: false, errors });
    return {
      now,
      remaining: usage.requestsRemaining,
      started: changes.started.length,
      standing: changes.standing.length,
      ended: changes.ended.length,
    };
  });
  log.info("live.checked", { ...result, credits: usage.requestsLast });
  if ((usage.requestsLast ?? 0) > CHECK_COST)
    throw new LiveCostError(`a check cost ${usage.requestsLast} credits, not ${CHECK_COST}`);
  return result;
}

/** Is the book still showing this exact line and price? */
function quoted(quotes: readonly NormalizedQuote[], a: OpenAlert): "same" | "changed" | "missing" {
  const feed = LIVE_BOOKS.find((b) => b.id === a.bookId)?.feed ?? a.bookId;
  const at = (book: string) =>
    quotes.find(
      (q) => q.bookmakerKey === book && q.market === a.marketType && q.selection === a.selection,
    );
  const q = at(feed);
  if (!q || !at("pinnacle")) return "missing";
  return q.point === a.point && q.americanPrice === a.americanPrice ? "same" : "changed";
}
