import "server-only";
import {
  claimBoostCheck,
  finishBoostCheck,
  liveGames,
  skillPlayers,
  type Database,
  type LiveGameRow,
} from "@marketscope/db";
import {
  americanToDecimal,
  BOOST_RULE,
  GOOD_PRICE,
  judgeSlip,
  LINE_MARKETS,
  LIVE_BOOKS,
  pinnaclePropIn,
  propPrices,
  propStat,
  SLIP_BETS,
  slipAverage,
  valueNow,
  type NormalizedQuote,
  type PropPrice,
  type SlipLeg,
} from "@marketscope/shared";
import { createTheOddsApiClient, type TheOddsApiClient } from "@marketscope/shared/odds-api";
import { log } from "@/lib/log";
import { namedPlayers, PLAYER_BETS, toSlipDraft, type Slip, type SlipDraft } from "@/lib/slip";
import { readSlip } from "./boost-reader";
import { BOOST_LIMITS, countedRead, MONTHLY } from "./boosts";

const NFL = "americanfootball_nfl";

export type SlipReadResult = { ok: true; draft: SlipDraft } | { ok: false; error: string };

/** One slip from a screenshot, for the owner to correct. Saves nothing but the count. */
export async function slipFromScreenshot(
  db: Database,
  owner: string,
  jpeg: Uint8Array,
  options: { now: Date; read?: typeof readSlip },
): Promise<SlipReadResult> {
  const { now, read = readSlip } = options;
  const result = await countedRead(db, owner, () => read(Buffer.from(jpeg).toString("base64")));
  if (!result.ok) return result;
  const { legs, sameGame } = result.reading;
  if (legs.length === 0) return { ok: false, error: "No NFL bets found on it." };
  if (!sameGame)
    return {
      ok: false,
      error: "Its bets are from more than one game. This check is for bets in one game.",
    };
  const games = await liveGames(db, now.toISOString());
  return { ok: true, draft: toSlipDraft(result.reading, games.map(toGame)) };
}
export const toGame = (g: LiveGameRow) => ({
  eventId: g.providerEventId,
  homeTeam: g.homeTeam,
  awayTeam: g.awayTeam,
  kickoff: g.kickoff,
});

export type SlipAnswer =
  | { status: "cannot"; reason: string; credits: number }
  | { status: "failed"; reason: string }
  | {
      status: "judged";
      /** Worth it even at the cautious chance. */
      good: boolean;
      /** Each bet's own chance, in the slip's order. */
      chances: number[];
      chance: number;
      cautiousChance: number;
      multiplied: number;
      fairPrice: number;
      cautiousPrice: number;
      /** The price judged: after the boost, if there is one. */
      price: number;
      stake: number;
      win: number;
      average: number;
      cautiousAverage: number;
      /** When the oldest price behind a chance was last updated. */
      pricedAt: string;
      credits: number;
    };

type SlipClient = Pick<TheOddsApiClient, "fetchEvents" | "fetchEventOdds">;

/** A bet's own chance and when its price was updated, or why there is none. */
type Chance = { chance: number; pricedAt: string; mainLine?: number | null } | { reason: string };
const older = (a: string, b: string) => (Date.parse(a) < Date.parse(b) ? a : b);
const label = (leg: Slip["legs"][number]) =>
  SLIP_BETS.find((b) => b.id === leg.bet)!.label.toLowerCase();

/**
 * Judges a corrected slip. Game bets use the live prices already stored. Player bets need Pinnacle's prices,
 * at one credit for each kind of bet, asked for only when everything else about the slip can be judged.
 */
