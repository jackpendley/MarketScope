import { describe, expect, it } from "vitest";
import {
  evidenceFor,
  levelCounts,
  MULTIPLIER_CAP,
  parseInterval,
  parseSigned,
  powerSentence,
  sampleOf,
} from "./evidence";
import { MARKET_STUDIES, MODEL_STUDIES, STUDIES, type Study } from "./research-studies";

const ALL = [...STUDIES, ...MARKET_STUDIES, ...MODEL_STUDIES];
const card = (id: string) => ALL.find((s) => s.id === id)!;

describe("parsing card numbers", () => {
  it("reads the Unicode minus and plus signs", () => {
    expect(parseSigned("−0.26")).toBe(-0.26);
    expect(parseSigned("+0.0026")).toBe(0.0026);
    expect(parseInterval("−0.26 to +0.28")).toEqual([-0.26, 0.28]);
    expect(() => parseInterval("0.1–0.2")).toThrow();
  });
});

describe("evidence levels", () => {
  it("puts every completed card on the ladder with a finite t and power", () => {
    for (const s of ALL.filter((x) => x.primary)) {
      const e = evidenceFor(s);
      expect(e.level, s.id).toBeGreaterThanOrEqual(1);
      expect(Number.isFinite(e.t!), s.id).toBe(true);
      expect(e.mde!, s.id).toBeGreaterThan(0);
      expect(powerSentence(e), s.id).toMatch(/80% of the time/);
    }
  });

  it("gives level 2 or more only to the card's own claims, and level 4 only with a Holm-surviving confirmation", () => {
    for (const s of ALL.filter((x) => x.primary)) {
      const e = evidenceFor(s);
      const claimed = s.status === "claim" || s.status === "discovery claim";
      expect(e.level >= 2, s.id).toBe(claimed);
      if (e.level === 4)
        expect(
          s.confirmations?.some((c) => c.holm === true),
          s.id,
        ).toBe(true);
    }
  });

  it("scores the known cards as their reports read", () => {
    expect(evidenceFor(card("S2")).level).toBe(4); // confirmed, survives Holm
    expect(evidenceFor(card("S1")).level).toBe(1); // confirmed, then overturned by a retest
    const r2w = evidenceFor(card("R2w"));
    expect(r2w.level).toBe(2); // one 2026 sample, t ≈ 2.7
    expect(r2w.t!).toBeCloseTo(0.4 / (0.59 / (2 * 1.959964)), 6);
    const r6 = evidenceFor(card("R6"));
    expect(r6.level).toBe(1); // the blend is worse: decided, no claim
    expect(r6.decided).toBe(true);
    expect(r6.needed).toBeNull();
  });

  it("says how much more data an open question needs, and when it is out of reach", () => {
    const r4 = evidenceFor(card("R4")); // +0.12 (−0.05 to +0.29) on 2,367 games
    expect(r4.decided).toBe(false);
    expect(r4.needed!.multiplier).toBeGreaterThan(1);
    expect(r4.needed!.multiplier).toBeLessThan(MULTIPLIER_CAP);
    expect(r4.needed!.n).toBe(Math.ceil(2367 * r4.needed!.multiplier));
    expect(powerSentence(r4)).toMatch(/games \(.+ more\)/);

    const r1 = evidenceFor(card("R1")); // +0.03 (−0.26 to +0.28): far too small to see
    expect(r1.needed!.multiplier).toBeGreaterThan(MULTIPLIER_CAP);
    expect(powerSentence(r1)).toMatch(/out of reach/);
  });

  it("uses the runner's recorded games when the card gives no sample", () => {
    expect(card("M3").sample).toBeUndefined();
    expect(sampleOf(card("M3"))).toEqual({ n: 66, unit: "games" });
  });

  it("leaves waiting studies at level 0 without a power line", () => {
    const waiting: Study = { ...card("R2"), primary: null };
    expect(evidenceFor(waiting).level).toBe(0);
    expect(powerSentence(evidenceFor(waiting))).toBeNull();
  });

  it("counts every card once", () => {
    const c = levelCounts(ALL);
    expect(Object.values(c).reduce((a, b) => a + b, 0)).toBe(ALL.length);
  });
});
