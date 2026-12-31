import {
  alertRecord,
  getBankroll,
  lastCrossedCheck,
  lastLiveCheck,
  listCrossedPrices,
  listPriceAlerts,
  listUserBets,
  listUserBooks,
  type GameRow,
} from "@marketscope/db";
import {
  CROSSED,
  decimalToAmerican,
  formatAge,
  formatAmericanOdds,
  formatPoint,
} from "@marketscope/shared";
import { notFound } from "next/navigation";
import { AppLink as Link } from "@/components/app-link";
import { GameAndTime } from "@/components/phone-short";
import { DataUnavailable, Notice } from "@/components/data-states";
import { OddsFilters } from "@/components/odds-filters";
import { usualLimits } from "@/lib/crossed-view";
import { toNormalizedQuote } from "@/lib/game-data";
import { myBookIds } from "@/lib/my-books";
import { matchesTeamSearch, parseOddsFilters, type SearchParams } from "@/lib/odds-filters";
import { MAX_GAMES } from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { hasSyntheticData, loadGamesWithQuotes } from "@/lib/server/games";
import { currentOwnerId } from "@/lib/server/owner";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";
import {
  alertNote,
  findValue,
  MIN_VALUE,
  RECHECK_MINUTES,
  type ValueRow,
} from "@/lib/value-finder";
import { CrossedPrices } from "./crossed-prices";
import { RealValue } from "./real-value";

const HOUR = 3_600_000;
const OTHERS_SHOWN = 20;
const pct = (x: number, digits = 1) =>
  `${x < 0 ? "−" : x > 0 ? "+" : ""}${Math.abs(100 * x).toFixed(digits)}%`;

interface Row extends ValueRow {
  game: GameRow;
  ageMinutes: number;
  note: string;
}

function side(r: Row): string {
  const team = (r.selection === "HOME" ? r.game.homeTeam : r.game.awayTeam).split(" ").at(-1);
  if (r.market === "totals") return `${r.selection === "OVER" ? "Over" : "Under"} ${r.point}`;
  return r.market === "h2h" ? `${team} to win` : `${team} ${formatPoint(r.point!, "spreads")}`;
}

