import type { PaperPositionQuote, PaperPositionRow } from "@marketscope/db";
import { decimalAfterFees } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { comparePrices, gradeAt, indexQuotes, parsePriceChoice, reprice } from "./portfolio-prices";
import { straightBook, straightUnits, summarize } from "./portfolio-view";

const row = (over: Partial<PaperPositionRow> = {}): PaperPositionRow => ({
  id: 1,
  strategy: "F1",
  mode: "live",
  gameId: "g1",
  season: 2026,
  week: 8,
  kickoffUtc: "2026-10-25T17:00:00.000Z",
  homeTeam: "BUF",
  awayTeam: "KC",
  homeScore: 20,
  awayScore: 23, // KC by 3, 43 points
  market: "spread",
  side: "BUF",
  line: 3.5,
  teasedLine: null,
  price: -110,
  bookmakerKey: "draftkings",
  quoteObservedAt: "2026-10-25T12:07:00.000Z",
  placedAt: "2026-10-25T12:20:00.000Z",
  stake: 1,
  result: "win",
  closeLine: 3,
  closeSource: "pinnacle",
  clv: 0.5,
  ...over,
});
const q = (bookmakerKey: string, line: number, price: number, positionId = 1) =>
  ({ positionId, bookmakerKey, line, price }) satisfies PaperPositionQuote;
const index = indexQuotes([
  q("draftkings", 3.5, -110),
  q("fanduel", 3.5, -102),
  q("betmgm", 3, 105), // a better price at a worse line: not comparable
  q("kalshi", 3.5, -106), // beats DraftKings before its fee, not after
  q("pinnacle", 3.5, 150), // reference book: never something to bet at
]);
const one = (choice: string, mine?: Set<string>) => reprice([row()], index, choice, mine);

describe("portfolio prices", () => {
  it("leaves the recorded view exactly as it was", () => {
    const rows = [row(), row({ id: 2, market: "teaser_leg", price: null, teasedLine: 9.5 })];
    expect(reprice(rows, index, "recorded").rows).toEqual(rows);
    expect(summarize(straightBook(reprice(rows, index, "recorded").rows))).toEqual(
      summarize(straightBook(rows)),
    );
  });

  it("takes the best price at the recorded line only, after exchange fees", () => {
    const [best] = one("best").rows;
    expect(best).toMatchObject({ bookmakerKey: "fanduel", line: 3.5, price: -102, result: "win" });
    expect(straightUnits(best!)).toBeCloseTo(100 / 102);
  });

  it("limits my books to the books marked, and leaves out what they never offered", () => {
    expect(one("mine", new Set(["draftkings", "kalshi"])).rows[0]!.bookmakerKey).toBe("draftkings");
    expect(one("mine", new Set(["betmgm"]))).toEqual({ rows: [], unpriced: 1 });
    expect(one("caesars").unpriced).toBe(1);
  });

  it("regrades one book at its own line, and moves CLV with it", () => {
    expect(one("betmgm").rows[0]).toMatchObject({ line: 3, price: 105, result: "push", clv: 0 });
    const over = row({ market: "total", side: "over", line: 42.5, closeLine: 44, clv: 1.5 });
    const quotes = indexQuotes([q("betmgm", 43.5, -110)]);
    expect(reprice([over], quotes, "betmgm").rows[0]).toMatchObject({ result: "loss", clv: 0.5 });
    // Still open: the page never settles a position the paper job hasn't.
    const open = row({ result: null, clv: null, closeLine: null });
    expect(reprice([open], index, "betmgm").rows[0]).toMatchObject({ result: null, clv: null });
  });

  it("grades from the side's point of view", () => {
    expect(gradeAt(row({ side: "KC" }), -2.5)).toBe("win");
    expect(gradeAt(row({ side: "KC" }), -3)).toBe("push");
    expect(gradeAt(row({ market: "total", side: "under" }), 42.5)).toBe("loss");
    expect(gradeAt(row({ homeScore: null }), 3)).toBeNull();
  });

  it("charges exchange fees and compares over the same positions", () => {
    const rows = [row(), row({ id: 2, result: "loss", homeScore: 0 })];
    const quotes = indexQuotes([q("kalshi", 3.5, -101), q("fanduel", 3.5, 100, 2)]);
    const byChoice = Object.fromEntries(
      comparePrices(rows, quotes, null).map((c) => [c.choice, c]),
    );
    expect(byChoice.kalshi).toMatchObject({ priced: 1, settled: 1, staked: 1 });
    expect(byChoice.kalshi!.units).toBeCloseTo(decimalAfterFees("kalshi", -101) - 1);
    expect(byChoice.kalshi!.recorded).toBeCloseTo(100 / 110); // the loss isn't in either number
    expect(byChoice.fanduel).toMatchObject({ units: -1, recorded: -1 });
    expect(byChoice.mine).toBeUndefined();
  });

  it("accepts only known choices, and my books only for the owner", () => {
    expect(parsePriceChoice("mine", false)).toBe("recorded");
    expect(parsePriceChoice("mine", true)).toBe("mine");
    expect(parsePriceChoice("fanduel", false)).toBe("fanduel");
    expect(parsePriceChoice("pinnacle", true)).toBe("recorded");
  });
});
