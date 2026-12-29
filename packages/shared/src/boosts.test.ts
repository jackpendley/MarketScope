import { describe, expect, it } from "vitest";
import {
  americanAtLeast,
  assign,
  boostedWin,
  boostSchema,
  marketsFor,
  rankBoosts,
  sameTeam,
  valuedLegs,
  type Boost,
  type BoostLeg,
  type GamePrices,
} from "./boosts";
import type { NormalizedQuote } from "./domain";
import type { PropPrice } from "./props";

// Synthetic prices throughout.
const NOW = new Date("2027-01-03T17:00:00Z");
const boost = (over: Partial<Boost> = {}): Boost =>
  boostSchema.parse({ id: "b1", book: "fanduel", percent: 20, ...over });
const leg = (over: Partial<BoostLeg> = {}): BoostLeg => ({
  book: "fanduel",
  eventId: "g1",
  homeTeam: "Home Hawks",
  awayTeam: "Away Aces",
  kickoff: "2027-01-03T18:00:00Z",
  market: "anytime_td",
  player: "Sam Synthetic",
  side: "yes",
  line: null,
  price: 230,
  chance: 0.3,
  pricedAt: "2027-01-03T16:59:00Z",
  ...over,
});
const one = (b: Boost, legs: BoostLeg[]) => rankBoosts([b], legs, NOW)[0]!;

describe("boost arithmetic", () => {
  it("multiplies winnings, not the stake", () => {
    // $25 at +230 wins $57.50; 20% more is $69.00. 0.3 × 69 − 0.7 × 25 = 3.20.
    const { best } = one(boost(), [leg()]);
    expect(best!.win).toBeCloseTo(69, 6);
    expect(best!.average).toBeCloseTo(3.2, 6);
    expect(best!.boostedPrice).toBe(276);
    expect(best!.stake).toBe(25);
  });

  it("is worth about 4.5% on a fair -110 bet, as the plan says", () => {
    const p = 110 / 210;
    const win = boostedWin(1, 1 + 100 / 110, 0.2, null);
    expect(p * win - (1 - p)).toBeCloseTo(0.095, 3); // at a truly fair chance
    expect(0.5 * win - 0.5).toBeCloseTo(0.0455, 4); // -110 on an even chance, as books sell it
  });

  it("respects a limit on extra winnings", () => {
    expect(boostedWin(50, 4, 0.5, 20)).toBe(170);
    expect(boostedWin(50, 4, 0.5, 100)).toBe(225);
  });

  it("gives the lowest price still worth taking", () => {
    for (const b of [boost(), boost({ maxExtra: 5 }), boost({ percent: 50, maxStake: 10 })]) {
      const { worstPrice } = one(b, [leg()]).best!;
      const at = one(b, [leg({ price: worstPrice })]);
      const below = one(b, [leg({ price: worstPrice - 1 })]);
      expect(at.status).toBe("bet");
      expect(at.best!.average).toBeGreaterThanOrEqual(0);
      expect(below.best!.average).toBeLessThan(0);
    }
    expect(one(boost({ minOdds: 220 }), [leg()]).best!.worstPrice).toBe(220);
    expect(americanAtLeast(1.5)).toBe(-200);
    expect(americanAtLeast(2)).toBe(100);
    expect(americanAtLeast(2.301)).toBe(131);
  });

  it("assumes the book's usual maximum when the offer doesn't say", () => {
    expect(one(boost({ book: "draftkings" }), [leg({ book: "draftkings" })]).best!.stake).toBe(50);
    expect(one(boost({ maxStake: 10 }), [leg()]).best!.stake).toBe(10);
  });
});

