import { describe, expect, it } from "vitest";
import { noVigChance, pinnacleMove, type BookLook } from "./pinnacle-move";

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
