import { americanToDecimal } from "./odds";

/**
 * ProphetX's taker fee per contract is 0.025 · p · (1 − p) on straight orders placed from 2026-12-09
 * (its fee schedule v1.1, ADR-193). Before that it kept 2% of net winnings, which is what the studies
 * of earlier prices use (research/exchanges.py).
 */
const PROPHETX_FEE = 0.025;
/** Kalshi's taker fee per contract is 0.07 · p · (1 − p) (Addendum K). */
const KALSHI_FEE = 0.07;
const TAKER_FEE: Readonly<Record<string, number>> = { kalshi: KALSHI_FEE, prophetx: PROPHETX_FEE };

/**
 * Decimal odds after the exchange's fee; sportsbooks charge none beyond their price. Assumes the
 * quoted price is before fees: The Odds API doesn't say, and the other way round would flatter
 * exchanges.
 */
export function decimalAfterFees(bookId: string, american: number): number {
  const decimal = americanToDecimal(american);
  const fee = TAKER_FEE[bookId];
  if (fee === undefined) return decimal;
  const price = 1 / decimal;
  return 1 / (price + fee * price * (1 - price));
}

export const FEE_NOTES: Readonly<Record<string, string>> = {
  kalshi: "taker fee of 7% × price × (1 − price) per contract",
  prophetx: "taker fee of 2.5% × price × (1 − price) per contract",
};
