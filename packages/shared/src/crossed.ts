// Crossed prices (MS-174, ADR-182, Addendum BM): a price at one of Jack's books so far from Pinnacle's that
// betting it and Pinnacle's opposite side would lock in a profit. The same rule as research/…/crossed.py, on one
// per-event answer. Not proven yet: nothing here suggests a stake. Pure, no I/O.

import { z } from "zod";
import { LIVE_BOOKS } from "./bookmakers";
import { americanToDecimal } from "./odds";
import { lockedReturn } from "./pricing";
import {
  eventPrices,
  pinnaclePropIn,
  playerKey,
  PROP_STATS,
  type EventPrice,
  type PropSide,
} from "./props";

export const CROSSED = {
  /** Anything up to this is break-even: the study's stored prices were rounded. */
  zero: 1e-6,
  /** A larger locked profit is more likely a mistake. */
  most: 0.06,
  /** Decimal odds, −200 to +400. */
  shortest: 1.5,
  longest: 5,
  freshMinutes: 20,
  /** Shown beside a crossed price when two of Jack's own books would lock in this much. */
  worthBothSides: 0.01,
} as const;

/** The five books of the registered test, by feed. */
export const CROSSED_BOOKS: readonly { id: string; feed: string }[] = LIVE_BOOKS.filter(
  (b) => b.tested,
);

/** The study's 16 markets. */
export const CROSSED_MARKETS: readonly { market: string; label: string; kind: Kind }[] = [
  ...PROP_STATS.filter((s) => s.id !== "first_td").map((s) => ({
    market: s.market,
    label: s.label,
    kind: "player" as const,
  })),
  { market: "player_reception_longest", label: "Longest reception", kind: "player" },
  { market: "team_totals", label: "Team total", kind: "team" },
  { market: "alternate_spreads", label: "Spread", kind: "spread" },
  { market: "alternate_totals", label: "Total", kind: "game" },
  { market: "spreads_h1", label: "First-half spread", kind: "spread" },
  { market: "totals_h1", label: "First-half total", kind: "game" },
  { market: "h2h_h1", label: "First-half moneyline", kind: "game" },
];
type Kind = "player" | "team" | "spread" | "game";
const KINDS = new Map(CROSSED_MARKETS.map((m) => [m.market, m.kind]));

/** Names the books spell differently, from the 2023–24 study (props_v2.ALIASES). */
const ALIASES: Readonly<Record<string, string>> = {
  "kenneth gainwell": "kenny gainwell",
  "chigoziem okonkwo": "chig okonkwo",
  "joshua palmer": "josh palmer",
  "gabriel davis": "gabe davis",
  "josh dobbs": "joshua dobbs",
  "michael woods": "mike woods",
  "drew ogletree": "andrew ogletree",
  "mitch trubisky": "mitchell trubisky",
};
const nameKey = (name: string) => {
  const key = playerKey(name);
  return ALIASES[key] ?? key;
};

const teams = z.object({ home_team: z.string(), away_team: z.string() });

interface Offer extends EventPrice {
  /** Same bet, either side: market, player or team, and line in the home team's terms. */
  bet: string;
  /** Over, yes or home. */
  first: boolean;
  decimal: number;
}

export interface OtherSide {
  bookId: string;
  americanPrice: number;
  /** Per unit staked on both sides together. */
  locked: number;
}

export interface CrossedPrice {
  market: string;
  /** The player or team as the book spells it. Null for the game itself. */
  who: string | null;
  /** "Over", "Under", "Yes", "No" or a team's full name. */
  outcome: string;
  /** As the book posts it. */
  line: number | null;
  bookId: string;
  americanPrice: number;
  /** Pinnacle's price on the other side. */
  oppositePrice: number;
  /** What both bets together would lock in, per unit. */
  locked: number;
  /** The price's average return at Pinnacle's own chance, without its margin. Null if it posts one side only. */
  value: number | null;
  /** When the feed last read the older of the two prices. */
  updatedAt: string;
  /** The best opposite price at another of the five books, if both would lock in 1% or more. */
  otherSide: OtherSide | null;
}

/** Stable for one bet at one book, for keeping when it was first seen. */
export const crossedKey = (
  c: Pick<CrossedPrice, "market" | "who" | "outcome" | "line" | "bookId">,
) => [c.market, c.who === null ? "" : nameKey(c.who), c.outcome, c.line ?? "", c.bookId].join("|");

function offers(payload: unknown, now: string): Offer[] {
  const game = teams.safeParse(payload);
  if (!game.success) return [];
  const { home_team: home, away_team: away } = game.data;
  const sides = new Map([
    ["Over", true],
    ["Yes", true],
    [home, true],
    ["Under", false],
    ["No", false],
    [away, false],
  ]);
  const seen = new Set<string>();
  return eventPrices(payload).flatMap((p) => {
    const kind = KINDS.get(p.market);
    const first = sides.get(p.outcome);
    if (!kind || first === undefined) return [];
    if (kind !== "game" && kind !== "spread" && p.who === null) return [];
    if (p.updatedAt === null) return [];
    if (Date.parse(now) - Date.parse(p.updatedAt) > CROSSED.freshMinutes * 60_000) return [];
    const who = kind === "player" ? nameKey(p.who!) : kind === "team" ? p.who! : "";
    // Home −3.5 and away +3.5 are one bet. `+ 0` turns −0 into 0.
    const line = (kind === "spread" && !first ? -(p.line ?? 0) : (p.line ?? 0)) + 0;
    const bet = `${p.market}|${who}|${line}`;
    // A feed now and then lists one line twice at two prices: the first counts, as in the study.
    const once = `${p.book}|${bet}|${first}`;
    if (seen.has(once)) return [];
    seen.add(once);
    return [{ ...p, bet, first, decimal: americanToDecimal(p.americanPrice) }];
  });
}