describe("what a boost allows", () => {
  const legs = [
    leg(),
    leg({ player: "Lou Longshot", chance: 0.08, price: 1300 }),
    leg({ market: "spread", player: null, side: "home", line: -3.5, price: -105, chance: 0.5 }),
    leg({ player: "Obvious Error", chance: 0.5, price: 160 }),
    leg({ player: "Other Book", book: "draftkings", price: 260 }),
  ];
  const names = (b: Boost) => {
    const r = one(b, legs);
    return [r.best, ...r.next].flatMap((x) => (x ? [x.legs[0]!.player ?? x.legs[0]!.market] : []));
  };

  it("leaves out longshots, prices that look like errors and other books", () => {
    expect(names(boost())).toEqual(["Sam Synthetic", "spread"]);
  });

  it("keeps to the offer's markets, teams, players, day and minimum odds", () => {
    expect(names(boost({ markets: ["spread"] }))).toEqual(["spread"]);
    expect(names(boost({ players: ["SAM SYNTHETIC"] }))).toEqual(["Sam Synthetic"]);
    expect(names(boost({ minOdds: 100 }))).toEqual(["Sam Synthetic"]);
    expect(names(boost({ games: ["AWA Aces"] }))).toHaveLength(2);
    expect(names(boost({ games: ["Bears"] }))).toEqual([]);
    // A player's team isn't in the feed, so he stays; the away team's spread doesn't.
    expect(names(boost({ teams: ["Aces"] }))).toEqual(["Sam Synthetic"]);
    expect(names(boost({ gameDay: "2027-01-03" }))).toHaveLength(2);
    expect(names(boost({ gameDay: "2027-01-04" }))).toEqual([]);
    expect(sameTeam("DET Lions", "Detroit Lions")).toBe(true);
  });

  it("counts a late game on its Eastern day", () => {
    const late = leg({ kickoff: "2027-01-04T01:20:00Z" });
    expect(one(boost({ gameDay: "2027-01-03" }), [late]).status).toBe("bet");
  });

  it("stops at expiry and at kickoff", () => {
    expect(one(boost({ expiresAt: "2027-01-03T16:59:59Z" }), legs).status).toBe("expired");
    expect(one(boost({ expiresAt: "2027-01-03T10:30:00-07:00" }), legs).status).toBe("bet");
    expect(one(boost(), [leg({ kickoff: "2027-01-03T17:00:00Z" })]).status).toBe("none");
  });

  it("says when no bet is worth it", () => {
    const r = one(boost(), [leg({ price: 150 })]);
    expect(r).toMatchObject({ status: "none", next: [] });
    expect(r.reason).toMatch(/No bet is worth it/);
    expect(r.best!.average).toBeLessThan(0);
  });

  it("never values a same-game parlay or a market without both sides", () => {
    expect(one(boost({ kind: "sgp" }), legs)).toMatchObject({ status: "unvalued", best: null });
    expect(one(boost({ markets: ["first_td"] }), legs).status).toBe("unvalued");
    expect(marketsFor(boost({ kind: "sgp" }), true)).toEqual([]);
    expect(marketsFor(boost(), false)).not.toContain("receiving_yards");
  });
});

