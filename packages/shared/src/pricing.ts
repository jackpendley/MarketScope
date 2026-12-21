// Quant core (MS-069): pricing, value, sizing and evidence arithmetic.
//
// The Python twin is research/src/marketscope_research/quant.py. Both are checked against one
// committed fixture, packages/shared/fixtures/pricing-cases.json: the fixture is the contract, so a
// change to either language must keep every case passing in both.
//
// Conventions:
// - `implied` probabilities still contain the margin; `fair` probabilities sum to 1.
// - `decimal` odds return the stake: 1.80 pays 0.80 profit per unit.
// - A prediction-market contract at price c (dollars) has decimal odds 1 / c.
// - Everything here is arithmetic for analysis. Sizing results are hypothetical, never advice.
//
// Invalid inputs throw RangeError, like odds.ts.

export const DEVIG_METHODS = ["multiplicative", "power", "shin"] as const;
export type DevigMethod = (typeof DEVIG_METHODS)[number];

// --- prices and probabilities -------------------------------------------------------------------

/** Hit rate at which a position at `decimal` neither gains nor loses: 1 / d. 1.80 → 0.556. */
export function breakEven(decimal: number): number {
  checkDecimal(decimal);
  return 1 / decimal;
}

/** Decimal odds of a prediction-market contract bought at price c (in dollars): 1 / c. */
export function contractDecimal(price: number): number {
  if (!(price > 0 && price < 1))
    throw new RangeError(`contract price must be in (0, 1), got ${price}`);
  return 1 / price;
}

/** Sum of implied probabilities minus 1, for any complete set of outcomes. */
export function impliedOverround(implied: readonly number[]): number {
  checkImplied(implied);
  return sum(implied) - 1;
}

/**
 * Fair probabilities from a complete set of implied probabilities.
 *
 * - multiplicative: divide by the sum (spreads the margin evenly);
 * - power: raise each to a common k > 1 (puts more of the margin on longshots);
 * - shin: assume a share z of informed money (also loads longshots).
 *
 * Power and Shin need a margin (sum > 1) and throw otherwise.
 */
export function devig(implied: readonly number[], method: DevigMethod): number[] {
  checkImplied(implied);
  const total = sum(implied);
  if (method === "multiplicative") return implied.map((q) => q / total);
  if (total <= 1) {
    throw new RangeError(`${method} devig needs a margin (sum of implied > 1), got ${total}`);
  }
  if (method === "power") {
    const k = powerK(implied);
    return implied.map((q) => q ** k);
  }
  if (method === "shin") {
    const z = shinZ(implied);
    return implied.map((q) => shinP(z, q, total));
  }
  throw new RangeError(`unknown devig method: ${String(method)}`);
}

/** The power method's common exponent k: Σ qᵢᵏ = 1 (1 when there is no margin). */
export function powerK(implied: readonly number[]): number {
  if (sum(implied) <= 1) return 1;
  return bisect((k) => sum(implied.map((q) => q ** k)) - 1, 1, 50);
}

/** Shin's informed-money share z: the Shin probabilities sum to 1 (0 when there is no margin). */
export function shinZ(implied: readonly number[]): number {
  const total = sum(implied);
  if (total <= 1) return 0;
  return bisect((z) => sum(implied.map((q) => shinP(z, q, total))) - 1, 0, 0.999);
}

function shinP(z: number, q: number, total: number): number {
  return (Math.sqrt(z * z + (4 * (1 - z) * q * q) / total) - z) / (2 * (1 - z));
}

// --- value and sizing ---------------------------------------------------------------------------

/** Expected profit per unit staked: p·d − 1. */
export function expectedValue(p: number, decimal: number): number {
  checkProbability(p);
  checkDecimal(decimal);
  return p * decimal - 1;
}

export interface KellyOptions {
  /** Share of full Kelly to stake, in (0, 1]. Professionals use 0.25–0.5. Default 1. */
  fraction?: number;
  /** Largest share of bankroll on one position, in (0, 1]. Default 1. */
  cap?: number;
}

/**
 * Growth-optimal share of bankroll, (p·d − 1)/(d − 1), never negative, times `fraction`, then
 * capped. For a YES contract at price c use contractDecimal(c), which gives (p − c)/(1 − c); for NO
 * use 1 − p and contractDecimal(1 − c). It assumes p is exact: size to the edge you can defend.
 */
