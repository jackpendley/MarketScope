// The live checker (MS-117, MS-168, ADR-176): one look at every book, the prices predicted to be worth 1% or
// more, and how long each lasts. What was standing and what earlier checks saw are in the database, so a
// restart or a hand-over between runs loses nothing.

import {
  events,
  liveCheckDays,
  liveQuotes,
  liveSnapshots,
  priceAlerts,
  type Database,
} from "@marketscope/db";
import {
  CLOSE_MINUTES,
  findRealValue,
  legChances,
  LIVE_BOOKS,
  LIVE_FEED_KEYS,
  LIVE_GAP_MINUTES,
  MARKETS,
  MEMORY_MINUTES,
  normalizeEventOdds,
  parseOddsResponse,
  REAL_VALUE,
  rememberGame,
  valueNow,
  type GameMemory,
  type LegChance,
  type NormalizedQuote,
  type RealPrice,
} from "@marketscope/shared";
import { asc, gte, inArray, isNull, lt, sql } from "drizzle-orm";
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
  /** From loadMemory(). Each check adds to it, so the database is read once a run. */
  memory: LiveMemory;
  log?: Logger;
}

/** Earlier checks, oldest first. */
export type LiveMemory = { at: string; games: Record<string, GameMemory> }[];

/** Remember one check about every 5 minutes, however often they run. */
const REMEMBER_MINUTES = 4.5;
const MINUTE = 60_000;
const minutesBefore = (now: string, minutes: number) =>
  new Date(Date.parse(now) - minutes * MINUTE).toISOString();

export async function loadMemory(db: Database, now: string): Promise<LiveMemory> {
  return db
    .select()
    .from(liveSnapshots)
    .where(gte(liveSnapshots.at, minutesBefore(now, MEMORY_MINUTES)))
    .orderBy(asc(liveSnapshots.at));
}

type OpenAlert = typeof priceAlerts.$inferSelect;
type Seen = RealPrice & { eventId: string };
type EndReason = NonNullable<OpenAlert["endReason"]>;

const key = (x: { eventId: string; bookId: string; market: string; selection: string }) =>
  [x.eventId, x.bookId, x.market, x.selection].join("|");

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
      standing.push({ id: a.id, price: g });
      seen.delete(k);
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
  const { remember, ...result } = await db.transaction(async (tx) => {
    const ids = games.map((g) => g.event.providerEventId);
    const stored = ids.length
      ? await tx
          .select({ id: events.id, provider: events.providerEventId, home: events.homeTeam })
          .from(events)
          .where(inArray(events.providerEventId, ids))
      : [];
    const good: Seen[] = [];
    const seen: Record<string, GameMemory> = {};
    const closing: string[] = [];
    const quotes = new Map<string, NormalizedQuote[]>();
    const worth = new Map<string, LegChance[]>();
    let errors = 0;
    for (const g of games) {
      // The scheduled collector creates events; a game it hasn't seen yet waits for it. A game whose
      // home team changed is skipped, as the collector does: its sides would be swapped.
      const event = stored.find((s) => s.provider === g.event.providerEventId);
      if (!event || event.home !== g.event.homeTeam) continue;
      quotes.set(event.id, g.quotes);
      const past = deps.memory.flatMap((c) =>
        c.games[event.id] ? [{ at: c.at, game: c.games[event.id]! }] : [],
      );
      const found = findRealValue(g.quotes, g.event.commenceTime, past);
      errors += found.errors;
      worth.set(event.id, legChances(g.quotes, g.event.commenceTime, past));
      good.push(...found.found.map((x) => ({ ...x, eventId: event.id })));
      const lead = (Date.parse(g.event.commenceTime) - Date.parse(now)) / MINUTE;
      if (lead > 0 && lead <= REAL_VALUE.maxLeadMinutes + MEMORY_MINUTES)
        seen[event.id] = rounded(rememberGame(g.quotes));
      if (lead >= CLOSE_MINUTES.to && lead <= CLOSE_MINUTES.from) closing.push(event.id);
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
    if (closing.length > 0) await recordClose(tx, closing, quotes, now);
    await showNow(tx, games, quotes, worth, now);
    const last = deps.memory.at(-1);
    const due =
      Object.keys(seen).length > 0 &&
      (!last || Date.parse(now) - Date.parse(last.at) >= REMEMBER_MINUTES * MINUTE);
    if (due) {
      await tx.insert(liveSnapshots).values({ at: now, games: seen }).onConflictDoNothing();
      await tx
        .delete(liveSnapshots)
        .where(lt(liveSnapshots.at, minutesBefore(now, MEMORY_MINUTES)));
    }
    await record(tx, now, { usage, failed: false, errors });
    return {
      remember: due ? seen : null,
      now,
      remaining: usage.requestsRemaining,
      started: changes.started.length,
      standing: changes.standing.length,
      ended: changes.ended.length,
    };
  });
  if (remember) deps.memory.push({ at: now, games: remember });
  const oldest = Date.parse(now) - MEMORY_MINUTES * MINUTE;
  while (deps.memory[0] && Date.parse(deps.memory[0].at) < oldest) deps.memory.shift();
  log.info("live.checked", { ...result, credits: usage.requestsLast });
  if ((usage.requestsLast ?? 0) > CHECK_COST)
    throw new LiveCostError(`a check cost ${usage.requestsLast} credits, not ${CHECK_COST}`);
  return result;
}

