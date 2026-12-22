// Two-leg Wong teasers (MS-102, ADR-124): what a ticket pays, and what each book charges. Pure, no I/O.
//
// No odds feed carries teaser prices, so a ticket stores its two legs and the reader picks the price.
// The books' prices below were published by the source named on each row, on the date shown.

import type { PaperTeaserRow } from "@marketscope/db";

/** Prices the page can apply, best first. */
export const TEASER_PRICES = [-110, -115, -120, -125, -130, -135, -140] as const;
export const DEFAULT_TEASER_PRICE = -125;

export function parseTeaserPrice(value: string | undefined): number {
  return TEASER_PRICES.find((p) => String(p) === value) ?? DEFAULT_TEASER_PRICE;
}

export type TicketResult = "win" | "loss" | "push";

/**
 * A ticket's result. One lost leg loses it, even before the other game is played. A push with no loss
 * returns the stake: the published rule at DraftKings, FanDuel and Hard Rock. (The 2016–25 backtest
 * counted a push as a loss, which is stricter.)
 */
export function ticketResult(legs: readonly { result: string | null }[]): TicketResult | null {
  if (legs.some((l) => l.result === "loss")) return "loss";
  if (legs.some((l) => l.result === null)) return null;
  return legs.some((l) => l.result === "push") ? "push" : "win";
}

export const ticketUnits = (result: TicketResult, price: number): number =>
  result === "win" ? (price < 0 ? 100 / -price : price / 100) : result === "push" ? 0 : -1;

/** Leg win rate a two-leg teaser needs at this price. */
export const legBreakEven = (price: number): number =>
  Math.sqrt(1 / (1 + ticketUnits("win", price)));

export interface TicketRecord {
  won: number;
  lost: number;
  refunded: number;
  open: number;
  units: number;
}

export function ticketRecord(tickets: readonly PaperTeaserRow[], price: number): TicketRecord {
  const out = { won: 0, lost: 0, refunded: 0, open: 0, units: 0 };
  for (const t of tickets) {
    const r = ticketResult(t.legs);
    if (r === null) {
      out.open += 1;
      continue;
    }
    out[r === "win" ? "won" : r === "loss" ? "lost" : "refunded"] += 1;
    out.units += ticketUnits(r, price);
  }
  return out;
}

export interface TeaserBook {
  book: string;
  /** Two teams, six points, NFL. Null when the book prices each ticket by its legs. */
  price: number | null;
  detail: string;
  push: string;
  source: string;
  href: string;
}

/** Two-team, six-point NFL teaser prices at books an Arizona bettor can use, best first. */
export const TEASER_BOOKS: readonly TeaserBook[] = [
  {
    book: "Caesars",
    price: -120,
    detail: "Fixed price. Caesars' own guide uses the same price as its example.",
    push: "Not confirmed",
    source: "BettingUSA, June 2026",
    href: "https://www.bettingusa.com/sports/teaser/",
  },
  {
    book: "bet365",
    price: -120,
    detail: "Fixed price, the same for Wong legs. The report is three years old.",
    push: "Not confirmed",
    source: "Sports Handle, November 2023",
    href: "https://sportshandle.com/sportsbooks-dynamic-pricing-teaser-bets/",
  },
  {
    book: "Hard Rock",
    price: -125,
    detail: "Fixed price, from a 2024 comparison.",
    push: "Stake returned (its own help page)",
    source: "Action Network, 2024; Hard Rock, September 2026",
    href: "https://www.hardrock.bet/sportsbook/teaser/",
  },
  {
    book: "BetMGM",
    price: -130,
    detail: "Fixed price.",
    push: "Not confirmed",
    source: "BettingUSA, June 2026",
    href: "https://www.bettingusa.com/sports/teaser/",
  },
  {
    book: "FanDuel",
    price: -134,
    detail: "Fixed price.",
    push: "Stake returned (its Massachusetts rules)",
    source: "BettingUSA, June 2026",
    href: "https://www.bettingusa.com/sports/teaser/",
  },
  {
    book: "DraftKings",
    price: -135,
    detail:
      "From its own Massachusetts rules. Other guides still say −120, so check the app: it is the biggest open question here.",
    push: "Stake returned (its own rules)",
    source: "DraftKings house rules, August 2025",
    href: "https://massgaming.com/wp-content/uploads/DraftKings-House-Rules-8.18.25.pdf",
  },
  {
    book: "BetRivers, Fanatics, theScore",
    price: null,
    detail:
      "Priced by the legs. In 2023 tests, Wong legs cost −136 at BetRivers, −141 at Fanatics and −165 at ESPN BET (now theScore), against −110 or better for other legs.",
    push: "Not confirmed",
    source: "Sports Handle, November 2023",
    href: "https://sportshandle.com/sportsbooks-dynamic-pricing-teaser-bets/",
  },
];
