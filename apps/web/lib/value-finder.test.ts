import { devig, type Market, type NormalizedQuote, type Selection } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { SHOP_BOOKS } from "./shop";
import { findValue, STAKE_CAP, suggestedStake } from "./value-finder";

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
const find = (quotes: NormalizedQuote[], minutesLater = 5, books = ALL, kickoff = KICKOFF) =>
  findValue(quotes, books, {
    kickoff,
    now: new Date(Date.parse(AT) + minutesLater * 60_000),
  });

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
    expect(rows[0]!.stake).toBeGreaterThan(0);
  });

  it("never compares different lines, other snapshots, or without Pinnacle", () => {
    expect(find([...SHARP, q("fanduel", "HOME", -2.5, 100)])).toEqual([]);
    expect(find([q("fanduel", "HOME", -3, 100)])).toEqual([]);
    const old = SHARP.map((s) => ({ ...s, observedAt: "2026-12-24T06:00:00.000Z" }));
    expect(find([...old, q("fanduel", "HOME", -3, 100)])).toEqual([]);
  });

  it("uses only the chosen books", () => {
    const quotes = [...SHARP, q("fanduel", "HOME", -3, 100), q("betmgm", "HOME", -3, -110)];
    expect(find(quotes, 5, new Set(["betmgm"]))[0]!.offer.bookId).toBe("betmgm");
  });

  it("shows no stake once the snapshot is over 30 minutes old", () => {
    const quotes = [...SHARP, q("fanduel", "HOME", -3, -108)];
    expect(find(quotes, 30)[0]!.stake).not.toBeNull();
    expect(find(quotes, 31)[0]).toMatchObject({ status: "value", stake: null });
  });

  it("gives no stake to prices that break a rule, and says why", () => {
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
      const [row] = find(quotes, 5, ALL, kickoff ?? KICKOFF);
      expect(row!.reason).toContain(reason);
      expect(row!.stake).toBeNull();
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

describe("suggestedStake", () => {
  it("is quarter Kelly at half the value, never above the cap", () => {
    // Value 2% at even money: half is 1%, full Kelly 1%, a quarter of it 0.25%.
    expect(suggestedStake(0.02, 2)).toBeCloseTo(0.0025, 12);
    expect(suggestedStake(0.09, 2)).toBe(STAKE_CAP);
    expect(suggestedStake(-0.02, 2)).toBe(0);
  });
});
