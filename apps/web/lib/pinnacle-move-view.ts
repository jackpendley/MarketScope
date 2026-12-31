// The words of the game page's "Why this price" panel (MS-175, ADR-183). Pure: no I/O, no React.
// "First" is the first price we saw, never the opening line, and nothing here suggests a side.

import {
  formatPoint,
  getBookmakerInfo,
  LIVE_BOOKS,
  MARKET_LABELS,
  type BookMove,
  type Market,
  type MoveInterval,
  type PinnacleMove,
  type Selection,
} from "@marketscope/shared";
import { formatTimestamp } from "./time";

/**
 * What the registered test measured (research/reports/pinnacle-leans.md): value at Pinnacle's last pregame price. It ran
 * once, so these don't change.
 */
export const LEAN_TEST = {
  seasons: "2020–24",
  followed: "−3.2%",
  otherSide: "−3.1%",
  prices: "1,328",
} as const;

export interface MoveRow {
  market: Market;
  label: string;
  /** "−3 → −3.5" as the side it moved toward sees it, or a moneyline's chance: "52.0% → 55.0%". */
  line: string;
  /** "Bills" or "Over"; null when Pinnacle is back at its first price. */
  toward: string | null;
  /** "+2.1 points" */
  size: string | null;
  /** The biggest step toward that side: "+4.0 points". */
  step: string | null;
  /** "after …" and "by …", the looks on either side of it, or one time when that is known. */
  when: string[];
  held: string;
  heldNote: string;
  /** When the side was last set, if it had been the other one. */
  heldSince: string | null;
  followed: string;
  /** Books that didn't, and why, one line per kind. */
  rest: string[];
  /** Finished games only: how Circa moved. */
  circa: string | null;
}

export interface MoveGame {
  homeTeam: string;
  awayTeam: string;
  finished: boolean;
}

const nickname = (team: string) => team.split(" ").at(-1) ?? team;

/** Short, so nine names fit beside the rest of the table. */
const SHORT_BOOKS: Record<string, string> = {
  hardrockbet: "Hard Rock",
  espnbet: "theScore",
  ballybet: "Bally",
};
export const bookName = (feed: string) =>
  SHORT_BOOKS[feed] ??
  LIVE_BOOKS.find((b) => b.feed === feed)?.displayName ??
  getBookmakerInfo(feed)?.displayName ??
  feed;

/** Points of chance to one decimal, with its sign: "+2.1". */
export function points(change: number): string {
  const text = Math.abs(100 * change).toFixed(1);
  return text === "0.0" ? "0.0" : `${change < 0 ? "−" : "+"}${text}`;
}

function sideName(side: Selection, game: MoveGame): string {
  if (side === "HOME") return nickname(game.homeTeam);
  if (side === "AWAY") return nickname(game.awayTeam);
  return side === "OVER" ? "Over" : "Under";
}

const minus = (text: string) => text.replace("-", "−");

/** Pinnacle's first and latest line as the side it moved toward sees them. If neither, the home team's, by name. */
function lineText(market: Market, m: PinnacleMove, game: MoveGame): string {
  const side: Selection = m.leaning ?? (market === "totals" ? "OVER" : "HOME");
  if (market === "h2h") {
    const now = side === "HOME" ? m.chance : 1 - m.chance;
    const percent = (p: number) => `${(100 * p).toFixed(1)}%`;
    return m.leaning
      ? `${percent(now - m.moved)} → ${percent(now)}`
      : `${sideName(side, game)} ${percent(now)}`;
  }
  const seen = (line: number) => minus(formatPoint(side === "AWAY" ? 0 - line : line, market));
  const [from, to] = [seen(m.firstLine!), seen(m.lastLine!)];
  if (from !== to) return `${from} → ${to}`;
  if (m.leaning) return `${to}, price only`;
  return market === "totals" ? to : `${sideName(side, game)} ${to}`;
}

/**
 * A change between two of our looks is known only to lie between them; looks minutes apart need one time. A finished
 * game's changes carry their own minute.
 */
function between({ after, by }: MoveInterval, exact: boolean, zone: string): string[] {
  if (exact) return [`at ${formatTimestamp(by, zone)}`];
  if (Date.parse(by) - Date.parse(after) <= 15 * 60_000)
    return [`about ${formatTimestamp(by, zone)}`];
  return [`after ${formatTimestamp(after, zone)}`, `by ${formatTimestamp(by, zone)}`];
}

/** "Dec 28, 1:00 AM MST", or one time per market when we didn't first see them together. */
export function firstSeen(
  found: readonly { market: Market; move: PinnacleMove }[],
  zone: string,
): string {
  const each = found.map(({ market, move }) => ({
    label: MARKET_LABELS[market].toLowerCase(),
    at: formatTimestamp(move.firstAt, zone),
  }));
  if (new Set(each.map((e) => e.at)).size === 1) return each[0]!.at;
  return each.map((e) => `${e.at} (${e.label})`).join(", ");
}

const list = (books: readonly BookMove[]) => books.map((b) => bookName(b.bookmakerKey)).join(", ");

export function moveRow(
  market: Market,
  m: PinnacleMove,
  game: MoveGame,
  /** Books the feed for this kind of game carries: those without a price at the last look are named as missing. */
  expected: readonly string[],
  zone: string,
): MoveRow {
  const books = m.others.filter((b) => b.bookmakerKey !== "circa");
  const kind = (way: BookMove["way"]) => books.filter((b) => b.way === way);
  const same = kind("same");
  const judged = books.length - kind("late").length;
  const missing = expected.filter((k) => !books.some((b) => b.bookmakerKey === k));
  const leaning = m.leaning !== null;
  const didnt = game.finished ? "Didn't follow" : "Haven't followed";
  const rest = [
    ...(leaning && kind("none").length > 0 ? [`${didnt}: ${list(kind("none"))}`] : []),
    ...(leaning && kind("opposite").length > 0
      ? [`Moved the other way: ${list(kind("opposite"))}`]
      : []),
    ...(leaning && kind("late").length > 0
      ? [`First seen after the move: ${list(kind("late"))}`]
      : []),
    ...(missing.length > 0
      ? [`No price at the last look: ${missing.map(bookName).join(", ")}`]
      : []),
  ];
  const circa = m.others.find((b) => b.bookmakerKey === "circa");
  const largest = m.largestStep;
  return {
    market,
    label: MARKET_LABELS[market],
    line: lineText(market, m, game),
    toward: m.leaning && sideName(m.leaning, game),
    size: leaning ? `${points(m.moved)} points` : null,
    step: largest && `${points(largest.moved)} points`,
    when: largest ? between(largest, game.finished, zone) : [],
    held: !leaning ? "No move left" : m.steady ? "Yes" : "Switched sides",
    heldNote: !leaning
      ? "Back at its first price"
      : m.steady
        ? game.finished
          ? "Never the other side"
          : `At all ${m.looks.toLocaleString("en-US")} looks`
        : "This side since",
    heldSince: leaning && !m.steady ? formatTimestamp(m.leaningSince!.by, zone) : null,
    followed: !leaning
      ? "–"
      : judged === 0
        ? "None to compare"
        : `${same.length} of ${judged} followed`,
    rest,
    circa: !game.finished
      ? null
      : !circa
        ? "no price"
        : !leaning || circa.way === "none"
          ? "didn't move"
          : circa.way === "same"
            ? "moved the same way"
            : circa.way === "late"
              ? "first seen after the move"
              : "moved the other way",
  };
}
