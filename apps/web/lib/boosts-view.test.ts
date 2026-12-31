import { boostSchema, type Boost } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import {
  clockIn,
  fillGaps,
  fromClock,
  isOver,
  matchKey,
  mergeReading,
  parseBoostForm,
  readingSchema,
  termsText,
  toDrafts,
  type BoostDraft,
  type Reading,
} from "./boosts-view";

const NOW = new Date("2027-01-03T17:00:00Z");
const PHOENIX = "America/Phoenix";
const boost = (over: Partial<Boost> = {}): Boost =>
  boostSchema.parse({ id: "read", book: "draftkings", percent: 25, title: "NFL Boost", ...over });
const raw = (over: Partial<Reading["boosts"][number]> = {}): Reading["boosts"][number] => ({
  book: "draftkings",
  title: "NFL Boost",
  kind: "single",
  percent: 25,
  maxStake: null,
  maxExtra: null,
  minOdds: null,
  minLegs: null,
  minLegOdds: null,
  markets: [],
  games: [],
  teams: [],
  players: [],
  gameDay: null,
  expires: null,
  ...over,
});
const read = (boosts: Reading["boosts"], skipped: Reading["skipped"] = []) =>
  toDrafts(readingSchema.parse({ boosts, skipped }), PHOENIX);

describe("clocks", () => {
  it("turns a clock's time into a moment and back, on both sides of daylight saving", () => {
    expect(fromClock("2027-01-03T11:00", PHOENIX)).toBe("2027-01-03T18:00:00.000Z");
    expect(fromClock("2027-01-03T13:00", "America/New_York")).toBe("2027-01-03T18:00:00.000Z");
    expect(fromClock("2027-07-04T13:00", "America/New_York")).toBe("2027-07-04T17:00:00.000Z");
    // Clocks go back at 2 am that day.
    expect(fromClock("2026-11-01T03:30", "America/New_York")).toBe("2026-11-01T08:30:00.000Z");
    expect(clockIn("2027-01-03T18:00:00Z", PHOENIX)).toBe("2027-01-03T11:00");
    for (const bad of ["soon", "2027-13-03T11:00", ""]) expect(fromClock(bad, PHOENIX)).toBeNull();
  });
});

describe("a reading", () => {
  it("becomes boosts, with the expiry read on the reader's own clock", () => {
    const { drafts } = read([raw({ expires: "2027-01-03T11:00", minOdds: -200, maxStake: 50 })]);
    expect(drafts[0]!.read).toMatchObject({
      expiresAt: "2027-01-03T18:00:00.000Z",
      minOdds: -200,
      maxStake: 50,
    });
  });

  it("drops values that can't be right and never replaces them", () => {
    const { drafts, skipped } = read([
      raw({ minOdds: 50, maxStake: 0, minLegs: 1, gameDay: "Sunday", expires: "tonight" }),
      raw({ percent: 0, title: "Broken" }),
    ]);
    expect(drafts).toHaveLength(1);
    expect(drafts[0]!.read).toMatchObject({
      minOdds: null,
      maxStake: null,
      minLegs: null,
      gameDay: null,
      expiresAt: null,
    });
    expect(skipped).toEqual([{ title: "Broken", reason: "unreadable" }]);
  });

  it("asks for a book it couldn't see, and counts identical boosts on one picture", () => {
    const { drafts } = read([raw({ book: null }), raw(), raw()]);
    expect(drafts.map((d) => [d.read.book, d.copy])).toEqual([
      [null, 1],
      ["draftkings", 1],
      ["draftkings", 2],
    ]);
    expect(termsText(drafts[0]!.read, PHOENIX)[0]).toEqual({ text: "Which book?", missing: true });
  });
});

