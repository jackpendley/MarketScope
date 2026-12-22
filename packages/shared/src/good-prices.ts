// Prices better than Pinnacle's, as the live checker sees them (MS-117). The rule is Addendum AK's. Its
// Python version is research/src/marketscope_research/good_prices.py, and both must reproduce
// fixtures/good-price-cases.json. Pure, no I/O.

import { LIVE_BOOKS } from "./bookmakers";
import { SELECTIONS_BY_MARKET, type Market, type NormalizedQuote, type Selection } from "./domain";
import landing from "./generated/landing-tables.json";
import { americanToDecimal, americanToImpliedProbability } from "./odds";
import { devig } from "./pricing";

export const GOOD_PRICE = {
  minValue: 0.01,
  /** Above this a price is more likely an error, and books void obvious errors. */
  maxValue: 0.1,
  maxOdds: 200,
  maxPointsFromPinnacle: 3,
  freshMinutes: 20,
  minLeadMinutes: 60,
  maxLeadMinutes: 7 * 24 * 60,
} as const;

type LineMarket = Exclude<Market, "h2h">;
/** How many games landed on each margin or total, by size of closing line. */
const TABLES = landing as unknown as Record<LineMarket, [value: number, games: number][][]>;

function bucket(market: LineMarket, source: number): number {
  const x = market === "spreads" ? Math.abs(source) : source;
  const tops = market === "spreads" ? [2.5, 4, 7] : [40.5, 44.5, 48.5];
  const i = tops.findIndex((t) => x <= t);
  return i < 0 ? tops.length : i;
}

/** Side 1's (home or over) chance to win and to push at `line`, in games whose closing line was `source`. */
function landed(market: LineMarket, source: number, line: number) {
  let win = 0;
  let push = 0;
  let games = 0;
  for (const [value, n] of TABLES[market][bucket(market, source)]!) {
    // Margins are stored for the favorite.
    const beat = market === "spreads" ? (source <= 0 ? value : -value) + line : value - line;
    if (beat > 0) win += n;
    else if (beat === 0) push += n;
    games += n;
  }
  return { win: win / games, push: push / games };
}

/** Moves side 1's chance `p` (pushes aside) from Pinnacle's line to another line. */
export function convertLine(market: Market, source: number | null, p: number, line: number | null) {
  if (market === "h2h" || source === null || line === null) return { win: p, push: 0 };
  const from = landed(market, source, source);
  const to = landed(market, source, line);
  const shift = p - (from.push < 1 ? from.win / (1 - from.push) : 0.5);
  return {
    win: Math.min(Math.max(to.win + shift * (1 - to.push), 0), 1 - to.push),
    push: to.push,
  };
}

/** Expected profit per unit for side 1 (`first`) or side 2. */
export function valueAt(chance: { win: number; push: number }, first: boolean, decimal: number) {
  const win = first ? chance.win : 1 - chance.win - chance.push;
  return win * (decimal - 1) - (1 - win - chance.push);
}

export interface GoodPrice {
  bookId: string;
  market: Market;
  selection: Selection;
  /** The line as this side sees it. */
  point: number | null;
  americanPrice: number;
  value: number;
  /** Chance of winning, given no push. */
  fairProbability: number;
  /** Pinnacle's main line, seen from this side. */
  pinnaclePoint: number | null;
  bookUpdatedAt: string;
  pinnacleUpdatedAt: string;
}

/** One game's quotes from a single check: the good prices, and how many were left out as errors. */
export function findGoodPrices(
  quotes: readonly NormalizedQuote[],
  kickoff: string,
): { good: GoodPrice[]; errors: number } {
  const good: GoodPrice[] = [];
  let errors = 0;
  const get = (feed: string, market: Market, selection: Selection) =>
    quotes.find((q) => q.bookmakerKey === feed && q.market === market && q.selection === selection);
  const fresh = (q: NormalizedQuote) =>
    q.bookmakerUpdatedAt !== null &&
    Date.parse(q.observedAt) - Date.parse(q.bookmakerUpdatedAt) <= GOOD_PRICE.freshMinutes * 60_000;

  for (const market of ["spreads", "totals", "h2h"] as const) {
    const [one, two] = SELECTIONS_BY_MARKET[market] as [Selection, Selection];
    const sharp = [get("pinnacle", market, one), get("pinnacle", market, two)];
    const [a, b] = sharp;
    if (!a || !b || !fresh(a)) continue;
    const lead = (Date.parse(kickoff) - Date.parse(a.observedAt)) / 60_000;
    if (lead < GOOD_PRICE.minLeadMinutes || lead > GOOD_PRICE.maxLeadMinutes) continue;
    const implied = [a, b].map((q) => americanToImpliedProbability(q.americanPrice));
    if (implied[0]! + implied[1]! <= 1) continue; // no margin to remove: not a usable pair
    const p = devig(implied, "shin")[0]!;

    for (const book of LIVE_BOOKS) {
      for (const [i, selection] of [one, two].entries()) {
        const q = get(book.feed, market, selection);
        // Both sides must be posted, as in the study: a lone side is a market being changed.
        if (!q || !get(book.feed, market, i === 0 ? two : one) || !fresh(q)) continue;
        if (Math.abs(q.americanPrice) > GOOD_PRICE.maxOdds) continue;
        const pinnaclePoint = sharp[i]!.point;
        if (
          market !== "h2h" &&
          Math.abs(q.point! - pinnaclePoint!) > GOOD_PRICE.maxPointsFromPinnacle
        )
          continue;
        const line = q.point !== null && selection === "AWAY" ? -q.point + 0 : q.point;
        const chance = convertLine(market, a.point, p, line);
        const value = valueAt(chance, i === 0, americanToDecimal(q.americanPrice));
        if (value < GOOD_PRICE.minValue) continue;
        if (value > GOOD_PRICE.maxValue) {
          errors++;
          continue;
        }
        const win = i === 0 ? chance.win : 1 - chance.win - chance.push;
        good.push({
          bookId: book.id,
          market,
          selection,
          point: q.point,
          americanPrice: q.americanPrice,
          value,
          fairProbability: win / (1 - chance.push),
          pinnaclePoint,
          bookUpdatedAt: q.bookmakerUpdatedAt!,
          pinnacleUpdatedAt: a.bookmakerUpdatedAt!,
        });
      }
    }
  }
  return { good, errors };
}
