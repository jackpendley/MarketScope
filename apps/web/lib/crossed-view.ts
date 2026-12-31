// How prices crossed against Pinnacle read on the owner's page (MS-174, ADR-182). Pure.

import type { CrossedPriceRow, UserBetRow } from "@marketscope/db";
import {
  CROSSED_MARKETS,
  formatAge,
  formatAmericanOdds,
  formatPoint,
  isScorerProp,
  LIVE_BOOKS,
} from "@marketscope/shared";

type Side = Pick<CrossedPriceRow, "market" | "who" | "outcome" | "line" | "homeTeam" | "awayTeam">;

const nickname = (team: string) => team.split(" ").at(-1)!;
const signed = (line: number) => formatPoint(line, "spreads");

/** "Over 4.5 receptions", "Chiefs +7.5", "Under 21.5 in the first half", with the player on their own. */
export function crossedSide(r: Side): { who: string | null; bet: string } {
  const info = CROSSED_MARKETS.find((m) => m.market === r.market);
  const half = r.market.endsWith("_h1") ? " in the first half" : "";
  if (r.market === "player_anytime_td")
    return { who: r.who, bet: r.outcome === "No" ? "No touchdown" : "Anytime touchdown" };
  if (info?.kind === "player")
    return { who: r.who, bet: `${r.outcome} ${r.line} ${info.label.toLowerCase()}` };
  if (info?.kind === "team")
    return {
      who: null,
      bet: `${nickname(r.who ?? "")} ${r.outcome.toLowerCase()} ${r.line} points`,
    };
  if (r.outcome === "Over" || r.outcome === "Under")
    return { who: null, bet: `${r.outcome} ${r.line}${half}` };
  const team = nickname(r.outcome);
  return {
    who: null,
    bet: r.line === null ? `${team} to win the first half` : `${team} ${signed(r.line)}${half}`,
  };
}

/** The other side of the same bet: the other team at the opposite line, or Under for Over. */
export function otherOutcome(r: Side): string {
  const flip: Record<string, string> = { Over: "Under", Under: "Over", Yes: "No", No: "Yes" };
  if (flip[r.outcome]) return flip[r.outcome]!;
  const team = nickname(r.outcome === r.homeTeam ? r.awayTeam : r.homeTeam);
  return r.line === null ? team : `${team} ${signed(-r.line)}`;
}

const bookName = (id: string) => LIVE_BOOKS.find((b) => b.id === id)?.displayName ?? id;

/** "Under -102 at FanDuel: +1.9% on both together". Null without one at a book the owner uses. */
export function bothSides(r: CrossedPriceRow, mine: ReadonlySet<string>) {
  if (r.otherBookId === null || !mine.has(r.otherBookId)) return null;
  return {
    price: `${otherOutcome(r)} ${formatAmericanOdds(r.otherPrice!)}`,
    book: bookName(r.otherBookId),
    percent: `+${(100 * r.otherLocked!).toFixed(1)}%`,
  };
}

/** "8m ago", or "just now". */
export function agoText(at: string, now: Date): string {
  const minutes = (now.getTime() - Date.parse(at)) / 60_000;
  return minutes < 1 ? "just now" : `${formatAge(minutes)} ago`;
}

/** Fewer noted limits than this at a book say little about the next one. */
export const LIMITS_NEEDED = 5;
type LimitType = "touchdown" | "player";
export type UsualLimits = ReadonlyMap<string, { dollars: number; bets: number }>;

/**
 * The middle one of the limits noted in the bet log, by book and type, once there are enough. Only player props
 * have a matching type in the log: a limit on a main spread says nothing about an alternate one.
 */
export function usualLimits(
  bets: readonly Pick<UserBetRow, "bookId" | "market" | "stat" | "maxStake">[],
): UsualLimits {
  const noted = new Map<string, number[]>();
  for (const b of bets) {
    if (b.market !== "prop" || b.maxStake === null) continue;
    const type: LimitType = isScorerProp(b.stat) ? "touchdown" : "player";
    const key = `${b.bookId}|${type}`;
    noted.set(key, [...(noted.get(key) ?? []), b.maxStake]);
  }
  return new Map(
    [...noted]
      .filter(([, all]) => all.length >= LIMITS_NEEDED)
      .map(([key, all]) => {
        const sorted = all.sort((a, b) => a - b);
        const middle = sorted.length >> 1;
        const dollars =
          sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
        return [key, { dollars, bets: sorted.length }];
      }),
  );
}

export function limitFor(limits: UsualLimits, r: Pick<CrossedPriceRow, "bookId" | "market">) {
  if (!r.market.startsWith("player_")) return null;
  const type: LimitType = r.market === "player_anytime_td" ? "touchdown" : "player";
  return limits.get(`${r.bookId}|${type}`) ?? null;
}
