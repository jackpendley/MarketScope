import { describe, expect, it } from "vitest";
import { betSizes, type SizedBet } from "./bet-size";

const bet = (x: Partial<SizedBet>): SizedBet => ({
  eventId: "g1",
  market: "spreads",
  selection: "HOME",
  americanPrice: -110,
  value: 0.015,
  ...x,
});

describe("betSizes", () => {
  it("stakes half of Kelly: value ÷ (decimal odds − 1) ÷ 2", () => {
    // 1.6% ÷ 0.909 ÷ 2 = 0.88% of $10,000 = $88
    expect(betSizes(10_000, [bet({ value: 0.016 })])).toEqual([90]);
    // The same value at longer odds loses more often, so it gets less: 1.6% ÷ 2 ÷ 2 = 0.4%
    expect(betSizes(10_000, [bet({ americanPrice: 200, value: 0.016 })])).toEqual([40]);
    expect(betSizes(10_000, [bet({ americanPrice: 200, value: 0.03 })])).toEqual([75]);
  });

  it("never puts more than 2% on one result", () => {
    expect(betSizes(10_000, [bet({ value: 0.09 })])).toEqual([200]);
  });

  it("splits one stake between a game's spread and moneyline, but not its total or another game", () => {
    const bets = [
      bet({ value: 0.02 }),
      bet({ value: 0.02, market: "h2h" }),
      bet({ value: 0.02, market: "totals", selection: "OVER" }),
      bet({ value: 0.02, eventId: "g2" }),
    ];
    expect(betSizes(10_000, bets)).toEqual([55, 55, 110, 110]);
  });

  it("counts one side at two books once", () => {
    expect(betSizes(10_000, [bet({ value: 0.02 }), bet({ value: 0.02 })])).toEqual([110, 110]);
  });

  it("uses whole dollars for a small bankroll, and nothing without value", () => {
    expect(betSizes(500, [bet({})])).toEqual([4]);
    expect(betSizes(20, [bet({})])).toEqual([0]);
    expect(betSizes(10_000, [bet({ value: 0 }), bet({ value: -0.02, eventId: "g2" })])).toEqual([
      0, 0,
    ]);
  });
});