export function kelly(p: number, decimal: number, options: KellyOptions = {}): number {
  const { fraction = 1, cap = 1 } = options;
  checkProbability(p);
  checkDecimal(decimal);
  if (!(fraction > 0 && fraction <= 1 && cap > 0 && cap <= 1)) {
    throw new RangeError("fraction and cap must be in (0, 1]");
  }
  const full = Math.max(0, (p * decimal - 1) / (decimal - 1));
  return Math.min(full * fraction, cap);
}

/** Posterior mean hit rate under a Beta(a, b) prior: shrinks small samples toward the middle. */
export function betaMean(wins: number, losses: number, priorA = 2, priorB = 2): number {
  if (wins < 0 || losses < 0 || priorA <= 0 || priorB <= 0) {
    throw new RangeError("counts must be >= 0 and the prior positive");
  }
  return (wins + priorA) / (wins + losses + priorA + priorB);
}

/** (1 + R)^(365/days) − 1: compares edges that tie money up for different lengths of time. */
export function annualizedReturn(periodReturn: number, days: number): number {
  if (!(days > 0) || !(periodReturn > -1))
    throw new RangeError("days must be > 0 and the return > -1");
  return (1 + periodReturn) ** (365 / days) - 1;
}

/** Price CLV: d_entry / d_close − 1. Positive when the price shortened after entry. */
export function closingPriceRatio(decimalEntry: number, decimalClose: number): number {
  checkDecimal(decimalEntry);
  checkDecimal(decimalClose);
  return decimalEntry / decimalClose - 1;
}

// --- structures ---------------------------------------------------------------------------------

/** Share of stake the price keeps on a combination of independent legs: 1 − Π(p_k·d_k). */
export function comboMarginKept(
  probabilities: readonly number[],
  decimals: readonly number[],
): number {
  if (probabilities.length !== decimals.length || probabilities.length === 0) {
    throw new RangeError("one probability per leg, at least one leg");
  }
  let product = 1;
  probabilities.forEach((p, i) => {
    const d = decimals[i]!;
    checkProbability(p);
    checkDecimal(d);
    product *= p * d;
  });
  return 1 - product;
}

/**
 * A = Σ 1/dᵢ over the best quote for every outcome. Below 1, a split stake returns more than it
 * costs whatever happens: before fills, limits and delays, which is where such gaps usually die.
 */
export function lockSum(decimals: readonly number[]): number {
  if (decimals.length < 2) throw new RangeError("a lock needs at least two outcomes");
  decimals.forEach(checkDecimal);
  return sum(decimals.map((d) => 1 / d));
}

/** 1/A − 1 per unit split in proportion to 1/dᵢ (negative when there is no lock). */
export function lockedReturn(decimals: readonly number[]): number {
  return 1 / lockSum(decimals) - 1;
}

/**
 * Probability of landing in the middle at which one unit on each side breaks even. Both sides win
 * in the middle; outside it one wins and one loses. With unequal prices the worse one-sided result
 * is used, so the answer is conservative (exact for equal prices).
 */
export function middleBreakEven(decimalA: number, decimalB: number): number {
  checkDecimal(decimalA);
  checkDecimal(decimalB);
  const both = decimalA - 1 + (decimalB - 1);
  const one = Math.min(decimalA, decimalB) - 2;
  if (one >= 0) return 0;
  return -one / (both - one);
}

// --- scoring and evidence -----------------------------------------------------------------------

export function brier(forecasts: readonly number[], outcomes: readonly number[]): number {
  checkPairs(forecasts, outcomes);
  return sum(forecasts.map((f, i) => (f - outcomes[i]!) ** 2)) / forecasts.length;
}

export function logLoss(forecasts: readonly number[], outcomes: readonly number[]): number {
  checkPairs(forecasts, outcomes);
  if (forecasts.some((f) => !(f > 0 && f < 1))) {
    throw new RangeError("log loss needs forecasts strictly between 0 and 1");
  }
  return (
    -sum(
      forecasts.map((f, i) => outcomes[i]! * Math.log(f) + (1 - outcomes[i]!) * Math.log(1 - f)),
    ) / forecasts.length
  );
}

/** 1 − model/reference: above 0 beats the reference (the market), below 0 trails it. */
export function brierSkill(modelBrier: number, referenceBrier: number): number {
  if (!(referenceBrier > 0)) throw new RangeError("reference Brier must be positive");
  return 1 - modelBrier / referenceBrier;
}

