import { describe, expect, it } from "vitest";
import {
  CROSSED_LOOKS,
  CROSSED_MARKETS,
  crossedGapMinutes,
  crossedKey,
  crossedPrices,
  dueLook,
  minutesToNextLook,
} from "./crossed";

// Synthetic teams, players and prices.
const NOW = "2027-01-02T18:00:00Z";
const READ = "2027-01-02T17:59:30Z";
type Row = [outcome: string, price: number, point?: number, who?: string];

const market = (key: string, rows: Row[], last_update = READ) => ({
  key,
  last_update,
  outcomes: rows.map(([name, price, point, description]) => ({ name, price, point, description })),
});
const event = (books: Record<string, ReturnType<typeof market>[]>) => ({
  home_team: "Home Town",
  away_team: "Away City",
  bookmakers: Object.entries(books).map(([key, markets]) => ({ key, markets })),
});
const REC = "player_receptions";
const over = (price: number, point = 4.5, who = "Synthetic Player"): Row => [
  "Over",
  price,
  point,
  who,
];
const under = (price: number, point = 4.5, who = "Synthetic Player"): Row => [
  "Under",
  price,
  point,
  who,
];
const PIN = market(REC, [over(-120), under(100)]);

describe("crossedPrices", () => {
  it("matches a hand-worked example", () => {
    // Over +110 (2.10) against Pinnacle's under +100 (2.00): 1 / (1/2.1 + 1/2) − 1 = 2.44%.
    const [c, ...rest] = crossedPrices(
      event({ pinnacle: [PIN], draftkings: [market(REC, [over(110), under(-140)])] }),
      NOW,
    );
    expect(rest).toEqual([]);
    expect(c).toMatchObject({
      bookId: "draftkings",
      outcome: "Over",
      line: 4.5,
      americanPrice: 110,
      oppositePrice: 100,
      otherSide: null,
    });
    expect(c!.locked).toBeCloseTo(0.0243902, 6);
    // Pinnacle: 54.55% and 50% raw, so 52.27% without the margin; 0.5227 × 2.1 − 1 = 9.77%.
    expect(c!.value).toBeCloseTo(0.0977, 3);
  });

  it.each([
    [100, 100, 0], // break-even
    [-250, 250, 0],
    [101, 100, 1],
    [125, 100, 1], // 5.88%
    [126, 100, 0], // 6.10%
    [-200, 210, 1],
    [-205, 215, 0], // shorter than −200
    [400, -380, 1],
    [410, -390, 0], // longer than +400
  ])("over %i against Pinnacle's under %i", (mine, opposite, count) => {
    const e = event({
      pinnacle: [market(REC, [under(opposite)])],
      fanduel: [market(REC, [over(mine)])],
    });
    expect(crossedPrices(e, NOW)).toHaveLength(count);
  });

  it("needs the same player, market and exact line", () => {
    const with_ = (m: ReturnType<typeof market>) =>
      crossedPrices(event({ pinnacle: [PIN], draftkings: [m] }), NOW);
    expect(with_(market(REC, [over(110, 5.5)]))).toEqual([]);
    expect(with_(market(REC, [over(110, 4.5, "Another Player")]))).toEqual([]);
    expect(with_(market("player_reception_yds", [over(110)]))).toEqual([]);
  });

  it("matches a player two books spell differently", () => {
    const e = event({
      pinnacle: [market(REC, [under(100, 4.5, "Kenneth Gainwell (AWY)")])],
      draftkings: [market(REC, [over(110, 4.5, "Kenny Gainwell Jr.")])],
    });
    expect(crossedPrices(e, NOW)).toHaveLength(1);
  });

  it("takes a book outside the test, an old quote or a missing time as nothing", () => {
    const dk = market(REC, [over(110)]);
    expect(crossedPrices(event({ pinnacle: [PIN], betrivers: [dk] }), NOW)).toEqual([]);
    const old = market(REC, [over(110)], "2027-01-02T17:39:00Z");
    expect(crossedPrices(event({ pinnacle: [PIN], draftkings: [old] }), NOW)).toEqual([]);
    const untimed = { ...dk, last_update: undefined };
    expect(crossedPrices(event({ pinnacle: [PIN], draftkings: [untimed as never] }), NOW)).toEqual(
      [],
    );
    expect(crossedPrices({ nothing: true }, NOW)).toEqual([]);
  });

  it("puts spreads in the home team's terms and shows the book's own line", () => {
    const m = "alternate_spreads";
    const e = event({
      pinnacle: [
        market(m, [
          ["Home Town", 100, -3.5],
          ["Away City", -120, 3.5],
        ]),
      ],
      hardrockbet: [
        market(m, [
          ["Away City", 105, 3.5],
          ["Home Town", 105, 3.5],
        ]),
      ],
    });
    expect(crossedPrices(e, NOW)).toMatchObject([
      { outcome: "Away City", line: 3.5, bookId: "hardrock" },
    ]);
  });

  it("keeps one price per side: the largest profit, then the feed's name", () => {
    const e = event({
      pinnacle: [PIN],
      fanduel: [market(REC, [over(106)])],
      betmgm: [market(REC, [over(106)])],
      hardrockbet: [market(REC, [over(104)])],
    });
    expect(crossedPrices(e, NOW).map((c) => c.bookId)).toEqual(["betmgm"]);
  });

  it("uses the first price when a feed lists one line twice", () => {
    const e = event({
      pinnacle: [market(REC, [under(-130), under(100)])],
      draftkings: [market(REC, [over(110)])],
    });
    expect(crossedPrices(e, NOW)).toEqual([]);
  });

  it("shows the other side at another of the five books only from 1%", () => {
    const at = (price: number) =>
      crossedPrices(
        event({
          pinnacle: [PIN],
          draftkings: [market(REC, [over(110)])],
          fanduel: [market(REC, [under(price)])],
          betrivers: [market(REC, [under(100)])],
        }),
        NOW,
      )[0]!.otherSide;
    expect(at(-107)).toBeNull(); // 0.69%
    expect(at(-102)).toMatchObject({ bookId: "fanduel", americanPrice: -102 });
  });

  it("splits Pinnacle's touchdown margin as the rest of the site does, and reads No", () => {
    const m = "player_anytime_td";
    const rows: Row[] = [
      ["Yes", 200, undefined, "Synthetic Player"],
      ["No", -240, undefined, "Synthetic Player"],
    ];
    const yes = crossedPrices(
      event({
        pinnacle: [market(m, rows)],
        draftkings: [market(m, [["Yes", 250, undefined, "Synthetic Player"]])],
      }),
      NOW,
    );
    expect(yes).toMatchObject([{ outcome: "Yes", line: null }]);
    const margin = 1 / 3 + 240 / 340 - 1;
    expect(yes[0]!.value).toBeCloseTo((1 / 3 - 0.6098 * margin) * 3.5 - 1, 9);
  });

  it("reads the rest of an answer when one price is unusable", () => {
    const bad = [
      ["Over", 0, 3.5, "Synthetic Player"],
      ["Over", null, 2.5, "Synthetic Player"],
    ] as unknown as Row[];
    const e = event({ pinnacle: [PIN], draftkings: [market(REC, [...bad, over(110)])] });
    expect(crossedPrices(e, NOW)).toMatchObject([{ line: 4.5, americanPrice: 110 }]);
  });

  it("covers the study's 16 markets", () => {
    expect(CROSSED_MARKETS).toHaveLength(16);
  });
});

