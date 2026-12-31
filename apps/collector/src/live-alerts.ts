// Phone alerts for the owner's own devices (MS-117, MS-168, ADR-176). A push says a price is worth checking
// and opens the site. It names a bet size only if the owner has set a bankroll (ADR-178). The message is
// encrypted end to end by the push protocol.

import {
  deletePushSubscriptions,
  events,
  listPushOwners,
  priceAlerts,
  type Database,
  type PushTarget,
} from "@marketscope/db";
import {
  americanToDecimal,
  betSizes,
  decimalToAmerican,
  formatAmericanOdds,
  formatPoint,
  isTimeZone,
  LIVE_BOOKS,
  myBookIds,
  TESTED_BOOKS,
  worthlessAt,
  type Market,
  type Selection,
} from "@marketscope/shared";
import { and, eq, inArray, isNotNull, isNull, sql } from "drizzle-orm";
import webpush from "web-push";
import type { CollectorConfig } from "./config";
import { silentLogger, type Logger } from "./log";

/** The owner's zone until the site has saved one (ADR-180). */
const DEFAULT_ZONE = "America/Phoenix";
/** No alerts from midnight to 4 am on the owner's clock; a price still there at 4 is sent then. */
const QUIET_FROM = 0;
const QUIET_TO = 4;
export const ALERT_PATH = "/nfl?view=value#real-value";

/** Where the owner last opened the site. A stored name this server doesn't know must not stop the alerts. */
export const alertZone = (saved: string | null) => (isTimeZone(saved) ? saved : DEFAULT_ZONE);

export function isQuiet(now: string, zone: string): boolean {
  const hour = Number(
    new Intl.DateTimeFormat("en-US", {
      timeZone: zone,
      hour: "numeric",
      hourCycle: "h23",
    }).format(new Date(now)),
  );
  return hour >= QUIET_FROM && hour < QUIET_TO;
}

export interface AlertLine {
  bookId: string;
  market: Market;
  selection: Selection;
  point: number | null;
  americanPrice: number;
  value: number;
  fairProbability: number;
  homeTeam: string;
  awayTeam: string;
  lastSeenAt: string;
  /** Dollars, or null without a bankroll. */
  betSize: number | null;
}

const clock = (iso: string, zone: string) =>
  new Intl.DateTimeFormat("en-US", {
    timeZone: zone,
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(iso));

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
  const zero = worthlessAt(americanToDecimal(a.americanPrice), a.value, a.fairProbability);
  return `${side}, ${formatAmericanOdds(a.americanPrice)} at ${book}: worth about +${(100 * a.value).toFixed(1)}%, nothing at ${formatAmericanOdds(Math.round(decimalToAmerican(zero)))}${a.betSize ? `. Bet size: $${a.betSize.toLocaleString("en-US")}` : ""}`;
}

export function alertMessage(alerts: readonly AlertLine[], zone: string) {
  const lines = alerts.slice(0, 3).map(describe);
  if (alerts.length > 3) lines.push(`and ${alerts.length - 3} more`);
  lines.push(
    `Estimate. Seen at ${clock(alerts[0]!.lastSeenAt, zone)}: check the app's price first.`,
  );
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

/**
 * One push for the prices this check found or still sees (ADR-176), at the owner's books, and once for each side
 * of a game's spread, total or moneyline. A side needs an alert at a book the rule was tested at; the owner may have
 * a better price on it elsewhere (ADR-179). Nothing waits: waiting 15 minutes cost about a third of the value.
 */
export async function sendDueAlerts(
  db: Database,
  now: string,
  send: Send,
  log: Logger = silentLogger,
): Promise<number> {
  const owners = (await listPushOwners(db)).filter((o) => !isQuiet(now, alertZone(o.timeZone)));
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
      fairProbability: priceAlerts.fairProbability,
      homeTeam: events.homeTeam,
      awayTeam: events.awayTeam,
      lastSeenAt: priceAlerts.lastSeenAt,
      notifiedAt: priceAlerts.notifiedAt,
    })
    .from(priceAlerts)
    .innerJoin(events, eq(events.id, priceAlerts.eventId))
    .where(and(isNull(priceAlerts.endedAt), eq(priceAlerts.lastSeenAt, now)))
    .orderBy(sql`${priceAlerts.lastValue} DESC`);
  if (standing.every((a) => a.notifiedAt !== null)) return 0;
  const before = await db
    .select({
      eventId: priceAlerts.eventId,
      market: priceAlerts.marketType,
      selection: priceAlerts.selection,
    })
    .from(priceAlerts)
    .where(
      and(
        isNotNull(priceAlerts.notifiedAt),
        inArray(
          priceAlerts.eventId,
          standing.map((a) => a.eventId),
        ),
      ),
    );
  const side = (a: { eventId: string; market: string; selection: string }) =>
    `${a.eventId}|${a.market}|${a.selection}`;
  const told = new Set(before.map(side));
  const proven = new Set(standing.filter((a) => TESTED_BOOKS.has(a.bookId)).map(side));

  const notified = new Set<number>();
  for (const owner of owners) {
    const books = new Set(myBookIds(owner.books));
    const sides = new Set(told);
    // Sized beside everything still standing: a spread and moneyline on one game share a stake.
    const mine = standing.filter((a) => books.has(a.bookId) && proven.has(side(a)));
    const sizes = owner.bankroll === null ? null : betSizes(owner.bankroll, mine);
    const sized = mine.map((a, i) => ({ ...a, betSize: sizes && sizes[i]! }));
    const due = sized.filter((a) => {
      if (a.notifiedAt !== null || sides.has(side(a))) return false;
      sides.add(side(a)); // the best-valued book speaks for the side
      return true;
    });
    if (due.length === 0) continue;
    const sent = await push(
      db,
      owner.devices,
      alertMessage(due, alertZone(owner.timeZone)),
      send,
      log,
    );
    if (sent > 0) due.forEach((a) => notified.add(a.id));
  }
  if (notified.size > 0)
    await db
      .update(priceAlerts)
      .set({ notifiedAt: now })
      .where(inArray(priceAlerts.id, [...notified]));
  return notified.size;
}
