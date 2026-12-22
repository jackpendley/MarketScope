import { describe, expect, it } from "vitest";
import contract from "../fixtures/good-price-cases.json";
import type { Market, NormalizedQuote, Selection } from "./domain";
import { convertLine, findGoodPrices, valueAt } from "./good-prices";
import { LIVE_FEED_KEYS } from "./bookmakers";

const NOW = "2026-12-20T15:00:00.000Z";
const KICKOFF = "2026-12-20T18:00:00.000Z";

function pair(
  bookmakerKey: string,
  market: Market,
  line: number | null,
  prices: [number, number],
  over: Partial<NormalizedQuote> = {},
): NormalizedQuote[] {
  const sides: Selection[] = market === "totals" ? ["OVER", "UNDER"] : ["HOME", "AWAY"];
  return sides.map((selection, i) => ({
    providerEventId: "g",
    bookmakerKey,
    market,
    selection,
    point: line === null ? null : selection === "AWAY" ? -line : line,
    americanPrice: prices[i]!,
    bookmakerUpdatedAt: NOW,
    observedAt: NOW,
    isLive: false,
    ...over,
  }));
}
const find = (...q: NormalizedQuote[][]) => findGoodPrices(q.flat(), KICKOFF);
const pinnacle = pair("pinnacle", "spreads", -3, [-108, -108]);

describe("good prices", () => {
  it("values every case as the Python study does", () => {
    expect(contract.cases.length).toBeGreaterThan(100);
    for (const c of contract.cases) {
      const chance = convertLine(c.market as Market, c.source, c.p, c.line);
      expect(Math.abs(valueAt(chance, c.first, c.decimal) - c.value)).toBeLessThan(
        contract.tolerance,
      );
    }
  });

  it("asks for ten books, so a check costs three credits", () => {
    expect(new Set(LIVE_FEED_KEYS).size).toBe(10);
  });

  it("finds a better price at Pinnacle's own number", () => {
    const { good } = find(pinnacle, pair("draftkings", "spreads", -3, [105, -125]));
    expect(good).toHaveLength(1);
    expect(good[0]).toMatchObject({ bookId: "draftkings", selection: "HOME", point: -3 });
    expect(good[0]!.fairProbability).toBeCloseTo(0.5, 2);
  });

  it("values a better number at the same price, for either side", () => {
    const home = find(pinnacle, pair("fanduel", "spreads", -2.5, [-108, -108])).good;
    expect(home.map((g) => [g.selection, g.point, g.pinnaclePoint])).toEqual([["HOME", -2.5, -3]]);
    const away = find(pinnacle, pair("fanduel", "spreads", -3.5, [-108, -108])).good;
    expect(away.map((g) => [g.selection, g.point, g.pinnaclePoint])).toEqual([["AWAY", 3.5, 3]]);
  });

  it("handles totals and moneylines", () => {
    const over = find(
      pair("pinnacle", "totals", 44.5, [-108, -108]),
      pair("betmgm", "totals", 43.5, [-110, -110]),
    ).good;
    expect(over.map((g) => [g.selection, g.point])).toEqual([["OVER", 43.5]]);
    const money = find(
      pair("pinnacle", "h2h", null, [-150, 135]),
      pair("betmgm", "h2h", null, [-135, 115]),
    ).good;
    expect(money.map((g) => [g.selection, g.point])).toEqual([["HOME", null]]);
  });

  it("leaves out stale, one-sided, far, long and too-good prices", () => {
    const good = pair("draftkings", "spreads", -3, [105, -125]);
    const old = { bookmakerUpdatedAt: "2026-12-20T14:39:00.000Z" };
    expect(find(pinnacle, pair("draftkings", "spreads", -3, [105, -125], old)).good).toEqual([]);
    expect(find(pair("pinnacle", "spreads", -3, [-108, -108], old), good).good).toEqual([]);
    expect(find(pinnacle, good.slice(0, 1)).good).toEqual([]);
    expect(find(pinnacle, pair("draftkings", "spreads", 0.5, [-110, -110])).good).toEqual([]);
    expect(find(pinnacle, pair("draftkings", "spreads", -3, [150, -180]))).toEqual({
      good: [],
      errors: 1,
    });
    expect(findGoodPrices([...pinnacle, ...good], "2026-12-20T15:59:00.000Z").good).toEqual([]);
    expect(findGoodPrices([...pinnacle, ...good], "2026-12-28T15:00:00.000Z").good).toEqual([]);
  });
});
