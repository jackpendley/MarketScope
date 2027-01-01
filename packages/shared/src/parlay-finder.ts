// Which 1 to 4 bets in different games a profit boost is worth the most on (MS-177, ADR-185). Owner only. Pure.
//
// The legs' chances come from leg-chances.ts, never from a price's plain gap to Pinnacle. A push drops a leg out:
// the rest pays as a shorter parlay, and the boost is counted only if that still meets the offer.

import {
  BOOST_BOOKS,
  BOOST_RULE,
  gameQualifies,
  isExpired,
  LINE_MARKETS,
  meetsMinimum,
  resultOf,
  sameTeam,
  type Boost,
  type BoostBook,
  type BoostGame,
} from "./boosts";
import { LIVE_BOOKS } from "./bookmakers";
import { decimalAfterFees } from "./fees";
import type { LegChance } from "./leg-chances";
import { americanToDecimal, decimalToAmerican } from "./odds";

export const MAX_PARLAY_LEGS = 4;
/** When the offer doesn't say and the book has no usual maximum here. */
const ASSUMED_STAKE = 25;

/** A saved boost, at any book with live prices. */
export type ParlayOffer = Omit<Boost, "book"> & { book: string };
export type ParlayLeg = Omit<LegChance, "closeValue" | "ruleValue"> & BoostGame;

export interface ParlayChoice {
  legs: ParlayLeg[];
  /** Before the boost. */
  price: number;
  /** After it, and after any limit on extra winnings. */
  boostedPrice: number;
  /** The chance that the bet makes money. */
  chance: number;
  stake: number;
  win: number;
  /** Average profit, in dollars and per dollar staked. */
  average: number;
  averageShare: number;
  /** One standard deviation of the profit, in dollars. */
  swing: number;
  /** False when the offer needs more legs than this. */
  allowed: boolean;
  pricedAt: string;
}

export interface ParlayResult {
  /** The best set for each number of legs that has one, fewest first. */
  choices: ParlayChoice[];
  /** The allowed choice with the highest average, if any makes money on average. */
  best: ParlayChoice | null;
  /** A shorter choice that would average more than `best`, if the offer allowed it. */
  shorterIsBetter: ParlayChoice | null;
  /** Legs left out because a price is more than 30 minutes old. */
  stale: number;
  /** Why there is no best choice. */
  reason: string | null;
}

/** Pushed legs aside, what is left of a parlay: its chance, its price, and how many legs. */
interface State {
  p: number;
  decimal: number;
  legs: number;
}

const older = (a: string, b: string) => (Date.parse(a) < Date.parse(b) ? a : b);
const decimalOf = (l: ParlayLeg) => decimalAfterFees(l.bookId, l.americanPrice);
const fewest = (o: ParlayOffer) =>
  o.kind === "single" ? 1 : (o.minLegs ?? BOOST_RULE.assumedLegs);

/** One game's finished states times one more leg. */
function extend(states: readonly State[], win: number, push: number, decimal: number): State[] {
  const next = states.map((s) => ({
    p: s.p * win,
    decimal: s.decimal * decimal,
    legs: s.legs + 1,
  }));
  if (push > 0) for (const s of states) next.push({ ...s, p: s.p * push });
  return next;
}

interface Terms {
  boost: number;
  cap: number;
  /** Lowest decimal price that earns the boost, and the fewest legs. */
  minimum: number;
  minLegs: number;
}

function profit(s: State, stake: number, t: Terms): number {
  const plain = stake * (s.decimal - 1);
  const boosted = s.legs >= t.minLegs && s.decimal >= t.minimum - 1e-9;
  return boosted ? plain + Math.min(plain * t.boost, t.cap) : plain;
}

function average(states: readonly State[], stake: number, t: Terms): number {
  let paid = 0;
  let kept = 0;
  for (const s of states) {
    paid += s.p * profit(s, stake, t);
    kept += s.p;
  }
  return paid - (1 - kept) * stake;
}

/** The most the offer allows, or less when a limit on extra winnings makes the last dollars lose on average. */
function bestStake(states: readonly State[], most: number, t: Terms): number {
  const full = most * (states[0]!.decimal - 1) * t.boost;
  if (full <= t.cap) return most;
  const less = Math.max(1, Math.floor((most * t.cap) / full));
  return less < most && average(states, less, t) > average(states, most, t) ? less : most;
}

