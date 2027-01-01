// Prices crossed against Pinnacle on player props and side markets (MS-174, ADR-182). One paid request a game at each
// planned look. Everything a look needs is in the database, so a restart repeats nothing. Ships switched off.

import { crossedChecks, crossedPrices, events, type Database } from "@marketscope/db";
import {
  CROSSED_BOOKS,
  CROSSED_MARKETS,
  crossedGapMinutes,
  crossedKey,
  crossedPrices as findCrossed,
  dueLook,
} from "@marketscope/shared";
import { and, desc, eq, gte, inArray, isNotNull, sql } from "drizzle-orm";
import { NFL_SPORT_KEY } from "./collect";
import type { CollectorConfig } from "./config";
import { silentLogger, type Logger } from "./log";
import {
  estimateOddsCost,
  type ProviderUsage,
  type TheOddsApiClient,
} from "./providers/the-odds-api/client";

const MARKETS = CROSSED_MARKETS.map((m) => m.market);
const FEEDS = ["pinnacle", ...CROSSED_BOOKS.map((b) => b.feed)];
/** The most one game's look can cost. Markets nobody has posted yet are free. */
export const CROSSED_COST = estimateOddsCost(MARKETS, FEEDS);

export interface CrossedDeps {
  db: Database;
  client: Pick<TheOddsApiClient, "fetchEvents" | "fetchEventOdds">;
  config: Pick<CollectorConfig, "CROSSED_CREDIT_CAP" | "LIVE_MIN_REMAINING">;
  log?: Logger;
  now?: () => number;
}

export interface CrossedOutcome {
  /** Every upcoming game's kickoff, to plan the next look. */
  kickoffs: string[];
  checked: number;
  failed: number;
  /** Why it had to stop, or null. */
  refusal: string | null;
}

export class CrossedCostError extends Error {
  override name = "CrossedCostError";
}

/** Check every game whose look is due, soonest kickoff first; at most `limit` of them. */
export async function checkCrossed(deps: CrossedDeps, limit = Infinity): Promise<CrossedOutcome> {
  const { db, client, config } = deps;
  const log = deps.log ?? silentLogger;
  const clock = deps.now ?? Date.now;
  const { data: games, usage } = await client.fetchEvents(NFL_SPORT_KEY); // free
  const upcoming = games
    .filter((g) => Date.parse(g.commence_time) > clock())
    .sort((a, b) => Date.parse(a.commence_time) - Date.parse(b.commence_time));
  const out: CrossedOutcome = {
    kickoffs: upcoming.map((g) => g.commence_time),
    checked: 0,
    failed: 0,
    refusal: null,
  };
  const due = upcoming.filter((g) => dueLook(g.commence_time, clock()) !== null);
  if (due.length === 0) return out;
  const known = await db
    .select({ id: events.id, provider: events.providerEventId, home: events.homeTeam })
    .from(events)
    .where(
      inArray(
        events.providerEventId,
        due.map((g) => g.id),
      ),
    );

  let remaining = usage.requestsRemaining;
  for (const game of due) {
    if (out.checked + out.failed >= limit) break;
    // The scheduled collector creates games. One whose home team changed is skipped, as the live checker does.
    const event = known.find((e) => e.provider === game.id && e.home === game.home_team);
    const look = dueLook(game.commence_time, clock());
    if (!event || look === null) continue;
    const [done] = await db
      .select({ look: crossedChecks.look })
      .from(crossedChecks)
      .where(and(eq(crossedChecks.eventId, event.id), eq(crossedChecks.look, look)));
    if (done) continue;
    out.refusal = await crossedRefusal(db, config, remaining, clock());
    if (out.refusal) break;
    const claimed = await db
      .insert(crossedChecks)
      .values({
        eventId: event.id,
        look,
        checkedAt: new Date(clock()).toISOString(),
        creditsUsed: CROSSED_COST,
      })
      .onConflictDoNothing()
      .returning();
    if (claimed.length === 0) continue;

    let spent: ProviderUsage | null = null;
    try {
      const answer = await client.fetchEventOdds({
        sportKey: NFL_SPORT_KEY,
        eventId: game.id,
        bookmakers: FEEDS,
        markets: MARKETS,
      });
      spent = answer.usage;
      const found = await store(db, event.id, look, answer.data, answer.receivedAt);
      out.checked++;
      log.info("crossed.checked", { look, found, credits: spent.requestsLast });
    } catch (err) {
      spent ??= (err as { usage?: ProviderUsage | null }).usage ?? null;
      out.failed++;
      log.warn("crossed.failed", { look, message: firstLine(err) });
    }
    remaining = spent?.requestsRemaining ?? (remaining === null ? null : remaining - CROSSED_COST);
    // An unknown cost (a timeout may still be charged) stays at the full price.
    if (spent && spent.requestsLast !== null) {
      await db
        .update(crossedChecks)
        .set({ creditsUsed: spent.requestsLast })
        .where(and(eq(crossedChecks.eventId, event.id), eq(crossedChecks.look, look)));
      if (spent.requestsLast > CROSSED_COST)
        throw new CrossedCostError(
          `a look cost ${spent.requestsLast} credits, not ${CROSSED_COST}`,
        );
    }
  }
  return out;
}

