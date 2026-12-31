// The boost finder (MS-163, ADR-171): which bet a DraftKings or FanDuel profit boost is worth the most on.
// Pure arithmetic and ranking, no I/O.
//
// A profit boost of b multiplies what a bet wins, never the stake. At stake S, decimal odds d and a chance p:
//   won  = S(d − 1) + min(b·S(d − 1), cap)      cap: the offer's limit on extra winnings, if it has one
//   lost = S
//   average = p · won − (1 − p) · lost
//
// The chance comes only from Pinnacle's own two-sided price at the same exact line. Touchdown chances are
// then lowered by 4%, because the finder's choices scored that much less often on past seasons.

import { z } from "zod";
import { SELECTIONS_BY_MARKET, type NormalizedQuote, type Selection } from "./domain";
import { formatPoint } from "./format";
import { americanToDecimal, americanToImpliedProbability, decimalToAmerican } from "./odds";
import { devig } from "./pricing";
import { pinnaclePropIn, playerKey, PROP_STATS, type PropPrice, type PropStat } from "./props";

export const BOOST_BOOKS = {
  draftkings: { name: "DraftKings", assumedMaxStake: 50 },
  fanduel: { name: "FanDuel", assumedMaxStake: 25 },
} as const;
export type BoostBook = keyof typeof BOOST_BOOKS;

export const LINE_MARKETS = { moneyline: "h2h", spread: "spreads", total: "totals" } as const;
export type LineMarket = keyof typeof LINE_MARKETS;
export type BoostMarket = LineMarket | PropStat;
export const BOOST_MARKETS = [
  ...(Object.keys(LINE_MARKETS) as LineMarket[]),
  ...PROP_STATS.map((s) => s.id),
] as const;
const isLine = (m: BoostMarket): m is LineMarket => m in LINE_MARKETS;

/** Pinnacle no longer posts both sides of these, so there is no fair price to rank them by. */
export const UNPRICED_MARKETS: ReadonlySet<BoostMarket> = new Set(["first_td"]);
/** What "any bet" looks at. Yardage costs a credit per game and stat, so it is only checked on request. */
export const DEFAULT_MARKETS: readonly BoostMarket[] = [
  "moneyline",
  "spread",
  "total",
  "anytime_td",
];
export const YARDAGE_MARKETS: readonly BoostMarket[] = [
  "receptions",
  "receiving_yards",
  "rushing_yards",
  "passing_yards",
];

export const BOOST_RULE = {
  /** Keeps extreme longshots out: they have the highest average and almost never win. */
  minChance: 0.1,
  /** An unboosted price this much better than fair is more likely an error, and books void those. */
  maxEdge: 0.1,
  maxTouchdownEdge: 0.2,
  /**
   * The finder's top touchdown choices scored 0.96 times as often as Pinnacle's fair chance said on 2023–24
   * (Addendum BI, research/reports/boost-touchdowns.md): the biggest gaps are partly errors in that chance.
   */
  touchdownScale: 0.96,
  /** Pinnacle pairs with a wider margin say little about the chance. */
  maxMargin: 0.15,
  /** Both books' prices must have been updated this recently when they were fetched. */
  freshMinutes: 20,
  /** No stake is shown on a price older than this (ADR-108). */
  stakeMinutes: 30,
  /** Legs of a parlay when the offer doesn't say. */
  assumedLegs: 2,
} as const;

const american = z
  .number()
  .int()
  .refine(
    (x) => Math.abs(x) >= 100 && Math.abs(x) <= 100_000,
    "American odds, such as -200 or 150",
  );

