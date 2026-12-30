// How much to stake on a price predicted to be worth more than it costs (MS-170, ADR-178). Owner only. Pure.
//
// Half the Kelly share: the stake that grows a bankroll fastest if the value is exactly right, cut in half
// because it is an estimate. The seasons it was tried on are in research/reports/bet-size.md.

import type { Market } from "./domain";
import { americanToDecimal } from "./odds";
import { kelly } from "./pricing";

export const BET_SIZE = {
  kellyFraction: 0.5,
  /** The most of a bankroll on one game's winner, or on its total. */
  maxShare: 0.02,
} as const;

export interface SizedBet {
  eventId: string;
  market: Market;
  selection: string;
  americanPrice: number;
  /** Predicted profit per dollar. */
  value: number;
}

/** A spread and a moneyline both depend on who wins, so they share one stake. A total is separate. */
const riskOf = (b: SizedBet) => `${b.eventId}|${b.market === "totals" ? "total" : "winner"}`;

/** Whole dollars, in fives from $20, so a stake looks like anyone else's. */
const round = (dollars: number) =>
  dollars >= 20 ? 5 * Math.round(dollars / 5) : Math.round(dollars);

/** Each bet's stake in dollars, given everything else standing. Zero means less than 50 cents, or no value. */
export function betSizes(bankroll: number, bets: readonly SizedBet[]): number[] {
  const sides = new Map<string, Set<string>>();
  for (const b of bets)
    sides.set(
      riskOf(b),
      (sides.get(riskOf(b)) ?? new Set()).add(`${b.market}|${b.selection}`), // one side at two books is one bet
    );
  return bets.map((b) => {
    if (!(b.value > 0)) return 0;
    const decimal = americanToDecimal(b.americanPrice);
    const share = kelly((1 + b.value) / decimal, decimal, {
      fraction: BET_SIZE.kellyFraction,
      cap: BET_SIZE.maxShare,
    });
    return round((bankroll * share) / sides.get(riskOf(b))!.size);
  });
}
