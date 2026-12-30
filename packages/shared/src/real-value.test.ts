import { describe, expect, it } from "vitest";
import contract from "../fixtures/real-value-cases.json";
import { LIVE_BOOKS, RULE_FEEDS, TESTED_BOOKS } from "./bookmakers";
import type { Market, NormalizedQuote, Selection } from "./domain";
import { findRealValue, rememberGame, valueNow, worthlessAt, type PastCheck } from "./real-value";

const NOW = Date.parse("2027-01-03T12:00:00Z");
const KICKOFF = "2027-01-03T18:00:00Z";
const iso = (t: number) => new Date(t).toISOString();

function pair(
  bookmakerKey: string,
  market: Market,
  line: number,
  prices: [number, number],
  at = NOW,
  oldMinutes = 0,
): NormalizedQuote[] {
  const sides: Selection[] = market === "totals" ? ["OVER", "UNDER"] : ["HOME", "AWAY"];
  return sides.map((selection, i) => ({
    providerEventId: "g",
    bookmakerKey,
    market,
    selection,
    point: market === "h2h" ? null : selection === "AWAY" ? -line + 0 : line,
    americanPrice: prices[i]!,
    bookmakerUpdatedAt: iso(at - oldMinutes * 60_000),
    observedAt: iso(at),
    isLive: false,
  }));
}

describe("findRealValue", () => {
  it("reproduces every price the tested Python rule finds, and finds no others", () => {
    let found = 0;
    for (const c of contract.cases) {
      const now = Date.parse(c.now);
      const checks = new Map<number, NormalizedQuote[]>();
      for (const [age, feed, market, line, a1, a2, old] of c.quotes as [
        number,
        string,
        Market,
        number,
        number,
        number,
        number,
      ][])
        checks.set(age, [
          ...(checks.get(age) ?? []),
          ...pair(feed, market, line, [a1, a2], now - age * 60_000, old),
        ]);
      const past: PastCheck[] = [...checks]
        .filter(([age]) => age > 0)
        .map(([age, q]) => ({ at: iso(now - age * 60_000), game: rememberGame(q) }));
      const got = findRealValue(checks.get(0)!, c.kickoff, past).found.filter((g) =>
        TESTED_BOOKS.has(g.bookId),
      );
      const name = (market: string, feed: string, first: boolean) => `${market}|${feed}|${first}`;
      const byName = new Map(
        got.map((g) => [
          name(
            g.market,
            LIVE_BOOKS.find((b) => b.id === g.bookId)!.feed,
            g.selection === "HOME" || g.selection === "OVER",
          ),
          g,
        ]),
      );
      const want = c.found as [string, string, boolean, number, number][];
      expect([...byName.keys()].sort()).toEqual(want.map(([m, f, s]) => name(m, f, s)).sort());
      for (const [m, f, s, value, raw] of want) {
        const g = byName.get(name(m, f, s))!;
        expect(Math.abs(g.value - value)).toBeLessThan(contract.tolerance);
        expect(Math.abs(g.rawValue - raw)).toBeLessThan(contract.tolerance);
        found++;
      }
    }
    expect(found).toBeGreaterThan(20);
  });

  const good = [
    ...pair("pinnacle", "h2h", 0, [-102, -108]),
    ...pair("betonlineag", "h2h", 0, [-108, -104]),
    ...pair("draftkings", "h2h", 0, [-110, -110]),
    ...pair("fanduel", "h2h", 0, [112, -132]),
  ];

  it("alerts on one look, without waiting for a second", () => {
    const { found } = findRealValue(good, KICKOFF, []);
    expect(found.map((g) => [g.bookId, g.selection])).toEqual([["fanduel", "HOME"]]);
    expect(found[0]!.value).toBeLessThan(found[0]!.rawValue);
  });

  it("stays quiet outside 3 days to 1 hour before kickoff", () => {
    const at = (hours: number) =>
      findRealValue(good, iso(NOW + hours * 3_600_000), []).found.length;
    expect([72.1, 72, 1, 0.9].map(at)).toEqual([0, 1, 1, 0]);
  });

  it("needs both sides, at one line, updated in the last 20 minutes, and Pinnacle", () => {
    const but = (feed: string, q: NormalizedQuote[]) =>
      findRealValue([...good.filter((x) => x.bookmakerKey !== feed), ...q], KICKOFF, []).found;
    expect(but("fanduel", pair("fanduel", "h2h", 0, [112, -132], NOW, 21))).toEqual([]);
    expect(but("fanduel", pair("fanduel", "h2h", 0, [112, -132]).slice(0, 1))).toEqual([]);
    expect(but("pinnacle", pair("pinnacle", "h2h", 0, [-102, -108], NOW, 21))).toEqual([]);
    expect(but("pinnacle", [])).toEqual([]);
  });

  it("values every other Arizona book by the same rule, and none of the new ones moves the answer", () => {
    const at = (feed: string, price: [number, number] = [118, -138]) =>
      findRealValue([...good, ...pair(feed, "h2h", 0, price)], KICKOFF, []).found;
    const alone = findRealValue(good, KICKOFF, []).found[0]!;
    for (const feed of ["fanatics", "ballybet", "kalshi", "prophetx"]) {
      expect(RULE_FEEDS).not.toContain(feed);
      const found = at(feed);
      expect(found.find((g) => g.bookId === "fanduel")).toEqual(alone);
      expect(found.map((g) => g.bookId)).toContain(LIVE_BOOKS.find((b) => b.feed === feed)!.id);
    }
    // Kalshi's fee comes off: +118 there is worth less than +118 at a sportsbook.
    const [kalshi, bally] = ["kalshi", "ballybet"].map(
      (id) => at(id).find((g) => g.bookId === id)!.value,
    );
    expect(kalshi!).toBeLessThan(bally! - 0.01);
  });

  it("counts a price that is too good as an error, not a find", () => {
    const wrong = [
      ...good.filter((q) => q.bookmakerKey !== "fanduel"),
      ...pair("fanduel", "h2h", 0, [150, -180]),
    ];
    expect(findRealValue(wrong, KICKOFF, [])).toEqual({ found: [], errors: 1 });
  });
});

describe("closing value", () => {
  it("prices a position at Pinnacle's price now, either side", () => {
    const q = pair("pinnacle", "spreads", -3, [-105, -105]);
    const home = {
      market: "spreads",
      selection: "HOME",
      point: -3,
      americanPrice: 100,
    } as const;
    expect(valueNow(home, q)).toMatchObject({ pinnaclePoint: -3 });
    expect(valueNow(home, q)!.value).toBeCloseTo(0, 6);
    expect(valueNow({ ...home, selection: "AWAY", point: 3.5 }, q)!.value).toBeGreaterThan(0.03);
    expect(valueNow(home, [])).toBeNull();
  });

  it("knows the price at which the value is gone", () => {
    expect(worthlessAt(2.1, 0.02, 0.5)).toBeCloseTo(2.06, 9);
  });
});
