// Phone alerts for touchdown picks worth a look (MS-182, ADR-188). research/…/pick_watch.py decides which ones; this
// only sends them, once each, to the owner's own devices, and never after kickoff.

import { events, listPushOwners, postedPicks, type Database } from "@marketscope/db";
import { decimalToAmerican, formatAmericanOdds, LIVE_BOOKS } from "@marketscope/shared";
import { and, asc, eq, gt, inArray, isNull } from "drizzle-orm";
import { ALERT_PATH, alertZone, isQuiet, push, type Send } from "./live-alerts";
import { silentLogger, type Logger } from "./log";

export interface PickLine {
  player: string;
  market: string;
  book: string | null;
  price: number;
  fair: number | null;
  bestPrice: number | null;
  bestBook: string | null;
  lowestPrice: number | null;
  kickoff: string;
}

const odds = (decimal: number) => formatAmericanOdds(Math.round(decimalToAmerican(decimal)));
/** The first whole price that pays at least this much. */
const atLeast = (decimal: number) => {
  const a = decimalToAmerican(decimal);
  return formatAmericanOdds(Math.ceil(a - 1e-9));
};

function describe(p: PickLine, zone: string): string {
  const fair = `fair ${odds(1 / p.fair!)}, pass below ${atLeast(p.lowestPrice!)}`;
  const at = new Date(p.kickoff).toLocaleTimeString("en-US", {
    timeZone: zone,
    hour: "numeric",
    minute: "2-digit",
  });
  const book = LIVE_BOOKS.find((b) => b.feed === p.bestBook)?.displayName;
  return p.market === "first"
    ? `${p.player} first touchdown, ${odds(p.bestPrice!)} at ${book ?? p.bestBook}: ${fair}. Kickoff ${at}`
    : `${p.player} first touchdown for their team, posted at ${odds(p.price)}${p.book ? ` (${p.book})` : ""}: ${fair}. Kickoff ${at}`;
}

export function pickMessage(picks: readonly PickLine[], zone: string) {
  const lines = picks.slice(0, 3).map((p) => describe(p, zone));
  if (picks.length > 3) lines.push(`and ${picks.length - 3} more`);
  lines.push("Estimate, not proven yet. Check the app's price first.");
  return {
    title:
      picks.length === 1 ? "Touchdown price to check" : `${picks.length} touchdown prices to check`,
    body: lines.join("\n"),
    url: ALERT_PATH,
  };
}

/** Sends what is due and returns how many picks went out. In quiet hours they wait. */
export async function sendPickAlerts(
  db: Database,
  now: string,
  send: Send,
  log: Logger = silentLogger,
): Promise<number> {
  const due = await db
    .select({
      id: postedPicks.id,
      eventId: postedPicks.eventId,
      playerKey: postedPicks.playerKey,
      player: postedPicks.player,
      market: postedPicks.market,
      book: postedPicks.book,
      price: postedPicks.price,
      fair: postedPicks.fairNow,
      bestPrice: postedPicks.bestPrice,
      bestBook: postedPicks.bestBook,
      lowestPrice: postedPicks.lowestPrice,
      kickoff: events.commenceTimeUtc,
    })
    .from(postedPicks)
    .innerJoin(events, eq(events.id, postedPicks.eventId))
    .where(
      and(
        eq(postedPicks.worthAlert, true),
        isNull(postedPicks.notifiedAt),
        gt(events.commenceTimeUtc, now),
      ),
    )
    .orderBy(asc(events.commenceTimeUtc), asc(postedPicks.id));
  if (due.length === 0) return 0;
  const owners = (await listPushOwners(db)).filter((o) => !isQuiet(now, alertZone(o.timeZone)));
  // Two accounts can post one player: one line is enough.
  const key = (p: (typeof due)[number]) => `${p.eventId}|${p.playerKey}|${p.market}`;
  const lines = [...new Map(due.map((p) => [key(p), p])).values()];
  let sent = 0;
  for (const owner of owners)
    sent += await push(db, owner.devices, pickMessage(lines, alertZone(owner.timeZone)), send, log);
  if (sent === 0) return 0;
  await db
    .update(postedPicks)
    .set({ notifiedAt: now })
    .where(
      inArray(
        postedPicks.id,
        due.map((p) => p.id),
      ),
    );
  return lines.length;
}
