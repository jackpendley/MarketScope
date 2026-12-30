// How the live checker's prices read on the page (MS-117, MS-168). Pure.

import type { alertRecord, PriceAlertRow } from "@marketscope/db";
import {
  formatAge,
  formatAmericanOdds,
  formatPoint,
  LIVE_BOOKS,
  LIVE_GAP_MINUTES,
  minutesStood,
  TESTED_BOOKS,
} from "@marketscope/shared";

/** Without a check for this long, nobody knows what is still there. */
export const isStale = (lastCheck: string | null, now: Date) =>
  lastCheck === null || minutes(lastCheck, now.getTime()) > LIVE_GAP_MINUTES;

const minutes = (from: string, to: number) => (to - Date.parse(from)) / 60_000;

export type LiveStatus = "there" | "unknown" | "gone";

export function alertStatus(row: PriceAlertRow, now: Date): { status: LiveStatus; text: string } {
  const stood = minutesStood(row);
  const lasted = stood < 1 ? "under a minute" : formatAge(stood);
  const ago = minutes(row.lastSeenAt, now.getTime());
  if (row.endedAt === null)
    return ago <= LIVE_GAP_MINUTES
      ? { status: "there", text: stood < 1 ? "Just appeared" : `Standing for ${lasted}` }
      : { status: "unknown", text: `Not checked for ${formatAge(ago)}` };
  const why = {
    price: "the book moved",
    value: "no longer worth it",
    missing: "taken down",
    unwatched: "we stopped checking",
  }[row.endReason ?? "unwatched"];
  return { status: "gone", text: `Lasted ${lasted}: ${why}` };
}

export function alertSide(
  row: Pick<PriceAlertRow, "market" | "selection" | "point" | "homeTeam" | "awayTeam">,
): string {
  if (row.market === "totals") return `${row.selection === "OVER" ? "Over" : "Under"} ${row.point}`;
  const team = (row.selection === "HOME" ? row.homeTeam : row.awayTeam).split(" ").at(-1);
  return row.market === "h2h" ? `${team} to win` : `${team} ${formatPoint(row.point!, "spreads")}`;
}

export const bookName = (id: string) => LIVE_BOOKS.find((b) => b.id === id)?.displayName ?? id;

type Item = { row: PriceAlertRow; status: LiveStatus; text: string };
export interface SideItem extends Item {
  /** A book the rule was tested at has this side too. Without one, the value isn't proven (ADR-179). */
  proven: boolean;
  /** The same side at other books, best first. */
  others: PriceAlertRow[];
}

/** One line per side of a game, led by its best price; proven sides first. A price seen gone in the app never leads another. */
export function bySide(items: readonly Item[]): SideItem[] {
  const sides = new Map<string, Item[]>();
  for (const x of items) {
    const key = [x.row.eventId, x.row.market, x.row.selection].join("|");
    sides.set(key, [...(sides.get(key) ?? []), x]);
  }
  const gone = (x: Item) => Number(x.row.appCheck === "gone");
  return [...sides.values()]
    .map((all) => {
      const [lead, ...rest] = [...all].sort(
        (a, b) => gone(a) - gone(b) || b.row.lastValue - a.row.lastValue,
      );
      return {
        ...lead!,
        proven: all.some((x) => TESTED_BOOKS.has(x.row.bookId)),
        others: rest.filter((x) => !gone(x)).map((x) => x.row),
      };
    })
    .sort((a, b) => Number(b.proven) - Number(a.proven) || b.row.lastValue - a.row.lastValue);
}

const MOST_OTHERS = 3;
/** "Also +102 DraftKings, −2 +105 Caesars": the owner's own books first, with the line where it differs. */
export function othersText(item: SideItem, mine: ReadonlySet<string>): string | null {
  if (item.others.length === 0) return null;
  const sorted = [...item.others].sort(
    (a, b) => Number(mine.has(b.bookId)) - Number(mine.has(a.bookId)),
  );
  const shown = sorted.slice(0, MOST_OTHERS).map((o) => {
    const line =
      o.point === item.row.point || o.point === null
        ? ""
        : `${o.market === "spreads" ? formatPoint(o.point, "spreads") : o.point} at `;
    return `${line}${formatAmericanOdds(o.americanPrice)} ${bookName(o.bookId)}`;
  });
  const more = sorted.length - shown.length;
  return `Also ${shown.join(", ")}${more > 0 ? ` and ${more} more` : ""}`;
}

/** Standing prices first, best value first; then the rest, newest first. */
export function orderAlerts(rows: readonly PriceAlertRow[], now: Date) {
  const items = rows.map((row) => ({ row, ...alertStatus(row, now) }));
  const there = items.filter((x) => x.status === "there");
  return {
    there: there.sort((a, b) => b.row.lastValue - a.row.lastValue),
    earlier: items.filter((x) => x.status !== "there"),
  };
}

/** What the alerts sent so far were worth just before kickoff, with a 95% range once there are enough. */
export function recordText(r: Awaited<ReturnType<typeof alertRecord>>): string {
  const pct = (x: number) => `${x < 0 ? "−" : "+"}${Math.abs(100 * x).toFixed(1)}%`;
  const sent = `${r.sent} ${r.sent === 1 ? "alert" : "alerts"} sent so far.`;
  if (r.closed === 0 || r.value === null || r.predicted === null)
    return `${sent} None has reached kickoff yet.`;
  const half = r.closed >= 10 && r.spread !== null ? (1.96 * r.spread) / Math.sqrt(r.closed) : null;
  const range = half === null ? "" : ` (${pct(r.value - half)} to ${pct(r.value + half)})`;
  return `${sent} At the close, ${r.closed} averaged ${pct(r.value)}${range}, against ${pct(r.predicted)} predicted.${half === null ? " Too few to judge." : ""}`;
}
