import { describe, expect, it } from "vitest";
import { boostSchema } from "./boosts";
import { americanToDecimal } from "./odds";
import { findParlays, findParlaysForEach, type ParlayLeg, type ParlayOffer } from "./parlay-finder";

// Synthetic prices throughout.
const NOW = new Date("2027-01-03T15:00:00Z");
const offer = (over: Partial<ParlayOffer> = {}): ParlayOffer => ({
  ...boostSchema.parse({ id: "b1", book: "fanduel", percent: 25, kind: "parlay", minLegs: 2 }),
  maxStake: 100,
  ...over,
});
const leg = (game: number, over: Partial<ParlayLeg> = {}): ParlayLeg => ({
  bookId: "fanduel",
  eventId: `g${game}`,
  homeTeam: `City${game} Hawks${game}`,
  awayTeam: `Town${game} Aces${game}`,
  kickoff: "2027-01-03T18:00:00Z",
  market: "h2h",
  selection: "HOME",
  point: null,
  americanPrice: 100,
  value: 0,
  win: 0.5,
  push: 0,
  pricedAt: "2027-01-03T14:55:00Z",
  ...over,
});
const find = (o: ParlayOffer, legs: ParlayLeg[]) => findParlays(o, legs, NOW);

describe("findParlays", () => {
  it.each([
    [-110, [6.8, 7.6, 5.6]],
    [-105, [9.5, 12.9, 13.2]],
    [104, [15.0, 23.8, 29.5]],
  ])("reproduces the plan's table at %i with even chances and a 25%% boost", (price, want) => {
    const legs = [1, 2, 3].map((g) => leg(g, { americanPrice: price }));
    const { choices } = find(offer(), legs);
    expect(choices.map((c) => Math.round(1000 * c.averageShare) / 10)).toEqual(want);
    expect(choices.map((c) => c.chance)).toEqual([0.5, 0.25, 0.125]);
  });

  it("says when fewer legs would be better, even if the offer doesn't allow it", () => {
    const legs = [1, 2, 3, 4].map((g) => leg(g, { americanPrice: -110, win: 0.495 }));
    const got = find(offer({ minLegs: 3 }), legs);
    expect(got.choices.map((c) => c.allowed)).toEqual([false, false, true, true]);
    expect(got.best!.legs).toHaveLength(3);
    expect(got.shorterIsBetter!.legs.length).toBeLessThan(3);
    expect(got.shorterIsBetter!.average).toBeGreaterThan(got.best!.average);
  });

  it("tries every combination, one bet a game", () => {
    let seed = 7;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const legs = Array.from({ length: 24 }, (_, i) => {
      const americanPrice = Math.round(100 + 100 * random()) * (random() < 0.5 ? 1 : -1);
      const push = random() < 0.4 ? 0.05 * random() : 0;
      return leg(i % 6, {
        americanPrice,
        push,
        win: (0.93 + 0.08 * random() - push) / americanToDecimal(americanPrice),
      });
    });
    const by = (set: ParlayLeg[]) => {
      // Straight from the definition: every way the legs can push or win.
      let total = 0;
      let kept = 0;
      for (let ways = 0; ways < 2 ** set.length; ways++) {
        const p = set.reduce((x, l, i) => x * (ways & (1 << i) ? l.push : l.win), 1);
        const left = set.filter((_, i) => !(ways & (1 << i)));
        const plain = 100 * (left.reduce((d, l) => d * americanToDecimal(l.americanPrice), 1) - 1);
        total += p * plain * (left.length >= Math.min(2, set.length) ? 1.25 : 1);
        kept += p;
      }
      return total - 100 * (1 - kept);
    };
    const top = [0, -Infinity, -Infinity, -Infinity, -Infinity];
    const walk = (from: number, set: ParlayLeg[]) => {
      if (set.length > 0) top[set.length] = Math.max(top[set.length]!, by(set));
      if (set.length < 4)
        for (let i = from; i < 24; i++)
          if (!set.some((l) => l.eventId === legs[i]!.eventId)) walk(i + 1, [...set, legs[i]!]);
    };
    walk(0, []);
    const got = find(offer(), legs).choices;
    got.forEach((c, i) => {
      expect(c.average).toBeCloseTo(top[i + 1]!, 8);
      expect(new Set(c.legs.map((l) => l.eventId)).size).toBe(i + 1);
    });
    expect(got).toHaveLength(4);
  });

  it("drops a pushed leg, and the boost with it when too few legs are left", () => {
    const legs = [leg(1, { win: 0.45, push: 0.1 }), leg(2)];
    const two = find(offer(), legs).choices[1]!;
    // Both win: 0.225 of $375. First pushes, second wins: 0.05 of $100. Everything else but nothing: lost.
    expect(two.average).toBeCloseTo(0.225 * 375 + 0.05 * 100 - (1 - 0.275) * 100, 9);
    expect(two.chance).toBeCloseTo(0.275, 12);
    const mean = two.average;
    const square = 0.225 * 375 ** 2 + 0.05 * 100 ** 2 + 0.725 * 100 ** 2;
    expect(two.swing).toBeCloseTo(Math.sqrt(square - mean ** 2), 9);
  });

  it("stakes less when a limit on extra winnings makes the rest lose on average", () => {
    const legs = [1, 2].map((g) => leg(g, { americanPrice: -110 }));
    const capped = find(offer({ maxExtra: 10 }), legs).choices[1]!;
    // $10 is 25% of what about $15 wins at +264.
    expect(capped.stake).toBe(15);
    expect(capped.win).toBeLessThanOrEqual(15 * (americanToDecimal(-110) ** 2 - 1) + 10);
    // With legs better than fair, the extra stake still helps.
    const good = [1, 2].map((g) => leg(g, { americanPrice: 104 }));
    expect(find(offer({ maxExtra: 10 }), good).choices[1]!.stake).toBe(100);
  });

  it("keeps to the offer's book, odds, games and markets", () => {
    const legs = [leg(1), leg(2, { americanPrice: -150, win: 0.58 }), leg(3, { bookId: "betmgm" })];
    const sizes = (o: Partial<ParlayOffer>) => find(offer(o), legs).choices.map((c) => c.legs);
    expect(
      sizes({})
        .at(-1)!
        .map((l) => l.eventId),
    ).toEqual(["g1", "g2"]);
    expect(sizes({ minLegOdds: -120 })).toHaveLength(1);
    expect(find(offer({ minOdds: 300 }), legs).reason).toMatch(/minimum odds/);
    expect(sizes({ games: ["Aces2"] })).toHaveLength(1);
    expect(find(offer({ markets: ["anytime_td"] }), legs).reason).toMatch(/No live price/);
    expect(find(offer({ markets: ["moneyline"] }), legs).best!.legs).toHaveLength(2);
    expect(find(offer({ minLegs: 3 }), legs).reason).toMatch(/3 different games/);
    expect(find(offer({ minLegs: 5 }), legs).reason).toMatch(/needs 5 legs/);
    expect(find(offer({ book: "betmgm", kind: "single", minLegs: null }), legs).best!.legs).toEqual(
      [legs[2]],
    );
  });

  it("never uses an old price, an expired boost or a game that started", () => {
    const old = leg(1, { pricedAt: "2027-01-03T14:29:00Z" });
    expect(find(offer(), [old, leg(2), leg(3)])).toMatchObject({ stale: 1 });
    expect(find(offer(), [old]).reason).toMatch(/30 minutes/);
    expect(find(offer({ expiresAt: "2027-01-03T14:00:00Z" }), [leg(1), leg(2)]).reason).toMatch(
      /expired/,
    );
    expect(find(offer(), [leg(1, { kickoff: "2027-01-03T14:00:00Z" })]).choices).toEqual([]);
    expect(find(offer({ kind: "sgp" }), [leg(1), leg(2)]).reason).toMatch(/one game/);
  });

  it("names no best choice when every one loses", () => {
    const bad = [1, 2, 3].map((g) => leg(g, { americanPrice: -110, win: 0.42 }));
    const got = find(offer({ percent: 5 }), bad);
    expect(got.best).toBeNull();
    expect(got.reason).toMatch(/loses on average/);
    expect(got.choices).toHaveLength(3);
  });

  it("lets a boost for any bet go on one bet or several", () => {
    const got = find(
      offer({ kind: "single", minLegs: null }),
      [1, 2, 3].map((g) => leg(g)),
    );
    expect(got.choices.map((c) => c.allowed)).toEqual([true, true, true]);
  });

  it("never gives two boosts the same result, and the bigger one chooses first", () => {
    const legs = [1, 2, 3, 4, 5].map((g) => leg(g, { win: 0.5 - g / 200 }));
    const small = offer({ percent: 20, maxStake: 10 });
    const [a, b, c] = findParlaysForEach([small, offer(), offer()], legs, NOW, ["g1|winner"]);
    const games = (r: typeof a) => r!.best!.legs.map((l) => l.eventId);
    expect(games(b)).toEqual(["g2", "g3"]);
    expect(games(c)).toEqual(["g4", "g5"]);
    expect(a!.best).toBeNull();
    expect(a!.reason).toMatch(/No live price/);
  });

  it("is quick on a full Sunday", () => {
    const legs = Array.from({ length: 96 }, (_, i) =>
      leg(i % 16, { americanPrice: 100 + i, win: 0.96 / (2 + i / 100), push: i % 3 ? 0 : 0.03 }),
    );
    const start = performance.now();
    expect(find(offer({ maxExtra: 20 }), legs).choices).toHaveLength(4);
    console.log(`full slate: ${Math.round(performance.now() - start)} ms`);
  });
});