/** Pinnacle's chance of this offer's side: its fitted split for touchdowns, an even split of the margin elsewhere. */
function chance(all: readonly Offer[], o: Offer): number | null {
  const pair = (first: boolean) =>
    all.find((x) => x.book === "pinnacle" && x.bet === o.bet && x.first === first);
  const [mine, other] = [pair(o.first), pair(!o.first)];
  if (!mine || !other) return null;
  const stat = PROP_STATS.find((s) => s.market === o.market);
  if (stat && o.who !== null && o.outcome !== "No") {
    const side = o.outcome.toLowerCase() as PropSide;
    const prices = [mine, other].map((p) => ({ ...p, player: o.who! }));
    return (
      pinnaclePropIn(prices, { player: o.who, stat: stat.id, side, line: o.line })?.chance ?? null
    );
  }
  const [a, b] = [1 / mine.decimal, 1 / other.decimal];
  return a + b > 1 ? 0.5 + (a - b) / 2 : null;
}

/**
 * Every crossed price in one per-event answer, once per player or team, market and side: the largest locked
 * profit, then the book's name in the study's order, then the lower line. `now`: when the answer arrived.
 */
export function crossedPrices(payload: unknown, now: string): CrossedPrice[] {
  const all = offers(payload, now);
  const books = new Map(CROSSED_BOOKS.map((b) => [b.feed, b.id]));
  const pinnacle = new Map(
    all.filter((o) => o.book === "pinnacle").map((o) => [`${o.bet}|${o.first}`, o]),
  );
  const found = all.flatMap((o) => {
    const opposite = pinnacle.get(`${o.bet}|${!o.first}`);
    if (!books.has(o.book) || !opposite) return [];
    if (o.decimal < CROSSED.shortest - 1e-9 || o.decimal > CROSSED.longest + 1e-9) return [];
    const locked = lockedReturn([o.decimal, opposite.decimal]);
    return locked > CROSSED.zero && locked <= CROSSED.most ? [{ o, opposite, locked }] : [];
  });
  found.sort(
    (a, b) =>
      b.locked - a.locked ||
      (a.o.book < b.o.book ? -1 : a.o.book > b.o.book ? 1 : 0) ||
      homeLine(a.o) - homeLine(b.o),
  );
  const once = new Set<string>();
  return found.flatMap(({ o, opposite, locked }) => {
    const [market, who] = o.bet.split("|");
    const key = `${market}|${who}|${o.first}`;
    if (once.has(key)) return [];
    once.add(key);
    const p = chance(all, o);
    const others = all
      .filter((x) => x.bet === o.bet && x.first !== o.first && x.book !== o.book)
      .flatMap((x) => {
        const bookId = books.get(x.book);
        if (!bookId) return [];
        const both = lockedReturn([o.decimal, x.decimal]);
        const ok = both >= CROSSED.worthBothSides && both <= CROSSED.most;
        return ok ? [{ bookId, americanPrice: x.americanPrice, locked: both }] : [];
      })
      .sort((a, b) => b.locked - a.locked);
    return [
      {
        market: o.market,
        who: o.who,
        outcome: o.outcome,
        line: o.line,
        bookId: books.get(o.book)!,
        americanPrice: o.americanPrice,
        oppositePrice: opposite.americanPrice,
        locked,
        value: p === null ? null : p * o.decimal - 1,
        updatedAt: o.updatedAt! < opposite.updatedAt! ? o.updatedAt! : opposite.updatedAt!,
        otherSide: others[0] ?? null,
      },
    ];
  });
}

const homeLine = (o: Offer) => Number(o.bet.slice(o.bet.lastIndexOf("|") + 1));

/**
 * When to check a game, in minutes before kickoff: every 4 hours from 48 hours out, every 2 from 24, every 30
 * minutes from 6 hours and every 15 from 90 minutes. Includes the six looks of the study. Newest last.
 */
export const CROSSED_LOOKS: readonly number[] = [
  ...every(48 * 60, 24 * 60, 240),
  ...every(24 * 60, 6 * 60, 120),
  ...every(6 * 60, 90, 30),
  ...every(90, 0, 15),
];

/** From `from` down to just above `above`. */
function every(from: number, above: number, step: number): number[] {
  return Array.from({ length: (from - above) / step }, (_, i) => from - i * step);
}

/** The look a game is due now, or null when it starts more than 48 hours from now or has started. */
export function dueLook(kickoff: string, now: number): number | null {
  const lead = (Date.parse(kickoff) - now) / 60_000;
  return lead <= 0 ? null : (CROSSED_LOOKS.findLast((look) => look >= lead) ?? null);
}

/** Minutes until any of these games is due its next look, or null when none has one left. */
export function minutesToNextLook(kickoffs: readonly string[], now: number): number | null {
  const waits = kickoffs.flatMap((k) => {
    const lead = (Date.parse(k) - now) / 60_000;
    const next = CROSSED_LOOKS.find((look) => look < lead);
    return next === undefined ? [] : [lead - next];
  });
  return waits.length === 0 ? null : Math.min(...waits);
}

/** Longer than this since the last look and nobody knows whether a price stood: one and a half planned waits. */
export function crossedGapMinutes(look: number): number {
  const before = CROSSED_LOOKS[CROSSED_LOOKS.indexOf(look) - 1] ?? look;
  return 1.5 * (before - look);
}
