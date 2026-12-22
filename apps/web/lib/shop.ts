// Line shopping (MS-092): the best price at every exact line, across the chosen books. Pure, no I/O.

import {
  BOARD_BOOKS,
  decimalAfterFees,
  SHOPPING_BOOKS,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "@marketscope/shared";

export interface ShopBook {
  id: string;
  displayName: string;
}

/** Every book the shop can show: those in our snapshots, board books first. */
export const SHOP_BOOKS = [...BOARD_BOOKS, ...SHOPPING_BOOKS];

export interface Offer {
  bookId: string;
  bookName: string;
  americanPrice: number;
  /** Decimal odds after exchange fees; what offers are ranked by. */
  netDecimal: number;
  /** When the book says it last changed this market. */
  bookUpdatedAt: string | null;
}

export interface ShopSide {
  selection: Selection;
  /** The line as this side sees it: −3.5 for one team, +3.5 for the other. */
  point: number | null;
  /** Best first. Empty when no chosen book offers this side at this line. */
  offers: Offer[];
  /** Offers tied for best; empty unless at least two books have this exact line. */
  best: ReadonlySet<string>;
}

export interface ShopLine {
  market: Market;
  /** Home spread or total; null for moneylines. */
  line: number | null;
  sides: [ShopSide, ShopSide];
  books: number;
  /**
   * What the best price on each side still costs, after fees: 1/d₁ + 1/d₂ − 1. Below zero, both
   * sides together would return more than they cost, if both prices are still there.
   */
  marginLeft: number | null;
}

const SIDES: Record<Market, [Selection, Selection]> = {
  spreads: ["AWAY", "HOME"],
  h2h: ["AWAY", "HOME"],
  totals: ["OVER", "UNDER"],
};

/**
 * Lines for one game, from its newest snapshot only: older quotes from a book that has since dropped
 * out are not prices anyone can take. Prices are compared only at the identical line. Lines are
 * ordered by how many books have them, so each market's main line comes first.
 */
export function shopLines(
  quotes: readonly NormalizedQuote[],
  bookIds: ReadonlySet<string>,
): ShopLine[] {
  const newest = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const current = quotes.filter((q) => q.observedAt === newest && !q.isLive);

  const byLine = new Map<string, { market: Market; line: number | null; offers: SideOffer[] }>();
  for (const book of SHOP_BOOKS) {
    if (!bookIds.has(book.id)) continue;
    const feed = book.feeds.find((f) => current.some((q) => q.bookmakerKey === f));
    for (const q of current) {
      if (q.bookmakerKey !== feed) continue;
      // Home orientation, so both sides of one spread share a line. "+ 0" turns −0 into 0.
      const line = q.selection === "AWAY" && q.point !== null ? -q.point + 0 : q.point;
      const key = `${q.market}|${line}`;
      const entry = byLine.get(key) ?? { market: q.market, line, offers: [] };
      entry.offers.push({
        selection: q.selection,
        bookId: book.id,
        bookName: book.displayName,
        americanPrice: q.americanPrice,
        netDecimal: decimalAfterFees(book.id, q.americanPrice),
        bookUpdatedAt: q.bookmakerUpdatedAt,
      });
      byLine.set(key, entry);
    }
  }

  return [...byLine.values()]
    .map(({ market, line, offers }): ShopLine => {
      const sides = SIDES[market].map((selection) =>
        toSide(
          selection,
          selection === "AWAY" && line !== null ? -line + 0 : line,
          offers.filter((o) => o.selection === selection),
        ),
      ) as [ShopSide, ShopSide];
      const [a, b] = sides.map((s) => s.offers[0]?.netDecimal);
      return {
        market,
        line,
        sides,
        books: new Set(offers.map((o) => o.bookId)).size,
        marginLeft: a && b ? 1 / a + 1 / b - 1 : null,
      };
    })
    .sort(
      (x, y) =>
        MARKET_ORDER.indexOf(x.market) - MARKET_ORDER.indexOf(y.market) ||
        y.books - x.books ||
        (x.line ?? 0) - (y.line ?? 0),
    );
}

type SideOffer = Offer & { selection: Selection };
const MARKET_ORDER: readonly Market[] = ["spreads", "h2h", "totals"];

function toSide(selection: Selection, point: number | null, offers: SideOffer[]): ShopSide {
  const sorted = [...offers].sort((a, b) => b.netDecimal - a.netDecimal);
  const top = sorted[0]?.netDecimal;
  return {
    selection,
    point,
    offers: sorted,
    best: new Set(
      sorted.length >= 2 ? sorted.filter((o) => o.netDecimal === top).map((o) => o.bookId) : [],
    ),
  };
}
