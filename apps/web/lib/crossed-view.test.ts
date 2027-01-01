import type { CrossedPriceRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import {
  agoText,
  bothSides,
  crossedSide,
  limitFor,
  otherOutcome,
  usualLimits,
} from "./crossed-view";

const NOW = new Date("2027-01-03T18:00:00Z");
const row = (over: Partial<CrossedPriceRow> = {}): CrossedPriceRow => ({
  id: 1,
  eventId: "e",
  homeTeam: "Synthetic City Hawks",
  awayTeam: "Synthetic Town Owls",
  kickoff: "2027-01-03T21:00:00Z",
  bookId: "draftkings",
  market: "player_receptions",
  who: "Synthetic Player",
  outcome: "Over",
  line: 4.5,
  americanPrice: 110,
  oppositePrice: 100,
  locked: 0.024,
  otherBookId: "fanduel",
  otherPrice: -102,
  otherLocked: 0.0194,
  quotesUpdatedAt: "2027-01-03T17:52:00Z",
  firstSeenAt: "2027-01-03T16:30:00Z",
  ...over,
});

describe("crossed prices", () => {
  it.each([
    [{}, "Synthetic Player", "Over 4.5 receptions", "Under"],
    [
      { market: "player_anytime_td", outcome: "Yes", line: null },
      "Synthetic Player",
      "Anytime touchdown",
      "No",
    ],
    [
      { market: "player_anytime_td", outcome: "No", line: null },
      "Synthetic Player",
      "No touchdown",
      "Yes",
    ],
    [
      { market: "team_totals", who: "Synthetic Town Owls", line: 20.5, outcome: "Under" },
      null,
      "Owls under 20.5 points",
      "Over",
    ],
    [
      { market: "alternate_spreads", who: null, outcome: "Synthetic Town Owls", line: 7.5 },
      null,
      "Owls +7.5",
      "Hawks -7.5",
    ],
    [
      { market: "spreads_h1", who: null, outcome: "Synthetic City Hawks", line: -0.5 },
      null,
      "Hawks -0.5 in the first half",
      "Owls +0.5",
    ],
    [{ market: "alternate_totals", who: null, line: 44.25 }, null, "Over 44.25", "Under"],
    [{ market: "totals_h1", who: null, line: 21.5 }, null, "Over 21.5 in the first half", "Under"],
    [
      { market: "h2h_h1", who: null, outcome: "Synthetic City Hawks", line: null },
      null,
      "Hawks to win the first half",
      "Owls",
    ],
  ] as const)("reads %o", (over, who, bet, other) => {
    expect(crossedSide(row(over))).toEqual({ who, bet });
    expect(otherOutcome(row(over))).toBe(other);
  });

  it("shows the other side only at a book the owner uses", () => {
    expect(bothSides(row(), new Set(["fanduel"]))).toEqual({
      price: "Under -102",
      book: "FanDuel",
      percent: "+1.9%",
    });
    expect(bothSides(row(), new Set(["draftkings"]))).toBeNull();
    expect(bothSides(row({ otherBookId: null }), new Set(["fanduel"]))).toBeNull();
  });

  it("says how long ago", () => {
    expect(agoText(row().quotesUpdatedAt, NOW)).toBe("8m ago");
    expect(agoText(row().firstSeenAt, NOW)).toBe("1h 30m ago");
    expect(agoText(NOW.toISOString(), NOW)).toBe("just now");
  });

  it("gives the middle noted limit by book and type once there are five", () => {
    const bet = (bookId: string, stat: string | null, maxStake: number | null) => ({
      bookId,
      stat,
      maxStake,
      market: stat === null ? ("spread" as const) : ("prop" as const),
    });
    const many = (stat: string | null, all: (number | null)[], book = "draftkings") =>
      all.map((x) => bet(book, stat, x));
    const limits = usualLimits([
      ...many("receptions", [100, 900, 200]),
      ...many("rushing_yards", [150, 250, 50]),
      ...many("anytime_td", [20, 40, 30, 60]),
      ...many("receptions", [100, 100, 100, 100, null], "fanduel"), // one left empty
      ...many(null, [5000, 5000, 5000, 5000, 5000]),
    ]);
    expect(limitFor(limits, row())).toEqual({ dollars: 175, bets: 6 });
    expect(limitFor(limits, row({ market: "player_anytime_td" }))).toBeNull();
    expect(limitFor(limits, row({ bookId: "fanduel" }))).toBeNull();
    // A limit on main spreads says nothing about an alternate one.
    expect(limitFor(limits, row({ market: "alternate_spreads" }))).toBeNull();
    const scorers = usualLimits(many("first_td", [20, 40, 30, 60, 50]));
    expect(limitFor(scorers, row({ market: "player_anytime_td" }))?.dollars).toBe(40);
  });
});
