// The owner's bet log (MS-093, ADR-109). Pure: parsing, grading and totals, no I/O.

import type { NewUserBet, UserBetRow } from "@marketscope/db";
import { decimalAfterFees, MY_BOOK_OPTIONS } from "@marketscope/shared";
import { STRATEGIES } from "./portfolio-view";

/** Market and side in one choice, so an impossible pair can't be picked. */
export const BET_TYPES = [
  { value: "spread:away", label: "Spread: away team" },
  { value: "spread:home", label: "Spread: home team" },
  { value: "moneyline:away", label: "Moneyline: away team" },
  { value: "moneyline:home", label: "Moneyline: home team" },
  { value: "total:over", label: "Total: over" },
  { value: "total:under", label: "Total: under" },
] as const;

export const BET_ERRORS = {
  game: "Choose a game from the list.",
  type: "Choose what you bet on.",
  line: "Spreads and totals need a line in half points, such as -3.5 or 44.",
  price: "Enter American odds of +100 or longer, or -100 or shorter.",
  book: "Choose a book.",
  stake: "Enter a stake above zero, in dollars.",
} as const;
export type BetError = keyof typeof BET_ERRORS;
export const isBetError = (v: unknown): v is BetError =>
  typeof v === "string" && Object.hasOwn(BET_ERRORS, v);

/** Plain decimal only: "", "1e3" and "0x10" are not numbers anyone types into a bet slip. */
function number(form: FormData, name: string): number | null {
  const raw = String(form.get(name) ?? "")
    .trim()
    .replace("−", "-");
  return /^[+-]?\d+(\.\d+)?$/.test(raw) ? Number(raw) : null;
}

export function parseBetForm(form: FormData): { bet: NewUserBet } | { error: BetError } {
  const gameId = String(form.get("game") ?? "");
  if (!gameId) return { error: "game" };
  const type = BET_TYPES.find((t) => t.value === form.get("type"));
  if (!type) return { error: "type" };
  const [market, side] = type.value.split(":") as [NewUserBet["market"], NewUserBet["side"]];

  const line = market === "moneyline" ? null : number(form, "line");
  if (market !== "moneyline") {
    const limit = market === "total" ? 100 : 60;
    if (line === null || !Number.isInteger(line * 2) || Math.abs(line) > limit)
      return { error: "line" };
    if (market === "total" && line <= 0) return { error: "line" };
  }
  const price = number(form, "price");
  if (price === null || !Number.isInteger(price) || Math.abs(price) < 100 || Math.abs(price) > 1e5)
    return { error: "price" };
  const bookId = MY_BOOK_OPTIONS.find((b) => b.id === form.get("book"))?.id;
  if (!bookId) return { error: "book" };
  const stake = number(form, "stake");
  const cents = stake === null ? 0 : Math.round(stake * 100);
  if (cents <= 0 || cents > 1e8) return { error: "stake" };

  return {
    bet: {
      gameId,
      market,
      side,
      line,
      price,
      bookId,
      stake: cents / 100,
      bonusBet: form.get("bonus") === "on",
      strategy: STRATEGIES.find((s) => s.id === form.get("strategy"))?.id ?? null,
    },
  };
}

export interface GradedBet extends UserBetRow {
  result: "win" | "loss" | "push" | null;
  /** Dollars won or lost after exchange fees; null while open. */
  profit: number | null;
  /** Points better than the closing line; null for moneylines, open bets and unknown closes. */
  clv: number | null;
}

export function gradeBet(b: UserBetRow): GradedBet {
  if (b.homeScore === null || b.awayScore === null)
    return { ...b, result: null, profit: null, clv: null };
  const margin = b.homeScore - b.awayScore;
  const points = b.homeScore + b.awayScore;
  const line = b.line ?? 0;
  const v =
    b.side === "over"
      ? points - line
      : b.side === "under"
        ? line - points
        : (b.side === "home" ? margin : -margin) + line;
  const result = v > 0 ? "win" : v === 0 ? "push" : "loss";
  const profit =
    result === "win"
      ? b.stake * (decimalAfterFees(b.bookId, b.price) - 1)
      : result === "loss" && !b.bonusBet
        ? -b.stake
        : 0;

  let clv: number | null = null;
  if (b.market === "total" && b.closeTotal !== null)
    clv = b.side === "over" ? b.closeTotal - line : line - b.closeTotal;
  if (b.market === "spread" && b.closeHomeSpread !== null)
    clv = line - (b.side === "home" ? b.closeHomeSpread : -b.closeHomeSpread);
  return { ...b, result, profit, clv };
}

export interface BetTotals {
  key: string;
  bets: number;
  open: number;
  wins: number;
  losses: number;
  pushes: number;
  /** Settled cash stakes: bonus bets risk none of the owner's money. */
  staked: number;
  /** From cash bets, and separately from bonus bets, so bonuses never look like skill. */
  cashProfit: number;
  bonusProfit: number;
  /** Cash profit over cash staked. */
  roi: number | null;
  meanClv: number | null;
}

export function totals(key: string, bets: readonly GradedBet[]): BetTotals {
  const settled = bets.filter((b) => b.result !== null);
  const sum = (list: readonly GradedBet[], f: (b: GradedBet) => number) =>
    list.reduce((n, b) => n + f(b), 0);
  const cash = settled.filter((b) => !b.bonusBet);
  const staked = sum(cash, (b) => b.stake);
  const cashProfit = sum(cash, (b) => b.profit!);
  const clvs = settled.flatMap((b) => (b.clv === null ? [] : [b.clv]));
  return {
    key,
    bets: bets.length,
    open: bets.length - settled.length,
    wins: settled.filter((b) => b.result === "win").length,
    losses: settled.filter((b) => b.result === "loss").length,
    pushes: settled.filter((b) => b.result === "push").length,
    staked,
    cashProfit,
    bonusProfit: sum(
      settled.filter((b) => b.bonusBet),
      (b) => b.profit!,
    ),
    roi: staked > 0 ? cashProfit / staked : null,
    meanClv: clvs.length ? clvs.reduce((a, b) => a + b, 0) / clvs.length : null,
  };
}

export function groupTotals(
  bets: readonly GradedBet[],
  keyOf: (b: GradedBet) => string,
): BetTotals[] {
  const groups = new Map<string, GradedBet[]>();
  for (const b of bets) groups.set(keyOf(b), [...(groups.get(keyOf(b)) ?? []), b]);
  return [...groups]
    .map(([key, list]) => totals(key, list))
    .sort((a, b) => b.bets - a.bets || a.key.localeCompare(b.key));
}