export const boostSchema = z.strictObject({
  /** Anything unique among the boosts given together. */
  id: z.string().min(1).max(80),
  book: z.enum(Object.keys(BOOST_BOOKS) as [BoostBook, ...BoostBook[]]),
  title: z.string().max(200).default(""),
  /** single: a single bet may use it. parlay: legs from different games. sgp: legs from one game. */
  kind: z.enum(["single", "parlay", "sgp"]).default("single"),
  /** Extra winnings in percent: 25 for a 25% boost. */
  percent: z.number().positive().max(300),
  /** Null when the offer doesn't say; the book's usual maximum is then assumed. */
  maxStake: z.number().positive().max(10_000).nullable().default(null),
  /** The most the boost may add to a win, in dollars. */
  maxExtra: z.number().positive().max(1_000_000).nullable().default(null),
  /** The longest favorite the whole bet may be: -200 allows +100 and doesn't allow -250. */
  minOdds: american.nullable().default(null),
  minLegs: z.number().int().min(2).max(12).nullable().default(null),
  /** The same for each leg of a parlay. */
  minLegOdds: american.nullable().default(null),
  /** Empty: any bet. */
  markets: z
    .array(z.enum(BOOST_MARKETS as [BoostMarket, ...BoostMarket[]]))
    .max(20)
    .default([]),
  /** Teams whose games qualify. Empty: any game. */
  games: z.array(z.string().min(2).max(60)).max(40).default([]),
  /** Teams the bet itself must be on. */
  teams: z.array(z.string().min(2).max(60)).max(40).default([]),
  /** Players the bet must be on. */
  players: z.array(z.string().min(2).max(60)).max(40).default([]),
  /** The one day its games are played, in Eastern time (2027-01-03). Null: any day. */
  gameDay: z.iso.date().nullable().default(null),
  /** When the bet must be placed by. */
  expiresAt: z.iso.datetime({ offset: true }).nullable().default(null),
});
export type Boost = z.infer<typeof boostSchema>;

/** One side of one market at the boost's book, with the fair chance from Pinnacle at the same exact line. */
export interface BoostLeg {
  book: BoostBook;
  eventId: string;
  homeTeam: string;
  awayTeam: string;
  kickoff: string;
  market: BoostMarket;
  /** Null for game lines. */
  player: string | null;
  side: "home" | "away" | "over" | "under" | "yes";
  /** As this side sees it. Null for moneylines and touchdown scorers. */
  line: number | null;
  price: number;
  chance: number;
  /** When the older of the two prices was last updated. */
  pricedAt: string;
}

export interface BoostGame {
  eventId: string;
  homeTeam: string;
  awayTeam: string;
  kickoff: string;
}

export interface GamePrices extends BoostGame {
  lines: readonly NormalizedQuote[];
  props: readonly PropPrice[];
  /** When the answer with the props arrived. Line quotes carry their own. */
  propsSeenAt: string | null;
}

const freshEnough = (updatedAt: string | null, seenAt: string | null): updatedAt is string =>
  updatedAt !== null &&
  seenAt !== null &&
  Date.parse(seenAt) - Date.parse(updatedAt) <= BOOST_RULE.freshMinutes * 60_000;
const older = (a: string, b: string) => (Date.parse(a) < Date.parse(b) ? a : b);
const BOOK_IDS = Object.keys(BOOST_BOOKS) as BoostBook[];

/** Every price at DraftKings and FanDuel that Pinnacle also prices, both sides, at the same exact line. */
export function valuedLegs(prices: GamePrices): BoostLeg[] {
  const { lines, props, propsSeenAt, ...game } = prices;
  return [...lineLegs(game, lines), ...propLegs(game, props, propsSeenAt)];
}

function lineLegs(game: BoostGame, quotes: readonly NormalizedQuote[]): BoostLeg[] {
  const legs: BoostLeg[] = [];
  const get = (book: string, market: NormalizedQuote["market"], selection: Selection) =>
    quotes.find(
      (q) =>
        q.bookmakerKey === book && q.market === market && q.selection === selection && !q.isLive,
    );
  for (const [market, key] of Object.entries(LINE_MARKETS) as [
    LineMarket,
    keyof typeof SELECTIONS_BY_MARKET,
  ][]) {
    const sides = SELECTIONS_BY_MARKET[key];
    const sharp = sides.map((s) => get("pinnacle", key, s));
    const [a, b] = sharp;
    if (!a || !b || !freshEnough(a.bookmakerUpdatedAt, a.observedAt)) continue;
    const implied = [a, b].map((q) => americanToImpliedProbability(q.americanPrice));
    const margin = implied[0]! + implied[1]! - 1;
    if (margin <= 0 || margin > BOOST_RULE.maxMargin) continue;
    const fair = devig(implied, "shin");
    for (const book of BOOK_IDS) {
      sides.forEach((selection, i) => {
        const q = get(book, key, selection);
        if (!q || q.point !== sharp[i]!.point) return;
        if (!freshEnough(q.bookmakerUpdatedAt, q.observedAt)) return;
        legs.push({
          book,
          ...game,
          market,
          player: null,
          side: selection.toLowerCase() as BoostLeg["side"],
          line: q.point,
          price: q.americanPrice,
          chance: fair[i]!,
          pricedAt: older(q.bookmakerUpdatedAt, a.bookmakerUpdatedAt!),
        });
      });
    }
  }
  return legs;
}

