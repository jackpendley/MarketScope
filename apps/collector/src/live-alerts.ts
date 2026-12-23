// Phone alerts for the owner's own devices (MS-117, ADR-134). A push says a price is worth checking and
// opens the site; it never suggests a stake. The message is encrypted end to end by the push protocol.

import {
  deletePushSubscriptions,
  events,
  listPushOwners,
  priceAlerts,
  type Database,
  type PushTarget,
} from "@marketscope/db";
import {
  formatAmericanOdds,
  formatPoint,
  LIVE_BOOKS,
  myBookIds,
  type Market,
  type Selection,
} from "@marketscope/shared";
import { and, eq, gte, inArray, isNotNull, isNull, sql } from "drizzle-orm";
import webpush from "web-push";
import type { CollectorConfig } from "./config";
import { silentLogger, type Logger } from "./log";

/**
 * How long a price must have stood. Half of good prices are gone within 5 minutes; three in four of those
 * that last 5 also last an hour (reports/limits-audit.md, on a feed that was often late). Prices that last
 * 15 minutes showed no edge on 2023-24 (reports/good-prices-check.md).
 */
export const ALERT_AFTER_MINUTES = 5;
/** Arizona has no daylight saving. No alerts from 11 pm to 7 am; a price still there at 7 is sent then. */
const ARIZONA_OFFSET_HOURS = -7;
const QUIET_FROM = 23;
const QUIET_TO = 7;
export const ALERT_PATH = "/nfl?view=value#live";

export function isQuiet(now: string): boolean {
  const hour = (new Date(now).getUTCHours() + 24 + ARIZONA_OFFSET_HOURS) % 24;
  return hour >= QUIET_FROM || hour < QUIET_TO;
}

export interface AlertLine {
  bookId: string;
  market: Market;
  selection: Selection;
  point: number | null;
  americanPrice: number;
  value: number;
  homeTeam: string;
  awayTeam: string;
}

function describe(a: AlertLine): string {
  const team = (a.selection === "HOME" ? a.homeTeam : a.awayTeam).split(" ").at(-1);
  const game = `${a.awayTeam.split(" ").at(-1)} at ${a.homeTeam.split(" ").at(-1)}`;
  const side =
    a.market === "totals"
      ? `${game} ${a.selection === "OVER" ? "over" : "under"} ${a.point}`
      : a.market === "h2h"
        ? `${team} to win`
        : `${team} ${formatPoint(a.point!, "spreads")}`;
  const book = LIVE_BOOKS.find((b) => b.id === a.bookId)?.displayName ?? a.bookId;
  return `${side}, ${formatAmericanOdds(a.americanPrice)} at ${book}: about ${(100 * a.value).toFixed(1)}% better than fair`;
}

export function alertMessage(alerts: readonly AlertLine[]) {
  const lines = alerts.slice(0, 3).map(describe);
  if (alerts.length > 3) lines.push(`and ${alerts.length - 3} more`);
  return {
    title: alerts.length === 1 ? "Price worth checking" : `${alerts.length} prices worth checking`,
    body: lines.join("\n"),
    url: ALERT_PATH,
  };
}

export type Send = (device: PushTarget, payload: string) => Promise<void>;

/** The real sender, or null when alerts aren't set up. */
export function pushSender(config: CollectorConfig): Send | null {
  const { VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT } = config;
  if (!VAPID_PUBLIC_KEY || !VAPID_PRIVATE_KEY || !VAPID_SUBJECT) return null;
  const vapidDetails = {
    subject: VAPID_SUBJECT,
    publicKey: VAPID_PUBLIC_KEY,
    privateKey: VAPID_PRIVATE_KEY,
  };
  return async ({ endpoint, p256dh, auth }, payload) => {
    // Ten minutes: a price alert delivered later than that is worse than none.
    await webpush.sendNotification({ endpoint, keys: { p256dh, auth } }, payload, {
      vapidDetails,
      TTL: 600,
      urgency: "high",
      timeout: 10_000,
    });
  };
}

/** Send to every device; forget devices that unsubscribed. Returns how many got it. */
export async function push(
  db: Database,
  devices: readonly PushTarget[],
  message: { title: string; body: string; url: string },
  send: Send,
  log: Logger = silentLogger,
): Promise<number> {
  const gone: string[] = [];
  let sent = 0;
  for (const device of devices) {
    try {
      await send(device, JSON.stringify(message));
      sent++;
    } catch (err) {
      const status = (err as { statusCode?: number }).statusCode;
      if (status === 404 || status === 410) gone.push(device.endpoint);
      else log.warn("live.push_failed", { status: status ?? null }); // never the endpoint: it is private
    }
  }
  await deletePushSubscriptions(db, gone);
  return sent;
}

/** One push for every standing price that is due: at the owner's books, once a day per side of a game. */
export async function sendDueAlerts(
  db: Database,
  now: string,
  send: Send,
  log: Logger = silentLogger,
): Promise<number> {
  if (isQuiet(now)) return 0;
  const owners = await listPushOwners(db);
  if (owners.length === 0) return 0;
  const standing = await db
    .select({
      id: priceAlerts.id,
      eventId: priceAlerts.eventId,
      bookId: priceAlerts.bookId,
      market: priceAlerts.marketType,
      selection: priceAlerts.selection,
      point: priceAlerts.point,
      americanPrice: priceAlerts.americanPrice,
      value: priceAlerts.lastValue,
      homeTeam: events.homeTeam,
      awayTeam: events.awayTeam,
    })
    .from(priceAlerts)
    .innerJoin(events, eq(events.id, priceAlerts.eventId))
    .where(
      and(
        isNull(priceAlerts.endedAt),
        isNull(priceAlerts.notifiedAt),
        eq(priceAlerts.lastSeenAt, now),
        sql`${priceAlerts.lastSeenAt} - ${priceAlerts.firstSeenAt} >= make_interval(mins => ${ALERT_AFTER_MINUTES})`,
      ),
    )
    .orderBy(sql`${priceAlerts.lastValue} DESC`);
  if (standing.length === 0) return 0;
  const recent = await db
    .select({
      eventId: priceAlerts.eventId,
      market: priceAlerts.marketType,
      selection: priceAlerts.selection,
    })
    .from(priceAlerts)
    .where(
      and(
        isNotNull(priceAlerts.notifiedAt),
        gte(priceAlerts.notifiedAt, sql`${now}::timestamptz - interval '1 day'`),
      ),
    );
  const side = (a: { eventId: string; market: string; selection: string }) =>
    `${a.eventId}|${a.market}|${a.selection}`;
  const told = new Set(recent.map(side));

  const notified = new Set<number>();
  for (const owner of owners) {
    const books = new Set(myBookIds(owner.books));
    const sides = new Set(told);
    const due = standing.filter((a) => {
      if (!books.has(a.bookId) || sides.has(side(a))) return false;
      sides.add(side(a)); // the best-valued book speaks for the side
      return true;
    });
    if (due.length === 0) continue;
    const sent = await push(db, owner.devices, alertMessage(due), send, log);
    if (sent > 0) due.forEach((a) => notified.add(a.id));
  }
  if (notified.size > 0)
    await db
      .update(priceAlerts)
      .set({ notifiedAt: now })
      .where(inArray(priceAlerts.id, [...notified]));
  return notified.size;
}
