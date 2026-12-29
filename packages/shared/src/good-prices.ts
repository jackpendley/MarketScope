// Pricing one line from another, and the bounds a price must meet to be judged (MS-117). The Python version
// is research/src/marketscope_research/good_prices.py, and both must reproduce
// fixtures/good-price-cases.json. Pure, no I/O.

import type { Market } from "./domain";
import landing from "./generated/landing-tables.json";

export const GOOD_PRICE = {
  /** Above this a price is more likely an error, and books void obvious errors. */
  maxValue: 0.1,
  maxOdds: 200,
  maxPointsFromPinnacle: 3,
  freshMinutes: 20,
  minLeadMinutes: 60,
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
