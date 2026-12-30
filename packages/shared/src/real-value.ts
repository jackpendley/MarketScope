// What a sportsbook price is really worth in the last 3 days (MS-168, ADR-176). A price's gap to Pinnacle
// overstates its value, so two frozen linear steps correct it: where Pinnacle will close, then what prices
// this good turned out to be worth. The Python version is research/src/marketscope_research/real_value.py;
// both must reproduce fixtures/real-value-cases.json. Pure, no I/O.

import { LIVE_BOOKS, RULE_FEEDS } from "./bookmakers";
import {
  MARKETS,
  SELECTIONS_BY_MARKET,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "./domain";
import rule from "./generated/real-value-rule.json";
import { decimalAfterFees } from "./fees";
import { convertLine, GOOD_PRICE, valueAt } from "./good-prices";
import { americanToDecimal } from "./odds";

export const REAL_VALUE = {
  /** Predicted value that earns an alert, as tested on 2025 (Addendum BJ, test BJ-1). */
  minValue: rule.alert,
  maxLeadMinutes: 3 * 24 * 60,
  minLeadMinutes: GOOD_PRICE.minLeadMinutes,
} as const;

/** Step 2 was fitted only on prices at least this good after step 1. */
const POOL = 0.005;
const CLIP_FIRST = 0.05;
const CLIP_SECOND = 0.06;
/** The sharper second opinion. The tested seasons since 2023 have BetOnline only. */
const SECOND = "betonlineag";
const PINNACLE = "pinnacle";
const MINUTE = 60_000;

/** One market at one check: Pinnacle's line and chance for side 1 (home or over), and each book's at that line. */
export interface MarketMemory {
  line: number;
  p: number;
  own: Record<string, number>;
}
export type GameMemory = Partial<Record<Market, MarketMemory>>;
/** What an earlier check saw of the same game. */
export interface PastCheck {
  at: string;
  game: GameMemory;
}

/** How old a remembered price may be, in minutes, to count as "15 minutes ago" and so on. As in the study. */
const LOOKBACK = {
  own15: [14.4, 20],
  pin15: [14.4, 35.4],
  pin60: [60, 81],
  pin24: [24 * 60, 30 * 60],
} as const;
/** Checks older than this are never read. */
export const MEMORY_MINUTES = LOOKBACK.pin24[1];

export interface RealPrice {
  bookId: string;
  market: Market;
  selection: Selection;
  /** The line as this side sees it. */
  point: number | null;
  americanPrice: number;
  /** Predicted profit per unit at Pinnacle's close. */
  value: number;
  /** The plain gap to Pinnacle's price. It overstates the value, so pages don't call it one. */
  rawValue: number;
  /** Corrected chance of winning, given no push. */
  fairProbability: number;
  /** Pinnacle's main line, seen from this side. */
  pinnaclePoint: number | null;
  bookUpdatedAt: string;
  pinnacleUpdatedAt: string;
}

interface Pair {
  /** Side 1's line; 0 for moneylines. */
  line: number;
  p: number;
  sides: [NormalizedQuote, NormalizedQuote];
  fresh: boolean;
}

/** Both sides of a book's market, or null unless they are one line with a margin to remove. */
function pairOf(quotes: readonly NormalizedQuote[], feed: string, market: Market): Pair | null {
  const [a, b] = (SELECTIONS_BY_MARKET[market] as [Selection, Selection]).map((s) =>
    quotes.find((q) => q.bookmakerKey === feed && q.market === market && q.selection === s),
  );
  if (!a || !b) return null;
  const other = market === "spreads" ? -(b.point ?? 0) : (b.point ?? 0);
  if ((a.point ?? 0) - other !== 0) return null;
  const [q1, q2] = [a, b].map((q) => 1 / americanToDecimal(q.americanPrice)) as [number, number];
  if (q1 + q2 <= 1) return null;
  const age = a.bookmakerUpdatedAt && Date.parse(a.observedAt) - Date.parse(a.bookmakerUpdatedAt);
  return {
    line: a.point ?? 0,
    p: 0.5 + (q1 - q2) / 2, // Shin's method has this closed form for two outcomes
    sides: [a, b],
    fresh: typeof age === "number" && age <= GOOD_PRICE.freshMinutes * MINUTE,
  };
}

const lineOf = (market: Market, line: number) => (market === "h2h" ? null : line);
const clip = (x: number, most: number) => Math.min(Math.max(x, -most), most);
const dot = (a: readonly number[], b: readonly number[]) =>
  a.reduce((sum, x, i) => sum + x * b[i]!, 0);

/** Side 1's chance, pushes aside, moved from one line to another. */
function chanceAt(market: Market, from: number, p: number, to: number): number {
  const { win, push } = convertLine(market, lineOf(market, from), p, lineOf(market, to));
  return win / Math.max(1 - push, 1e-9);
}

/** What this check saw of one game, to store for later checks. */
export function rememberGame(quotes: readonly NormalizedQuote[]): GameMemory {
  const out: GameMemory = {};
  for (const market of MARKETS) {
    const pin = pairOf(quotes, PINNACLE, market);
    if (!pin) continue;
    const own: Record<string, number> = {};
    for (const feed of new Set(quotes.map((q) => q.bookmakerKey))) {
      if (feed === PINNACLE || !pin.fresh) continue;
      const pair = pairOf(quotes, feed, market);
      if (!pair?.fresh || Math.abs(pair.line - pin.line) > GOOD_PRICE.maxPointsFromPinnacle)
        continue;
      own[feed] = chanceAt(market, pair.line, pair.p, pin.line);
    }
    out[market] = { line: pin.line, p: pin.p, own };
  }
  return out;
}

/** One game's quotes from a single check: the prices predicted to be worth 1% or more, and how many look like errors. */
export function findRealValue(
  quotes: readonly NormalizedQuote[],
  kickoff: string,
  past: readonly PastCheck[],
): { found: RealPrice[]; errors: number } {
  const found: RealPrice[] = [];
  let errors = 0;
  const now = Date.parse(quotes[0]?.observedAt ?? "");
  const lead = (Date.parse(kickoff) - now) / MINUTE;
  if (!(lead >= REAL_VALUE.minLeadMinutes && lead <= REAL_VALUE.maxLeadMinutes))
    return { found, errors };
  const seen = rememberGame(quotes);
  const newestFirst = past
    .map((c) => ({ age: (now - Date.parse(c.at)) / MINUTE, game: c.game }))
    .sort((a, b) => a.age - b.age);

  for (const market of MARKETS) {
    const memory = seen[market];
    const pin = pairOf(quotes, PINNACLE, market);
    if (!memory || !pin) continue;
    const { line, p, own } = memory;
    const ago = <T>(
      [from, to]: readonly [number, number],
      read: (m: MarketMemory) => T | undefined,
    ) => {
      const hit = newestFirst.find(
        (c) => c.age >= from && c.age <= to && c.game[market] && read(c.game[market]) !== undefined,
      );
      return hit && read(hit.game[market]!);
    };
    const pinMove = (window: readonly [number, number]) => {
      const then = ago(window, (m) => m);
      return then ? p - chanceAt(market, then.line, then.p, line) : 0;
    };
    const moves = [
      pinMove(LOOKBACK.pin15),
      pinMove(LOOKBACK.pin60),
      pinMove(LOOKBACK.pin24),
    ] as const;
    const soft = Object.entries(own).filter(
      ([feed]) => feed !== SECOND && RULE_FEEDS.includes(feed),
    );
    const first = rule.first[`${market}|${lead <= 24 * 60 ? 0 : 1}`];

    for (const book of LIVE_BOOKS) {
      const mine = own[book.feed];
      if (mine === undefined) continue;
      const pair = pairOf(quotes, book.feed, market)!;
      const rest = soft.filter(([feed]) => feed !== book.feed).map(([, x]) => x);
      const others = rest.length > 0 ? rest.reduce((a, b) => a + b, 0) / rest.length - p : 0;
      const before = ago(LOOKBACK.own15, (m) => m.own[book.feed]);
      // In the order of rule.signals.
      const signals = [
        mine - p,
        others,
        own[SECOND] === undefined ? 0 : own[SECOND] - p,
        ...moves,
        before === undefined ? 0 : mine - before,
      ];
      const corrected = clipChance(
        p +
          dot(
            signals.map((x) => clip(x, CLIP_FIRST)),
            first,
          ),
      );
      const from = lineOf(market, line);
      const to = lineOf(market, pair.line);
      const chance = convertLine(market, from, corrected, to);
      const plain = convertLine(market, from, p, to);

      for (const [i, q] of pair.sides.entries()) {
        if (Math.abs(q.americanPrice) > GOOD_PRICE.maxOdds) continue;
        const decimal = decimalAfterFees(book.id, q.americanPrice);
        const better = valueAt(chance, i === 0, decimal);
        const rawValue = valueAt(plain, i === 0, decimal);
        if (better > GOOD_PRICE.maxValue || rawValue > GOOD_PRICE.maxValue) {
          errors++;
          continue;
        }
        if (better < POOL) continue;
        const sign = i === 0 ? 1 : -1;
        const inputs = [
          100 * better,
          100 * rawValue,
          ...signals.map((x) => 100 * sign * clip(x, CLIP_SECOND)),
          market === "h2h" ? 1 : 0,
          market === "spreads" ? 1 : 0,
        ];
        const value = (dot(inputs, rule.second.weights) + rule.second.base) / 100;
        if (value < REAL_VALUE.minValue) continue;
        const win = i === 0 ? chance.win : 1 - chance.win - chance.push;
        found.push({
          bookId: book.id,
          market,
          selection: q.selection,
          point: q.point,
          americanPrice: q.americanPrice,
          value,
          rawValue,
          fairProbability: win / (1 - chance.push),
          pinnaclePoint: pin.sides[i]!.point,
          bookUpdatedAt: q.bookmakerUpdatedAt!,
          pinnacleUpdatedAt: pin.sides[0].bookmakerUpdatedAt!,
        });
      }
    }
  }
  return { found, errors };
}

const clipChance = (p: number) => Math.min(Math.max(p, 0.01), 0.99);

/** What a position is worth at this check's Pinnacle price: near kickoff, its closing value. Null without a fair price. */
export function valueNow(
  position: {
    market: Market;
    selection: Selection;
    point: number | null;
    americanPrice: number;
    /** An exchange's fee comes off first. */
    bookId?: string;
  },
  quotes: readonly NormalizedQuote[],
): { value: number; pinnaclePoint: number | null } | null {
  const pin = pairOf(quotes, PINNACLE, position.market);
  if (!pin?.fresh) return null;
  const i = SELECTIONS_BY_MARKET[position.market].indexOf(position.selection);
  const line = position.market === "spreads" && i === 1 ? -position.point! : position.point;
  const chance = convertLine(position.market, lineOf(position.market, pin.line), pin.p, line);
  return {
    value: valueAt(
      chance,
      i === 0,
      decimalAfterFees(position.bookId ?? "", position.americanPrice),
    ),
    pinnaclePoint: pin.sides[i]!.point,
  };
}

/** The decimal price at which a position predicted to be worth `value` at `decimal` is worth nothing. */
export function worthlessAt(decimal: number, value: number, fairProbability: number): number {
  return Math.max(decimal - value / fairProbability, 1.01);
}
