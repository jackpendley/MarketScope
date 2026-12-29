// How the live checker's prices read on the page (MS-117). Pure.

import type { PriceAlertRow } from "@marketscope/db";
import {
  findGoodPrices,
  formatAge,
  formatPoint,
  LIVE_GAP_MINUTES,
  minutesStood,
  STRONG_PRICE,
  weaknesses,
  type LivePrice,
  type NormalizedQuote,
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
    value: "no longer better",
    missing: "taken down",
    unwatched: "we stopped checking",
    stronger: "then it became a stronger price",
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

export type TopPrice = LivePrice &
  Pick<
    PriceAlertRow,
    "eventId" | "homeTeam" | "awayTeam" | "bookId" | "market" | "selection" | "americanPrice"
  >;

const top = (prices: readonly TopPrice[], books: ReadonlySet<string>) =>
  prices
    .filter((p) => p.value >= STRONG_PRICE.minValue && books.has(p.bookId))
    .sort((a, b) => weaknesses(a).length - weaknesses(b).length || b.value - a.value);

/** Prices 3% or more better than fair at these books in the newest live check, the alert's kind first. */
export function topLive(rows: readonly PriceAlertRow[], books: ReadonlySet<string>, now: Date) {
  const there = rows.filter((row) => alertStatus(row, now).status === "there");
  return top(
    there.map((row) => ({ ...row, value: row.lastValue })),
    books,
  );
}

/** The same rule on each game's last stored snapshot, for when the checker isn't running. */
export function topStored(
  games: readonly {
    game: { id: string; homeTeam: string; awayTeam: string; commenceTime: string };
    quotes: readonly NormalizedQuote[];
  }[],
  books: ReadonlySet<string>,
) {
  return top(
    games.flatMap(({ game, quotes }) => {
      const at = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
      const newest = quotes.filter((q) => q.observedAt === at);
      return findGoodPrices(newest, game.commenceTime).good.map((g) => ({
        ...g,
        eventId: game.id,
        homeTeam: game.homeTeam,
        awayTeam: game.awayTeam,
        kickoff: game.commenceTime,
        firstSeenAt: at,
        lastSeenAt: at,
      }));
    }),
    books,
  );
}

/** What kind of price it is. `once`: seen in a single snapshot, so nobody knows how long it lasted. */
export function priceKind(p: LivePrice, once = false): string {
  const names = { "different line": "Different line", early: "Early", new: "New" } as const;
  const weak = weaknesses(p).filter((w) => !(once && w === "new"));
  if (weak.length > 0) return weak.map((w) => names[w]).join(", ");
  return once ? "Exact line, under 3 days" : "Strongest kind";
}
