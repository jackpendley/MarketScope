// The /methods calculator (MS-072, ADR-096): pure functions from what the reader typed to what the
// shared quant core says. Educational: it takes only numbers the reader enters, never a quote from
// the board or a signal, and its wording never recommends a bet.

import {
  americanToDecimal,
  breakEven,
  comboMarginKept,
  DEVIG_METHODS,
  devig,
  expectedValue,
  impliedOverround,
  isValidAmericanOdds,
  kelly,
  middleBreakEven,
  tradesNeeded,
  type DevigMethod,
} from "@marketscope/shared";

export type Result<T> = { ok: true; value: T } | { ok: false; error: string };
const fail = (error: string): { ok: false; error: string } => ({ ok: false, error });

/** An American price as typed ("+105", "-110", "105"), or null. */
export function parseAmerican(text: string): number | null {
  const t = text.trim().replace(/^\+/, "").replace("−", "-");
  if (!/^-?\d+(\.\d+)?$/.test(t)) return null;
  const v = Number(t);
  return isValidAmericanOdds(v) ? v : null;
}

/** A percentage as typed ("55", "55.5%") as a fraction, or null outside (min, max). */
export function parsePercent(text: string, min = 0, max = 100): number | null {
  const t = text.trim().replace(/%$/, "");
  if (!/^-?\d+(\.\d+)?$/.test(t)) return null;
  const v = Number(t);
  return v > min && v < max ? v / 100 : null;
}

function parseCount(text: string, min: number, max: number): number | null {
  const t = text.trim();
  if (!/^\d+$/.test(t)) return null;
  const v = Number(t);
  return v >= min && v <= max ? v : null;
}

export const METHOD_LABELS: Record<DevigMethod, string> = {
  multiplicative: "Proportional",
  power: "Power",
  shin: "Shin",
};

export interface Quote {
  decimals: number[];
  implied: number[];
  breakEvens: number[];
  overround: number;
  fair: { method: DevigMethod; probabilities: number[] }[];
}

/** Step 1, price to probability: every side's break-even, the margin, and the three devig methods. */
export function quote(prices: readonly string[]): Result<Quote> {
  const filled = prices.filter((p) => p.trim() !== "");
  if (filled.length < 2) return fail("Enter every side of one market: two prices, or three.");
  const american = filled.map(parseAmerican);
  if (american.some((a) => a === null))
    return fail("Prices are American odds: −110, +105, 150 (at least 100 either way).");
  const decimals = american.map((a) => americanToDecimal(a!));
  const implied = decimals.map((d) => 1 / d);
  const overround = impliedOverround(implied);
  if (!(overround > 0))
    return fail(
      "These prices carry no margin (they sum to 100% or less), so there is no vig to remove. Across books that is a lock, which the structure section measures.",
    );
  return {
    ok: true,
    value: {
      decimals,
      implied,
      breakEvens: decimals.map(breakEven),
      overround,
      fair: DEVIG_METHODS.map((method) => ({ method, probabilities: devig(implied, method) })),
    },
  };
}

export interface Value {
  decimal: number;
  breakEven: number;
  /** Expected return per unit at the reader's probability, and at that probability less their error. */
  ev: number;
  evCautious: number;
  kelly: { label: string; fraction: number; atP: number; atCautious: number }[];
  cap: number;
}

export const KELLY_FRACTIONS = [
  { label: "Full Kelly", fraction: 1 },
  { label: "Half Kelly", fraction: 0.5 },
  { label: "Quarter Kelly", fraction: 0.25 },
] as const;

/** Steps 3 and 5: expected value and the Kelly stake, at p and at p less the model's error. */
export function value(input: {
  price: string;
  probability: string;
  error: string;
  cap: string;
}): Result<Value> {
  const american = parseAmerican(input.price);
  if (american === null) return fail("Price: American odds such as −110 or +150.");
  const p = parsePercent(input.probability);
  if (p === null) return fail("Your probability: a percentage between 0 and 100.");
  const err = input.error.trim() === "" ? 0 : parsePercent(input.error, -1e-9, 50);
  if (err === null) return fail("Model error: percentage points, from 0 to under 50.");
  const cap = parsePercent(input.cap, 0, 100.000001);
  if (cap === null) return fail("Cap: a percentage of the bankroll, above 0 and at most 100.");
  const decimal = americanToDecimal(american);
  const cautious = Math.max(p - err, 1e-9);
  return {
    ok: true,
    value: {
      decimal,
      breakEven: breakEven(decimal),
      ev: expectedValue(p, decimal),
      evCautious: expectedValue(cautious, decimal),
      kelly: KELLY_FRACTIONS.map(({ label, fraction }) => ({
        label,
        fraction,
        atP: kelly(p, decimal, { fraction, cap }),
        atCautious: kelly(cautious, decimal, { fraction, cap }),
      })),
      cap,
    },
  };
}

export interface Proof {
  /** Standard deviation of one unit's result at this price. */
  sd: number;
  trades: number;
  z: number;
}

export const CONFIDENCE = { "95": 1.645, "99": 2.326 } as const;
export type Confidence = keyof typeof CONFIDENCE;

/**
 * Step 4: independent positions needed before an average edge this size stands out from luck
 * (one-sided). The result of one unit at decimal d is d − 1 or −1, so its spread is d·√(q(1−q)),
 * taken at the break-even rate q.
 */
export function proof(input: {
  edge: string;
  price: string;
  confidence: Confidence;
}): Result<Proof> {
  const american = parseAmerican(input.price);
  if (american === null) return fail("Price: American odds such as −110 or +150.");
  const edge = parsePercent(input.edge, 0, 100);
  if (edge === null) return fail("Edge: expected return per unit, as a percentage above 0.");
  const decimal = americanToDecimal(american);
  const q = breakEven(decimal);
  const sd = decimal * Math.sqrt(q * (1 - q));
  const z = CONFIDENCE[input.confidence];
  return { ok: true, value: { sd, trades: tradesNeeded(edge, sd, z), z } };
}

export interface Structure {
  combo: { legs: number; kept: number; perLegFair: number } | null;
  middle: number | null;
}

/** Parlay margin compounding, and the hit rate a middle needs. */
export function structure(input: {
  legs: string;
  legPrice: string;
  legFair: string;
  middleA: string;
  middleB: string;
}): Result<Structure> {
  const legs = parseCount(input.legs, 1, 12);
  const legPrice = parseAmerican(input.legPrice);
  const legFair = parsePercent(input.legFair);
  if (legs === null) return fail("Legs: a whole number from 1 to 12.");
  if (legPrice === null) return fail("Leg price: American odds such as −110.");
  if (legFair === null) return fail("Fair chance per leg: a percentage between 0 and 100.");
  const a = parseAmerican(input.middleA);
  const b = parseAmerican(input.middleB);
  if (a === null || b === null) return fail("Middle: both prices as American odds.");
  const d = americanToDecimal(legPrice);
  return {
    ok: true,
    value: {
      combo: {
        legs,
        perLegFair: legFair,
        kept: comboMarginKept(Array(legs).fill(legFair), Array(legs).fill(d)),
      },
      middle: middleBreakEven(americanToDecimal(a), americanToDecimal(b)),
    },
  };
}
