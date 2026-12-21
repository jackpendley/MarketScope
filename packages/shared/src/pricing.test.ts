import { describe, expect, it } from "vitest";
import contract from "../fixtures/pricing-cases.json";
import { americanToDecimal } from "./odds";
import {
  annualizedReturn,
  betaMean,
  breakEven,
  brier,
  brierSkill,
  closingPriceRatio,
  comboMarginKept,
  contractDecimal,
  DEVIG_METHODS,
  devig,
  expectedValue,
  impliedOverround,
  kelly,
  lockedReturn,
  lockSum,
  logLoss,
  middleBreakEven,
  minimumDetectableEffect,
  powerK,
  sampleMultiplier,
  shinZ,
  standardErrorFromInterval,
  tradesNeeded,
  tStat,
  wilsonLower,
} from "./pricing";

type Case = {
  id: string;
  fn: string;
  args: unknown[];
  options?: { fraction?: number; cap?: number };
  value: number | number[];
  published?: number | number[];
  tolerance?: number;
};

// The fixture names functions as quant.py does; this maps them to their TypeScript twins.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const FUNCTIONS: Record<string, (...args: any[]) => number | number[]> = {
  american_to_decimal: americanToDecimal,
  break_even: breakEven,
  overround: impliedOverround,
  devig,
  power_k: powerK,
  shin_z: shinZ,
  expected_value: expectedValue,
  kelly,
  beta_mean: betaMean,
  annualized_return: annualizedReturn,
  closing_price_ratio: closingPriceRatio,
  combo_margin_kept: comboMarginKept,
  lock_sum: lockSum,
  locked_return: lockedReturn,
  middle_break_even: middleBreakEven,
  brier,
  log_loss: logLoss,
  brier_skill: brierSkill,
  t_stat: tStat,
  trades_needed: tradesNeeded,
  standard_error_from_interval: standardErrorFromInterval,
  minimum_detectable_effect: minimumDetectableEffect,
  sample_multiplier: sampleMultiplier,
  wilson_lower: wilsonLower,
};

const cases = contract.cases as Case[];
const asList = (x: number | number[]) => (Array.isArray(x) ? x : [x]);
const run = (c: Case) => {
  const f = FUNCTIONS[c.fn];
  if (!f) throw new Error(`no TypeScript twin for ${c.fn}`);
  return c.options ? f(...c.args, c.options) : f(...c.args);
};

describe("pricing parity with quant.py (fixtures/pricing-cases.json)", () => {
  it("covers every function in the contract", () => {
    expect(new Set(cases.map((c) => c.fn))).toEqual(new Set(Object.keys(FUNCTIONS)));
  });

  it.each(cases.map((c) => [c.id, c] as const))("%s reproduces Python's value", (_id, c) => {
    const got = asList(run(c));
    const want = asList(c.value);
    expect(got).toHaveLength(want.length);
    got.forEach((g, i) => expect(Math.abs(g - want[i]!)).toBeLessThan(1e-9));
  });

  it.each(cases.filter((c) => c.published !== undefined).map((c) => [c.id, c] as const))(
    "%s matches the published example",
    (_id, c) => {
      const got = asList(run(c));
      asList(c.published!).forEach((p, i) =>
        expect(Math.abs(got[i]! - p)).toBeLessThanOrEqual(c.tolerance!),
      );
    },
  );
});

const SETS = [
  [americanToDecimal(-110), americanToDecimal(-110)],
  [americanToDecimal(-400), americanToDecimal(310)],
  [1.85, 3.75, 4.2],
  [2.1, 3.4, 3.9, 9.5],
].map((ds) => ds.map((d) => 1 / d));

