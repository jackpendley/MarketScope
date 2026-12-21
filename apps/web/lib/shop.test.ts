import type { Market, NormalizedQuote, Selection } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { formStatuses, myBookIds, parseBookForm } from "./my-books";
import { parseShopFilters, SHOP_BOOKS, shopLines } from "./shop";

const NEW = "2026-12-21T12:07:00.000Z";
const OLD = "2026-12-21T06:07:00.000Z";
const q = (
  bookmakerKey: string,
  selection: Selection,
  point: number | null,
  americanPrice: number,
  over: Partial<NormalizedQuote> & { market?: Market } = {},
): NormalizedQuote => ({
  providerEventId: "e",
  bookmakerKey,
  market: "spreads",
  selection,
  point,
  americanPrice,
  bookmakerUpdatedAt: null,
  observedAt: NEW,
  isLive: false,
  ...over,
});
const ALL = new Set(SHOP_BOOKS.map((b) => b.id));

describe("shopLines", () => {
  it("compares prices only at the identical line and orders lines by how many books have them", () => {
    const lines = shopLines(
      [
        q("draftkings", "HOME", -3.5, -110),
        q("draftkings", "AWAY", 3.5, -110),
        q("espnbet", "HOME", -3.5, -105),
        q("espnbet", "AWAY", 3.5, -115),
        q("fanduel", "HOME", -3, -120),
        q("fanduel", "AWAY", 3, 100),
      ],
      ALL,
    );
    expect(lines.map((l) => [l.line, l.books])).toEqual([
      [-3.5, 2],
      [-3, 1],
    ]);
    const [away, home] = lines[0]!.sides;
    expect(home.offers.map((o) => o.bookId)).toEqual(["thescore", "draftkings"]);
    expect([...home.best]).toEqual(["thescore"]);
    expect(away.point).toBe(3.5);
    expect([...away.best]).toEqual(["draftkings"]);
    // −110 one way and −105 the other: 52.38% + 51.22% − 1.
    expect(lines[0]!.marginLeft).toBeCloseTo(0.036, 3);
    // One book alone is never "best".
    expect(lines[1]!.sides[0].best.size).toBe(0);
  });

  it("ranks exchanges after their fees", () => {
    const h2h = { market: "h2h" as const };
    const [line] = shopLines(
      [q("kalshi", "HOME", null, 102, h2h), q("fanduel", "HOME", null, 100, h2h)],
      ALL,
    );
    // Kalshi's +102 is worth less than an even-money sportsbook price once the fee is paid.
    expect([...line!.sides[1].best]).toEqual(["fanduel"]);
    expect(line!.marginLeft).toBeNull(); // no away price
  });

  it("drops stale and in-play quotes and unchosen books, and uses one feed per book", () => {
    const lines = shopLines(
      [
        q("draftkings", "HOME", -3, -110),
        q("betmgm", "HOME", -3, 150, { observedAt: OLD }),
        q("fanduel", "HOME", -3, 200),
        q("hardrockbet_az", "HOME", -3, -108),
        q("hardrockbet", "HOME", -3, -101),
      ],
      new Set(["draftkings", "betmgm", "hardrock"]),
    );
    expect(lines[0]!.sides[1].offers.map((o) => [o.bookId, o.americanPrice])).toEqual([
      ["hardrock", -108],
      ["draftkings", -110],
    ]);
    expect(shopLines([q("draftkings", "HOME", -3, -110, { isLive: true })], ALL)).toEqual([]);
  });

  it("keeps a pick'em line together", () => {
    const lines = shopLines([q("draftkings", "HOME", 0, -110), q("fanduel", "AWAY", 0, -105)], ALL);
    expect(lines).toHaveLength(1);
    expect(Object.is(lines[0]!.sides[0].point, 0)).toBe(true);
  });
});

describe("filters and my books", () => {
  it("offers My books only to the owner, and falls back to every book", () => {
    expect(parseShopFilters({ set: "mine" }, ["kalshi"]).books).toEqual(new Set(["kalshi"]));
    expect(parseShopFilters({ set: "mine" }, null)).toMatchObject({ set: "all", books: ALL });
    expect(
      parseShopFilters({ set: "custom", books: ["kalshi", "nope"], days: "3" }, null),
    ).toMatchObject({ set: "custom", books: new Set(["kalshi"]), days: 3 });
    expect(parseShopFilters({ set: "custom" }, null).set).toBe("all");
  });

  it("starts from the five board books, then uses exactly the registered ones", () => {
    expect(myBookIds({})).toEqual(["draftkings", "fanduel", "betmgm", "caesars", "hardrock"]);
    const marked = { kalshi: "registered", betmgm: "limited" } as const;
    expect(myBookIds(marked)).toEqual(["kalshi"]);
    expect(formStatuses(marked)).toMatchObject({ betmgm: "limited", draftkings: "available" });
    expect(formStatuses({}).draftkings).toBe("registered");
  });

  it("ignores unknown books and statuses in the form", () => {
    const form = new FormData();
    form.set("book:kalshi", "registered");
    form.set("book:draftkings", "available");
    form.set("book:fanduel", "hacked");
    form.set("book:nope", "registered");
    expect(parseBookForm(form)).toEqual({ kalshi: "registered" });
  });
});
