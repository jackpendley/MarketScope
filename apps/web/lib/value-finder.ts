// The owner's value finder (MS-095): prices better than Pinnacle's fair price at the same exact line in
// the same snapshot. Pure, no I/O. The rules are Addendum AD's, so what the page flags is what the
// forward test scores; exchanges are shown too but are not part of that test.

import {
  americanToImpliedProbability,
  devig,
  LIVE_BOOKS,
  REAL_VALUE,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "@marketscope/shared";
import { shopLines, type Offer, type ShopLine } from "./shop";
import { formatKickoff } from "./time";

export const MIN_VALUE = 0.01;
/** Above this a price is more likely an error than an opportunity, and books void obvious errors. */
export const MAX_VALUE = 0.1;
const MAX_ODDS = 200;
const BOOK_STALE_MINUTES = 24 * 60;
export const SHARP_STALE_MINUTES = 60;
const MAX_LEAD_MINUTES = 7 * 24 * 60;
const MIN_LEAD_MINUTES = 10;
/** Past this age a price must be rechecked. No stake is shown at any age: the rule failed its test (ADR-136). */
export const RECHECK_MINUTES = 30;
const EXCHANGES = new Set(["kalshi", "prophetx"]);
const LONG_ODDS = "odds outside −200 to +200";

export type ValueStatus = "value" | "error" | "below" | "excluded";

export interface ValueRow {
  market: Market;
  selection: Selection;
  point: number | null;
  offer: Offer;
  exchange: boolean;
  /** Pinnacle's no-vig probability of this side (given no push, on whole numbers). */
  fairProbability: number;
  /** Expected profit per unit at that probability, after exchange fees. */
  value: number;
  status: ValueStatus;
  /** Why a price at or above the minimum doesn't count. */
  reason: string | null;
}

const minutes = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 60_000;

/**
 * Pinnacle's no-vig chance of each side of a line, in `line.sides` order (given no push), and how old the older of its two
 * prices was at the newest snapshot. Null when Pinnacle doesn't post both sides of that exact line there.
 */
export function pinnacleFair(
  quotes: readonly NormalizedQuote[],
): (line: ShopLine) => { fair: [number, number]; ageMinutes: number } | null {
  const newest = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const sharp = quotes.filter(
    (q) => q.bookmakerKey === "pinnacle" && q.observedAt === newest && !q.isLive,
  );
  return (line) => {
    const [a, b] = line.sides.map((s) =>
      sharp.find(
        (q) => q.market === line.market && q.selection === s.selection && q.point === s.point,
      ),
    );
    if (!a || !b) return null;
    const implied = [a, b].map((q) => americanToImpliedProbability(q.americanPrice));
    if (implied[0]! + implied[1]! <= 1) return null; // no margin to remove: not a usable pair
    const [one, two] = devig(implied, "shin");
    const ages = [a, b].map((q) =>
      q.bookmakerUpdatedAt ? minutes(q.bookmakerUpdatedAt, newest) : Infinity,
    );
    return { fair: [one!, two!], ageMinutes: Math.max(...ages) };
  };
}

/** The best-valued chosen book on every side Pinnacle prices, best value first. */
export function findValue(
  quotes: readonly NormalizedQuote[],
  bookIds: ReadonlySet<string>,
  kickoff: string,
): ValueRow[] {
  const newest = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const fairOf = pinnacleFair(quotes);
  const lead = minutes(newest, kickoff);
  const windowReason =
    lead > MAX_LEAD_MINUTES
      ? "more than 7 days before kickoff"
      : lead < MIN_LEAD_MINUTES
        ? "too close to kickoff"
        : null;

  const rows: ValueRow[] = [];
  for (const line of shopLines(quotes, bookIds)) {
    const pinnacle = fairOf(line);
    if (!pinnacle) continue;
    const { fair, ageMinutes } = pinnacle;

    line.sides.forEach((side, i) => {
      const offer = side.offers[0]; // best after fees, and every offer here shares one fair price
      if (!offer) return;
      const value = fair[i]! * offer.netDecimal - 1;
      const reason =
        windowReason ??
        (Math.abs(offer.americanPrice) > MAX_ODDS
          ? LONG_ODDS
          : ageMinutes > SHARP_STALE_MINUTES
            ? "Pinnacle's price is over an hour older than the snapshot"
            : !offer.bookUpdatedAt || minutes(offer.bookUpdatedAt, newest) > BOOK_STALE_MINUTES
              ? "the book hasn't updated this price in a day"
              : null);
      const status: ValueStatus =
        value < MIN_VALUE ? "below" : reason ? "excluded" : value > MAX_VALUE ? "error" : "value";
      rows.push({
        market: line.market,
        selection: side.selection,
        point: side.point,
        offer,
        exchange: EXCHANGES.has(offer.bookId),
        fairProbability: fair[i]!,
        value,
        status,
        reason:
          status === "excluded"
            ? reason
            : status === "error"
              ? "over 10%: probably an error"
              : null,
      });
    });
  }
  return rows.sort((x, y) => y.value - x.value);
}

/**
 * Why a price better than Pinnacle's isn't an alert (MS-169): one short reason, the most lasting first. Alerts cover the
 * owner's tested books, odds of −200 to +200, and the last 3 days; earlier and longer prices failed their test (ADR-177).
 */
export function alertNote(
  row: Pick<ValueRow, "status" | "reason" | "offer">,
  kickoff: string,
  mine: ReadonlySet<string>,
  now: Date,
): string {
  if (row.status === "below") return "—";
  const { bookId } = row.offer;
  if (!mine.has(bookId)) return "Not one of your books";
  if (!LIVE_BOOKS.some((b) => b.id === bookId)) return "Book not tested";
  if (row.reason === LONG_ODDS) return "Odds beyond ±200";
  if (row.reason) return row.reason;
  const lead = minutes(now.toISOString(), kickoff);
  if (lead < REAL_VALUE.minLeadMinutes) return "Too close to kickoff";
  if (lead <= REAL_VALUE.maxLeadMinutes) return "Checked live above";
  const opens = new Date(Date.parse(kickoff) - REAL_VALUE.maxLeadMinutes * 60_000);
  return `Opens ${formatKickoff(opens.toISOString())}`;
}