describe("the same boost on another screenshot", () => {
  it("has the same key whatever limits or dates are visible", () => {
    const a = boost({ title: "NFL Boost!", maxStake: 50, expiresAt: "2027-01-03T18:00:00Z" });
    expect(matchKey(a, 1)).toBe(matchKey(boost({ title: "nfl  boost" }), 1));
    expect(matchKey(a, 1)).not.toBe(matchKey(a, 2));
    expect(matchKey(a, 1)).not.toBe(matchKey(boost({ markets: ["anytime_td"] }), 1));
  });

  it("keeps a correction unless the picture now says something else", () => {
    const saved = { asRead: boost({ maxStake: 5 }), terms: boost({ maxStake: 50 }) };
    expect(mergeReading(saved, boost({ maxStake: 5 }), NOW).terms.maxStake).toBe(50);
    expect(mergeReading(saved, boost({ maxStake: null }), NOW)).toEqual(saved);
    expect(mergeReading(saved, boost({ maxStake: 100 }), NOW)).toEqual({
      asRead: boost({ maxStake: 100 }),
      terms: boost({ maxStake: 100 }),
    });
  });

  it("drops a passed date when the renewed offer doesn't show one, and doesn't revive an old offer", () => {
    const old = boost({ expiresAt: "2026-12-27T18:00:00Z", gameDay: "2026-12-27" });
    const saved = { asRead: old, terms: old };
    expect(mergeReading(saved, boost(), NOW).terms).toMatchObject({
      expiresAt: null,
      gameDay: null,
    });
    expect(mergeReading(saved, old, NOW).terms.expiresAt).toBe(old.expiresAt);
  });

  it("is filled in from a second picture without losing what the first showed", () => {
    const one = (terms: BoostDraft) => ({ key: "k", copy: 1, read: terms, terms, saved: false });
    const both = fillGaps(one(boost({ maxStake: 50 })), one(boost({ maxStake: 5, minOdds: 100 })));
    expect(both.terms).toMatchObject({ maxStake: 50, minOdds: 100 });
  });
});

describe("correcting a boost", () => {
  const form = (over: Record<string, string | string[]> = {}) => {
    const f = new FormData();
    const base = {
      book: "fanduel",
      kind: "parlay",
      percent: "30",
      minOdds: "+300",
      minLegs: "3",
      zone: PHOENIX,
    };
    for (const [k, v] of Object.entries({ ...base, ...over }))
      for (const x of [v].flat()) f.append(k, x);
    return f;
  };

  it("reads every field, with the expiry on the clock the form was shown in", () => {
    const got = parseBoostForm(
      form({
        maxStake: "$25",
        minLegOdds: "−300",
        markets: ["moneyline", "anytime_td"],
        games: "Lions, Packers",
        gameDay: "2027-01-03",
        expiresAt: "2027-01-03T11:00",
      }),
      { ...boost(), book: null },
    );
    expect(got).toEqual({
      boost: boost({
        book: "fanduel",
        kind: "parlay",
        percent: 30,
        minOdds: 300,
        minLegs: 3,
        maxStake: 25,
        minLegOdds: -300,
        markets: ["moneyline", "anytime_td"],
        games: ["Lions", "Packers"],
        gameDay: "2027-01-03",
        expiresAt: "2027-01-03T18:00:00.000Z",
      }),
    });
  });

  it("names the field that is wrong", () => {
    const error = (over: Record<string, string>) => parseBoostForm(form(over), boost());
    expect(error({ percent: "" })).toEqual({ error: "Check “Boost (%)”." });
    expect(error({ minOdds: "50" })).toEqual({ error: "Check “Minimum odds”." });
    expect(error({ book: "" })).toEqual({ error: "Check “Book”." });
    expect(error({ expiresAt: "later" })).toEqual({ error: "Check “Use by”." });
  });
});

describe("what the list says", () => {
  it("marks assumed and missing terms", () => {
    const missing = (b: Boost) => termsText(b, PHOENIX).flatMap((t) => (t.missing ? [t.text] : []));
    expect(missing(boost({ book: "fanduel" }))).toEqual([
      "Bets up to $25 (assumed)",
      "Minimum odds not shown",
      "Expiry not shown",
    ]);
    expect(missing(boost({ kind: "parlay" }))).toContain("2+ legs (assumed)");
    expect(termsText(boost({ maxStake: 12.5 }), PHOENIX)[0]).toEqual({ text: "Bets up to $12.50" });
  });

  it("hides a boost a day after it ran out, or once its day has passed", () => {
    expect(isOver(boost({ expiresAt: "2027-01-03T12:00:00Z" }), NOW)).toBe(false);
    expect(isOver(boost({ expiresAt: "2027-01-02T12:00:00Z" }), NOW)).toBe(true);
    expect(isOver(boost({ gameDay: "2027-01-03" }), NOW)).toBe(false);
    expect(isOver(boost({ gameDay: "2027-01-02" }), NOW)).toBe(true);
    expect(isOver(boost(), NOW)).toBe(false);
  });
});
