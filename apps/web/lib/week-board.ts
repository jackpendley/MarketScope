// This week's board (MS-104, ADR-125): what every system picks in the coming games, and what the best
// current price on that side is worth against Pinnacle's fair price. Pure, no I/O. Owner only.
//
// A system's pick is a side, not a value: none of them has beaten the closing line. The value column is
// the part that can say a price is good, so the board is ordered by it.

import type { GameRow, LatestQuoteRow, PaperPositionRow, SystemPickRow } from "@marketscope/db";
import type { Selection } from "@marketscope/shared";
import { toNormalizedQuote } from "./game-data";
import { findValue, type ValueRow } from "./value-finder";
import { isTeaser } from "./portfolio-view";

export interface WeekPick {
  key: string;
  game: GameRow;
  homeTeam: string;
  awayTeam: string;
  market: "spreads" | "totals";
  selection: Selection;
  /** Team abbreviation, "Over" or "Under". */
  side: string;
  /** Systems on this side, and the line each one saw. */
  systems: { id: string; line: number }[];
  /** Best-valued price on this side at the owner's books, and at any book, against Pinnacle. */
  mine: ValueRow | null;
  any: ValueRow | null;
}

export interface TeaserPick {
  gameId: string;
  kickoffUtc: string;
  homeTeam: string;
  awayTeam: string;
  side: string;
  line: number;
  teasedLine: number;
  systems: string[];
}

type Side = Pick<
  SystemPickRow,
  "strategy" | "gameId" | "homeTeam" | "awayTeam" | "market" | "side" | "line"
>;

const selectionOf = (p: Side): Selection =>
  p.market === "total"
    ? p.side === "under"
      ? "UNDER"
      : "OVER"
    : p.side === p.homeTeam
      ? "HOME"
      : "AWAY";

/** Open model-edge positions keep the line they took; the other systems' picks move with the market. */
export function openModelEdges(rows: readonly PaperPositionRow[], now: string): PaperPositionRow[] {
  return rows.filter(
    (r) => r.strategy.startsWith("model-edge") && r.result === null && r.kickoffUtc > now,
  );
}

export function weekBoard({
  picks,
  edges,
  games,
  eventIds,
  mine,
  any,
  now,
}: {
  picks: readonly SystemPickRow[];
  edges: readonly PaperPositionRow[];
  games: readonly { game: GameRow; quotes: readonly LatestQuoteRow[] }[];
  /** nflverse game id → odds event id. */
  eventIds: ReadonlyMap<string, string>;
  mine: ReadonlySet<string>;
  any: ReadonlySet<string>;
  now: Date;
}): WeekPick[] {
  const byEvent = new Map(games.map((g) => [g.game.id, g]));
  const values = new Map<string, { mine: ValueRow[]; any: ValueRow[] }>();
  const out = new Map<string, WeekPick>();
  for (const p of [...picks, ...edges] as Side[]) {
    if (isTeaser(p.strategy)) continue;
    const eventId = eventIds.get(p.gameId);
    const g = eventId ? byEvent.get(eventId) : undefined;
    if (!g) continue;
    const selection = selectionOf(p);
    const market = p.market === "total" ? "totals" : "spreads";
    const key = `${p.gameId}|${market}|${selection}`;
    const row = out.get(key);
    if (row) {
      if (!row.systems.some((s) => s.id === p.strategy))
        row.systems.push({ id: p.strategy, line: p.line });
      continue;
    }
    let v = values.get(g.game.id);
    if (!v) {
      const quotes = g.quotes.map((q) => toNormalizedQuote(g.game, q));
      const at = { kickoff: g.game.commenceTime, now };
      v = { mine: findValue(quotes, mine, at), any: findValue(quotes, any, at) };
      values.set(g.game.id, v);
    }
    // findValue sorts by value, so the first match is the best line and price for the side. Prices it
    // set aside as errors or stale are not offered.
    const best = (rows: ValueRow[]) =>
      rows.find(
        (r) =>
          r.market === market &&
          r.selection === selection &&
          r.status !== "error" &&
          r.status !== "excluded",
      ) ?? null;
    out.set(key, {
      key,
      game: g.game,
      homeTeam: p.homeTeam,
      awayTeam: p.awayTeam,
      market,
      selection,
      side: market === "totals" ? (selection === "UNDER" ? "Under" : "Over") : p.side,
      systems: [{ id: p.strategy, line: p.line }],
      mine: best(v.mine),
      any: best(v.any),
    });
  }
  const worth = (p: WeekPick) => p.mine?.value ?? p.any?.value ?? -Infinity;
  return [...out.values()].sort(
    (a, b) =>
      worth(b) - worth(a) ||
      b.systems.length - a.systems.length ||
      a.game.commenceTime.localeCompare(b.game.commenceTime),
  );
}

/** Legs that qualify now, one row per game, in kickoff order (the order the tickets pair them). */
export function teaserPicks(picks: readonly SystemPickRow[]): TeaserPick[] {
  const out = new Map<string, TeaserPick>();
  for (const p of picks) {
    if (!isTeaser(p.strategy) || p.teasedLine === null) continue;
    const key = `${p.gameId}|${p.side}`;
    const row = out.get(key);
    if (row) row.systems.push(p.strategy);
    else
      out.set(key, {
        gameId: p.gameId,
        kickoffUtc: p.kickoffUtc,
        homeTeam: p.homeTeam,
        awayTeam: p.awayTeam,
        side: p.side,
        line: p.line,
        teasedLine: p.teasedLine,
        systems: [p.strategy],
      });
  }
  return [...out.values()].sort(
    (a, b) => a.kickoffUtc.localeCompare(b.kickoffUtc) || a.side.localeCompare(b.side),
  );
}
