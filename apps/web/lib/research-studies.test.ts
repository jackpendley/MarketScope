import { describe, expect, it } from "vitest";
import {
  GENERATED_RESULTS,
  generatedPrimary,
  MARKET_STUDIES,
  MODEL_STUDIES,
  STUDIES,
} from "./research-studies";

const num = (s: string) => Number(s.replace("−", "-"));

describe("research studies", () => {
  it("lists every study once, in order", () => {
    expect(STUDIES.map((s) => s.id)).toEqual([
      "R1",
      "R2",
      "R2h",
      "R2w",
      "R3",
      "R4",
      "R5",
      "R6",
      "R7",
    ]);
  });

  it("lists the sharp-market studies in order", () => {
    expect(MARKET_STUDIES.map((s) => s.id)).toEqual([
      "S1",
      "S2",
      "S3",
      "M1",
      "M2",
      "I1",
      "I2",
      "O1",
      "T1",
      "X1",
      "M3",
      "W2",
      "C1",
      "C2",
      "A1",
      "F1",
      "Y1",
      "Z",
      "AC-1",
      "AC-2",
      "AE-1",
      "AE-2",
      "AG-1",
      "AG-2",
      "AG-3",
      "AI-1",
      "AI-2",
      "AK-1",
      "AK-2",
      "AL-1",
      "AL-2",
      "AL-3",
      "AM-1",
      "AM-2",
      "AN-1",
      "AN-2",
      "AO-1",
      "AT-1",
      "AW-1",
      "BJ-1",
      "BK-1",
      "BN-1",
      "BR-1",
      "BO-1",
      "MS-177",
      "BM-1",
      "BB-1",
      "BC-1",
      "BD-2",
      "BF-1",
    ]);
  });

  it("gives every completed study a primary estimate inside its interval and a report", () => {
    for (const s of [...STUDIES, ...MARKET_STUDIES, ...MODEL_STUDIES].filter(
      (x) => x.status !== "waiting for data",
    )) {
      expect(s.primary, s.id).not.toBeNull();
      expect(s.report, s.id).toMatch(
        /^https:\/\/github\.com\/.+\/(research|apps\/football)\/reports\/.+\.md$/,
      );
      const [lo = NaN, hi = NaN] = s.primary!.interval.split(" to ").map(num);
      const est = num(s.primary!.estimate);
      expect(lo, s.id).toBeLessThanOrEqual(est);
      expect(hi, s.id).toBeGreaterThanOrEqual(est);
      // A claim needs an interval that excludes its threshold (zero unless stated).
      const t = s.primary!.threshold ?? 0;
      if (s.status === "claim" || s.status === "discovery claim")
        expect(lo > t || hi < t, s.id).toBe(true);
    }
  });

  it("shows every confirmation result exactly once, with the runner's numbers and report", () => {
    const shown = MARKET_STUDIES.flatMap((s) => (s.confirmations ?? []).map((c) => ({ s, c })));
    // "-confirmation" and a two-interval primary's "-confirmation-direct" (Addendum R).
    const keys = Object.keys(GENERATED_RESULTS).filter((k) => k.includes("-confirmation"));
    expect(shown.map(({ c }) => c.key).sort()).toEqual(keys.sort());
    for (const { s, c } of shown) {
      const r = GENERATED_RESULTS[c.key]!;
      const [lo = NaN, hi = NaN] = c.interval.split(" to ").map(num);
      expect(lo, c.key).toBeCloseTo(r.low, r.digits);
      expect(hi, c.key).toBeCloseTo(r.high, r.digits);
      expect(c.report, c.key).toContain(r.report!.replace(/^reports\//, "research/reports/"));
      expect(r.dirty, c.key).toBe(false);
      // A card marked "claim" after confirmation has its first confirmed primary claimed.
      if (s.status === "claim" && s.confirmations![0] === c) expect(c.holm, c.key).not.toBeNull();
    }
  });

  it("takes every runner-recorded result onto its card, linked to the same report", () => {
    for (const [id, r] of Object.entries(GENERATED_RESULTS)) {
      if (id.includes("-confirmation")) continue; // checked above
      const card = MARKET_STUDIES.find((s) => s.id === id);
      expect(card, id).toBeDefined();
      expect(card!.primary).toEqual(generatedPrimary(id, card!.primary!.label));
      if (r.report)
        expect(card!.report, id).toContain(r.report.replace(/^reports\//, "research/reports/"));
      expect(r.dirty, id).toBe(false);
    }
  });

  it("shows what the retest did to S1 and S2, and the caution on S3 (ADR-157)", () => {
    const card = (id: string) => MARKET_STUDIES.find((s) => s.id === id)!;
    expect(card("S1").status).toBe("no claim");
    expect(card("S1").retest).toMatchObject({ overturned: true });
    expect(card("S2").retest).toMatchObject({ overturned: false });
    expect(card("S3").caveat).toMatch(/often late.*no retest is registered/);
  });

  it("never uses wagering language", () => {
    // The words on the cards (report links are file paths, e.g. ms068-model-edge.md).
    const text = JSON.stringify(
      [...STUDIES, ...MARKET_STUDIES, ...MODEL_STUDIES].map((s) => ({ ...s, report: null })),
    ).toLowerCase();
    for (const word of [/\bbet(s|ting|tor)?\b/, /\bpicks?\b/, /\bedge\b/, /\blocks?\b/])
      expect(text).not.toMatch(word);
  });
});