export async function checkSlipPrice(
  db: Database,
  owner: string,
  slip: Slip,
  options: { now: Date; client?: SlipClient },
): Promise<SlipAnswer> {
  const { now } = options;
  let credits = 0;
  const cannot = (reason: string): SlipAnswer => ({ status: "cannot", reason, credits });
  const game = (await liveGames(db, now.toISOString())).find(
    (g) => g.providerEventId === slip.game,
  );
  if (!game) return cannot("That game has no live prices, or it has started.");
  const minutes = (at: string) => (now.getTime() - Date.parse(at)) / 60_000;
  const homeFavored = favorite(game);
  if (homeFavored === null) return cannot("Pinnacle has no price for this game.");

  // Who and what each bet is, with a stand-in chance: enough to know whether it can be judged at all.
  const players = slip.legs.some((l) => l.player)
    ? await skillPlayers(db, [game.homeTeam, game.awayTeam])
    : [];
  const legs: SlipLeg[] = [];
  for (const l of slip.legs) {
    if (l.bet === "other")
      return cannot("One of its bets is a kind we have never measured together with others.");
    const leg: SlipLeg = { ...l, bet: l.bet, position: null, chance: 0.5 };
    if (l.player) {
      const found = namedPlayers(players, l.player);
      if (found.length === 0)
        return cannot(`We don't have a ${l.player} on either team. Check the name.`);
      if (found.length > 1) return cannot(`Two players in this game are called ${l.player}.`);
      leg.player = found[0]!.name;
      leg.position = found[0]!.position;
      leg.team = found[0]!.team === game.homeTeam ? "home" : "away";
    }
    legs.push(leg);
  }
  const first = judgeSlip(legs, homeFavored);
  if (!first.judged) return cannot(first.reason);

  const chances: Chance[] = slip.legs.map((l) =>
    PLAYER_BETS.has(l.bet) ? { reason: "" } : gameChance(game, slip.book, l),
  );
  const missing = chances.find((c, i) => "reason" in c && !PLAYER_BETS.has(slip.legs[i]!.bet));
  if (missing && "reason" in missing) return cannot(missing.reason);

  const markets = [
    ...new Set(slip.legs.flatMap((l) => (l.player ? (propStat(l.bet)?.market ?? []) : []))),
  ];
  if (markets.length > 0) {
    const asked = await askPinnacle(db, owner, slip.game, markets, options.client);
    if ("reason" in asked) return { status: "failed", reason: asked.reason };
    credits = asked.credits;
    slip.legs.forEach((l, i) => {
      if (l.player) chances[i] = playerChance(asked.prices, asked.seenAt, l, legs[i]!.player!);
    });
  }

  let pricedAt = now.toISOString();
  for (const [i, c] of chances.entries()) {
    if ("reason" in c) return cannot(c.reason);
    if (minutes(c.pricedAt) > BOOST_RULE.stakeMinutes)
      return cannot(
        `Our price for the ${label(slip.legs[i]!)} is over ${BOOST_RULE.stakeMinutes} minutes old.`,
      );
    pricedAt = older(pricedAt, c.pricedAt);
    legs[i] = { ...legs[i]!, chance: c.chance, mainLine: c.mainLine };
  }
  const judged = judgeSlip(legs, homeFavored);
  if (!judged.judged) return cannot(judged.reason);
  const price = slip.boostedPrice ?? slip.price;
  const decimal = americanToDecimal(price);
  // The boosted price already holds the boost and any limit on it.
  const plain = { stake: slip.stake, boost: 0, cap: null };
  const cautiousAverage = slipAverage(judged.cautiousChance, decimal, plain);
  return {
    status: "judged",
    good: cautiousAverage > 0,
    chances: legs.map((l) => l.chance),
    chance: judged.chance,
    cautiousChance: judged.cautiousChance,
    multiplied: judged.multiplied,
    fairPrice: judged.fairPrice,
    cautiousPrice: judged.cautiousPrice,
    price,
    stake: slip.stake,
    win: slip.stake * (decimal - 1),
    average: slipAverage(judged.chance, decimal, plain),
    cautiousAverage,
    pricedAt,
    credits,
  };
}

/** Whether the home team is Pinnacle's favorite, or null without a price. */
function favorite(game: LiveGameRow): boolean | null {
  const of = (selection: "HOME" | "AWAY") =>
    game.quotes.find(
      (q) => q.bookmakerKey === "pinnacle" && q.market === "h2h" && q.selection === selection,
    )?.americanPrice;
  const [home, away] = [of("HOME"), of("AWAY")];
  return home === undefined || away === undefined
    ? null
    : americanToDecimal(home) <= americanToDecimal(away);
}

