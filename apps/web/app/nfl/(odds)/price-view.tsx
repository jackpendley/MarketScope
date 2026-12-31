import { AppLink as Link } from "@/components/app-link";
import { listUserBooks, type GameRow } from "@marketscope/db";
import {
  FEE_NOTES,
  formatAge,
  formatAmericanOdds,
  formatPoint,
  MARKET_LABELS,
} from "@marketscope/shared";
import { DataUnavailable, Notice } from "@/components/data-states";
import { OddsFilters } from "@/components/odds-filters";
import { PhoneIntro } from "@/components/phone-intro";
import { toNormalizedQuote } from "@/lib/game-data";
import { myBookIds } from "@/lib/my-books";
import { matchesTeamSearch, parseOddsFilters, type SearchParams } from "@/lib/odds-filters";
import { MAX_GAMES } from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { hasSyntheticData, loadGamesWithQuotes } from "@/lib/server/games";
import { currentOwnerId } from "@/lib/server/owner";
import { shopLines, type ShopLine, type ShopSide } from "@/lib/shop";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";

const HOUR = 3_600_000;
/** Older than this, a price is a lead to check rather than something to act on. */
const RECHECK_MINUTES = 30;

const short = (team: string) => team.split(" ").at(-1) ?? team;

/** The best price at every exact line, across every book we collect (MS-092). */
export async function PriceView({ params }: { params: SearchParams }) {
  const now = new Date();
  let data;
  try {
    const db = getDb();
    const owner = await currentOwnerId();
    const mine = owner ? myBookIds(await listUserBooks(db, owner)) : null;
    const filters = parseOddsFilters(params, mine);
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
    <div className="space-y-5 max-sm:space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Best Price</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          The best price at every exact line, after exchange fees. Margin left is what the two best
          prices together still cost: the closer to zero, the better the shopping. A good price is
          not by itself a good bet.
        </PhoneIntro>
      </div>

      {hasSyntheticData(games) && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <OddsFilters filters={filters} hasMine={mine !== null} />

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
        bet365, Desert Diamond and BetCris have no feed. Desert Diamond&apos;s odds usually match
        Bally Bet&apos;s.
      </p>
    </div>
  );
}

async function GameLines({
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
  const zone = await viewerZone();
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
          <Link
            href={`/nfl/games/${game.id}`}
            className="hover:text-accent max-sm:block max-sm:py-1"
          >
            {game.awayTeam} <span className="text-muted">@</span> {game.homeTeam}
          </Link>
          <span className="ml-3 text-sm font-normal text-muted max-sm:ml-0">
            {formatKickoff(game.commenceTime, zone)}
          </span>
        </h2>
        <p className={`text-xs ${age > RECHECK_MINUTES ? "text-warn" : "text-muted"}`}>
          Prices {formatAge(age)} old{age > RECHECK_MINUTES && ": recheck before using"}
        </p>
      </div>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[720px] text-sm phone-cards phone-cols-2">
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
                <td
                  data-label="Margin left"
                  className="px-4 py-2 text-right tabular-nums phone-key"
                >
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
