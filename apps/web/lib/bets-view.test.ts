import type { UserBetRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import { gradeBet, groupTotals, parseBetForm, totals } from "./bets-view";

const bet = (over: Partial<UserBetRow> = {}): UserBetRow => ({
  id: 1,
  gameId: "2026_16_KC_BUF",
  market: "spread",
  side: "away",
  line: 3.5,
  price: -110,
  bookId: "draftkings",
  stake: 110,
  bonusBet: false,
  strategy: null,
  kickoffUtc: "2026-12-20T18:00:00.000Z",
  homeTeam: "BUF",
  awayTeam: "KC",
  homeScore: 23,
  awayScore: 20, // BUF by 3, 43 points
  closeHomeSpread: -2.5,
  closeTotal: 44,
  ...over,
});
const form = (over: Record<string, string> = {}) => {
  const f = new FormData();
  const fields = {
    game: "2026_16_KC_BUF",
    type: "spread:away",
    line: "+3.5",
    price: "-110",
    book: "fanduel",
    stake: "25.50",
    ...over,
  };
  for (const [k, v] of Object.entries(fields)) f.set(k, v);
  return f;
};

describe("bet log", () => {
  it("grades each market from the side taken", () => {
    const cases: [Partial<UserBetRow>, string, number | null][] = [
      [{}, "win", 1], // took +3.5, closed +2.5
      [{ side: "home", line: -3 }, "push", -0.5],
      [{ market: "total", side: "over", line: 43.5 }, "loss", 0.5],
      [{ market: "total", side: "under", line: 43.5 }, "win", -0.5],
      [{ market: "moneyline", side: "away", line: null, price: 140 }, "loss", null],
      [{ market: "moneyline", side: "home", line: null, price: -160 }, "win", null],
    ];
    for (const [over, result, clv] of cases)
      expect(gradeBet(bet(over)), JSON.stringify(over)).toMatchObject({ result, clv });
    expect(gradeBet(bet({ homeScore: null }))).toMatchObject({ result: null, profit: null });
  });

  it("works out dollars, exchange fees and bonus bets", () => {
    expect(gradeBet(bet()).profit).toBeCloseTo(100);
    expect(gradeBet(bet({ side: "home", line: -3.5 })).profit).toBe(-110);
    expect(gradeBet(bet({ bookId: "prophetx" })).profit).toBeCloseTo(98);
    expect(gradeBet(bet({ bonusBet: true })).profit).toBeCloseTo(100);
    expect(gradeBet(bet({ bonusBet: true, side: "home", line: -3.5 })).profit).toBe(0);
  });

  it("keeps bonus winnings out of the return", () => {
    const t = totals(
      "all",
      [
        bet(),
        bet({ side: "home", line: -3.5 }),
        bet({ bonusBet: true }),
        bet({ homeScore: null }),
      ].map(gradeBet),
    );
    expect(t).toMatchObject({ bets: 4, open: 1, wins: 2, losses: 1, staked: 220 });
    expect(t.cashProfit).toBeCloseTo(-10);
    expect(t.bonusProfit).toBeCloseTo(100);
    expect(t.roi).toBeCloseTo(-10 / 220);
    const books = groupTotals(
      [gradeBet(bet()), gradeBet(bet({ bookId: "kalshi" }))],
      (b) => b.bookId,
    );
    expect(books.map((g) => g.key)).toEqual(["draftkings", "kalshi"]);
  });

  it("reads a valid form and names the first problem otherwise", () => {
    expect(parseBetForm(form())).toEqual({
      bet: {
        gameId: "2026_16_KC_BUF",
        market: "spread",
        side: "away",
        line: 3.5,
        price: -110,
        bookId: "fanduel",
        stake: 25.5,
        bonusBet: false,
        strategy: null,
      },
    });
    expect(parseBetForm(form({ type: "moneyline:home", line: "7" }))).toMatchObject({
      bet: { market: "moneyline", line: null },
    });
    expect(parseBetForm(form({ bonus: "on", strategy: "F1" }))).toMatchObject({
      bet: { bonusBet: true, strategy: "F1" },
    });
    const bad: [Record<string, string>, string][] = [
      [{ game: "" }, "game"],
      [{ type: "spread:over" }, "type"],
      [{ line: "" }, "line"],
      [{ line: "3.25" }, "line"],
      [{ type: "total:over", line: "-44" }, "line"],
      [{ price: "-50" }, "price"],
      [{ price: "1e3" }, "price"],
      [{ book: "pinnacle" }, "book"],
      [{ stake: "0" }, "stake"],
      [{ stake: "-5" }, "stake"],
    ];
    for (const [over, error] of bad) expect(parseBetForm(form(over))).toEqual({ error });
  });
});
