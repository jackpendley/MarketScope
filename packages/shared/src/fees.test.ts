import { describe, expect, it } from "vitest";
import { decimalAfterFees } from "./fees";

describe("decimalAfterFees", () => {
  it("adds each exchange's taker fee to the price", () => {
    // ProphetX's own example: 100 contracts at $0.40 cost $40 and a $0.60 fee.
    expect(100 / decimalAfterFees("prophetx", 150)).toBeCloseTo(40.6);
    expect(decimalAfterFees("prophetx", 100)).toBeCloseTo(1 / 0.50625);
    // Kalshi at 50 cents: the fee is 1.75 cents, so 51.75 cents buys a dollar.
    expect(decimalAfterFees("kalshi", 100) - 1).toBeCloseTo(0.4825 / 0.5175);
    expect(decimalAfterFees("draftkings", -110)).toBeCloseTo(1 + 100 / 110);
  });
});