function propLegs(
  game: BoostGame,
  prices: readonly PropPrice[],
  seenAt: string | null,
): BoostLeg[] {
  const usable = withoutNamesakes(prices);
  const legs: BoostLeg[] = [];
  for (const q of usable) {
    const book = BOOK_IDS.find((b) => b === q.book);
    const stat = PROP_STATS.find((s) => s.market === q.market);
    const side = q.outcome.toLowerCase();
    if (!book || !stat || !freshEnough(q.updatedAt, seenAt)) continue;
    if (side !== "over" && side !== "under" && side !== "yes") continue;
    if (!Number.isInteger(q.americanPrice) || Math.abs(q.americanPrice) < 100) continue;
    const close = pinnaclePropIn(
      usable,
      { player: q.player, stat: stat.id, side, line: q.line },
      BOOST_RULE.maxMargin,
    );
    if (!close || close.line !== q.line) continue;
    const sharpAt = usable.find((p) => p.book === "pinnacle" && p.market === q.market)!.updatedAt;
    if (!freshEnough(sharpAt, seenAt)) continue;
    legs.push({
      book,
      ...game,
      market: stat.id,
      player: q.player,
      side,
      line: q.line,
      price: q.americanPrice,
      chance: close.chance * (stat.id === "anytime_td" ? BOOST_RULE.touchdownScale : 1),
      pricedAt: older(q.updatedAt, sharpAt),
    });
  }
  return legs;
}

/** Two players of one name in a game can't be told apart, so neither is used. */
function withoutNamesakes(prices: readonly PropPrice[]): PropPrice[] {
  const id = (p: PropPrice) => [p.book, p.market, p.outcome, p.line, playerKey(p.player)].join("|");
  const seen = new Map<string, number>();
  for (const p of prices) seen.set(id(p), (seen.get(id(p)) ?? 0) + 1);
  return prices.filter((p) => seen.get(id(p)) === 1);
}

// --- one boost, one bet ---------------------------------------------------------------------------

export const stakeOf = (b: Boost) => b.maxStake ?? BOOST_BOOKS[b.book].assumedMaxStake;
export const legsOf = (b: Boost) =>
  b.kind === "single" ? 1 : (b.minLegs ?? BOOST_RULE.assumedLegs);

/** What a bet makes if it wins with a boost. `boost`: 0.25 for 25%. `cap`: the most it may add, in dollars. */
export function boostedWin(stake: number, decimal: number, boost: number, cap: number | null) {
  const plain = stake * (decimal - 1);
  return plain + Math.min(plain * boost, cap ?? Infinity);
}

/** Whether a price meets an offer's minimum odds: +100 meets −200, −250 doesn't. */
export const meetsMinimum = (americanPrice: number, minimum: number | null): boolean =>
  minimum === null || americanToDecimal(americanPrice) >= americanToDecimal(minimum) - 1e-9;

/** The lowest whole American price that pays at least `decimal`. */
export function americanAtLeast(decimal: number): number {
  return decimal >= 2
    ? Math.ceil(100 * (decimal - 1) - 1e-9)
    : -Math.floor(100 / (decimal - 1) + 1e-9);
}

export interface BoostBet {
  legs: BoostLeg[];
  /** Before the boost. For a parlay, the legs' prices multiplied. */
  price: number;
  /** What the boost turns that price into, after any limit on extra winnings. */
  boostedPrice: number;
  chance: number;
  stake: number;
  /** Average profit in dollars. Any one bet makes `win` or loses `stake`. */
  average: number;
  win: number;
  /** The lowest price (before the boost) at which the average isn't negative and the offer still applies. */
  worstPrice: number;
  pricedAt: string;
}

function toBet(boost: Boost, legs: BoostLeg[]): BoostBet {
  const stake = stakeOf(boost);
  const decimal = legs.reduce((d, l) => d * americanToDecimal(l.price), 1);
  const chance = legs.reduce((p, l) => p * l.chance, 1);
  const share = boost.percent / 100;
  const win = boostedWin(stake, decimal, share, boost.maxExtra);
  // Break-even: the boosted win per dollar equals (1 − p) / p.
  const need = (1 - chance) / chance;
  const extra = boost.maxExtra === null ? Infinity : boost.maxExtra / stake;
  const breakEven = 1 + Math.max(need / (1 + share), need - extra);
  const minimum = boost.minOdds === null ? 1 : americanToDecimal(boost.minOdds);
  return {
    legs,
    price: legs.length === 1 ? legs[0]!.price : decimalToAmerican(decimal),
    boostedPrice: decimalToAmerican(1 + win / stake),
    chance,
    stake,
    average: chance * win - (1 - chance) * stake,
    win,
    worstPrice: americanAtLeast(Math.max(breakEven, minimum)),
    pricedAt: legs.map((l) => l.pricedAt).reduce(older),
  };
}