/** Why the next look may not be paid for, or null. The cap counts this UTC month. */
export async function crossedRefusal(
  db: Database,
  config: CrossedDeps["config"],
  remaining: number | null,
  now: number,
): Promise<string | null> {
  if (remaining === null) return "the provider didn't say how many credits remain";
  if (remaining - CROSSED_COST < config.LIVE_MIN_REMAINING)
    return `only ${remaining} credits remain (floor ${config.LIVE_MIN_REMAINING})`;
  const month = `${new Date(now).toISOString().slice(0, 7)}-01T00:00:00Z`;
  const [used] = await db
    .select({ credits: sql<number>`coalesce(sum(${crossedChecks.creditsUsed}), 0)::int` })
    .from(crossedChecks)
    .where(gte(crossedChecks.checkedAt, month));
  if (used!.credits + CROSSED_COST > config.CROSSED_CREDIT_CAP)
    return `${used!.credits} of ${config.CROSSED_CREDIT_CAP} crossed-price credits used this month`;
  return null;
}

/**
 * Write what one look saw. A price goes on standing if the game's last good look saw the same one and the wait
 * wasn't too long. Otherwise a new spell starts now.
 */
async function store(db: Database, eventId: string, look: number, payload: unknown, now: string) {
  const found = findCrossed(payload, now);
  await db.transaction(async (tx) => {
    const [before] = await tx
      .select({ at: crossedChecks.checkedAt })
      .from(crossedChecks)
      .where(and(eq(crossedChecks.eventId, eventId), isNotNull(crossedChecks.found)))
      .orderBy(desc(crossedChecks.checkedAt))
      .limit(1);
    const watched =
      before && Date.parse(now) - Date.parse(before.at) <= crossedGapMinutes(look) * 60_000;
    const standing = watched
      ? await tx
          .select()
          .from(crossedPrices)
          .where(and(eq(crossedPrices.eventId, eventId), eq(crossedPrices.lastSeenAt, before.at)))
      : [];
    for (const c of found) {
      const key = crossedKey(c);
      const seen = {
        oppositePrice: c.oppositePrice,
        locked: c.locked,
        otherBookId: c.otherSide?.bookId ?? null,
        otherPrice: c.otherSide?.americanPrice ?? null,
        otherLocked: c.otherSide?.locked ?? null,
        quotesUpdatedAt: c.updatedAt,
        lastSeenAt: now,
      };
      const old = standing.find((s) => s.betKey === key && s.americanPrice === c.americanPrice);
      if (old)
        await tx
          .update(crossedPrices)
          .set({ ...seen, checks: old.checks + 1 })
          .where(eq(crossedPrices.id, old.id));
      else
        await tx.insert(crossedPrices).values({
          ...seen,
          eventId,
          betKey: key,
          bookId: c.bookId,
          market: c.market,
          who: c.who,
          outcome: c.outcome,
          line: c.line,
          americanPrice: c.americanPrice,
          firstSeenAt: now,
        });
    }
    await tx
      .update(crossedChecks)
      .set({ checkedAt: now, found: found.length })
      .where(and(eq(crossedChecks.eventId, eventId), eq(crossedChecks.look, look)));
  });
  return found.length;
}

/** Database errors can quote their parameters; keep the first line only. */
const firstLine = (err: unknown) =>
  (err instanceof Error ? err.message : String(err)).split("\n")[0]!.slice(0, 200);
