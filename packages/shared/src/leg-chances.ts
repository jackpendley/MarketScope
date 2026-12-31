// What every live game-line price is worth, good or not, for boosted parlays (MS-177, ADR-185). Pure, no I/O.
//
// real-value.ts reports only prices worth an alert. A boost can go on any price, so this values them all with the
// same two frozen steps and keeps the lower answer: step 2 was fitted only on prices at least 0.5% good, so
// elsewhere it may lower a value but never raise one (Addendum BP-1). On 104 days of 2020-24 the best parlays'
// legs were worth what this said (research/reports/boosted-parlays.md), so nothing more is taken off.

import { LIVE_BOOKS, RULE_FEEDS } from "./bookmakers";
import {
  MARKETS,
  SELECTIONS_BY_MARKET,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "./domain";
import { decimalAfterFees } from "./fees";
import rule from "./generated/real-value-rule.json";
import { convertLine, GOOD_PRICE, valueAt } from "./good-prices";
import { REAL_VALUE, rememberGame, type MarketMemory, type PastCheck } from "./real-value";

export interface LegChance {
  bookId: string;
  market: Market;
  selection: Selection;
  /** The line as this side sees it. */
  point: number | null;
  americanPrice: number;
  /** Profit per dollar without a boost: the lower of the two steps. Usually below zero. */
  value: number;
  /** Step 1: at the price where Pinnacle is expected to close. */
  closeValue: number;
  /** Step 2: what prices like this turned out to be worth. The alerts' number. */
  ruleValue: number;
  /** Corrected chance to win, and to push, matching `value`. They leave the chance to lose. */
  win: number;
  push: number;
  /** When the older of the two prices was last updated. */
  pricedAt: string;
}

const MINUTE = 60_000;
const DAY = 24 * 60;
const SECOND = "betonlineag";
/** Minutes ago, as in real-value.ts. The fixture test fails if they differ. */
const OWN_15 = [14.4, 20] as const;
const PIN = [
  [14.4, 35.4],
  [60, 81],
  [DAY, 30 * 60],
] as const;

const clip = (x: number, most: number) => Math.min(Math.max(x, -most), most);
const dot = (a: readonly number[], b: readonly number[]) =>
  a.reduce((sum, x, i) => sum + x * b[i]!, 0);
const lineOf = (market: Market, line: number) => (market === "h2h" ? null : line);

function chanceAt(market: Market, from: number, p: number, to: number): number {
  const { win, push } = convertLine(market, lineOf(market, from), p, lineOf(market, to));
  return win / Math.max(1 - push, 1e-9);
}

/** One game's quotes from a single check. Empty outside 1 hour to 3 days before kickoff, where nothing was tested. */
export function legChances(
  quotes: readonly NormalizedQuote[],
  kickoff: string,
  past: readonly PastCheck[],
): LegChance[] {
  const now = Date.parse(quotes[0]?.observedAt ?? "");
  const lead = (Date.parse(kickoff) - now) / MINUTE;
  if (!(lead >= REAL_VALUE.minLeadMinutes && lead <= REAL_VALUE.maxLeadMinutes)) return [];
  const seen = rememberGame(quotes);
  const newestFirst = past
    .map((c) => ({ age: (now - Date.parse(c.at)) / MINUTE, game: c.game }))
    .sort((a, b) => a.age - b.age);
  const quote = (feed: string, market: Market, selection: Selection) =>
    quotes.find(
      (q) => q.bookmakerKey === feed && q.market === market && q.selection === selection,
    )!;

  const legs: LegChance[] = [];
  for (const market of MARKETS) {
    const memory = seen[market];
    if (!memory) continue;
    const { line, p, own } = memory;
    const sides = SELECTIONS_BY_MARKET[market];
    const ago = (
      [from, to]: readonly [number, number],
      has: (m: MarketMemory) => boolean = () => true,
    ) =>
      newestFirst.find((c) => c.age >= from && c.age <= to && c.game[market] && has(c.game[market]))
        ?.game[market];
    const moves = PIN.map((window) => {
      const then = ago(window);
      return then ? p - chanceAt(market, then.line, then.p, line) : 0;
    });
    const first = rule.first[`${market}|${lead <= DAY ? 0 : 1}`];

    for (const book of LIVE_BOOKS) {
      const mine = own[book.feed];
      if (mine === undefined) continue; // no price, an old one, or too far from Pinnacle's line
      const rest = Object.entries(own).filter(
        ([feed]) => feed !== SECOND && feed !== book.feed && RULE_FEEDS.includes(feed),
      );
      const others = rest.length ? rest.reduce((sum, [, x]) => sum + x, 0) / rest.length - p : 0;
      const before = ago(OWN_15, (m) => m.own[book.feed] !== undefined)?.own[book.feed];
      // In the order of rule.signals.
      const signals = [
        mine - p,
        others,
        own[SECOND] === undefined ? 0 : own[SECOND] - p,
        ...moves,
        before === undefined ? 0 : mine - before,
      ];
      const move = dot(
        signals.map((x) => clip(x, 0.05)),
        first,
      );
      const corrected = Math.min(Math.max(p + move, 0.01), 0.99);
      const pair = sides.map((s) => quote(book.feed, market, s));
      const at = pair[0]!.point;
      const chance = convertLine(market, lineOf(market, line), corrected, at);
      const plain = convertLine(market, lineOf(market, line), p, at);

      for (const [i, q] of pair.entries()) {
        if (Math.abs(q.americanPrice) > GOOD_PRICE.maxOdds) continue;
        const decimal = decimalAfterFees(book.id, q.americanPrice);
        const closeValue = valueAt(chance, i === 0, decimal);
        const rawValue = valueAt(plain, i === 0, decimal);
        if (closeValue > GOOD_PRICE.maxValue || rawValue > GOOD_PRICE.maxValue) continue;
        const inputs = [
          100 * closeValue,
          100 * rawValue,
          ...signals.map((x) => 100 * (i === 0 ? 1 : -1) * clip(x, 0.06)),
          market === "h2h" ? 1 : 0,
          market === "spreads" ? 1 : 0,
        ];
        const ruleValue = (dot(inputs, rule.second.weights) + rule.second.base) / 100;
        const value = Math.min(closeValue, ruleValue);
        const pinnacleAt = quote("pinnacle", market, sides[0]!).bookmakerUpdatedAt!;
        const bookAt = q.bookmakerUpdatedAt!;
        legs.push({
          bookId: book.id,
          market,
          selection: q.selection,
          point: q.point,
          americanPrice: q.americanPrice,
          value,
          closeValue,
          ruleValue,
          win: (value + 1 - chance.push) / decimal,
          push: chance.push,
          pricedAt: Date.parse(bookAt) < Date.parse(pinnacleAt) ? bookAt : pinnacleAt,
        });
      }
    }
  }
  return legs;
}
