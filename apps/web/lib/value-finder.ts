// The owner's value finder (MS-095): prices better than Pinnacle's fair price at the same exact line in
// the same snapshot. Pure, no I/O. The rules are Addendum AD's, so what the page flags is what the
// forward test scores; exchanges are shown too but are not part of that test.

import {
  americanToImpliedProbability,
  devig,
  kelly,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "@marketscope/shared";
import { shopLines, type Offer } from "./shop";

export const MIN_VALUE = 0.01;
/** Above this a price is more likely an error than an opportunity, and books void obvious errors. */
export const MAX_VALUE = 0.1;
const MAX_ODDS = 200;
const BOOK_STALE_MINUTES = 24 * 60;
const SHARP_STALE_MINUTES = 60;
const MAX_LEAD_MINUTES = 7 * 24 * 60;
const MIN_LEAD_MINUTES = 10;
/** Past this age a price must be rechecked, and no stake is shown (ADR-108). */
export const RECHECK_MINUTES = 30;
/** Largest share of bankroll until the rule is confirmed on prices we collected ourselves. */
export const STAKE_CAP = 0.005;
const EXCHANGES = new Set(["kalshi", "prophetx"]);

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
  /** Share of bankroll, or null when no stake may be shown. */
  stake: number | null;
}

const minutes = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 60_000;

/**
 * Quarter Kelly at half the measured value, capped. Half, because the measured value is an upper guess:
 * the best of many prices is partly luck.
 */
export function suggestedStake(value: number, netDecimal: number): number {
  return kelly((1 + value / 2) / netDecimal, netDecimal, { fraction: 0.25, cap: STAKE_CAP });
}

/** The best-valued chosen book on every side Pinnacle prices, best value first. */
export function findValue(
  quotes: readonly NormalizedQuote[],
  bookIds: ReadonlySet<string>,
  { kickoff, now }: { kickoff: string; now: Date },
): ValueRow[] {
  const newest = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const sharp = quotes.filter(
    (q) => q.bookmakerKey === "pinnacle" && q.observedAt === newest && !q.isLive,
  );
  if (sharp.length === 0) return [];
  const age = minutes(newest, now.toISOString());
  const lead = minutes(newest, kickoff);
  const windowReason =
    lead > MAX_LEAD_MINUTES
      ? "more than 7 days before kickoff"
      : lead < MIN_LEAD_MINUTES
        ? "too close to kickoff"
        : null;

  const rows: ValueRow[] = [];
  for (const line of shopLines(quotes, bookIds)) {
    const pair = line.sides.map((s) =>
      sharp.find(
        (q) => q.market === line.market && q.selection === s.selection && q.point === s.point,
      ),
    );
    const [a, b] = pair;
    if (!a || !b) continue;
    const implied = [a, b].map((q) => americanToImpliedProbability(q.americanPrice));
    if (implied[0]! + implied[1]! <= 1) continue; // no margin to remove: not a usable pair
    const fair = devig(implied, "shin");
    const sharpAge = [a, b].map((q) =>
      q.bookmakerUpdatedAt ? minutes(q.bookmakerUpdatedAt, newest) : Infinity,
    );

    line.sides.forEach((side, i) => {
      const offer = side.offers[0]; // best after fees, and every offer here shares one fair price
      if (!offer) return;
      const value = fair[i]! * offer.netDecimal - 1;
      const reason =
        windowReason ??
        (Math.abs(offer.americanPrice) > MAX_ODDS
          ? "odds outside −200 to +200"
          : Math.max(...sharpAge) > SHARP_STALE_MINUTES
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
        stake:
          status === "value" && age <= RECHECK_MINUTES
            ? suggestedStake(value, offer.netDecimal)
            : null,
      });
    });
  }
  return rows.sort((x, y) => y.value - x.value);
}