/** The corrected chance where the slip's book posts the same line, else Pinnacle's moved to the slip's line. */
function gameChance(game: LiveGameRow, bookId: string, leg: Slip["legs"][number]): Chance {
  const market = LINE_MARKETS[leg.bet as keyof typeof LINE_MARKETS];
  if (!market) return { reason: `We have no fair price for ${label(leg)}.` };
  const selection =
    market === "totals"
      ? leg.side === "over"
        ? "OVER"
        : "UNDER"
      : leg.team === "home"
        ? "HOME"
        : "AWAY";
  const point = market === "h2h" ? null : leg.line;
  const feed = LIVE_BOOKS.find((b) => b.id === bookId)!.feed;
  const sharp = game.quotes.find((q) => q.bookmakerKey === "pinnacle" && q.market === market);
  if (!sharp?.bookmakerUpdatedAt) return { reason: `Pinnacle has no price for the ${label(leg)}.` };
  const same = game.quotes.find(
    (q) =>
      q.bookmakerKey === feed &&
      q.market === market &&
      q.selection === selection &&
      q.point === point,
  );
  if (same?.win !== undefined && same.bookmakerUpdatedAt)
    return {
      chance: same.win / (1 - (same.push ?? 0)),
      pricedAt: older(same.bookmakerUpdatedAt, sharp.bookmakerUpdatedAt),
    };
  const quotes = game.quotes.map((q): NormalizedQuote => ({
    ...q,
    providerEventId: game.providerEventId,
    observedAt: game.observedAt,
    isLive: false,
  }));
  // At even money a bet's value is its chance to win less its chance to lose. These lines can't push.
  const fair = valueNow({ market, selection, point, americanPrice: 100 }, quotes);
  if (!fair) return { reason: `Pinnacle's price for the ${label(leg)} is too old.` };
  if (Math.abs((fair.pinnaclePoint ?? 0) - (point ?? 0)) > GOOD_PRICE.maxPointsFromPinnacle)
    return {
      reason: `The ${label(leg)} is more than ${GOOD_PRICE.maxPointsFromPinnacle} points from Pinnacle's line, too far to judge.`,
    };
  return { chance: (1 + fair.value) / 2, pricedAt: sharp.bookmakerUpdatedAt };
}

function playerChance(
  prices: readonly PropPrice[],
  seenAt: string,
  leg: Slip["legs"][number],
  player: string,
): Chance {
  const scorer = leg.bet === "anytime_td";
  const bet = { player, stat: leg.bet, side: scorer ? ("yes" as const) : leg.side! };
  const at = pinnaclePropIn(prices, { ...bet, line: leg.line }, BOOST_RULE.maxMargin);
  if (!at)
    return { reason: `Pinnacle doesn't post both sides of ${player}'s ${label(leg)} right now.` };
  if (at.line !== leg.line)
    return {
      reason: `Pinnacle's line for ${player}'s ${label(leg)} is ${at.line}, not ${leg.line}, so we have no fair price for this one.`,
    };
  const market = propStat(leg.bet)!.market;
  const updatedAt = prices.find((p) => p.book === "pinnacle" && p.market === market)!.updatedAt;
  if (!updatedAt || Date.parse(seenAt) - Date.parse(updatedAt) > BOOST_RULE.freshMinutes * 60_000)
    return { reason: `Pinnacle's price for ${player}'s ${label(leg)} is too old.` };
  return {
    chance: at.chance * (scorer ? BOOST_RULE.touchdownScale : 1),
    pricedAt: updatedAt,
    // The most even line is the player's usual one.
    mainLine: pinnaclePropIn(prices, { ...bet, line: null }, BOOST_RULE.maxMargin)!.line,
  };
}

/** Pinnacle's prices for one game's players, counted against the page's monthly credits. */
async function askPinnacle(
  db: Database,
  owner: string,
  eventId: string,
  markets: string[],
  given?: SlipClient,
): Promise<{ prices: PropPrice[]; seenAt: string; credits: number } | { reason: string }> {
  const apiKey = process.env.ODDS_API_KEY_BOOSTS;
  if (!given && !apiKey) return { reason: "Checking player prices isn't set up yet." };
  const cost = markets.length;
  const claim = await claimBoostCheck(db, owner, { kind: "prices", credits: cost, ...MONTHLY });
  if (!claim)
    return {
      reason: `This month's ${BOOST_LIMITS.creditsPerMonth} credits for boosts are used up.`,
    };
  try {
    const client =
      given ??
      createTheOddsApiClient({
        apiKey: apiKey!,
        baseUrl: process.env.ODDS_API_BASE_URL,
        maxAttempts: 1, // a retry could be charged twice
      });
    const left = (await client.fetchEvents(NFL)).usage.requestsRemaining; // free
    if (left !== null && left - cost < BOOST_LIMITS.creditsKept) {
      await finishBoostCheck(db, owner, claim, { outcome: "failed", creditsUsed: 0 });
      return { reason: "Too few credits are left on the key." };
    }
    const { data, usage, receivedAt } = await client.fetchEventOdds({
      sportKey: NFL,
      eventId,
      bookmakers: ["pinnacle"],
      markets,
    });
    const credits = usage.requestsLast ?? cost;
    await finishBoostCheck(db, owner, claim, {
      outcome: "ok",
      creditsUsed: credits,
      creditsRemaining: usage.requestsRemaining,
    });
    return { prices: propPrices(data), seenAt: receivedAt, credits };
  } catch (err) {
    // It may have been charged, so the booked amount stands. Never the message: it can quote prices.
    log("error", "slips.check_failed", { error: err instanceof Error ? err.name : "unknown" });
    await finishBoostCheck(db, owner, claim, { outcome: "failed" });
    return { reason: "The odds service didn't answer. Try again." };
  }
}
