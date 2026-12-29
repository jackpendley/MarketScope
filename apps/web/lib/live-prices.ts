// How the live checker's prices read on the page (MS-117, MS-168). Pure.

import type { alertRecord, PriceAlertRow } from "@marketscope/db";
import { formatAge, formatPoint, LIVE_GAP_MINUTES, minutesStood } from "@marketscope/shared";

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
