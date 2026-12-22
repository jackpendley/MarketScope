// How the live checker's prices read on the page (MS-117). Pure.

import type { PriceAlertRow } from "@marketscope/db";
import { formatAge, formatPoint } from "@marketscope/shared";

/** Without a check for this long, nobody knows what is still there. */
export const STALE_MINUTES = 5;

const minutes = (from: string, to: number) => (to - Date.parse(from)) / 60_000;

export type LiveStatus = "there" | "unknown" | "gone";

export function alertStatus(row: PriceAlertRow, now: Date): { status: LiveStatus; text: string } {
  const stood = minutes(row.firstSeenAt, Date.parse(row.lastSeenAt));
  const lasted = stood < 1 ? "under a minute" : formatAge(stood);
  const ago = minutes(row.lastSeenAt, now.getTime());
  if (row.endedAt === null)
    return ago <= STALE_MINUTES
      ? { status: "there", text: stood < 1 ? "Just appeared" : `Standing for ${lasted}` }
      : { status: "unknown", text: `Not checked for ${formatAge(ago)}` };
  const why = {
    price: "the book moved",
    value: "no longer better",
    missing: "taken down",
    unwatched: "we stopped checking",
  }[row.endReason ?? "unwatched"];
  return { status: "gone", text: `Lasted ${lasted}: ${why}` };
}

export function alertSide(row: PriceAlertRow): string {
  if (row.market === "totals") return `${row.selection === "OVER" ? "Over" : "Under"} ${row.point}`;
  const team = (row.selection === "HOME" ? row.homeTeam : row.awayTeam).split(" ").at(-1);
  return row.market === "h2h" ? `${team} to win` : `${team} ${formatPoint(row.point!, "spreads")}`;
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
