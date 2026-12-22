// Parses the odds page's search params (/nfl, every view) into validated filters. Pure; unknown
// values fall back to defaults instead of erroring (it's a UI filter, not an API).
import { BOARD_BOOKS, isMarket, type Market } from "@marketscope/shared";
import type { EventBoard } from "@/lib/odds-board";
import { SHOP_BOOKS } from "@/lib/shop";

export type OddsView = "board" | "price" | "value";
export type BookSet = "all" | "mine" | "custom";

export interface OddsFilters {
  view: OddsView;
  q: string;
  market: Market | null;
  days: number;
  set: BookSet;
  books: ReadonlySet<string>;
}

export const DAY_OPTIONS = [1, 3, 7, 14] as const;

/** The books each view can show. The board and its consensus stay the original five (ADR-107). */
export const VIEW_BOOKS = { board: BOARD_BOOKS, price: SHOP_BOOKS, value: SHOP_BOOKS } as const;

export type SearchParams = Record<string, string | string[] | undefined>;
const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export const oddsView = (sp: SearchParams): OddsView => {
  const view = first(sp.view);
  return view === "price" || view === "value" ? view : "board";
};

/** `mine` is null for anyone but the owner, who alone has a My books filter (ADR-108). */
export function parseOddsFilters(sp: SearchParams, mine: readonly string[] | null): OddsFilters {
  const view = oddsView(sp);
  const valid = new Set(VIEW_BOOKS[view].map((b) => b.id));
  const chosen = [sp.books ?? []].flat().filter((b) => valid.has(b));
  const wanted = first(sp.set);
  // No books selected means every book: an empty page helps no one.
  const set: BookSet =
    wanted === "mine" && mine
      ? "mine"
      : wanted !== "all" && wanted !== "mine" && chosen.length > 0
        ? "custom"
        : "all";
  const market = first(sp.market) ?? "";
  const days = Number(first(sp.days));
  return {
    view,
    q: (first(sp.q) ?? "").trim().slice(0, 50),
    market: isMarket(market) ? market : null,
    days: DAY_OPTIONS.find((d) => d === days) ?? 7,
    set,
    books: new Set(set === "custom" ? chosen : set === "mine" ? mine! : valid),
  };
}

/** The odds page with these filters, using a whole set of books. */
export function oddsHref(
  { view, q, market, days }: Pick<OddsFilters, "view"> & Partial<OddsFilters>,
  set: BookSet = "all",
): string {
  const params = new URLSearchParams();
  if (view !== "board") params.set("view", view);
  if (set !== "all") params.set("set", set);
  if (q) params.set("q", q);
  if (market) params.set("market", market);
  if (days) params.set("days", String(days));
  const qs = params.toString();
  return qs ? `/nfl?${qs}` : "/nfl";
}

export function matchesTeamSearch(
  board: Pick<EventBoard, "homeTeam" | "awayTeam">,
  q: string,
): boolean {
  if (!q) return true;
  const needle = q.toLowerCase();
  return (
    board.homeTeam.toLowerCase().includes(needle) || board.awayTeam.toLowerCase().includes(needle)
  );
}
