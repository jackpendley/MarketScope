// The owner's bet log (MS-093, ADR-109). Pure: parsing, grading and totals, no I/O.

import type { LastPinnacleRow, NewUserBet, PropResult, UserBetRow } from "@marketscope/db";
import {
  americanToImpliedProbability,
  convertLine,
  decimalAfterFees,
  devig,
  GOOD_PRICE,
  isScorerProp,
  MY_BOOK_OPTIONS,
  propStat,
  valueAt,
} from "@marketscope/shared";
import { STRATEGIES } from "./portfolio-view";

/** Market and side in one choice, so an impossible pair can't be picked. */
export const BET_TYPES = [
  { value: "spread:away", label: "Spread: away team" },
  { value: "spread:home", label: "Spread: home team" },
  { value: "moneyline:away", label: "Moneyline: away team" },
  { value: "moneyline:home", label: "Moneyline: home team" },
  { value: "total:over", label: "Total: over" },
  { value: "total:under", label: "Total: under" },
  { value: "prop:over", label: "Player prop: over" },
  { value: "prop:under", label: "Player prop: under" },
  { value: "prop:yes", label: "Player prop: touchdown scorer" },
] as const;

export const BET_ERRORS = {
  game: "Choose a game from the list.",
  type: "Choose what you bet on.",
  line: "Spreads, totals and props need a line in half points, such as -3.5 or 44.",
  player: "Props need the player's name.",
  stat: "Choose what the prop counts. A touchdown scorer needs a touchdown choice, and an over or under doesn't.",
  price: "Enter American odds of +100 or longer, or -100 or shorter.",
  book: "Choose a book.",
  stake: "Enter a stake above zero, in dollars.",
  maxStake: "Enter the most the book allowed in dollars, or leave it empty.",
} as const;
export type BetError = keyof typeof BET_ERRORS;

/** Plain decimal only: "", "1e3" and "0x10" are not numbers anyone types into a bet slip. */
function number(form: FormData, name: string): number | null {
  const raw = String(form.get(name) ?? "")
    .trim()
    .replace("−", "-");
  return /^[+-]?\d+(\.\d+)?$/.test(raw) ? Number(raw) : null;
}

/** An amount above zero, to the cent. */
function dollarsIn(form: FormData, name: string): number | null {
  const cents = Math.round((number(form, name) ?? 0) * 100);
  return cents > 0 && cents <= 1e8 ? cents / 100 : null;
}

export function parseBetForm(form: FormData): { bet: NewUserBet } | { error: BetError } {
  const gameId = String(form.get("game") ?? "");
  if (!gameId) return { error: "game" };
  const type = BET_TYPES.find((t) => t.value === form.get("type"));
  if (!type) return { error: "type" };
  const [market, side] = type.value.split(":") as [NewUserBet["market"], NewUserBet["side"]];

  const isProp = market === "prop";
  const player = isProp ? String(form.get("player") ?? "").trim() : null;
  const stat = isProp ? (propStat(String(form.get("stat") ?? ""))?.id ?? null) : null;
  if (isProp) {
    if (!player || player.length > 60 || !/\p{L}/u.test(player)) return { error: "player" };
    if (!stat || isScorerProp(stat) !== (side === "yes")) return { error: "stat" };
  }
  const hasLine = market !== "moneyline" && side !== "yes";
  const line = hasLine ? number(form, "line") : null;
  if (hasLine) {
    const limit = isProp ? 700 : market === "total" ? 100 : 60;
    if (line === null || !Number.isInteger(line * 2) || Math.abs(line) > limit)
      return { error: "line" };
    if (market !== "spread" && line <= 0) return { error: "line" };
  }
  const price = number(form, "price");
  if (price === null || !Number.isInteger(price) || Math.abs(price) < 100 || Math.abs(price) > 1e5)
    return { error: "price" };
  const bookId = MY_BOOK_OPTIONS.find((b) => b.id === form.get("book"))?.id;
  if (!bookId) return { error: "book" };
  const stake = dollarsIn(form, "stake");
  if (stake === null) return { error: "stake" };
  const noted = String(form.get("maxStake") ?? "").trim() !== "";
  const maxStake = noted ? dollarsIn(form, "maxStake") : null;
  if (noted && maxStake === null) return { error: "maxStake" };

  return {
    bet: {
      gameId,
      market,
      side,
      line,
      price,
      bookId,
      stake,
      maxStake,
      bonusBet: form.get("bonus") === "on",
      strategy: STRATEGIES.find((s) => s.id === form.get("strategy"))?.id ?? null,
      player,
      stat,
    },
  };
}

export const PROP_RESULTS = ["win", "loss", "push", "void"] as const satisfies PropResult[];

export interface GradedBet extends UserBetRow {
  /** Void: the player didn't play and the stake came back. */
  result: PropResult | null;
  /** Dollars won or lost after exchange fees; null while open. */
  profit: number | null;
  /**
   * How much better the line taken was than the closing one: points on spreads and totals against the
   * nflverse close, or the stat's own units on props against Pinnacle's last line. Null without a line.
   */
  clv: number | null;
  /** Expected profit per dollar at Pinnacle's last price before kickoff, or null if we didn't see one. */
  closeValue: number | null;
}

