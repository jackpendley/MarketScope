import { americanToDecimal } from "./odds";

/** Share of net winnings ProphetX keeps (Addendum K; also in research/exchanges.py). */
const PROPHETX_FEE = 0.02;
/** Kalshi's taker fee per contract is 0.07 · p · (1 − p) (Addendum K). */
const KALSHI_FEE = 0.07;

/**
 * Decimal odds after the exchange's fee; sportsbooks charge none beyond their price. Assumes the
 * quoted price is before fees: The Odds API doesn't say, and the other way round would flatter
 * exchanges.
 */
export function decimalAfterFees(bookId: string, american: number): number {
  const decimal = americanToDecimal(american);
  if (bookId === "prophetx") return 1 + (decimal - 1) * (1 - PROPHETX_FEE);
  if (bookId === "kalshi") {
    const price = 1 / decimal;
    return 1 / (price + KALSHI_FEE * price * (1 - price));
  }
  return decimal;
}

export const FEE_NOTES: Readonly<Record<string, string>> = {
  kalshi: "taker fee of 7% × price × (1 − price) per contract",
  prophetx: "2% of net winnings",
};
