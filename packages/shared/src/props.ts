// Player props in the owner's bet log (MS-142): which provider market each stat is, and Pinnacle's no-vig
// chance for one player's prop in a per-event answer. Pure, no I/O.

import { z } from "zod";
import { americanToImpliedProbability, isValidAmericanOdds } from "./odds";

/**
 * `yesShare` is how much of Pinnacle's margin sits on "yes" for touchdowns, fitted on 2023–24 (ADR-143,
 * Addendum AR). Overs and unders split the margin evenly.
 */
export const PROP_STATS = [
  { id: "receptions", label: "Receptions", market: "player_receptions" },
  { id: "receiving_yards", label: "Receiving yards", market: "player_reception_yds" },
  { id: "rushing_yards", label: "Rushing yards", market: "player_rush_yds" },
  { id: "carries", label: "Rushing attempts", market: "player_rush_attempts" },
  { id: "passing_yards", label: "Passing yards", market: "player_pass_yds" },
  { id: "attempts", label: "Pass attempts", market: "player_pass_attempts" },
  { id: "completions", label: "Completions", market: "player_pass_completions" },
  { id: "passing_tds", label: "Passing touchdowns", market: "player_pass_tds" },
  { id: "anytime_td", label: "Anytime touchdown", market: "player_anytime_td", yesShare: 0.6098 },
  { id: "first_td", label: "First touchdown", market: "player_1st_td", yesShare: 0.39 },
] as const satisfies readonly { id: string; label: string; market: string; yesShare?: number }[];
export type PropStat = (typeof PROP_STATS)[number]["id"];
export type PropSide = "over" | "under" | "yes";

export const propStat = (id: string | null) => PROP_STATS.find((s) => s.id === id) ?? null;
/** Touchdown scorers have no line and one side to bet; everything else is over or under a line. */
export const isScorerProp = (id: string | null) => {
  const stat = propStat(id);
  return stat !== null && "yesShare" in stat;
};

/** "Kenneth Walker III (SEA)", "kenneth walker" → "kenneth walker". */
export function playerKey(name: string): string {
  return name
    .replace(/\([^)]*\)/g, " ")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z\s-]/g, "")
    .replace(/[\s-]+/g, " ")
    .trim()
    .replace(/ (jr|sr|ii|iii|iv|v)$/, "");
}

const answer = z.object({
  bookmakers: z.array(
    z.object({
      key: z.string(),
      markets: z.array(
        z.object({
          key: z.string(),
          last_update: z.string().optional(),
          outcomes: z.array(z.unknown()), // read one at a time, so a bad one can't sink the rest
        }),
      ),
    }),
  ),
});

const outcome = z.object({
  name: z.string(),
  description: z.string().nullish(),
  price: z.number().refine(isValidAmericanOdds),
  point: z.number().nullish(),
});

/** One price in a per-event answer, any market. */
export interface EventPrice {
  book: string;
  market: string;
  /** The player or team the price is about. Null for the game itself. */
  who: string | null;
  /** "Yes", "No", "Over", "Under" or a team's full name. */
  outcome: string;
  line: number | null;
  americanPrice: number;
  updatedAt: string | null;
}

export interface PropPrice extends Omit<EventPrice, "who"> {
  player: string;
}

/**
 * Every price in a per-event answer, in the order listed. An outcome without a usable price is left out: books
 * now and then post decimal 1.00, which has no American price. Empty when the answer has another shape.
 */
export function eventPrices(payload: unknown): EventPrice[] {
  const parsed = answer.safeParse(payload);
  if (!parsed.success) return [];
  return parsed.data.bookmakers.flatMap((b) =>
    b.markets.flatMap((m) =>
      m.outcomes.flatMap((x) => {
        const { success, data: o } = outcome.safeParse(x);
        if (!success) return [];
        return [
          {
            book: b.key,
            market: m.key,
            who: o.description ?? null,
            outcome: o.name,
            line: o.point ?? null,
            americanPrice: o.price,
            updatedAt: m.last_update ?? null,
          },
        ];
      }),
    ),
  );
}

/** Every player price in a per-event answer. Empty when the answer has another shape. */
export function propPrices(payload: unknown): PropPrice[] {
  return eventPrices(payload).flatMap(({ who, ...p }) =>
    who === null ? [] : [{ ...p, player: who }],
  );
}

export interface PropClose {
  /** Pinnacle's line: the bet's own if it is posted, otherwise the evenest one. Null for scorers. */
  line: number | null;
  /** The chance that the bet's side wins at that line, without the margin. */
  chance: number;
}

export interface PropBet {
  player: string;
  stat: string;
  side: PropSide;
  line: number | null;
}

/** Pinnacle's price for one bet, or null if it doesn't post both sides for that player. */
export const pinnacleProp = (payload: unknown, bet: PropBet): PropClose | null =>
  pinnaclePropIn(propPrices(payload), bet);

/** The same, from prices already read. Pairs with a margin over `maxMargin` are left out. */
export function pinnaclePropIn(
  prices: readonly PropPrice[],
  bet: PropBet,
  maxMargin = Infinity,
): PropClose | null {
  const stat = propStat(bet.stat);
  if (!stat) return null;
  const who = playerKey(bet.player);
  const outcomes = prices.filter(
    (p) => p.book === "pinnacle" && p.market === stat.market && playerKey(p.player) === who,
  );
  const [one, two] = isScorerProp(bet.stat) ? ["Yes", "No"] : ["Over", "Under"];
  const share = "yesShare" in stat ? stat.yesShare : 0.5;

  const lines: PropClose[] = [];
  for (const a of outcomes.filter((o) => o.outcome === one)) {
    const b = outcomes.find((o) => o.outcome === two && o.line === a.line);
    if (!b) continue;
    const raw = americanToImpliedProbability(a.americanPrice);
    const margin = raw + americanToImpliedProbability(b.americanPrice) - 1;
    if (margin <= 0 || margin > maxMargin) continue;
    lines.push({ line: a.line, chance: raw - share * margin });
  }
  const best =
    lines.find((l) => l.line === bet.line) ??
    lines.sort((a, b) => Math.abs(a.chance - 0.5) - Math.abs(b.chance - 0.5))[0];
  if (!best) return null;
  return { line: best.line, chance: bet.side === "under" ? 1 - best.chance : best.chance };
}