describe("devig", () => {
  it.each(DEVIG_METHODS.flatMap((m) => SETS.map((s) => [m, s] as const)))(
    "%s gives probabilities that sum to 1 (%j)",
    (method, implied) => {
      const fair = devig(implied, method);
      expect(fair.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 12);
      fair.forEach((p, i) => expect(p).toBeLessThan(implied[i]!));
    },
  );

  it("power and Shin leave the favourite more of its probability than multiplicative", () => {
    const implied = SETS[1]!; // −400 / +310
    const [mult] = devig(implied, "multiplicative");
    expect(devig(implied, "power")[0]!).toBeGreaterThan(mult!);
    expect(devig(implied, "shin")[0]!).toBeGreaterThan(mult!);
  });

  it("is symmetric for equal prices", () => {
    DEVIG_METHODS.forEach((m) =>
      expect(devig(SETS[0]!, m)).toEqual([0.5, 0.5].map((x) => expect.closeTo(x, 12))),
    );
  });

  it("refuses power and Shin without a margin, and bad inputs", () => {
    expect(() => devig([0.5, 0.45], "shin")).toThrow(RangeError);
    expect(() => devig([0.5, 0.45], "power")).toThrow(RangeError);
    expect(devig([0.5, 0.45], "multiplicative")[0]).toBeCloseTo(0.5 / 0.95, 12);
    expect(() => devig([0.5], "multiplicative")).toThrow(RangeError);
    expect(() => devig([0.5, 1.2], "multiplicative")).toThrow(RangeError);
  });
});

describe("kelly", () => {
  it("is zero at or below break-even and grows with p", () => {
    const d = americanToDecimal(-110);
    expect(kelly(breakEven(d), d)).toBeCloseTo(0, 12);
    expect(kelly(0.4, d)).toBe(0);
    expect(kelly(0.56, d)).toBeGreaterThan(kelly(0.54, d));
  });

  it("scales by the fraction and stops at the cap", () => {
    expect(kelly(0.6, 2, { fraction: 0.5 })).toBeCloseTo(0.1, 12);
    expect(kelly(0.6, 2, { fraction: 0.5, cap: 0.05 })).toBe(0.05);
  });

  it("gives the prediction-market forms through contractDecimal", () => {
    expect(kelly(0.48, contractDecimal(0.4))).toBeCloseTo((0.48 - 0.4) / (1 - 0.4), 12);
    expect(kelly(1 - 0.3, contractDecimal(1 - 0.4))).toBeCloseTo((0.4 - 0.3) / 0.4, 12);
  });

  it("rejects bad options and inputs", () => {
    expect(() => kelly(0.6, 2, { fraction: 0 })).toThrow(RangeError);
    expect(() => kelly(0.6, 2, { cap: 1.5 })).toThrow(RangeError);
    expect(() => kelly(1.2, 2)).toThrow(RangeError);
    expect(() => kelly(0.6, 1)).toThrow(RangeError);
    expect(() => contractDecimal(1)).toThrow(RangeError);
  });
});

describe("structures and evidence", () => {
  it("a lock sum below 1 is the same as a positive locked return", () => {
    for (const ds of [
      [1.96, 2.14],
      [1.91, 1.91],
      [2.5, 3.6, 3.1],
    ]) {
      expect(lockSum(ds) < 1).toBe(lockedReturn(ds) > 0);
    }
  });

  it("middle break-even is 0 when both sides already profit alone", () => {
    expect(middleBreakEven(2.1, 2.2)).toBe(0);
  });

  it("brier skill is 0 against itself and trades needed falls with the square of the edge", () => {
    expect(brierSkill(0.25, 0.25)).toBe(0);
    expect(tradesNeeded(0.02, 0.45) / tradesNeeded(0.04, 0.45)).toBeCloseTo(4, 12);
  });

  it("rejects bad scoring inputs", () => {
    expect(() => brier([0.5], [2])).toThrow(RangeError);
    expect(() => logLoss([1], [1])).toThrow(RangeError);
    expect(() => tStat(1, 0, 10)).toThrow(RangeError);
    expect(() => comboMarginKept([0.5], [])).toThrow(RangeError);
  });
});