it("keeps a key for one bet at one book, whatever the spelling", () => {
  const [c] = crossedPrices(
    event({ pinnacle: [PIN], draftkings: [market(REC, [over(110)])] }),
    NOW,
  );
  const key = crossedKey(c!);
  expect(crossedKey({ ...c!, who: "Synthetic Player (HOM)" })).toBe(key);
  expect(crossedKey({ ...c!, line: 5.5 })).not.toBe(key);
  expect(crossedKey({ ...c!, bookId: "fanduel" })).not.toBe(key);
});

describe("when to look", () => {
  const KICKOFF = "2027-01-03T18:00:00Z";
  const before = (minutes: number) => Date.parse(KICKOFF) - minutes * 60_000;

  it("looks 30 times a game, the study's six among them", () => {
    expect(CROSSED_LOOKS).toHaveLength(30);
    expect([...CROSSED_LOOKS].sort((a, b) => b - a)).toEqual(CROSSED_LOOKS);
    for (const hours of [48, 24, 12, 6, 1.5, 0.25]) expect(CROSSED_LOOKS).toContain(hours * 60);
  });

  it.each([
    [2881, null],
    [2880, 2880],
    [2641, 2880],
    [2640, 2640],
    [361, 480],
    [360, 360],
    [16, 30],
    [15, 15],
    [1, 15],
    [0, null],
    [-10, null],
  ])("%i minutes before kickoff, look %s is due", (minutes, look) => {
    expect(dueLook(KICKOFF, before(minutes))).toBe(look);
  });

  it("waits for the nearest next look of any game", () => {
    expect(minutesToNextLook([KICKOFF], before(3000))).toBe(120);
    expect(minutesToNextLook([KICKOFF], before(2880))).toBe(240);
    expect(minutesToNextLook([KICKOFF, "2027-01-03T18:10:00Z"], before(90))).toBe(10);
    expect(minutesToNextLook([KICKOFF], before(15))).toBeNull();
    expect(minutesToNextLook([], before(15))).toBeNull();
  });

  it("allows one and a half planned waits before a price counts as unwatched", () => {
    expect([2640, 1440, 480, 330, 60, 15].map(crossedGapMinutes)).toEqual([
      360, 360, 180, 45, 22.5, 22.5,
    ]);
  });
});
