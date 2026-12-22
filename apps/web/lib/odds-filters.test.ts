import { describe, expect, it } from "vitest";
import { matchesTeamSearch, oddsHref, parseOddsFilters } from "./odds-filters";
import { SHOP_BOOKS } from "./shop";

describe("the board view", () => {
  it("defaults to all markets, all books, 7 days", () => {
    const f = parseOddsFilters({}, null);
    expect(f).toMatchObject({ q: "", market: null, days: 7 });
    expect([...f.books]).toEqual(["draftkings", "fanduel", "betmgm", "caesars", "hardrock"]);
  });

  it("accepts valid values and ignores invalid ones", () => {
    const f = parseOddsFilters(
      {
        q: "  Bills ",
        market: "spreads",
        books: ["fanduel", "bovada"],
        days: "3",
      },
      null,
    );
    expect(f).toMatchObject({ q: "Bills", market: "spreads", days: 3 });
    expect([...f.books]).toEqual(["fanduel"]);
  });

  it("falls back on unknown market and day values", () => {
    expect(parseOddsFilters({ market: "props", days: "999" }, null)).toMatchObject({
      market: null,
      days: 7,
    });
  });

  it("treats a single book param as a one-item list", () => {
    expect([...parseOddsFilters({ books: "betmgm" }, null).books]).toEqual(["betmgm"]);
  });
});

describe("the best-price view", () => {
  const parse = (sp: Record<string, string | string[]>, mine: string[] | null) =>
    parseOddsFilters({ view: "price", ...sp }, mine);
  const ALL = new Set(SHOP_BOOKS.map((b) => b.id));

  it("offers My books only to the owner, and falls back to every book", () => {
    expect(parse({ set: "mine" }, ["kalshi"]).books).toEqual(new Set(["kalshi"]));
    expect(parse({ set: "mine" }, null)).toMatchObject({ set: "all", books: ALL });
    expect(parse({ set: "custom", books: ["kalshi", "nope"], days: "3" }, null)).toMatchObject({
      set: "custom",
      books: new Set(["kalshi"]),
      days: 3,
    });
    expect(parse({ set: "custom" }, null).set).toBe("all");
  });

  it("covers more books than the board, which ignores them", () => {
    expect(parse({ books: "kalshi" }, null).books).toEqual(new Set(["kalshi"]));
    expect(parseOddsFilters({ books: "kalshi" }, null)).toMatchObject({
      view: "board",
      set: "all",
    });
  });

  it("links to a set of books with the other filters kept", () => {
    const filters = parse({ q: "Bills", market: "totals", days: "3", books: "kalshi" }, null);
    expect(oddsHref(filters, "mine")).toBe("/nfl?view=price&set=mine&q=Bills&market=totals&days=3");
    expect(oddsHref({ view: "board" })).toBe("/nfl");
  });
});

describe("matchesTeamSearch", () => {
  const board = { homeTeam: "Buffalo Bills", awayTeam: "Miami Dolphins" };
  it("matches either team case-insensitively", () => {
    expect(matchesTeamSearch(board, "bills")).toBe(true);
    expect(matchesTeamSearch(board, "MIAMI")).toBe(true);
    expect(matchesTeamSearch(board, "Jets")).toBe(false);
    expect(matchesTeamSearch(board, "")).toBe(true);
  });
});