/** Prices better than Pinnacle's fair price, for the owner's own use (MS-095, ADR-108, ADR-121). */
export async function ValueView({ params }: { params: SearchParams }) {
  const zone = await viewerZone();
  const now = new Date();
  let data;
  try {
    const db = getDb();
    const owner = await currentOwnerId();
    if (owner) {
      const mine = myBookIds(await listUserBooks(db, owner));
      const filters = parseOddsFilters(params, mine);
      const [games, live, lastCheck, record, bankroll, crossed, crossedCheck, bets] =
        await Promise.all([
          loadGamesWithQuotes(db, {
            from: now.toISOString(),
            to: new Date(now.getTime() + filters.days * 24 * HOUR).toISOString(),
            limit: MAX_GAMES,
          }),
          listPriceAlerts(db, new Date(now.getTime() - 24 * HOUR).toISOString()),
          lastLiveCheck(db),
          alertRecord(db),
          getBankroll(db, owner),
          listCrossedPrices(
            db,
            now.toISOString(),
            new Date(now.getTime() - CROSSED.freshMinutes * 60_000).toISOString(),
          ),
          lastCrossedCheck(db),
          listUserBets(db, owner),
        ]);
      data = {
        filters,
        games,
        live,
        lastCheck,
        record,
        bankroll,
        mine: new Set(mine),
        crossed,
        crossedCheck,
        limits: usualLimits(bets),
      };
    }
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  if (!data) notFound();
  const { filters, games, live, lastCheck, record, bankroll, mine } = data;
  const { crossed, crossedCheck, limits } = data;
  const matching = games.filter(({ game }) => matchesTeamSearch(game, filters.q));
  const rows: Row[] = matching
    .flatMap(({ game, quotes }) => {
      const normalized = quotes.map((x) => toNormalizedQuote(game, x));
      const newest = quotes.reduce((max, x) => (x.observedAt > max ? x.observedAt : max), "");
      const ageMinutes = (now.getTime() - Date.parse(newest)) / 60_000;
      return findValue(normalized, filters.books, game.commenceTime).map((r) => ({
        ...r,
        game,
        ageMinutes,
        note: alertNote(r, game.commenceTime, now, zone),
      }));
    })
    .filter((r) => !filters.market || r.market === filters.market)
    .sort((a, b) => b.value - a.value);
  const flagged = rows.filter((r) => r.status === "value");
  const others = rows.filter((r) => r.status !== "value");
  const oldest = Math.max(0, ...rows.map((r) => r.ageMinutes));

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Value Finder</h1>
        <p className="max-w-3xl text-sm text-muted">
          Prices that beat what they are worth, and the best price on any side. Only your account
          can see this page.
        </p>
      </div>

      {hasSyntheticData(games) && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <RealValue
        rows={live}
        mine={mine}
        record={record}
        lastCheck={lastCheck}
        bankroll={bankroll}
        now={now}
      />

      <CrossedPrices
        rows={crossed}
        mine={mine}
        limits={limits}
        lastCheck={crossedCheck}
        now={now}
      />

      <div>
        <h2 className="font-medium">Compare any price with Pinnacle</h2>
        <p className="max-w-3xl text-sm text-muted">
          For finding the best price on a side you already want, at the same exact line. Prices are
          at most 5 minutes old while a game is within 3 days, and from our last snapshot otherwise.
          A gap to Pinnacle is not proven value: on 2023–24, prices with a gap of 1% or more were
          worth −0.4% per unit by the close (−0.8% to −0.1%, 1,304 prices).{" "}
          <Link href="/research" className="underline">
            See the study
          </Link>
          .
        </p>
      </div>
      <OddsFilters filters={filters} hasMine />

      {rows.length > 0 && oldest > RECHECK_MINUTES && (
        <Notice tone="warn" title={`These prices are up to ${formatAge(oldest)} old.`}>
          Check that the book still has the same line and price, and that Pinnacle hasn&apos;t
          moved, before relying on one.
        </Notice>
      )}

      {rows.length === 0 ? (
        <Notice title="Nothing to compare.">
          No upcoming game matching these filters has a Pinnacle price at the same line as one of
          these books in its newest snapshot.
        </Notice>
      ) : (
        <>
          <section aria-labelledby="value-found" className="space-y-2">
            <h3 id="value-found" className="font-medium">
              Better than Pinnacle <span className="text-muted">({flagged.length})</span>
            </h3>
            {flagged.length === 0 ? (
              <p className="text-sm text-muted">
                No price is {100 * MIN_VALUE}% better than Pinnacle&apos;s right now.
              </p>
            ) : (
              <ValueTable caption="Prices better than Pinnacle's" rows={flagged} />
            )}
          </section>
          {others.length > 0 && (
            <details className="space-y-2">
              <summary className="cursor-pointer text-sm text-accent">
                Closest of the rest ({Math.min(others.length, OTHERS_SHOWN)} of {others.length})
              </summary>
              <ValueTable caption="Other prices, best first" rows={others.slice(0, OTHERS_SHOWN)} />
            </details>
          )}
        </>
      )}

      <p className="max-w-4xl text-xs text-subtle">
        Fair price: Pinnacle&apos;s two prices with the margin removed (Shin&apos;s method), an
        estimate and not a certainty. On whole-number lines, values are per bet decided. Kalshi and
        ProphetX are valued after fees, and our data doesn&apos;t show how much money is available
        at their prices. Pinnacle isn&apos;t available in Arizona and is used only as a reference.
      </p>
    </div>
  );
}

async function ValueTable({ caption, rows }: { caption: string; rows: Row[] }) {
  const zone = await viewerZone();
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full min-w-[720px] text-sm phone-cards">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Side
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Best price
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Fair price
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Gap to Pinnacle
            </th>
            <th scope="col" className="px-4 py-2 text-right font-medium">
              Alert
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={`${r.game.id}|${r.market}|${r.selection}|${r.point}`}
              className="border-t border-line/60 align-top"
            >
              <th scope="row" className="px-4 py-2 text-left font-normal">
                <span className="font-medium">{side(r)}</span>
                <Link
                  href={`/nfl/games/${r.game.id}`}
                  className="block text-xs text-muted hover:text-accent max-sm:py-1"
                >
                  <GameAndTime
                    away={r.game.awayTeam}
                    home={r.game.homeTeam}
                    time={formatKickoff(r.game.commenceTime, zone)}
                  />
                </Link>
              </th>
              <td data-label="Best price" className="px-3 py-2">
                <span className="sm:whitespace-nowrap">
                  <span className="tabular-nums">{formatAmericanOdds(r.offer.americanPrice)}</span>{" "}
                  {r.offer.bookName}
                </span>
                <span className="block text-xs text-muted">
                  {r.ageMinutes < 1 ? "Just collected" : `${formatAge(r.ageMinutes)} old`}
                  {r.exchange &&
                    `, ${formatAmericanOdds(Math.round(decimalToAmerican(r.offer.netDecimal)))} after fees`}
                </span>
              </td>
              <td data-label="Fair price" className="px-3 py-2 text-right tabular-nums">
                {formatAmericanOdds(Math.round(decimalToAmerican(1 / r.fairProbability)))}
                <span className="block text-xs text-muted">
                  {(100 * r.fairProbability).toFixed(1)}%
                </span>
              </td>
              <td
                data-label="Gap to Pinnacle"
                className={`px-3 py-2 text-right tabular-nums phone-key ${r.status === "value" ? "font-semibold text-best" : ""}`}
              >
                {pct(r.value)}
              </td>
              <td data-label="Alert" className="px-4 py-2 text-right text-xs text-muted">
                {r.note}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
