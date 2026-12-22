import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import { listUserBooks, type GameRow } from "@marketscope/db";
import {
  FEE_NOTES,
  formatAge,
  formatAmericanOdds,
  formatPoint,
  MARKET_LABELS,
  MARKETS,
} from "@marketscope/shared";
import { DataUnavailable, Notice } from "@/components/data-states";
import { matchesTeamSearch } from "@/lib/board-filters";
import { toNormalizedQuote } from "@/lib/game-data";
import { myBookIds } from "@/lib/my-books";
import { MAX_GAMES } from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { hasSyntheticData, loadGamesWithQuotes } from "@/lib/server/games";
import { currentOwnerId } from "@/lib/server/owner";
import {
  parseShopFilters,
  SHOP_BOOKS,
  SHOP_DAYS,
  shopLines,
  type ShopFilters,
  type ShopLine,
  type ShopSide,
} from "@/lib/shop";
import { formatKickoff } from "@/lib/time";

export const metadata: Metadata = { title: "Line Shop" };

const HOUR = 3_600_000;
/** Older than this, a price is a lead to check rather than something to act on. */
const RECHECK_MINUTES = 30;

const short = (team: string) => team.split(" ").at(-1) ?? team;

export default async function ShopPage(props: PageProps<"/shop">) {
  await connection();
  const now = new Date();
  let data;
  try {
    const db = getDb();
    const owner = await currentOwnerId();
    const mine = owner ? myBookIds(await listUserBooks(db, owner)) : null;
    const filters = parseShopFilters(await props.searchParams, mine);
    const games = await loadGamesWithQuotes(db, {
      from: now.toISOString(),
      to: new Date(now.getTime() + filters.days * 24 * HOUR).toISOString(),
      limit: MAX_GAMES,
    });
    data = { mine, filters, games };
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const { mine, filters, games } = data;
  const shown = games
    .filter(({ game }) => matchesTeamSearch(game, filters.q))
    .map(({ game, quotes }) => ({
      game,
      observedAt: quotes.reduce((max, x) => (x.observedAt > max ? x.observedAt : max), ""),
      lines: shopLines(
        quotes.map((x) => toNormalizedQuote(game, x)),
        filters.books,
      ).filter((l) => !filters.market || l.market === filters.market),
    }))
    .filter((g) => g.lines.length > 0);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Line Shop</h1>
        <p className="max-w-3xl text-sm text-muted">
          The best price at every exact line, after exchange fees. Margin left is what the two best
          prices together still cost: the closer to zero, the better the shopping. A good price is
          not by itself a good bet.
        </p>
      </div>

      {hasSyntheticData(games) && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <Filters filters={filters} hasMine={mine !== null} />

      {shown.length === 0 ? (
        <Notice title="No prices match these filters.">
          Try more books, a longer window, or a different team.
        </Notice>
      ) : (
        shown.map(({ game, observedAt, lines }) => (
          <GameLines key={game.id} game={game} observedAt={observedAt} lines={lines} now={now} />
        ))
      )}

      <p className="max-w-4xl text-xs text-subtle">
        Prices are periodic snapshots, not live odds: confirm in the book before relying on one.
        Exchange prices are ranked after an assumed fee: Kalshi, {FEE_NOTES.kalshi}; ProphetX,{" "}
        {FEE_NOTES.prophetx}. The posted price is shown. Our data source doesn&apos;t say whether
        its exchange prices already include fees, so exchanges may be slightly better than ranked.
        Caesars, bet365 and Fanatics have no live prices on the current data plan.
      </p>
    </div>
  );
}

function Filters({ filters, hasMine }: { filters: ShopFilters; hasMine: boolean }) {
  const field = "rounded border border-line bg-canvas px-2 py-1 text-fg";
  // Presets keep the other filters. Submitting the form uses exactly the books checked.
  const presets: [ShopFilters["set"], string][] = [
    ["all", "All Arizona books"],
    ...(hasMine ? ([["mine", "My books"]] as [ShopFilters["set"], string][]) : []),
  ];
  const presetHref = (set: string) =>
    `/shop?${new URLSearchParams({ set, q: filters.q, market: filters.market ?? "", days: String(filters.days) })}`;
  return (
    <form
      method="get"
      action="/shop"
      className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm"
    >
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Team</span>
        <input type="search" name="q" defaultValue={filters.q} className={`w-36 ${field}`} />
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Market</span>
        <select name="market" defaultValue={filters.market ?? ""} className={field}>
          <option value="">All markets</option>
          {MARKETS.map((m) => (
            <option key={m} value={m}>
              {MARKET_LABELS[m]}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Kickoff within</span>
        <select name="days" defaultValue={String(filters.days)} className={field}>
          {SHOP_DAYS.map((d) => (
            <option key={d} value={d}>
              {d === 1 ? "24 hours" : `${d} days`}
            </option>
          ))}
        </select>
      </label>
      <input type="hidden" name="set" value="custom" />
      <fieldset>
        <legend className="mb-1 text-xs text-muted">Books</legend>
        <div className="mb-1.5 flex flex-wrap gap-x-4">
          {presets.map(([set, label]) => (
            <Link
              key={set}
              href={presetHref(set)}
              aria-current={filters.set === set ? "true" : undefined}
              className={
                filters.set === set ? "font-medium text-fg" : "text-accent hover:underline"
              }
            >
              {label}
            </Link>
          ))}
          {hasMine && (
            <Link href="/account#my-books" className="text-accent hover:underline">
              Edit my books
            </Link>
          )}
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          {SHOP_BOOKS.map((b) => (
            <label key={`${b.id}|${filters.books.has(b.id)}`} className="flex items-center gap-1.5">
              <input
                type="checkbox"
                name="books"
                value={b.id}
                defaultChecked={filters.books.has(b.id)}
                className="accent-accent"
              />
              {b.displayName}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex items-center gap-3">
        <button
          type="submit"
          className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90"
        >
          Apply
        </button>
      </div>
    </form>
  );
}

function GameLines({
  game,
  observedAt,
  lines,
  now,
}: {
  game: GameRow;
  observedAt: string;
  lines: ShopLine[];
  now: Date;
}) {
  const age = (now.getTime() - Date.parse(observedAt)) / 60_000;
  const name = (side: ShopSide) =>
    side.selection === "HOME"
      ? short(game.homeTeam)
      : side.selection === "AWAY"
        ? short(game.awayTeam)
        : side.selection === "OVER"
          ? "Over"
          : "Under";
  return (
    <section aria-labelledby={`shop-${game.id}`} className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={`shop-${game.id}`} className="font-medium">
          <Link href={`/nfl/games/${game.id}`} className="hover:text-accent">
            {game.awayTeam} <span className="text-muted">@</span> {game.homeTeam}
          </Link>
          <span className="ml-3 text-sm font-normal text-muted">
            {formatKickoff(game.commenceTime)}
          </span>
        </h2>
        <p className={`text-xs ${age > RECHECK_MINUTES ? "text-warn" : "text-muted"}`}>
          Prices {formatAge(age)} old{age > RECHECK_MINUTES && ": recheck before using"}
        </p>
      </div>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[720px] text-sm">
          <caption className="sr-only">
            Best prices for {game.awayTeam} at {game.homeTeam}
          </caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                Market
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Away or over
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Home or under
              </th>
              <th scope="col" className="px-4 py-2 text-right font-medium">
                Margin left
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l) => (
              <tr key={`${l.market}|${l.line}`} className="border-t border-line/60 align-top">
                <th scope="row" className="whitespace-nowrap px-4 py-2 text-left font-normal">
                  {MARKET_LABELS[l.market]}
                  <span className="block text-xs text-muted">
                    {l.books} {l.books === 1 ? "book" : "books"}
                  </span>
                </th>
                {l.sides.map((side) => (
                  <td key={side.selection} className="px-3 py-2">
                    <SideOffers side={side} market={l.market} name={name(side)} />
                  </td>
                ))}
                <td className="px-4 py-2 text-right tabular-nums">
                  {l.marginLeft === null ? (
                    <span className="text-subtle">—</span>
                  ) : (
                    `${(100 * l.marginLeft).toFixed(1)}%`
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function SideOffers({
  side,
  market,
  name,
}: {
  side: ShopSide;
  market: ShopLine["market"];
  name: string;
}) {
  return (
    <div>
      <div className="text-xs text-muted">
        {name} {side.point !== null && formatPoint(side.point, market)}
      </div>
      {side.offers.length === 0 ? (
        <span className="text-subtle">No price</span>
      ) : (
        <ul className="flex flex-wrap gap-x-3 gap-y-0.5">
          {side.offers.map((o) => {
            const best = side.best.has(o.bookId);
            return (
              <li key={o.bookId} className={best ? "font-semibold text-best" : "text-fg"}>
                <span className="tabular-nums">{formatAmericanOdds(o.americanPrice)}</span>{" "}
                <span className="text-xs">{o.bookName}</span>
                {best && <span className="sr-only"> (best)</span>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