function allows(offer: ParlayOffer, leg: ParlayLeg, now: Date): boolean {
  if (leg.bookId !== offer.book || !gameQualifies(offer, leg, now)) return false;
  if (offer.markets.length && !offer.markets.some((m) => LINES[m] === leg.market)) return false;
  if (offer.players.length) return false; // game lines only
  if (offer.teams.length) {
    const team =
      leg.selection === "HOME" ? leg.homeTeam : leg.selection === "AWAY" ? leg.awayTeam : null;
    if (!team || !offer.teams.some((t) => sameTeam(t, team))) return false;
  }
  return meetsMinimum(leg.americanPrice, offer.minLegOdds);
}
const LINES: Partial<Record<string, string>> = LINE_MARKETS;

/** A game's winner (moneyline or spread) or its total: one result, which two boosts shouldn't both back. */
const slot = (l: ParlayLeg) => resultOf(l.eventId, l.market === "totals" ? "total" : "winner");

/**
 * The best parlays for several offers, no result used by two of them. The offer with the most to gain chooses
 * first. `taken`: results other boosts already use, as `slotOf` names them.
 */
export function findParlaysForEach(
  offers: readonly ParlayOffer[],
  legs: readonly ParlayLeg[],
  now: Date,
  taken: Iterable<string> = [],
): ParlayResult[] {
  const used = new Set(taken);
  const search = (o: ParlayOffer) =>
    findParlays(
      o,
      legs.filter((l) => !used.has(slot(l))),
      now,
    );
  const results = offers.map(search);
  const waiting = new Set(offers.keys());
  while (waiting.size > 0) {
    const worth = (i: number) => results[i]!.best?.average ?? -Infinity;
    const next = [...waiting].reduce((a, b) => (worth(b) > worth(a) ? b : a));
    waiting.delete(next);
    const mine = new Set(results[next]!.best?.legs.map(slot));
    if (mine.size === 0) break; // the rest have nothing either
    for (const s of mine) used.add(s);
    for (const i of waiting)
      if (results[i]!.choices.some((c) => c.legs.some((l) => mine.has(slot(l)))))
        results[i] = search(offers[i]!);
  }
  return results;
}