export function tStat(mean: number, sd: number, n: number): number {
  if (!(sd > 0) || n < 2) throw new RangeError("sd must be > 0 and n >= 2");
  return mean / (sd / Math.sqrt(n));
}

/** Independent positions needed for a one-sided test at z to detect a mean edge: (z·sd/edge)². */
export function tradesNeeded(edge: number, sd: number, z = 2.33): number {
  if (!(edge > 0 && sd > 0 && z > 0)) throw new RangeError("edge, sd and z must be positive");
  return ((z * sd) / edge) ** 2;
}

/** Two-sided 5% critical value and the 80%-power quantile of the standard normal. */
export const Z_95 = 1.959963984540054;
export const Z_POWER_80 = 0.8416212335729143;

/** Standard error implied by a symmetric 95% interval: (high − low) / (2·1.96). */
export function standardErrorFromInterval(low: number, high: number, z = Z_95): number {
  if (!(high > low) || !(z > 0)) throw new RangeError("need high > low and z > 0");
  return (high - low) / (2 * z);
}

/** Smallest true effect a test with this standard error detects with 80% power (two-sided 5%). */
export function minimumDetectableEffect(se: number, zAlpha = Z_95, zPower = Z_POWER_80): number {
  if (!(se > 0)) throw new RangeError("standard error must be positive");
  return (zAlpha + zPower) * se;
}

/**
 * How many times larger the sample must be to detect `effect` with 80% power, assuming the
 * standard error shrinks with the square root of the sample: ((z_α + z_β)·se / effect)².
 */
export function sampleMultiplier(
  se: number,
  effect: number,
  zAlpha = Z_95,
  zPower = Z_POWER_80,
): number {
  if (!(effect > 0)) throw new RangeError("effect must be positive");
  return (minimumDetectableEffect(se, zAlpha, zPower) / effect) ** 2;
}

/**
 * Wilson score lower bound of a hit rate: the rate you can defend from `wins` in `n`, rather than
 * the rate you observed. z = 1.96 gives a two-sided 95% interval's lower end.
 */
export function wilsonLower(wins: number, n: number, z = Z_95): number {
  if (!(n > 0) || wins < 0 || wins > n) throw new RangeError("need 0 <= wins <= n and n > 0");
  const p = wins / n;
  const z2 = z * z;
  const centre = p + z2 / (2 * n);
  const spread = z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n));
  return (centre - spread) / (1 + z2 / n);
}

// --- helpers ------------------------------------------------------------------------------------

const sum = (xs: readonly number[]) => xs.reduce((a, b) => a + b, 0);

/** Root of a monotone function on [lo, hi] by bisection, to machine precision. */
function bisect(f: (x: number) => number, lo: number, hi: number): number {
  let flo = f(lo);
  if (flo === 0) return lo;
  if (Math.sign(flo) === Math.sign(f(hi))) throw new RangeError("no root in the bracket");
  for (let i = 0; i < 200 && hi - lo > 1e-15; i++) {
    const mid = (lo + hi) / 2;
    const fm = f(mid);
    if (fm === 0) return mid;
    if (Math.sign(fm) === Math.sign(flo)) {
      lo = mid;
      flo = fm;
    } else {
      hi = mid;
    }
  }
  return (lo + hi) / 2;
}

function checkProbability(p: number): void {
  if (!(p >= 0 && p <= 1)) throw new RangeError(`probability must be in [0, 1], got ${p}`);
}

function checkDecimal(d: number): void {
  if (!(Number.isFinite(d) && d > 1))
    throw new RangeError(`decimal odds must be finite and > 1, got ${d}`);
}

function checkImplied(q: readonly number[]): void {
  if (q.length < 2) throw new RangeError("need at least two outcomes");
  if (q.some((x) => !(x > 0 && x < 1))) {
    throw new RangeError("implied probabilities must be strictly between 0 and 1");
  }
}

function checkPairs(forecasts: readonly number[], outcomes: readonly number[]): void {
  if (forecasts.length !== outcomes.length || forecasts.length === 0) {
    throw new RangeError("one outcome per forecast, at least one");
  }
  if (outcomes.some((o) => o !== 0 && o !== 1)) throw new RangeError("outcomes must be 0 or 1");
}
