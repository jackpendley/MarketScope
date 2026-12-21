import { describe, expect, it } from "vitest";
import { parseAmerican, parsePercent, proof, quote, structure, value } from "./methods-calc";

const ok = <T>(r: { ok: true; value: T } | { ok: false; error: string }): T => {
  if (!r.ok) throw new Error(r.error);
  return r.value;
};

describe("parsing", () => {
  it("reads American prices as people type them", () => {
    expect(parseAmerican("+105")).toBe(105);
    expect(parseAmerican(" −110 ")).toBe(-110);
    expect(parseAmerican("150")).toBe(150);
    expect(parseAmerican("99")).toBeNull();
    expect(parseAmerican("-110.5")).toBeNull();
    expect(parseAmerican("abc")).toBeNull();
  });
  it("reads percentages within bounds", () => {
    expect(parsePercent("55")).toBeCloseTo(0.55, 12);
    expect(parsePercent("55%")).toBeCloseTo(0.55, 12);
    expect(parsePercent("0")).toBeNull();
    expect(parsePercent("100")).toBeNull();
  });
});

describe("quote", () => {
  it("reproduces the note's −125/+105 example", () => {
    const q = ok(quote(["-125", "+105"]));
    expect(q.breakEvens[0]).toBeCloseTo(0.5556, 4);
    expect(q.breakEvens[1]).toBeCloseTo(0.4878, 4);
    expect(q.overround).toBeCloseTo(0.0434, 4);
    for (const f of q.fair) expect(f.probabilities.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 9);
    expect(q.fair.map((f) => f.method)).toEqual(["multiplicative", "power", "shin"]);
  });
  it("takes three-way markets and rejects incomplete or margin-free ones", () => {
    expect(ok(quote(["+150", "+220", "+200"])).fair[2]!.probabilities).toHaveLength(3);
    expect(quote(["-110", ""]).ok).toBe(false);
    expect(quote(["+110", "+110"]).ok).toBe(false); // sums under 100%: no vig
    expect(quote(["-110", "x"]).ok).toBe(false);
  });
});

describe("value", () => {
  it("prices EV and Kelly at p and at p less the model error", () => {
    const v = ok(value({ price: "-110", probability: "55", error: "3", cap: "100" }));
    expect(v.breakEven).toBeCloseTo(110 / 210, 12);
    expect(v.ev).toBeCloseTo(0.55 * (210 / 110) - 1, 12);
    expect(v.evCautious).toBeLessThan(0); // 52% is below break-even at −110
    const full = v.kelly[0]!;
    expect(full.atP).toBeCloseTo((0.55 * (210 / 110) - 1) / (100 / 110), 12);
    expect(full.atCautious).toBe(0);
    expect(v.kelly[2]!.atP).toBeCloseTo(full.atP / 4, 12);
  });
  it("caps the stake and validates input", () => {
    const v = ok(value({ price: "+100", probability: "70", error: "", cap: "2" }));
    expect(v.kelly.every((k) => k.atP <= 0.02)).toBe(true);
    expect(value({ price: "-110", probability: "155", error: "0", cap: "2" }).ok).toBe(false);
    expect(value({ price: "-110", probability: "55", error: "60", cap: "2" }).ok).toBe(false);
  });
});

describe("proof", () => {
  it("needs about 2,000 positions to show a 5% edge at −110 with 99% confidence", () => {
    const p = ok(proof({ edge: "5", price: "-110", confidence: "99" }));
    expect(p.sd).toBeCloseTo(0.9535, 4); // 1.909 × √(0.524 × 0.476)
    expect(p.trades).toBeCloseTo(((2.326 * p.sd) / 0.05) ** 2, 6);
    expect(Math.round(p.trades)).toBe(1967);
    expect(ok(proof({ edge: "5", price: "-110", confidence: "95" })).trades).toBeLessThan(p.trades);
  });
});

describe("structure", () => {
  it("compounds the margin over legs and finds a middle's break-even", () => {
    const s = ok(
      structure({ legs: "3", legPrice: "-120", legFair: "50", middleA: "-105", middleB: "-105" }),
    );
    expect(s.combo!.kept).toBeCloseTo(1 - (0.5 * (220 / 120)) ** 3, 12); // the note's 23.0%
    expect(s.middle).toBeCloseTo(0.0244, 4); // the note's 2.4% at −105 each side
    expect(
      structure({ legs: "0", legPrice: "-110", legFair: "50", middleA: "-110", middleB: "-110" })
        .ok,
    ).toBe(false);
  });
});