/** Keep each upcoming game's newest prices for the odds pages (ADR-179). BetOnline is only an input to the rule. */
async function showNow(
  tx: Pick<Database, "insert">,
  games: readonly { event: { commenceTime: string }; quotes: NormalizedQuote[] }[],
  stored: ReadonlyMap<string, NormalizedQuote[]>,
  worth: ReadonlyMap<string, readonly LegChance[]>,
  now: string,
) {
  const upcoming = new Set(
    games.filter((g) => Date.parse(g.event.commenceTime) > Date.parse(now)).map((g) => g.quotes),
  );
  const rows = [...stored].flatMap(([eventId, all]) => {
    const legs = new Map(
      worth.get(eventId)?.map((l) => [`${FEED.get(l.bookId)}|${l.market}|${l.selection}`, l]),
    );
    const quotes = all
      .filter((q) => !q.isLive && q.bookmakerKey !== "betonlineag")
      .map(({ bookmakerKey, market, selection, point, americanPrice, bookmakerUpdatedAt }) => ({
        bookmakerKey,
        market,
        selection,
        point,
        americanPrice,
        bookmakerUpdatedAt,
        ...judged(legs.get(`${bookmakerKey}|${market}|${selection}`)),
      }));
    return upcoming.has(all) && quotes.length > 0 ? [{ eventId, observedAt: now, quotes }] : [];
  });
  if (rows.length > 0)
    await tx
      .insert(liveQuotes)
      .values(rows)
      .onConflictDoUpdate({
        target: liveQuotes.eventId,
        set: { observedAt: sql`excluded.observed_at`, quotes: sql`excluded.quotes` },
      });
}

const FEED = new Map(LIVE_BOOKS.map((b) => [b.id, b.feed]));
/** For the owner's parlay finder (ADR-185). */
const judged = (l: LegChance | undefined) =>
  l && { value: six(l.value), win: six(l.win), push: six(l.push) };
const six = (x: number) => Number(x.toFixed(6));

/** Six decimals are plenty, and keep a stored check small. */
function rounded(game: GameMemory): GameMemory {
  return JSON.parse(
    JSON.stringify(game, (_, x: unknown) => (typeof x === "number" ? six(x) : x)),
  ) as GameMemory;
}

/** Near kickoff, what every price found for these games is worth now. The last check before kickoff stands. */
async function recordClose(
  tx: Pick<Database, "select" | "update">,
  eventIds: string[],
  quotes: ReadonlyMap<string, NormalizedQuote[]>,
  now: string,
) {
  const rows = await tx.select().from(priceAlerts).where(inArray(priceAlerts.eventId, eventIds));
  for (const a of rows) {
    const close = valueNow({ ...a, market: a.marketType }, quotes.get(a.eventId) ?? []);
    if (close)
      await tx
        .update(priceAlerts)
        .set({
          closeValue: close.value,
          closePinnaclePoint: close.pinnaclePoint,
          closeAt: now,
        })
        .where(sql`${priceAlerts.id} = ${a.id}`);
  }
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
