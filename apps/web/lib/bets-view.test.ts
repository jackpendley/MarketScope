import type { LastPinnacleRow, UserBetRow } from "@marketscope/db";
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
  maxStake: null,
  bonusBet: false,
  strategy: null,
  player: null,
  stat: null,
  typedResult: null,
  closeLine: null,
  closeChance: null,
  closeSeenAt: null,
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
    expect(gradeBet(bet({ bookId: "prophetx" })).profit).toBeCloseTo(97.53);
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
      ].map((b) => gradeBet(b)),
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

  it("grades props from the typed result and keeps voids out of the stakes", () => {
    const prop = (over: Partial<UserBetRow> = {}) =>
      gradeBet(
        bet({
          market: "prop",
          side: "over",
          line: 4.5,
          player: "Synthetic Player",
          stat: "receptions",
          price: 100,
          ...over,
        }),
      );
    expect(prop()).toMatchObject({ result: null, profit: null, closeValue: null, clv: null });
    expect(prop({ typedResult: "win" }).profit).toBe(110);
    expect(prop({ typedResult: "void" }).profit).toBe(0);
    expect(
      totals("p", [prop({ typedResult: "void" }), prop({ typedResult: "loss" })]),
    ).toMatchObject({ staked: 110, cashProfit: -110, losses: 1, pushes: 0, open: 0 });
    const same = prop({ closeLine: 4.5, closeChance: 0.52 });
    expect(same.closeValue).toBeCloseTo(0.04);
    expect(same.clv).toBe(0);
    const moved = prop({ closeLine: 5.5, closeChance: 0.52 });
    expect(moved).toMatchObject({ closeValue: null, clv: 1 });
    expect(
      totals("p", [prop({ closeLine: 5.5, closeChance: 0.5, typedResult: "win" })]).meanClv,
    ).toBe(null);
    const scorer = prop({ side: "yes", line: null, stat: "anytime_td", closeChance: 0.45 });
    expect(scorer).toMatchObject({ clv: null });
    expect(scorer.closeValue).toBeCloseTo(-0.1);
  });

  it("values game bets at Pinnacle's last price, at the line that was bet", () => {
    const quote = (
      market: LastPinnacleRow["market"],
      selection: LastPinnacleRow["selection"],
      price: number,
      point: number | null,
    ): LastPinnacleRow => ({
      gameId: "2026_16_KC_BUF",
      market,
      selection,
      price,
      point,
      observedAt: "2026-12-20T17:40:00.000Z",
    });
    const last = [
      quote("h2h", "HOME", -150, null),
      quote("h2h", "AWAY", 130, null),
      quote("spreads", "HOME", -110, -2.5),
      quote("spreads", "AWAY", -110, 2.5),
      quote("totals", "OVER", -110, 44),
      quote("totals", "UNDER", -110, 44),
    ];
    const value = (over: Partial<UserBetRow>) => gradeBet(bet(over), last).closeValue;
    const away = 0.5 - (0.6 - 1 / 2.3) / 2; // half the margin off each side
    const ml = { market: "moneyline", side: "away", line: null, price: 140 } as const;
    expect(value(ml)).toBeCloseTo(away * 2.4 - 1, 4);
    expect(value({ ...ml, homeScore: null })).toBeCloseTo(away * 2.4 - 1, 4);
    expect(value({ side: "away", line: 2.5, price: 100 })).toBeCloseTo(0, 4);
    expect(value({ side: "away", line: 3.5, price: 100 })!).toBeGreaterThan(0.05); // past a 3
    expect(value({ side: "home", line: -3.5, price: 100 })!).toBeLessThan(-0.05);
    expect(value({ market: "total", side: "over", line: 43.5, price: 100 })!).toBeGreaterThan(0);
    expect(value({ side: "away", line: 6.5 })).toBeNull(); // too far to convert
    expect(gradeBet(bet(ml), []).closeValue).toBeNull();
    expect(gradeBet(bet(ml), last.slice(0, 1)).closeValue).toBeNull();
    const all = totals("all", [gradeBet(bet(ml), last), gradeBet(bet(ml))]);
    expect(all.priced).toBe(1);
    expect(all.meanCloseValue).toBeCloseTo(away * 2.4 - 1, 4);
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
        maxStake: null,
        bonusBet: false,
        strategy: null,
        player: null,
        stat: null,
      },
    });
    expect(parseBetForm(form({ maxStake: " 40.5 " }))).toMatchObject({
      bet: { stake: 25.5, maxStake: 40.5 },
    });
    const prop = {
      type: "prop:over",
      player: " Synthetic Player ",
      stat: "receptions",
      line: "4.5",
    };
    expect(parseBetForm(form(prop))).toMatchObject({
      bet: {
        market: "prop",
        side: "over",
        line: 4.5,
        player: "Synthetic Player",
        stat: "receptions",
      },
    });
    expect(parseBetForm(form({ ...prop, type: "prop:yes", stat: "first_td" }))).toMatchObject({
      bet: { side: "yes", line: null, stat: "first_td" },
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
      [{ maxStake: "0" }, "maxStake"],
      [{ maxStake: "lots" }, "maxStake"],
      [{ type: "prop:over", stat: "receptions" }, "player"],
      [{ type: "prop:over", player: "44", stat: "receptions" }, "player"],
      [{ type: "prop:over", player: "Synthetic" }, "stat"],
      [{ type: "prop:yes", player: "Synthetic", stat: "receptions" }, "stat"],
      [{ type: "prop:over", player: "Synthetic", stat: "anytime_td" }, "stat"],
      [{ type: "prop:over", player: "Synthetic", stat: "carries", line: "-4.5" }, "line"],
    ];
    for (const [over, error] of bad) expect(parseBetForm(form(over))).toEqual({ error });
  });
});
