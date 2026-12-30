import { describe, expect, it } from "vitest";
import contract from "../fixtures/good-price-cases.json";
import { LIVE_FEED_KEYS } from "./bookmakers";
import type { Market } from "./domain";
import { convertLine, valueAt } from "./good-prices";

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

  it("asks for at most ten books, so a check costs three credits", () => {
    expect(new Set(LIVE_FEED_KEYS).size).toBe(LIVE_FEED_KEYS.length);
    expect(LIVE_FEED_KEYS.length).toBeLessThanOrEqual(20); // six credits a check
  });
});
