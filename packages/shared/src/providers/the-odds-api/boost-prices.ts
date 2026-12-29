// Current prices for the boost finder (MS-163), within a credit cap. Server-side only, like the client.
// Used by the owner's page and by `pnpm --filter @marketscope/collector boosts`.

import {
  BOOST_BOOKS,
  gameQualifies,
  isExpired,
  LINE_MARKETS,
  marketsFor,
  valuedLegs,
  type Boost,
  type BoostGame,
  type BoostLeg,
  type BoostMarket,
  type GamePrices,
} from "../../boosts";
import type { Market } from "../../domain";
import { propPrices, propStat } from "../../props";
import { estimateOddsCost, type ProviderUsage, type TheOddsApiClient } from "./client";
import { normalizeEventOdds } from "./normalize";
import { parseOddsResponse } from "./schema";

const NFL = "americanfootball_nfl";
const BOOKS = ["pinnacle", ...Object.keys(BOOST_BOOKS)];
/** How far ahead games are priced. Pinnacle posts player prices about a day before kickoff. */
export const BOOST_HOURS = 72;

export interface BoostPricePlan {
  lines: Market[];
  /** Games to ask for player prices, soonest first. */
  props: { game: BoostGame; markets: string[] }[];
  /** Games whose player prices would pass the cap. */
  leftOut: BoostGame[];
  /** The most this can cost. */
  credits: number;
}

/** What to ask for: only markets and games some boost can use, soonest games first, never past `cap`. */
export function planBoostPrices(
  boosts: readonly Boost[],
  games: readonly BoostGame[],
  options: { now: Date; cap: number; yardage: boolean; hours?: number },
): BoostPricePlan {
  const { now, cap, yardage, hours = BOOST_HOURS } = options;
  const until = now.getTime() + hours * 3_600_000;
  const live = boosts.filter((b) => !isExpired(b, now));
  const soon = games
    .filter((g) => Date.parse(g.kickoff) <= until)
    .sort((a, b) => Date.parse(a.kickoff) - Date.parse(b.kickoff));
  const wanted = soon.map((game) => ({
    game,
    markets: new Set(
      live.filter((b) => gameQualifies(b, game, now)).flatMap((b) => marketsFor(b, yardage)),
    ),
  }));

  const lineOf = (m: BoostMarket) =>
    m in LINE_MARKETS ? [LINE_MARKETS[m as never] as Market] : [];
  const lines = [...new Set(wanted.flatMap((w) => [...w.markets].flatMap(lineOf)))];
  const plan: BoostPricePlan = { lines: [], props: [], leftOut: [], credits: 0 };
  if (lines.length > 0 && estimateOddsCost(lines, BOOKS) <= cap) {
    plan.lines = lines;
    plan.credits = estimateOddsCost(lines, BOOKS);
  }
  for (const { game, markets } of wanted) {
    const stats = [...markets].flatMap((m) => propStat(m)?.market ?? []);
    if (stats.length === 0) continue;
    const cost = estimateOddsCost(stats, BOOKS);
    if (plan.credits + cost > cap) {
      plan.leftOut.push(game);
      continue;
    }
    plan.props.push({ game, markets: stats });
    plan.credits += cost;
  }
  return plan;
}

export interface BoostPrices {
  legs: BoostLeg[];
  /** Credits charged. A failed or unlabeled answer counts at its full price. */
  creditsUsed: number;
  creditsRemaining: number | null;
  games: number;
  leftOut: number;
  failed: number;
}

/**
 * `floor`: credits that must be left on the key afterwards.
 * The client must be created with `maxAttempts: 1`: a retry could be charged twice and pass the cap.
 */
export async function fetchBoostPrices(
  client: Pick<TheOddsApiClient, "fetchEvents" | "fetchOdds" | "fetchEventOdds">,
  boosts: readonly Boost[],
  options: { now: Date; cap: number; floor: number; yardage: boolean; hours?: number },
): Promise<BoostPrices> {
  const { data: events, usage } = await client.fetchEvents(NFL); // free
  const games = events.map((e): BoostGame => ({
    eventId: e.id,
    homeTeam: e.home_team,
    awayTeam: e.away_team,
    kickoff: new Date(e.commence_time).toISOString(),
  }));
  const spare = (usage.requestsRemaining ?? Infinity) - options.floor;
  const plan = planBoostPrices(boosts, games, { ...options, cap: Math.min(options.cap, spare) });
  const out: BoostPrices = {
    legs: [],
    creditsUsed: 0,
    creditsRemaining: usage.requestsRemaining,
    games: 0,
    leftOut: plan.leftOut.length,
    failed: 0,
  };
  const priced = new Map<string, GamePrices>();
  const pricesOf = (game: BoostGame) => {
    const known = priced.get(game.eventId) ?? { ...game, lines: [], props: [], propsSeenAt: null };
    priced.set(game.eventId, known);
    return known;
  };
  const charge = (used: ProviderUsage | null, full: number) => {
    out.creditsUsed += used?.requestsLast ?? full;
    const left = used?.requestsRemaining;
    if (left != null) out.creditsRemaining = Math.min(out.creditsRemaining ?? left, left);
  };

  const asked: Promise<void>[] = plan.props.map(async ({ game, markets }) => {
    try {
      const { data, usage, receivedAt } = await client.fetchEventOdds({
        sportKey: NFL,
        eventId: game.eventId,
        bookmakers: BOOKS,
        markets,
      });
      charge(usage, markets.length);
      Object.assign(pricesOf(game), { props: propPrices(data), propsSeenAt: receivedAt });
    } catch {
      charge(null, markets.length);
      out.failed++;
    }
  });
  if (plan.lines.length > 0)
    asked.push(
      (async () => {
        try {
          const { data, usage, receivedAt } = await client.fetchOdds({
            sportKey: NFL,
            bookmakers: BOOKS,
            markets: plan.lines,
          });
          charge(usage, plan.lines.length);
          for (const event of parseOddsResponse(data).events) {
            const game = games.find((g) => g.eventId === event.id);
            if (!game) continue;
            const { quotes } = normalizeEventOdds(event, {
              observedAt: receivedAt,
              targetBookmakers: BOOKS,
              markets: plan.lines,
            });
            Object.assign(pricesOf(game), { lines: quotes });
          }
        } catch {
          charge(null, plan.lines.length);
          out.failed++;
        }
      })(),
    );
  await Promise.all(asked);
  out.legs = [...priced.values()].flatMap(valuedLegs);
  out.games = priced.size;
  return out;
}