describe("parlays across games", () => {
  const board = Array.from({ length: 12 }, (_, g) =>
    Array.from({ length: 10 }, (_, i) => {
      const chance = 0.2 + ((g * 7 + i * 13) % 60) / 100;
      const decimal = (0.9 + ((g * 5 + i * 3) % 17) / 100) / chance;
      const price =
        decimal >= 2 ? Math.round((decimal - 1) * 100) : Math.round(-100 / (decimal - 1));
      return leg({ eventId: `g${g}`, player: `Player ${"abcdefghij"[i]}`, chance, price });
    }),
  ).flat();
  const parlay = (over: Partial<Boost> = {}) => boost({ kind: "parlay", ...over });

  it("multiplies the legs and boosts the whole parlay", () => {
    const a = leg({ price: 100, chance: 0.5 });
    const b = leg({ eventId: "g2", player: "Pat Pretend", price: 100, chance: 0.5 });
    const { best } = one(parlay({ percent: 30, maxStake: 10 }), [a, b]);
    expect(best!.legs).toHaveLength(2);
    expect(best!.price).toBe(300);
    expect(best!.win).toBeCloseTo(39, 9);
    expect(best!.average).toBeCloseTo(0.25 * 39 - 0.75 * 10, 9);
  });

  it("never takes two legs from one game", () => {
    const r = one(parlay(), [leg(), leg({ player: "Pat Pretend" })]);
    expect(r.status).toBe("none");
    expect(r.reason).toMatch(/2 different games/);
    const three = one(parlay({ minLegs: 3 }), board).best!;
    expect(new Set(three.legs.map((l) => l.eventId)).size).toBe(3);
  });

  it("finds as good a parlay as trying every pair", () => {
    let top = -Infinity;
    for (const a of board)
      for (const b of board) {
        if (a.eventId >= b.eventId || a.chance * b.chance < 0.1) continue;
        const d = (x: number) => (x > 0 ? 1 + x / 100 : 1 - 100 / x);
        const p = a.chance * b.chance;
        top = Math.max(top, p * boostedWin(25, d(a.price) * d(b.price), 0.2, null) - (1 - p) * 25);
      }
    const found = one(parlay(), board).best!.average;
    expect(found).toBeLessThanOrEqual(top + 1e-9);
    expect(found).toBeGreaterThan(top - 0.1);
  });

  it("keeps each leg above the offer's minimum odds for legs", () => {
    const best = one(parlay({ minLegOdds: 100 }), board).best!;
    expect(best.legs.every((l) => l.price >= 100)).toBe(true);
  });
});

describe("several boosts", () => {
  it("gives each its own bet for the highest total", () => {
    const legs = [leg({ price: 240 }), leg({ player: "Pat Pretend", price: 235 })];
    const small = boost({ id: "small", percent: 10 });
    const large = boost({ id: "large", percent: 50, maxStake: 50 });
    const [a, b] = rankBoosts([small, large], legs, NOW);
    expect(b!.best!.legs[0]!.player).toBe("Sam Synthetic");
    expect(a!.best!.legs[0]!.player).toBe("Pat Pretend");
    expect(a!.next).toEqual([]);
  });

  it("doesn't back one winner twice through the moneyline and the spread", () => {
    const winner = { player: null, side: "home" as const, chance: 0.5, price: 105 };
    const legs = [
      leg({ ...winner, market: "moneyline" }),
      leg({ ...winner, market: "spread", line: -1.5 }),
    ];
    const got = rankBoosts([boost(), boost({ id: "b2" })], legs, NOW).map((r) => r.status);
    expect(got.sort()).toEqual(["bet", "none"]);
  });

  it("keeps a single's bet out of a parlay", () => {
    const legs = [leg(), leg({ eventId: "g2", player: "B" }), leg({ eventId: "g3", player: "C" })];
    const [parlay, single] = rankBoosts(
      [boost({ id: "p", kind: "parlay", minOdds: 100, percent: 50 }), boost()],
      legs.map((l) => ({ ...l, chance: 0.4, price: 160 })),
      NOW,
    );
    const taken = [...parlay!.best!.legs, ...single!.best!.legs].map((l) => l.player);
    expect(new Set(taken).size).toBe(3);
  });

  it("assigns like trying every order", () => {
    let seed = 7;
    const next = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
    for (let trial = 0; trial < 60; trial++) {
      const rows = 1 + Math.floor(next() * 4);
      const cols = Math.floor(next() * 6);
      const values = Array.from({ length: rows }, () =>
        Array.from({ length: cols }, () => Math.max(0, next() * 10 - 3)),
      );
      const total = (picks: (number | null)[]) =>
        picks.reduce<number>((sum, c, r) => sum + (c === null ? 0 : values[r]![c]!), 0);
      const search = (r: number, free: Set<number>): number =>
        r === rows
          ? 0
          : Math.max(
              search(r + 1, free),
              ...[...free].map((c) => {
                const rest = new Set(free);
                rest.delete(c);
                return values[r]![c]! + search(r + 1, rest);
              }),
            );
      const got = assign(values);
      const taken = got.filter((c) => c !== null);
      expect(new Set(taken).size).toBe(taken.length);
      expect(total(got)).toBeCloseTo(search(0, new Set(values[0]!.keys())), 9);
    }
    expect(assign([])).toEqual([]);
  });
});

