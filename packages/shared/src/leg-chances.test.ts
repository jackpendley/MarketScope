import { describe, expect, it } from "vitest";
import contract from "../fixtures/real-value-cases.json";
import { SELECTIONS_BY_MARKET, type Market, type NormalizedQuote, type Selection } from "./domain";
import { legChances } from "./leg-chances";
import { americanToDecimal } from "./odds";
import { findRealValue, REAL_VALUE, rememberGame } from "./real-value";

const iso = (t: number) => new Date(t).toISOString();

function pair(feed: string, market: Market, line: number, a: number[], at: number, old: number) {
  return (SELECTIONS_BY_MARKET[market] as [Selection, Selection]).map((selection, i) => ({
    providerEventId: "g",
    bookmakerKey: feed,
    market,
    selection,
    point: market === "h2h" ? null : selection === "AWAY" ? -line + 0 : line,
    americanPrice: a[i]!,
    bookmakerUpdatedAt: iso(at - old * 60_000),
    observedAt: iso(at),
    isLive: false,
  }));
}

describe("legChances", () => {
  const games = contract.cases.map((c) => {
    const now = Date.parse(c.now);
    const checks = new Map<number, NormalizedQuote[]>();
    for (const q of c.quotes) {
      const [age, feed, market, line, a1, a2, old] = q as [
        number,
        string,
        Market,
        number,
        number,
        number,
        number,
      ];
      checks.set(age, [
        ...(checks.get(age) ?? []),
        ...pair(feed, market, line, [a1, a2], now - age * 60_000, old),
      ]);
    }
    const past = [...checks]
      .filter(([age]) => age > 0)
      .map(([age, q]) => ({ at: iso(now - age * 60_000), game: rememberGame(q) }));
    return { quotes: checks.get(0)!, kickoff: c.kickoff, past };
  });

  it("gives every price the alerts find the alerts' own value, and no other price as much", () => {
    let same = 0;
    for (const g of games) {
      const { found } = findRealValue(g.quotes, g.kickoff, g.past);
      const good = legChances(g.quotes, g.kickoff, g.past).filter(
        (l) => l.ruleValue >= REAL_VALUE.minValue && l.closeValue >= 0.005,
      );
      expect(good.map((l) => [l.bookId, l.market, l.selection, l.ruleValue])).toEqual(
        found.map((f) => [f.bookId, f.market, f.selection, f.value]),
      );
      same += found.length;
    }
    expect(same).toBeGreaterThan(20);
  });

  it("keeps the lower of the two steps, with a chance that matches it", () => {
    const legs = games.flatMap((g) => legChances(g.quotes, g.kickoff, g.past));
    expect(legs.length).toBeGreaterThan(200);
    for (const l of legs) {
      expect(l.value).toBe(Math.min(l.closeValue, l.ruleValue));
      if (l.bookId !== "kalshi" && l.bookId !== "prophetx")
        expect(l.win * americanToDecimal(l.americanPrice) + l.push - 1).toBeCloseTo(l.value, 12);
      expect(l.win + l.push).toBeLessThan(1);
    }
    // Most prices cost something.
    expect(legs.filter((l) => l.value < 0).length / legs.length).toBeGreaterThan(0.5);
  });

  it("says nothing outside 1 hour to 3 days before kickoff", () => {
    const { quotes, past } = games[0]!;
    const at = Date.parse(quotes[0]!.observedAt);
    expect(legChances(quotes, iso(at + 59 * 60_000), past)).toEqual([]);
    expect(legChances(quotes, iso(at + 73 * 3_600_000), past)).toEqual([]);
    expect(legChances([], iso(at), past)).toEqual([]);
  });
});