/** The best set of legs for each number of legs from 1 to 4: every combination is tried. */
export function findParlays(
  offer: ParlayOffer,
  legs: readonly ParlayLeg[],
  now: Date,
): ParlayResult {
  const none = (reason: string, stale = 0): ParlayResult => ({
    choices: [],
    best: null,
    shorterIsBetter: null,
    stale,
    reason,
  });
  if (isExpired(offer, now)) return none("This boost has expired.");
  if (offer.kind === "sgp")
    return none("This boost is for bets in one game. Check a slip's price instead.");
  const allowed = legs.filter((l) => allows(offer, l, now));
  const fresh = allowed.filter(
    (l) => now.getTime() - Date.parse(l.pricedAt) <= BOOST_RULE.stakeMinutes * 60_000,
  );
  const stale = allowed.length - fresh.length;
  if (fresh.length === 0)
    return none(
      stale > 0
        ? "Every price is more than 30 minutes old."
        : "No live price this boost allows can be valued, or another boost already uses it. Prices are valued from 3 days to 1 hour before kickoff.",
      stale,
    );

  const terms: Terms = {
    boost: offer.percent / 100,
    cap: offer.maxExtra ?? Infinity,
    minimum: offer.minOdds === null ? 1 : americanToDecimal(offer.minOdds),
    minLegs: fewest(offer),
  };
  const most =
    offer.maxStake ?? BOOST_BOOKS[offer.book as BoostBook]?.assumedMaxStake ?? ASSUMED_STAKE;
  const games = [...new Set(fresh.map((l) => l.eventId))].map((id) =>
    fresh.filter((l) => l.eventId === id).map((leg) => ({ leg, decimal: decimalOf(leg) })),
  );
  const top: ({ average: number; legs: ParlayLeg[]; states: State[] } | null)[] = Array.from(
    { length: MAX_PARLAY_LEGS },
    () => null,
  );

  const walk = (from: number, chosen: ParlayLeg[], states: readonly State[]) => {
    const n = chosen.length + 1;
    // A shorter set than the offer allows is priced as if it were allowed, to compare.
    const t = { ...terms, minLegs: Math.min(terms.minLegs, n) };
    for (let g = from; g < games.length; g++)
      for (const { leg, decimal } of games[g]!) {
        const next = extend(states, leg.win, leg.push, decimal);
        const all = [...chosen, leg];
        if (next[0]!.decimal >= t.minimum - 1e-9) {
          const worth = average(next, bestStake(next, most, t), t);
          if (worth > (top[n - 1]?.average ?? -Infinity))
            top[n - 1] = { average: worth, legs: all, states: next };
        }
        if (n < MAX_PARLAY_LEGS) walk(g + 1, all, next);
      }
  };
  walk(0, [], [{ p: 1, decimal: 1, legs: 0 }]);

  const choices = top.flatMap((x, i): ParlayChoice[] => {
    if (!x) return [];
    const t = { ...terms, minLegs: Math.min(terms.minLegs, i + 1) };
    const stake = bestStake(x.states, most, t);
    const win = profit(x.states[0]!, stake, t);
    const lose = 1 - x.states.reduce((sum, s) => sum + s.p, 0);
    const square = x.states.reduce(
      (sum, s) => sum + s.p * profit(s, stake, t) ** 2,
      lose * stake ** 2,
    );
    return [
      {
        legs: x.legs,
        price: decimalToAmerican(x.states[0]!.decimal),
        boostedPrice: decimalToAmerican(1 + win / stake),
        chance: x.states.reduce((sum, s) => sum + (s.legs > 0 ? s.p : 0), 0),
        stake,
        win,
        average: x.average,
        averageShare: x.average / stake,
        swing: Math.sqrt(square - x.average ** 2),
        allowed: i + 1 >= terms.minLegs,
        pricedAt: x.legs.map((l) => l.pricedAt).reduce(older),
      },
    ];
  });

  const highest = (list: ParlayChoice[]) =>
    list.reduce<ParlayChoice | null>((a, b) => (a && a.average >= b.average ? a : b), null);
  const best = highest(choices.filter((c) => c.allowed));
  const shorter = highest(choices.filter((c) => !c.allowed));
  const reason = best
    ? best.average > 0
      ? null
      : "Every choice loses on average, even with the boost."
    : terms.minLegs > MAX_PARLAY_LEGS
      ? `The offer needs ${terms.minLegs} legs. This looks at up to ${MAX_PARLAY_LEGS}: more would only add risk.`
      : games.length < terms.minLegs
        ? `The offer needs ${terms.minLegs} different games, and only ${games.length} had usable prices.`
        : "Nothing meets the offer's minimum odds.";
  return {
    choices,
    best: reason === null ? best : null,
    shorterIsBetter: best && shorter && shorter.average > best.average ? shorter : null,
    stale,
    reason,
  };
}

/** A game's stored live prices (`live_quotes`), with the chances the live checker added to them. */
export interface LiveGamePrices {
  providerEventId: string;
  homeTeam: string;
  awayTeam: string;
  kickoff: string;
  quotes: readonly (Pick<ParlayLeg, "market" | "selection" | "point" | "americanPrice"> & {
    bookmakerKey: string;
    bookmakerUpdatedAt: string | null;
    value?: number;
    win?: number;
    push?: number;
  })[];
}
const BY_FEED = new Map(LIVE_BOOKS.map((b) => [b.feed, b.id]));

/** Every live price that has been valued, as a leg for the parlay finder. */
export function liveLegs(games: readonly LiveGamePrices[]): ParlayLeg[] {
  return games.flatMap(({ quotes, ...g }) => {
    const game = {
      eventId: g.providerEventId,
      homeTeam: g.homeTeam,
      awayTeam: g.awayTeam,
      kickoff: g.kickoff,
    };
    return quotes.flatMap((q): ParlayLeg[] => {
      const bookId = BY_FEED.get(q.bookmakerKey);
      const { value, win, push, bookmakerUpdatedAt } = q;
      const sharp = quotes.find((x) => x.bookmakerKey === "pinnacle" && x.market === q.market);
      if (!bookId || value === undefined || win === undefined || push === undefined) return [];
      if (!bookmakerUpdatedAt || !sharp?.bookmakerUpdatedAt) return [];
      return [
        {
          ...game,
          bookId,
          market: q.market,
          selection: q.selection,
          point: q.point,
          americanPrice: q.americanPrice,
          value,
          win,
          push,
          pricedAt: older(bookmakerUpdatedAt, sharp.bookmakerUpdatedAt),
        },
      ];
    });
  });
}