const lastWord = (s: string) => s.trim().toLowerCase().split(/\s+/).at(-1)!;
/** "Lions", "DET Lions" and "Detroit Lions" are one team. */
export const sameTeam = (written: string, team: string) => lastWord(written) === lastWord(team);
const easternDay = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" });

/** Whether a boost may be used on a game that hasn't started. */
export function gameQualifies(
  boost: Pick<Boost, "games" | "teams" | "gameDay">,
  game: BoostGame,
  now: Date,
): boolean {
  const has = (names: readonly string[]) =>
    names.length === 0 ||
    names.some((n) => sameTeam(n, game.homeTeam) || sameTeam(n, game.awayTeam));
  return (
    Date.parse(game.kickoff) > now.getTime() &&
    (boost.gameDay === null || easternDay.format(new Date(game.kickoff)) === boost.gameDay) &&
    has(boost.games) &&
    has(boost.teams)
  );
}

export const isExpired = (boost: Pick<Boost, "expiresAt">, now: Date) =>
  boost.expiresAt !== null && Date.parse(boost.expiresAt) <= now.getTime();

/** The markets to price for a boost, or none when nothing it allows can be valued. */
export function marketsFor(boost: Boost, yardage: boolean): BoostMarket[] {
  if (boost.kind === "sgp") return [];
  const wanted = boost.markets.length
    ? boost.markets
    : [...DEFAULT_MARKETS, ...(yardage ? YARDAGE_MARKETS : [])];
  return wanted.filter((m) => !UNPRICED_MARKETS.has(m));
}

function legQualifies(boost: Boost, leg: BoostLeg, now: Date): boolean {
  if (leg.book !== boost.book || !gameQualifies(boost, leg, now)) return false;
  if (boost.markets.length > 0 && !boost.markets.includes(leg.market)) return false;
  if (boost.players.length > 0) {
    const who = leg.player && playerKey(leg.player);
    if (!boost.players.some((p) => playerKey(p) === who)) return false;
  }
  // The feed doesn't say which team a player is on: the page asks the reader to check that.
  if (boost.teams.length > 0 && isLine(leg.market)) {
    const team = leg.side === "home" ? leg.homeTeam : leg.side === "away" ? leg.awayTeam : null;
    if (!team || !boost.teams.some((t) => sameTeam(t, team))) return false;
  }
  const most = isScorer(leg) ? BOOST_RULE.maxTouchdownEdge : BOOST_RULE.maxEdge;
  if (leg.chance * americanToDecimal(leg.price) - 1 > most) return false;
  return boost.kind === "single" || meetsMinimum(leg.price, boost.minLegOdds);
}
const isScorer = (leg: BoostLeg) => leg.side === "yes";

/** "Lions -3.5", "Over 47.5", "Sam Smith over 60.5 receiving yards", "Sam Smith anytime touchdown". */
export function legText(l: BoostLeg): string {
  if (l.player) {
    const stat = PROP_STATS.find((s) => s.id === l.market)!.label.toLowerCase();
    return l.line === null ? `${l.player} ${stat}` : `${l.player} ${l.side} ${l.line} ${stat}`;
  }
  if (l.market === "total") return `${l.side === "over" ? "Over" : "Under"} ${l.line}`;
  const team = (l.side === "home" ? l.homeTeam : l.awayTeam).split(" ").at(-1)!;
  return l.market === "moneyline" ? `${team} to win` : `${team} ${formatPoint(l.line, "spreads")}`;
}

/**
 * One result can't back two boosts: a player's stat, a game's winner (moneyline and spread together) and a
 * game's total each count once.
 */
export const slotOf = (l: BoostLeg) =>
  resultOf(
    l.eventId,
    l.player ? `${l.market}:${playerKey(l.player)}` : l.market === "total" ? "total" : "winner",
  );
export const resultOf = (eventId: string, result: string) => `${eventId}|${result}`;

