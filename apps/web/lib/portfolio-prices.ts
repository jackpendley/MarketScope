// What the paper positions would have returned at other books' prices (MS-093, ADR-109). Pure, no I/O.
//
// Every price is one that stood at the moment the position's own quote was observed, so nothing uses
// later information. "Best" compares prices only at the recorded line; one book uses that book's own
// line, regraded against the final score. Teaser legs have no price of their own and never change.

import type { PaperPositionQuote, PaperPositionRow } from "@marketscope/db";
import { decimalAfterFees } from "@marketscope/shared";
import { settleStraight } from "./portfolio-view";
import { SHOP_BOOKS } from "./shop";

/** "recorded", "best" (any book), "mine" (the owner's books), or one book's id. */
export type PriceChoice = string;

const FIXED_LABELS: Record<string, string> = {
  recorded: "As recorded",
  best: "Best price, any book",
  mine: "Best price, my books",
};
export const priceLabel = (choice: PriceChoice): string =>
  FIXED_LABELS[choice] ?? SHOP_BOOKS.find((b) => b.id === choice)?.displayName ?? choice;

export function parsePriceChoice(value: string | undefined, hasMine: boolean): PriceChoice {
  if (value === "best" || (value === "mine" && hasMine)) return value;
  return SHOP_BOOKS.some((b) => b.id === value) ? value! : "recorded";
}

interface Offer {
  bookmakerKey: string;
  line: number;
  price: number;
  netDecimal: number;
}

/** Book id → its offer. A book with several feeds uses the first one present, as on the board. */
function offersFor(row: PaperPositionRow, quotes: readonly PaperPositionQuote[]) {
  const out = new Map<string, Offer>();
  for (const book of SHOP_BOOKS)
    for (const feed of book.feeds) {
      const q =
        // The position's own quote is always available to it.
        feed === row.bookmakerKey
          ? { line: row.line, price: row.price! }
          : quotes.find((x) => x.bookmakerKey === feed);
      if (!q) continue;
      out.set(book.id, {
        bookmakerKey: feed,
        line: q.line,
        price: q.price,
        netDecimal: decimalAfterFees(book.id, q.price),
      });
      break;
    }
  return out;
}

/** The result of a straight position at `line`, from the final score (as grade_one in paper.py). */
export function gradeAt(row: PaperPositionRow, line: number): PaperPositionRow["result"] {
  if (row.homeScore === null || row.awayScore === null) return null;
  const margin = row.homeScore - row.awayScore;
  const points = row.homeScore + row.awayScore;
  const v =
    row.market === "total"
      ? row.side === "under"
        ? line - points
        : points - line
      : (row.side === row.homeTeam ? margin : -margin) + line;
  return v > 0 ? "win" : v === 0 ? "push" : "loss";
}

function clvAt(row: PaperPositionRow, line: number): number | null {
  if (row.closeLine === null) return null;
  return row.market === "total" && row.side === "over"
    ? row.closeLine - line
    : line - row.closeLine;
}

/** One straight position at the chosen price, or null if that choice had no price for it. */
function repriceOne(
  row: PaperPositionRow,
  quotes: readonly PaperPositionQuote[],
  choice: PriceChoice,
  mine: ReadonlySet<string>,
): PaperPositionRow | null {
  const offers = offersFor(row, quotes);
  if (choice !== "best" && choice !== "mine") {
    const o = offers.get(choice);
    if (!o) return null;
    if (o.line === row.line) return { ...row, ...o };
    // Ungraded stays open: the paper job, not this page, decides when a game counts as final.
    const result = row.result === null ? null : gradeAt(row, o.line);
    return { ...row, ...o, result, clv: row.clv === null ? null : clvAt(row, o.line) };
  }
  let best: Offer | null = null;
  for (const [id, o] of offers) {
    if (o.line !== row.line || (choice === "mine" && !mine.has(id))) continue;
    // A tie keeps the recorded book.
    if (
      !best ||
      o.netDecimal > best.netDecimal ||
      (o.netDecimal === best.netDecimal && o.bookmakerKey === row.bookmakerKey)
    )
      best = o;
  }
  return best && { ...row, ...best };
}

export type QuoteIndex = ReadonlyMap<number, readonly PaperPositionQuote[]>;
export function indexQuotes(quotes: readonly PaperPositionQuote[]): QuoteIndex {
  const out = new Map<number, PaperPositionQuote[]>();
  for (const q of quotes) out.set(q.positionId, [...(out.get(q.positionId) ?? []), q]);
  return out;
}

/** The positions at the chosen price. Those with no such price are left out and counted. */
export function reprice(
  rows: readonly PaperPositionRow[],
  quotes: QuoteIndex,
  choice: PriceChoice,
  mine: ReadonlySet<string> = new Set(),
): { rows: PaperPositionRow[]; unpriced: number } {
  if (choice === "recorded") return { rows: [...rows], unpriced: 0 };
  const out = rows
    .map((r) =>
      r.market === "teaser_leg" ? r : repriceOne(r, quotes.get(r.id) ?? [], choice, mine),
    )
    .filter((r): r is PaperPositionRow => r !== null);
  return { rows: out, unpriced: rows.length - out.length };
}

export interface PriceComparison {
  choice: PriceChoice;
  /** Straight positions this choice had a price for. */
  priced: number;
  settled: number;
  staked: number;
  units: number;
  /** Units at the recorded price over the SAME settled positions. */
  recorded: number;
}

/** Each choice against the recorded price, over the same spread and total positions. */
export function comparePrices(
  rows: readonly PaperPositionRow[],
  quotes: QuoteIndex,
  mine: ReadonlySet<string> | null,
): PriceComparison[] {
  const straight = rows.filter((r) => r.market !== "teaser_leg");
  const total = (list: readonly PaperPositionRow[]) => {
    const s = settleStraight(list);
    return {
      settled: s.length,
      units: s.reduce((n, x) => n + x.units, 0),
      staked: s.reduce((n, x) => n + x.staked, 0),
    };
  };
  return ["best", ...(mine ? ["mine"] : []), ...SHOP_BOOKS.map((b) => b.id)]
    .map((choice) => {
      const there = reprice(straight, quotes, choice, mine ?? undefined).rows;
      const ids = new Set(there.map((r) => r.id));
      return {
        choice,
        priced: there.length,
        ...total(there),
        recorded: total(straight.filter((r) => ids.has(r.id))).units,
      };
    })
    .filter((c) => c.priced > 0);
}