const LAST_MARKET = { spread: "spreads", total: "totals", moneyline: "h2h" } as const;

/** What the bet was worth at Pinnacle's last quote, moved to the bet's own line. */
export function gameCloseValue(b: UserBetRow, last: readonly LastPinnacleRow[]): number | null {
  if (b.market === "prop") return null;
  const market = LAST_MARKET[b.market];
  const [first, second] = market === "totals" ? ["OVER", "UNDER"] : ["HOME", "AWAY"];
  const find = (selection: string) =>
    last.find((q) => q.gameId === b.gameId && q.market === market && q.selection === selection);
  const [one, two] = [find(first!), find(second!)];
  if (!one || !two) return null;
  const implied = [one.price, two.price].map(americanToImpliedProbability);
  if (implied[0]! + implied[1]! <= 1) return null;
  const isFirst = b.side === "home" || b.side === "over";
  const line = b.side === "away" && b.line !== null ? -b.line + 0 : b.line;
  if (one.point !== null && line !== null) {
    // The conversion between lines was only checked this far (Addendum AK).
    if (Math.abs(line - one.point) > GOOD_PRICE.maxPointsFromPinnacle) return null;
  }
  const chance = convertLine(market, one.point, devig(implied, "shin")[0]!, line);
  return valueAt(chance, isFirst, decimalAfterFees(b.bookId, b.price));
}

function grade(b: UserBetRow): PropResult | null {
  if (b.market === "prop") return b.typedResult;
  if (b.homeScore === null || b.awayScore === null) return null;
  const margin = b.homeScore - b.awayScore;
  const points = b.homeScore + b.awayScore;
  const line = b.line ?? 0;
  const v =
    b.side === "over"
      ? points - line
      : b.side === "under"
        ? line - points
        : (b.side === "home" ? margin : -margin) + line;
  return v > 0 ? "win" : v === 0 ? "push" : "loss";
}

/** Units of line better than the closing line. */
function lineValue(b: UserBetRow): number | null {
  if (b.line === null) return null;
  if (b.market === "spread")
    return b.closeHomeSpread === null
      ? null
      : b.line - (b.side === "home" ? b.closeHomeSpread : -b.closeHomeSpread);
  const close = b.market === "prop" ? b.closeLine : b.closeTotal;
  if (close === null) return null;
  return b.side === "over" ? close - b.line : b.line - close;
}

export function gradeBet(b: UserBetRow, last: readonly LastPinnacleRow[] = []): GradedBet {
  const result = grade(b);
  const paid = decimalAfterFees(b.bookId, b.price);
  const profit =
    result === null
      ? null
      : result === "win"
        ? b.stake * (paid - 1)
        : result === "loss" && !b.bonusBet
          ? -b.stake
          : 0;
  // A game bet's closing line is only known once the game is final; a prop's is saved before kickoff.
  const clv = result === null && b.market !== "prop" ? null : lineValue(b);
  // A chance at another line doesn't price this bet; the line's own move is shown instead.
  const closeValue =
    b.market !== "prop"
      ? gameCloseValue(b, last)
      : b.closeChance !== null && b.closeLine === b.line
        ? b.closeChance * paid - 1
        : null;
  return { ...b, result, profit, clv, closeValue };
}

export interface BetTotals {
  key: string;
  bets: number;
  open: number;
  wins: number;
  losses: number;
  pushes: number;
  /** Settled cash stakes, without voids: bonus bets risk none of the owner's money. */
  staked: number;
  /** From cash bets, and separately from bonus bets, so bonuses never look like skill. */
  cashProfit: number;
  bonusProfit: number;
  /** Cash profit over cash staked. */
  roi: number | null;
  /** Average line value in points, spreads and totals only: a prop's units would not add up with them. */
  meanClv: number | null;
  /** Average value at Pinnacle's last price, over the bets that have one. */
  meanCloseValue: number | null;
  priced: number;
}

export function totals(key: string, bets: readonly GradedBet[]): BetTotals {
  const settled = bets.filter((b) => b.result !== null);
  const sum = (list: readonly GradedBet[], f: (b: GradedBet) => number) =>
    list.reduce((n, b) => n + f(b), 0);
  const cash = settled.filter((b) => !b.bonusBet && b.result !== "void");
  const staked = sum(cash, (b) => b.stake);
  const cashProfit = sum(cash, (b) => b.profit!);
  const clvs = settled.flatMap((b) => (b.clv === null || b.market === "prop" ? [] : [b.clv]));
  const values = bets.flatMap((b) => (b.closeValue === null ? [] : [b.closeValue]));
  const mean = (x: readonly number[]) =>
    x.length ? x.reduce((a, b) => a + b, 0) / x.length : null;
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
    meanClv: mean(clvs),
    meanCloseValue: mean(values),
    priced: values.length,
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
