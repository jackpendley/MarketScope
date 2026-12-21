import { describe, expect, it } from "vitest";
import { decimalAfterFees } from "./fees";

describe("decimalAfterFees", () => {
  it("matches the research rules (research/tests/test_exchanges.py)", () => {
    expect(decimalAfterFees("prophetx", 100)).toBeCloseTo(1.98);
    // Kalshi at 50 cents: the fee is 1.75 cents, so 51.75 cents buys a dollar.
    expect(decimalAfterFees("kalshi", 100) - 1).toBeCloseTo(0.4825 / 0.5175);
    expect(decimalAfterFees("draftkings", -110)).toBeCloseTo(1 + 100 / 110);
  });
});