function singles(boost: Boost, legs: readonly BoostLeg[]): BoostBet[] {
  const best = new Map<string, BoostBet>();
  for (const leg of legs) {
    if (leg.chance < BOOST_RULE.minChance || !meetsMinimum(leg.price, boost.minOdds)) continue;
    const bet = toBet(boost, [leg]);
    const slot = slotOf(leg);
    if (bet.average > (best.get(slot)?.average ?? -Infinity)) best.set(slot, bet);
  }
  return [...best.values()].sort((a, b) => b.average - a.average);
}

/**
 * The best parlays of exactly `count` legs, one per game, so the legs' chances can be multiplied.
 *
 * At a given chance, the better parlay is the one that pays more. So this walks the games once, keeping for
 * each number of legs the best-paying combination in every narrow band of chance (2% wide).
 */
function parlays(boost: Boost, legs: readonly BoostLeg[], count: number): BoostBet[] {
  interface Part {
    legs: BoostLeg[];
    chance: number;
    decimal: number;
  }
  const best: Map<number, Part>[] = Array.from(
    { length: count + 1 },
    () => new Map<number, Part>(),
  );
  best[0]!.set(0, { legs: [], chance: 1, decimal: 1 });
  for (const eventId of new Set(legs.map((l) => l.eventId))) {
    const game = legs.filter((l) => l.eventId === eventId);
    for (let k = count; k >= 1; k--) {
      for (const part of [...best[k - 1]!.values()]) {
        for (const leg of game) {
          const chance = part.chance * leg.chance;
          if (chance < BOOST_RULE.minChance) continue;
          const decimal = part.decimal * americanToDecimal(leg.price);
          const band = Math.round(Math.log(chance) / 0.02);
          const now = best[k]!.get(band);
          if (!now || chance * decimal > now.chance * now.decimal)
            best[k]!.set(band, { legs: [...part.legs, leg], chance, decimal });
        }
      }
    }
  }
  return [...best[count]!.values()]
    .map((p) => toBet(boost, p.legs))
    .filter((b) => meetsMinimum(b.price, boost.minOdds))
    .sort((a, b) => b.average - a.average);
}

// --- several boosts -------------------------------------------------------------------------------

export interface BoostResult {
  boost: Boost;
  /** bet: use `best`. none: nothing is worth it. unvalued: this offer can't be priced. expired. */
  status: "bet" | "none" | "unvalued" | "expired";
  reason: string | null;
  /** With status none, the least bad bet if there was one. */
  best: BoostBet | null;
  next: BoostBet[];
}

const NEXT = 4;

/**
 * The best bet for each boost, no result used twice. Single bets are assigned together so their total average
 * is the highest possible; parlays then take their legs from what is left.
 */
export function rankBoosts(
  boosts: readonly Boost[],
  legs: readonly BoostLeg[],
  now: Date,
): BoostResult[] {
  const found = new Map<Boost, BoostBet[]>();
  const results = new Map<Boost, BoostResult>();
  const qualified = new Map<Boost, BoostLeg[]>();
  const finish = (
    boost: Boost,
    status: BoostResult["status"],
    reason: string | null = null,
    best: BoostBet | null = null,
    next: BoostBet[] = [],
  ) => results.set(boost, { boost, status, reason, best, next });

  for (const boost of boosts) {
    if (isExpired(boost, now)) finish(boost, "expired", "This boost has expired.");
    else if (boost.kind === "sgp")
      finish(
        boost,
        "unvalued",
        "Build the parlay in the app with this boost on, then check its price under “Same-game slip check”.",
      );
    else if (marketsFor(boost, true).length === 0)
      finish(
        boost,
        "unvalued",
        "Pinnacle doesn't post both sides of this market, so there is no fair price.",
      );
    else {
      const usable = legs.filter((l) => legQualifies(boost, l, now));
      qualified.set(boost, usable);
      if (boost.kind === "single") found.set(boost, singles(boost, usable));
    }
  }

  const single = [...found.keys()];
  const slots = [
    ...new Set([...found.values()].flatMap((bets) => bets.map((b) => slotOf(b.legs[0]!)))),
  ];
  const column = new Map(slots.map((s, i) => [s, i]));
  const bySlot = single.map((boost) => {
    const row = new Array<BoostBet | null>(slots.length).fill(null);
    for (const bet of found.get(boost)!) row[column.get(slotOf(bet.legs[0]!))!] = bet;
    return row;
  });
  const chosen = assign(bySlot.map((row) => row.map((bet) => Math.max(0, bet?.average ?? 0))));
  const used = new Set<string>();
  const picked = new Map<Boost, BoostBet>();
  single.forEach((boost, i) => {
    const bet = chosen[i] === null ? null : bySlot[i]![chosen[i]!]!;
    if (!bet || bet.average <= 0) return;
    picked.set(boost, bet);
    used.add(slotOf(bet.legs[0]!));
  });

  // The parlay with the most to gain chooses first.
  const free = (bet: BoostBet) => bet.legs.every((l) => !used.has(slotOf(l)));
  const search = (boost: Boost) =>
    parlays(
      boost,
      qualified.get(boost)!.filter((l) => !used.has(slotOf(l))),
      legsOf(boost),
    );
  const waiting = [...qualified.keys()].filter((b) => b.kind === "parlay");
  while (waiting.length > 0) {
    const options = waiting.map((boost) => ({ boost, bets: search(boost) }));
    options.sort((a, b) => (b.bets[0]?.average ?? -Infinity) - (a.bets[0]?.average ?? -Infinity));
    const { boost, bets } = options[0]!;
    waiting.splice(waiting.indexOf(boost), 1);
    found.set(boost, bets);
    if (!bets[0] || bets[0].average <= 0) continue;
    picked.set(boost, bets[0]);
    for (const leg of bets[0].legs) used.add(slotOf(leg));
  }

  for (const [boost, bets] of found) {
    const best = picked.get(boost);
    const others = bets.filter((b) => b !== best && free(b));
    if (best) finish(boost, "bet", null, best, others.filter((b) => b.average > 0).slice(0, NEXT));
    else if (others[0] && others[0].average <= 0)
      finish(
        boost,
        "none",
        "No bet is worth it: every one loses on average, even with the boost.",
        others[0],
      );
    else if (bets.length > 0)
      finish(boost, "none", "Every bet worth making is already used for another boost.");
    else finish(boost, "none", nothing(boost, qualified.get(boost)!, legs, now));
  }
  return boosts.map((b) => results.get(b)!);
}

