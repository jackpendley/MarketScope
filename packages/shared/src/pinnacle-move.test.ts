import { describe, expect, it } from "vitest";
import {
  looksFromMemory,
  looksFromMoves,
  looksFromQuotes,
  noVigChance,
  pinnacleMove,
  type BookLook,
  type StoredMove,
  type StoredQuote,
} from "./pinnacle-move";

const T0 = Date.parse("2026-12-28T12:00:00Z");
const at = (hours: number) => new Date(T0 + hours * 3_600_000).toISOString();
const look = (
  hours: number,
  bookmakerKey: string,
  line: number | null,
  price1 = -110,
  price2 = -110,
): BookLook => ({
  bookmakerKey,
  observedAt: at(hours),
  line,
  chance: noVigChance(price1, price2)!,
});

describe("pinnacleMove", () => {
  it("measures a price move at one line in percentage points of chance", () => {
    const m = pinnacleMove(
      "h2h",
      [look(0, "pinnacle", null), look(6, "pinnacle", null, -120, 100)],
      [],
    )!;
    expect(m.leaning).toBe("HOME");
    // Shin: half the difference of 120/220 and 100/200.
    expect(m.moved).toBeCloseTo((120 / 220 - 0.5) / 2, 10);
    expect(m.chance).toBeCloseTo(0.5 + m.moved, 10);
    expect(m).toMatchObject({ steady: true, looks: 2, firstAt: at(0), lastAt: at(6) });
    expect(m.leaningSince).toEqual({ after: at(0), by: at(6) });
  });

  it("reads a line move in the home team's or the over's frame", () => {
    const side = (market: "spreads" | "totals", from: number, to: number) =>
      pinnacleMove(market, [look(0, "pinnacle", from), look(6, "pinnacle", to)], [])!.leaning;
    expect(side("spreads", -3, -3.5)).toBe("HOME");
    expect(side("spreads", -3.5, -2.5)).toBe("AWAY");
    expect(side("spreads", 3, 3.5)).toBe("AWAY");
    expect(side("totals", 44.5, 45.5)).toBe("OVER");
    expect(side("totals", 44.5, 43.5)).toBe("UNDER");
  });

  it("is steady through a partial pullback and a return to the start, but not a flip", () => {
    const run = (...prices: [number, number][]) =>
      pinnacleMove(
        "spreads",
        prices.map(([a, b], i) => look(i, "pinnacle", -3, a, b)),
        [],
      )!;
    const [even, home, slightlyHome, away] = [
      [-105, -105],
      [-115, 105],
      [-108, -102],
      [105, -115],
    ] as [number, number][];
    expect(run(even!, home!, slightlyHome!).steady).toBe(true);
    const back = run(even!, home!, even!, slightlyHome!);
    expect(back.steady).toBe(true);
    expect(back.leaningSince).toEqual({ after: at(2), by: at(3) });
    expect(back.largestStep).toMatchObject({ after: at(0), by: at(1) });
    const flipped = run(even!, away!, home!);
    expect(flipped).toMatchObject({ leaning: "HOME", steady: false });
    expect(flipped.leaningSince).toEqual({ after: at(1), by: at(2) });
  });

  it("says nothing leans when Pinnacle is back at its first price", () => {
    const m = pinnacleMove(
      "totals",
      [look(0, "pinnacle", 44.5), look(1, "pinnacle", 45.5), look(2, "pinnacle", 44.5)],
      ["draftkings"],
    )!;
    expect(m).toMatchObject({
      leaning: null,
      moved: 0,
      steady: false,
      leaningSince: null,
      largestStep: null,
    });
  });

  it("says which books moved the same way over Pinnacle's own window", () => {
    const m = pinnacleMove(
      "spreads",
      [
        look(-48, "fanduel", -2.5), // before Pinnacle's first price: not counted
        look(0, "pinnacle", -3),
        look(0, "draftkings", -3),
        look(0, "fanduel", -3.5),
        look(0, "betmgm", -3),
        look(0, "circa", -3),
        look(2, "betrivers", -3),
        look(6, "pinnacle", -3.5),
        look(6, "draftkings", -3.5),
        look(6, "fanduel", -3.5),
        look(6, "betmgm", -2.5),
        look(6, "circa", -3, -120, 100),
      ],
      ["draftkings", "fanduel", "betmgm", "betrivers", "circa", "fanatics"],
    )!;
    expect(m.leaning).toBe("HOME");
    // BetRivers has no price at Pinnacle's latest look, Fanatics none at all: missing, not "hasn't moved".
    expect(m.others.map((b) => [b.bookmakerKey, b.way])).toEqual([
      ["draftkings", "same"],
      ["fanduel", "none"],
      ["betmgm", "opposite"],
      ["circa", "same"],
    ]);
    expect(m.others[0]!.moved).toBeCloseTo(m.moved, 10);
    expect(m.others[2]!.moved).toBeLessThan(0);
  });

  it("removes the margin, and says so when there is none", () => {
    expect(noVigChance(-110, -110)).toBe(0.5);
    expect(noVigChance(110, 110)).toBeNull();
  });

  it("takes looks in any order", () => {
    const looks = [look(6, "pinnacle", -3.5), look(0, "pinnacle", -3)];
    const m = pinnacleMove("spreads", looks, [])!;
    expect(m).toMatchObject({ looks: 2, firstLine: -3, lastLine: -3.5 });
  });

  it("needs two Pinnacle looks", () => {
    expect(
      pinnacleMove("spreads", [look(0, "pinnacle", -3), look(6, "draftkings", -3)], []),
    ).toBeNull();
    expect(pinnacleMove("spreads", [], [])).toBeNull();
  });
});

