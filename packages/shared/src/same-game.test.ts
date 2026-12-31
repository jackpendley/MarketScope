import { describe, expect, it } from "vitest";
import contract from "../fixtures/same-game-cases.json";
import {
  jointChance,
  judgeSlip,
  normalCdf,
  normalScore,
  slipAverage,
  type SlipLeg,
} from "./same-game";

const leg = (over: Partial<SlipLeg>): SlipLeg => ({
  bet: "moneyline",
  team: "home",
  side: null,
  line: null,
  player: null,
  position: null,
  chance: 0.5,
  ...over,
});
const passer = leg({
  bet: "passing_yards",
  side: "over",
  line: 240.5,
  player: "Quinn Synthetic",
  position: "QB",
});
const receiver = leg({
  bet: "receiving_yards",
  side: "over",
  line: 70.5,
  mainLine: 70.5,
  player: "Will Synthetic",
  position: "WR",
});
const judged = (legs: SlipLeg[], homeFavored = true) => {
  const j = judgeSlip(legs, homeFavored);
  if (!j.judged) throw new Error(j.reason);
  return j;
};

describe("judgeSlip", () => {
  it("agrees with the study's Python on every invented slip, judged or not", () => {
    let count = 0;
    for (const c of contract.cases) {
      const got = judgeSlip(c.legs as SlipLeg[], c.homeFavored);
      expect(got.judged).toBe(c.want !== null);
      if (!got.judged || !c.want) continue;
      expect(Math.abs(got.chance - c.want[0]!)).toBeLessThan(contract.tolerance);
      expect(Math.abs(got.cautiousChance - c.want[1]!)).toBeLessThan(contract.tolerance);
      count++;
    }
    expect(count).toBeGreaterThan(150);
  });

  it("gives a quarterback and his receiver more than multiplying, and their opposites less", () => {
    const over = judged([passer, receiver]);
    expect(over.multiplied).toBeCloseTo(0.25);
    expect(over.chance).toBeGreaterThan(0.3);
    expect(over.cautiousChance).toBeLessThan(over.chance);
    expect(over.cautiousPrice).toBeGreaterThan(over.fairPrice);
    expect(judged([passer, { ...receiver, side: "under" }]).chance).toBeCloseTo(
      0.5 - over.chance,
      4,
    );
  });

  it("takes the lower chance when a receiver's usual line isn't known", () => {
    const unknown = judged([passer, { ...receiver, mainLine: null }]).chance;
    expect(unknown).toBe(judged([passer, { ...receiver, mainLine: 20.5 }]).chance);
    expect(unknown).toBeLessThan(judged([passer, receiver]).chance);
  });

  it("measures a spread from the player's own team", () => {
    const runner = leg({
      bet: "rushing_yards",
      side: "over",
      line: 60.5,
      player: "Rex Synthetic",
      position: "RB",
      team: "away",
    });
    const own = judged([leg({ team: "away" }), runner]).chance;
    const other = judged([leg({ team: "home" }), runner]).chance;
    expect(own).toBeGreaterThan(0.25);
    expect(other).toBeLessThan(0.25);
  });

  it("says so when it can't judge", () => {
    const why = (legs: SlipLeg[]) => {
      const j = judgeSlip(legs, true);
      return j.judged ? null : j.reason;
    };
    const scorer = (player: string) =>
      leg({ bet: "anytime_td", player, position: "RB", chance: 0.4 });
    expect(why([passer])).toMatch(/at least 2/);
    expect(why([scorer("A"), scorer("B")])).toMatch(/can't judge/);
    expect(why([leg({}), leg({ bet: "spread", line: -3.5 })])).toMatch(/can't judge/);
    const total = leg({ bet: "total", team: null, side: "over", line: 47.5 });
    expect(why([passer, receiver, leg({}), total])).toMatch(/4 bets/);
    expect(why([passer, { ...receiver, position: null }])).toMatch(/position/);
    expect(why([leg({}), { ...total, line: 47 }])).toMatch(/push/);
    expect(why([leg({}), { ...passer, bet: "rushing_yards" }])).toMatch(/haven't measured/);
    expect(why([passer, { ...receiver, chance: 0 }])).toMatch(/no fair price/);
  });
});

describe("the arithmetic", () => {
  it("knows the normal distribution", () => {
    expect(normalCdf(0)).toBeCloseTo(0.5, 14);
    expect(normalCdf(1.959963984540054)).toBeCloseTo(0.975, 12);
    expect(normalCdf(-6)).toBeCloseTo(9.865876450377e-10, 17);
    for (const p of [1e-10, 0.001, 0.02425, 0.3, 0.5, 0.9, 0.99999])
      expect(normalCdf(normalScore(p))).toBeCloseTo(p, 12);
    expect(() => normalScore(1)).toThrow(RangeError);
  });

  it("multiplies independent legs, and has the known answer for even chances", () => {
    const eye = [
      [1, 0, 0],
      [0, 1, 0],
      [0, 0, 1],
    ];
    expect(jointChance([0.3, 0.5, 0.6], eye)).toBeCloseTo(0.09, 10);
    // Three even chances: 1/8 + (sum of the three arcsines) / 4π.
    const r = [
      [1, 0.5, 0.3],
      [0.5, 1, 0.2],
      [0.3, 0.2, 1],
    ];
    const exact = 1 / 8 + (Math.asin(0.5) + Math.asin(0.3) + Math.asin(0.2)) / (4 * Math.PI);
    expect(jointChance([0.5, 0.5, 0.5], r)).toBeCloseTo(exact, 3);
  });

  it("values a boosted slip, with its limit on extra winnings", () => {
    expect(slipAverage(0.3, 4, { stake: 10, boost: 0.5, cap: null })).toBeCloseTo(0.3 * 45 - 7);
    expect(slipAverage(0.3, 4, { stake: 10, boost: 0.5, cap: 5 })).toBeCloseTo(0.3 * 35 - 7);
  });
});
