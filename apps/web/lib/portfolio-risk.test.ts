import { describe, expect, it } from "vitest";
import {
  bootstrapRisk,
  KELLY_CAP,
  maxDrawdown,
  MIN_WEEKS,
  observedPath,
  quantile,
  seeded,
  sizing,
  SIZING_LEVEL,
} from "./portfolio-risk";
import type { Settlement } from "./portfolio-view";

const WIN = 100 / 110; // −110

/** A synthetic record: `pattern` repeated over weeks, results in units at −110. */
function record(weeks: number, pattern: ("w" | "l" | "p")[]): Settlement[] {
  const out: Settlement[] = [];
  for (let w = 1; w <= weeks; w++)
    pattern.forEach((r, i) =>
      out.push({
        at: `2026-09-${String(w).padStart(2, "0")}T17:${String(i).padStart(2, "0")}:00Z`,
        week: `2026-${w}`,
        units: r === "w" ? WIN : r === "l" ? -1 : 0,
        staked: 1,
      }),
    );
  return out;
}

describe("sizing", () => {
  it("sizes nothing below the evidence bar, whatever the record says", () => {
    const hot = record(10, ["w", "w", "w", "l"]); // 75% at −110
    const s = sizing(hot, 1);
    expect(s.atRecord!).toBeGreaterThan(0);
    expect(s.sized).toBe(0);
    expect(sizing(hot, SIZING_LEVEL).sized).toBe(s.atDefensible);
  });

  it("reads break-even from the prices and shrinks and bounds the hit rate", () => {
    const s = sizing(record(5, ["w", "l", "p"]), 4);
    expect(s.decided).toBe(10);
    expect(s.decimal!).toBeCloseTo(1 + WIN, 12);
    expect(s.breakEven!).toBeCloseTo(110 / 210, 12);
    expect(s.shrunk!).toBeCloseTo(7 / 14, 12);
    expect(s.defensible!).toBeLessThan(0.5);
    expect(s.atDefensible).toBe(0); // a coin flip at −110 is worth nothing
  });

  it("caps the stake and handles a record with no wins", () => {
    expect(sizing(record(20, ["w", "w", "w", "w", "l"]), 4).atRecord).toBe(KELLY_CAP);
    expect(sizing(record(3, ["l"]), 4).shrunk).toBeNull();
  });
});

describe("bootstrap", () => {
  it("is reproducible from its seed", () => {
    const a = seeded(7);
    const b = seeded(7);
    expect([a(), a(), a()]).toEqual([b(), b(), b()]);
    const r = record(8, ["w", "l", "l"]);
    expect(bootstrapRisk(r, 500)).toEqual(bootstrapRisk(r, 500));
  });

  it("needs enough weeks and results", () => {
    expect(bootstrapRisk(record(MIN_WEEKS - 1, Array(10).fill("w")))).toBeNull();
    expect(bootstrapRisk(record(MIN_WEEKS, ["w"]))).toBeNull();
  });

  it("spreads around the observed result with ordered bands", () => {
    const r = bootstrapRisk(record(12, ["w", "l", "w", "l", "l"]), 1000)!;
    expect(r.weeks).toBe(12);
    expect(r.final.p05).toBeLessThanOrEqual(r.final.median);
    expect(r.final.median).toBeLessThanOrEqual(r.final.p95);
    // Every week is identical here, so every resample equals the observed record.
    expect(r.final.median).toBeCloseTo(r.observed, 9);
    expect(r.belowStart).toBe(1);
    expect(r.fan).toHaveLength(12);
    for (const f of r.fan)
      expect(f.p05 <= f.p25 && f.p25 <= f.median && f.median <= f.p75 && f.p75 <= f.p95).toBe(true);
  });

  it("finds a real spread when weeks differ", () => {
    const mixed = [
      ...record(6, ["w", "w", "w"]),
      ...record(6, ["l", "l", "l"]).map((s) => ({ ...s, week: `${s.week}b` })),
    ];
    const r = bootstrapRisk(mixed, 2000)!;
    expect(r.final.p95 - r.final.p05).toBeGreaterThan(5);
    expect(r.belowStart).toBeGreaterThan(0.3);
    expect(r.belowStart).toBeLessThan(0.9);
  });
});

describe("helpers", () => {
  it("drawdown and quantiles", () => {
    expect(maxDrawdown([1, -1, -1, 0.5, -1, 2])).toBe(2.5); // as research/backtest.py
    expect(maxDrawdown([-1, -1])).toBe(2);
    expect(quantile([1, 2, 3, 4], 0.5)).toBe(2.5);
    expect(quantile([5], 0.95)).toBe(5);
  });
});

describe("observed path", () => {
  it("accumulates by played week, in order", () => {
    const r = record(3, ["w", "l"]);
    const path = observedPath(r);
    expect(path).toHaveLength(3);
    expect(path[2]).toBeCloseTo(3 * (WIN - 1), 12);
  });
});
