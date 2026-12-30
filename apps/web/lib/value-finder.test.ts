import { devig, type Market, type NormalizedQuote, type Selection } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { SHOP_BOOKS } from "./shop";
import { alertNote, findValue } from "./value-finder";

const AT = "2026-12-24T12:00:00.000Z";
const KICKOFF = "2026-12-26T18:00:00.000Z";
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
  bookmakerUpdatedAt: "2026-12-24T11:58:00.000Z",
  observedAt: AT,
  isLive: false,
  ...over,
});
const ALL = new Set(SHOP_BOOKS.map((b) => b.id));
const SHARP = [q("pinnacle", "HOME", -3, -125), q("pinnacle", "AWAY", 3, 115)];
const find = (quotes: NormalizedQuote[], books = ALL, kickoff = KICKOFF) =>
  findValue(quotes, books, kickoff);

describe("findValue", () => {
  it("values the best price against Pinnacle's no-vig price at the same line", () => {
    const rows = find([
      ...SHARP,
      q("draftkings", "HOME", -3, -115),
      q("fanduel", "HOME", -3, -108),
    ]);
    expect(rows).toHaveLength(1);
    const p = devig([125 / 225, 100 / 215], "shin")[0]!;
    expect(rows[0]).toMatchObject({ status: "value", selection: "HOME", point: -3, reason: null });
    expect(rows[0]!.offer.bookId).toBe("fanduel");
    expect(rows[0]!.value).toBeCloseTo(p * (1 + 100 / 108) - 1, 12);
  });

  it("never compares different lines, other snapshots, or without Pinnacle", () => {
    expect(find([...SHARP, q("fanduel", "HOME", -2.5, 100)])).toEqual([]);
    expect(find([q("fanduel", "HOME", -3, 100)])).toEqual([]);
    const old = SHARP.map((s) => ({ ...s, observedAt: "2026-12-24T06:00:00.000Z" }));
    expect(find([...old, q("fanduel", "HOME", -3, 100)])).toEqual([]);
  });

  it("uses only the chosen books", () => {
    const quotes = [...SHARP, q("fanduel", "HOME", -3, 100), q("betmgm", "HOME", -3, -110)];
    expect(find(quotes, new Set(["betmgm"]))[0]!.offer.bookId).toBe("betmgm");
  });

  it("leaves out prices that break a rule, and says why", () => {
    const stale = "2026-12-23T11:00:00.000Z";
    const good = q("fanduel", "HOME", -3, -105);
    const cases: [NormalizedQuote[], string, string?][] = [
      [[...SHARP, q("fanduel", "HOME", -3, 130)], "probably an error"],
      [[...SHARP, { ...good, bookmakerUpdatedAt: stale }], "in a day"],
      [[...SHARP, { ...good, bookmakerUpdatedAt: null }], "in a day"],
      [[...SHARP.map((s) => ({ ...s, bookmakerUpdatedAt: stale })), good], "over an hour"],
      [[...SHARP, good], "more than 7 days", "2027-01-05T18:00:00.000Z"],
    ];
    for (const [quotes, reason, kickoff] of cases) {
      const [row] = find(quotes, ALL, kickoff ?? KICKOFF);
      expect(row!.reason).toContain(reason);
      expect(row!.status).not.toBe("value");
    }
  });

  it("leaves out long odds even when the value is there", () => {
    const ml = { market: "h2h" as const };
    const rows = find([
      q("pinnacle", "HOME", null, -260, ml),
      q("pinnacle", "AWAY", null, 230, ml),
      q("fanduel", "AWAY", null, 260, ml),
    ]);
    expect(rows[0]).toMatchObject({ status: "excluded", reason: "odds outside −200 to +200" });
  });
});

describe("alertNote", () => {
  const MINE = new Set(["draftkings", "fanduel", "betrivers"]);
  const note = (quotes: NormalizedQuote[], now: string, kickoff = KICKOFF) =>
    alertNote(find(quotes, ALL, kickoff)[0]!, kickoff, MINE, new Date(now));
  const good = q("fanduel", "HOME", -3, -105);

  it("says when alerts open for a game more than 3 days away, and not after", () => {
    const now = "2026-12-24T12:00:00.000Z";
    expect(note([...SHARP, good], now, "2026-12-27T18:00:00.000Z")).toBe("Opens Thu, 1:00 PM EST");
    expect(note([...SHARP, good], "2026-12-24T18:00:00.000Z", "2026-12-27T18:00:00.000Z")).toBe(
      "Checked live above",
    );
    expect(note([...SHARP, good], "2026-12-26T17:30:00.000Z")).toBe("Too close to kickoff");
  });

  it("names the book or the odds first, because those don't change with time", () => {
    const far = "2026-12-24T12:00:00.000Z";
    const at = (book: string) => note([...SHARP, q(book, "HOME", -3, -105)], far);
    expect(at("prophetx")).toBe("Not one of your books");
    expect(at("betrivers")).toBe("Book not tested");
    const long = [
      q("pinnacle", "HOME", null, -222, { market: "h2h" }),
      q("pinnacle", "AWAY", null, 191, { market: "h2h" }),
      q("fanduel", "AWAY", null, 215, { market: "h2h" }),
    ];
    expect(note(long, far)).toBe("Odds beyond ±200");
  });

  it("keeps the reasons for errors, and says nothing about small gaps", () => {
    const now = "2026-12-24T12:00:00.000Z";
    expect(note([...SHARP, q("fanduel", "HOME", -3, 130)], now)).toContain("probably an error");
    expect(note([...SHARP, q("fanduel", "HOME", -3, -140)], now)).toBe("—");
  });
});
