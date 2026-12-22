// The owner's game brief (MS-095): short, sourced lines about one game. Pure, no I/O.

import type { GameWeather, HistoryRow, PaperPositionRow } from "@marketscope/db";
import { BOARD_BOOKS, formatPoint } from "@marketscope/shared";

const BOARD_FEEDS = new Map(BOARD_BOOKS.flatMap((b) => b.feeds.map((f) => [f, b.id])));
const MIN_BOOKS = 2;

export interface Movement {
  first: number;
  firstAt: string;
  now: number;
  nowAt: string;
}

const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2;
};

/**
 * The board books' median line in our first and newest snapshots that have at least two of them.
 * "First" is the first we saw, not the opening line.
 */
export function lineMovement(rows: readonly HistoryRow[]): Movement | null {
  const byTime = new Map<string, Map<string, number>>();
  for (const r of rows) {
    const book = BOARD_FEEDS.get(r.bookmakerKey);
    if (!book || r.point === null || r.isLive) continue;
    const at = byTime.get(r.observedAt) ?? new Map<string, number>();
    at.set(book, r.point);
    byTime.set(r.observedAt, at);
  }
  const times = [...byTime]
    .filter(([, books]) => books.size >= MIN_BOOKS)
    .sort(([a], [b]) => a.localeCompare(b));
  const [first, last] = [times[0], times.at(-1)];
  if (!first || !last) return null;
  return {
    first: median([...first[1].values()]),
    firstAt: first[0],
    now: median([...last[1].values()]),
    nowAt: last[0],
  };
}

/** "24°F, wind 18 mph (gusts 31), 0.10 in of rain or snow", or why there is no forecast. */
export function weatherText(w: GameWeather | null): string {
  if (w?.roof === "dome" || w?.roof === "closed") return "Indoors";
  const f = w?.forecast;
  if (!f) return "No forecast stored yet";
  const precip = f.precipIn >= 0.01 ? `${f.precipIn.toFixed(2)} in of rain or snow` : "dry";
  return `${Math.round(f.temperatureF)}°F, wind ${Math.round(f.windMph)} mph (gusts ${Math.round(f.gustMph)}), ${precip}`;
}

export const leadText = (leadDays: number): string =>
  leadDays === 0
    ? "forecast made within a day"
    : `forecast made at least ${leadDays} ${leadDays === 1 ? "day" : "days"} ahead`;

/** A system position's side: "Under 44.5", "BUF +2.5", "BUF −8 → −2 (teaser leg)". */
export function positionText(
  p: Pick<PaperPositionRow, "market" | "side" | "line" | "teasedLine">,
): string {
  if (p.market === "total") return `${p.side === "under" ? "Under" : "Over"} ${p.line}`;
  const line = formatPoint(p.line, "spreads");
  return p.market === "teaser_leg"
    ? `${p.side} ${line} → ${formatPoint(p.teasedLine, "spreads")} (teaser leg)`
    : `${p.side} ${line}`;
}