function nothing(boost: Boost, usable: readonly BoostLeg[], legs: readonly BoostLeg[], now: Date) {
  const games = new Set(usable.map((l) => l.eventId)).size;
  if (boost.kind === "parlay" && games > 0 && games < legsOf(boost))
    return `It needs legs from ${legsOf(boost)} different games, and only ${games} had usable prices.`;
  if (usable.length > 0)
    return `Nothing meets the offer's minimum odds with at least a ${100 * BOOST_RULE.minChance}% chance.`;
  if (!legs.some((l) => l.book === boost.book && gameQualifies(boost, l, now)))
    return "No prices yet for a game this boost allows. Pinnacle posts player prices about a day ahead.";
  return "No price this boost allows also has a fair price from Pinnacle at the same exact line.";
}

/**
 * Gives each row at most one column, no column twice, for the highest total. Null: the row is better off with
 * nothing. This is the Hungarian method; each row also has a private column worth zero.
 */
export function assign(values: readonly (readonly number[])[]): (number | null)[] {
  const rows = values.length;
  const real = values[0]?.length ?? 0;
  const cols = real + rows;
  const cost = (r: number, c: number) => (c < real ? -values[r]![c]! : c === real + r ? 0 : 1e9);
  const u = new Array<number>(rows + 1).fill(0);
  const v = new Array<number>(cols + 1).fill(0);
  const owner = new Array<number>(cols + 1).fill(0);
  for (let r = 1; r <= rows; r++) {
    owner[0] = r;
    let at = 0;
    const from = new Array<number>(cols + 1).fill(0);
    const least = new Array<number>(cols + 1).fill(Infinity);
    const done = new Array<boolean>(cols + 1).fill(false);
    do {
      done[at] = true;
      const row = owner[at]!;
      let step = Infinity;
      let to = 0;
      for (let c = 1; c <= cols; c++) {
        if (done[c]) continue;
        const reduced = cost(row - 1, c - 1) - u[row]! - v[c]!;
        if (reduced < least[c]!) {
          least[c] = reduced;
          from[c] = at;
        }
        if (least[c]! < step) {
          step = least[c]!;
          to = c;
        }
      }
      for (let c = 0; c <= cols; c++) {
        if (done[c]) {
          u[owner[c]!]! += step;
          v[c]! -= step;
        } else least[c]! -= step;
      }
      at = to;
    } while (owner[at] !== 0);
    while (at !== 0) {
      owner[at] = owner[from[at]!]!;
      at = from[at]!;
    }
  }
  const result = new Array<number | null>(rows).fill(null);
  for (let c = 1; c <= real; c++) if (owner[c]) result[owner[c]! - 1] = c - 1;
  return result;
}