describe("fair chances", () => {
  const SEEN = "2027-01-03T17:00:00Z";
  const quote = (
    bookmakerKey: string,
    selection: NormalizedQuote["selection"],
    point: number | null,
    americanPrice: number,
    over: Partial<NormalizedQuote> = {},
  ): NormalizedQuote => ({
    providerEventId: "g1",
    bookmakerKey,
    market: "spreads",
    selection,
    point,
    americanPrice,
    bookmakerUpdatedAt: "2027-01-03T16:58:00Z",
    observedAt: SEEN,
    isLive: false,
    ...over,
  });
  const prop = (
    book: string,
    outcome: string,
    americanPrice: number,
    over: Partial<PropPrice> = {},
  ) => ({
    book,
    market: "player_anytime_td",
    player: "Sam Synthetic",
    outcome,
    line: null,
    americanPrice,
    updatedAt: "2027-01-03T16:59:00Z",
    ...over,
  });
  const game = (lines: NormalizedQuote[], props: PropPrice[] = []): GamePrices => ({
    eventId: "g1",
    homeTeam: "Home Hawks",
    awayTeam: "Away Aces",
    kickoff: "2027-01-03T18:00:00Z",
    lines,
    props,
    propsSeenAt: SEEN,
  });
  const sharp = [quote("pinnacle", "HOME", -3, -110), quote("pinnacle", "AWAY", 3, -110)];

  it("compares game lines only at Pinnacle's exact line, without its margin", () => {
    const got = valuedLegs(
      game([
        ...sharp,
        quote("fanduel", "HOME", -3, 100),
        quote("fanduel", "AWAY", 3, -120),
        quote("draftkings", "HOME", -3.5, 105),
      ]),
    );
    expect(got.map((l) => [l.book, l.side, l.line])).toEqual([
      ["fanduel", "home", -3],
      ["fanduel", "away", 3],
    ]);
    expect(got[0]!.chance).toBeCloseTo(0.5, 9);
    expect(got[0]!.pricedAt).toBe("2027-01-03T16:58:00Z");
  });

  it("needs both of Pinnacle's sides and recent updates", () => {
    const mine = quote("fanduel", "HOME", -3, 100);
    expect(valuedLegs(game([sharp[0]!, mine]))).toEqual([]);
    expect(
      valuedLegs(game([...sharp, { ...mine, bookmakerUpdatedAt: "2027-01-03T16:30:00Z" }])),
    ).toEqual([]);
  });

  it("values a scorer only when Pinnacle posts yes and no", () => {
    const yes = prop("pinnacle", "Yes", 200);
    const no = prop("pinnacle", "No", -260);
    const mine = prop("draftkings", "Yes", 220);
    const [got] = valuedLegs(game([], [yes, no, mine]));
    expect(got).toMatchObject({
      book: "draftkings",
      market: "anytime_td",
      side: "yes",
      price: 220,
    });
    expect(got!.chance).toBeCloseTo(0.96 * (1 / 3 - 0.6098 * (1 / 3 + 260 / 360 - 1)), 9);
    expect(valuedLegs(game([], [yes, mine]))).toEqual([]);
    // Two players of one name.
    expect(valuedLegs(game([], [yes, no, mine, { ...mine, player: "Sam Synthetic Jr." }]))).toEqual(
      [],
    );
  });

  it("never moves a yardage line to match", () => {
    const at = (book: string, line: number) =>
      ["Over", "Under"].map((o) => prop(book, o, -110, { market: "player_reception_yds", line }));
    const got = valuedLegs(
      game([], [...at("pinnacle", 60.5), ...at("fanduel", 60.5), ...at("draftkings", 61.5)]),
    );
    expect(got.map((l) => [l.book, l.side])).toEqual([
      ["fanduel", "over"],
      ["fanduel", "under"],
    ]);
  });
});