describe("looks from what is stored", () => {
  const quote = (
    selection: StoredQuote["selection"],
    point: number | null,
    extra: Partial<StoredQuote> = {},
  ): StoredQuote => ({
    bookmakerKey: "pinnacle",
    market: "spreads",
    selection,
    point,
    americanPrice: -110,
    bookmakerUpdatedAt: at(0),
    observedAt: at(0),
    ...extra,
  });

  it("pairs a snapshot's two sides at the home line", () => {
    const looks = looksFromQuotes("spreads", [quote("HOME", -3.5), quote("AWAY", 3.5)]);
    expect(looks).toEqual([
      { bookmakerKey: "pinnacle", observedAt: at(0), line: -3.5, chance: 0.5 },
    ]);
    expect(looksFromQuotes("spreads", [quote("HOME", 0), quote("AWAY", 0)])).toHaveLength(1);
    expect(looksFromQuotes("totals", [quote("HOME", -3.5), quote("AWAY", 3.5)])).toEqual([]);
  });

  it("leaves out a lone side, two different lines and a price nobody confirmed for 20 minutes", () => {
    expect(looksFromQuotes("spreads", [quote("HOME", -3.5)])).toEqual([]);
    expect(looksFromQuotes("spreads", [quote("HOME", -3.5), quote("AWAY", 3)])).toEqual([]);
    const later = (hours: number) => ({ observedAt: at(hours) });
    const pair = (hours: number) => [
      quote("HOME", -3.5, later(hours)),
      quote("AWAY", 3.5, later(hours)),
    ];
    expect(looksFromQuotes("spreads", pair(1 / 3))).toHaveLength(1);
    expect(looksFromQuotes("spreads", pair(0.4))).toEqual([]);
  });

  it("reads the live checker's memory at Pinnacle's line, and its rounding isn't a move", () => {
    const checks = [
      { at: at(1), game: { h2h: { line: 0, p: 0.523456, own: { fanduel: 0.53 } } } },
      { at: at(2), game: {} },
    ];
    const looks = looksFromMemory("h2h", checks);
    expect(looks).toEqual([
      { bookmakerKey: "pinnacle", observedAt: at(1), line: null, chance: 0.523456 },
      { bookmakerKey: "fanduel", observedAt: at(1), line: null, chance: 0.53 },
    ]);
    const first = { ...looks[0]!, observedAt: at(0), chance: 0.52345649 };
    expect(pinnacleMove("h2h", [first, ...looks], [])!.leaning).toBeNull();
  });

  const move = (
    hours: number,
    bookmakerKey: string,
    point: number | null,
    price1: number | null = -110,
  ): StoredMove => ({
    bookmakerKey,
    changedAt: at(hours),
    point,
    price1,
    price2: price1 === null ? null : -110,
  });

  it("holds each book's price between its moves, up to kickoff", () => {
    const moves = [
      move(0, "draftkings", -3),
      move(1, "pinnacle", -3),
      move(5, "pinnacle", -3.5),
      move(6, "draftkings", -3.5),
      move(6, "circa", -4),
      move(9, "pinnacle", -7), // in play
    ];
    const m = pinnacleMove("spreads", looksFromMoves("spreads", moves, at(9)), [
      "draftkings",
      "circa",
    ])!;
    expect(m).toMatchObject({
      leaning: "HOME",
      firstLine: -3,
      lastLine: -3.5,
      lastAt: at(9),
      leaningSince: { after: at(1), by: at(5) },
    });
    // Circa was first seen after the move, so nobody can say it stayed put.
    expect(m.others.map((b) => [b.bookmakerKey, b.way])).toEqual([
      ["draftkings", "same"],
      ["circa", "late"],
    ]);
  });

  it("ends when Pinnacle leaves the board, and drops a book that is off it then", () => {
    const moves = [
      move(0, "pinnacle", -3),
      move(0, "draftkings", -3),
      move(0, "fanduel", -3),
      move(4, "pinnacle", -3.5),
      move(5, "fanduel", null, null),
      move(6, "pinnacle", null, null),
      move(7, "draftkings", -4),
    ];
    const looks = looksFromMoves("spreads", moves, at(9));
    const m = pinnacleMove("spreads", looks, ["draftkings", "fanduel"])!;
    expect(Date.parse(m.lastAt)).toBe(Date.parse(at(6)) - 1);
    expect(m.others.map((b) => [b.bookmakerKey, b.way])).toEqual([["draftkings", "none"]]);
    expect(looksFromMoves("spreads", [move(0, "draftkings", -3)], at(9))).toEqual([]);
  });
});
