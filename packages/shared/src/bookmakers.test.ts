import { describe, expect, it } from "vitest";
import {
  ARIZONA_STATUS,
  BOARD_BOOKS,
  COLLECTED_BOOKMAKER_KEYS,
  getBookmakerInfo,
  KNOWN_BOOKMAKERS,
  MY_BOOK_OPTIONS,
  REFERENCE_BOOKMAKERS,
  SHOPPING_BOOKS,
} from "./bookmakers";

describe("book catalog", () => {
  it("keeps the consensus books frozen (ADR-107)", () => {
    expect(BOARD_BOOKS.map((b) => [b.id, b.feeds])).toEqual([
      ["draftkings", ["draftkings"]],
      ["fanduel", ["fanduel"]],
      ["betmgm", ["betmgm"]],
      ["caesars", ["williamhill_us"]],
      ["hardrock", ["hardrockbet_az", "hardrockbet"]],
    ]);
  });

  it("requests at most ten feeds, so a run stays at 3 credits, and none that need a paid plan", () => {
    expect(COLLECTED_BOOKMAKER_KEYS.length).toBeLessThanOrEqual(10);
    expect(COLLECTED_BOOKMAKER_KEYS.filter((k) => getBookmakerInfo(k)!.paidPlanOnly)).toEqual([]);
  });

  it("collects Pinnacle as a reference only: no board, shopping or My books entry (ADR-120)", () => {
    expect(COLLECTED_BOOKMAKER_KEYS).toContain("pinnacle");
    expect(REFERENCE_BOOKMAKERS.map((b) => b.key)).toEqual(["pinnacle"]);
    const bettable = [...BOARD_BOOKS, ...SHOPPING_BOOKS].flatMap((b) => b.feeds);
    expect(bettable).not.toContain("pinnacle");
    expect(MY_BOOK_OPTIONS.map((b) => b.id)).not.toContain("pinnacle");
  });

  it("lists each key once and knows every displayed feed and its Arizona status", () => {
    const keys = KNOWN_BOOKMAKERS.map((b) => b.key);
    expect(new Set(keys).size).toBe(keys.length);
    for (const book of [...BOARD_BOOKS, ...SHOPPING_BOOKS]) {
      expect(ARIZONA_STATUS[book.id]).toBeDefined();
      for (const feed of book.feeds) expect(keys).toContain(feed);
    }
  });
});
