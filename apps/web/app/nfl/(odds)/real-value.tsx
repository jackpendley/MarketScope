import type { alertRecord, PriceAlertRow } from "@marketscope/db";
import {
  americanToDecimal,
  BET_SIZE,
  betSizes,
  decimalToAmerican,
  formatAge,
  formatAmericanOdds,
  formatPoint,
  LIVE_EVERY_MINUTES,
  LIVE_FAST_HOURS,
  REAL_VALUE,
  worthlessAt,
} from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import { GameAndTime } from "@/components/phone-short";
import {
  alertSide,
  bookName,
  bySide,
  isStale,
  orderAlerts,
  othersText,
  recordText,
  type SideItem,
} from "@/lib/live-prices";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";
import { markAlert } from "./live-actions";

/** Prices predicted to be worth 1% or more, now and in the last day (MS-168, ADR-176). Owner only: the page has checked. */
export function RealValue({
  rows,
  mine,
  record,
  lastCheck,
  bankroll,
  now,
}: {
  rows: readonly PriceAlertRow[];
  /** Books the owner has an account at. */
  mine: ReadonlySet<string>;
  record: Awaited<ReturnType<typeof alertRecord>>;
  lastCheck: string | null;
  bankroll: number | null;
  now: Date;
}) {
  const stale = isStale(lastCheck, now);
  const ordered = orderAlerts(rows, now);
  const [there, earlier] = [bySide(ordered.there), bySide(ordered.earlier)];
  const percent = 100 * REAL_VALUE.minValue;
  return (
    <section
      id="real-value"
      aria-labelledby="real-value-title"
      className="scroll-mt-4 space-y-2 max-sm:scroll-mt-0"
    >
      <h2 id="real-value-title" className="font-medium">
        Worth more than they cost <span className="text-muted">({there.length})</span>
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        {lastCheck === null
          ? "The live checker hasn't run yet."
          : stale
            ? `The live checker isn't running. It last checked ${formatAge((now.getTime() - Date.parse(lastCheck)) / 60_000)} ago.`
            : `The best price at any Arizona book we can read, where we predict it is worth at least ${percent}% per dollar. From 3 days to 1 hour before kickoff, checked every ${LIVE_EVERY_MINUTES} minutes, and every minute in the last ${LIVE_FAST_HOURS} hours. A proven one at your books alerts your phone at once.`}
        {bankroll === null && (
          <>
            {" "}
            <Link href="/account#bankroll" className="text-accent">
              Set your bankroll
            </Link>{" "}
            to see bet sizes.
          </>
        )}
      </p>
      {there.length > 0 ? (
        <ValueTable
          caption="Prices worth more than they cost"
          items={there}
          mine={mine}
          bankroll={bankroll}
        />
      ) : (
        !stale && <p className="text-sm">None right now. Expect about six a week.</p>
      )}
      {record.sent > 0 && <p className="max-w-3xl text-sm text-muted">{recordText(record)}</p>}
      {earlier.length > 0 && (
        <details className="space-y-2">
          <summary className="cursor-pointer text-sm text-accent">
            Earlier in the last day ({earlier.length})
          </summary>
          <ValueTable caption="Earlier prices" items={earlier} mine={mine} bankroll={null} />
        </details>
      )}
      <details className="max-w-3xl text-sm">
        <summary className="cursor-pointer text-accent">
          How we know, and what we don&apos;t
        </summary>
        <div className="mt-2 space-y-2 text-muted">
          <p>
            <strong className="font-medium text-fg">It passed its test.</strong> The rule was locked
            on 2020–24, then run once on the 2025 season it had never seen. It predicted +1.5% per
            unit, and the prices were worth +1.6% at Pinnacle&apos;s close (+0.5% to +2.7%, 128
            prices).
          </p>
          <p>
            <strong className="font-medium text-fg">What &quot;not proven yet&quot; means.</strong>{" "}
            The test used DraftKings, FanDuel, BetMGM, Caesars and Hard Rock. When only another book
            has the price, the same rule applies but hasn&apos;t been tested there, so it gets no
            bet size and no alert. A better price elsewhere on a proven side counts as proven.
            bet365 and BetCris have no feed. Desert Diamond has none either, but its odds matched
            Bally Bet&apos;s on 91 of 92 lines when we compared.
          </p>
          <p>
            <strong className="font-medium text-fg">
              Why the number is smaller than elsewhere.
            </strong>{" "}
            A price 3% better than Pinnacle&apos;s is usually worth less, because Pinnacle is partly
            wrong or about to move. We correct for that with BetOnline, the other sportsbooks and
            who just moved.
          </p>
          <p>
            <strong className="font-medium text-fg">
              Why not earlier in the week, or at longer odds.
            </strong>{" "}
            We tested both on 2025. Early prices averaged +1.4% (−0.7% to +3.6%), which isn&apos;t
            clear enough to rely on, and odds beyond ±200 averaged −2.9%.
          </p>
          <p>
            <strong className="font-medium text-fg">How bets are sized.</strong> Half of the Kelly
            formula, which weighs value against odds: about 0.8% of your bankroll on a typical one,
            and never above {100 * BET_SIZE.maxShare}%. A game&apos;s spread and moneyline share one
            bet, and the same side at two books is one bet. Even if the value is real, about 4 in 10
            seasons would lose money.
          </p>
          <p>
            <strong className="font-medium text-fg">What it can&apos;t promise.</strong> Closing
            value is the best early sign of profit, not profit itself. Actual results in 2025 were
            +8% per unit, but anything from −8% to +26% fits. Books may also limit accounts that
            beat the close, and a price can be gone before you open the app.
          </p>
        </div>
      </details>
    </section>
  );
}

async function ValueTable({
  caption,
  items,
  mine,
  bankroll,
}: {
  caption: string;
  items: readonly SideItem[];
  mine: ReadonlySet<string>;
  /** Null shows no bet sizes: none is set, or the prices are gone. */
  bankroll: number | null;
}) {
  const zone = await viewerZone();
  // An unproven price, or one found gone in the app, takes no share of the stake and gets none.
  const open = items.filter((x) => x.proven && x.row.appCheck !== "gone").map((x) => x.row);
  const sizes =
    bankroll === null
      ? null
      : new Map(
          betSizes(
            bankroll,
            open.map((row) => ({ ...row, value: row.lastValue })),
          ).map((dollars, i) => [open[i]!.id, dollars]),
        );
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full text-sm sm:min-w-[680px] phone-cards">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Side
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Price
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              No value at
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Value (estimate)
            </th>
            {sizes && (
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Bet size
              </th>
            )}
            <th scope="col" className="px-4 py-2 text-right font-medium">
              In the app?
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const { row, text, proven } = item;
            const also = othersText(item, mine);
            const zero = worthlessAt(
              americanToDecimal(row.americanPrice),
              row.lastValue,
              row.fairProbability,
            );
            return (
              <tr key={row.id} className="border-t border-line/60 align-top">
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  <span className="font-medium">{alertSide(row)}</span>
                  <Link
                    href={`/nfl/games/${row.eventId}`}
                    className="block text-xs text-muted hover:text-accent max-sm:py-1"
                  >
                    <GameAndTime
                      away={row.awayTeam}
                      home={row.homeTeam}
                      time={formatKickoff(row.kickoff, zone)}
                    />
                  </Link>
                </th>
                <td data-label="Price" className="px-3 py-2 phone-2">
                  <span className="sm:whitespace-nowrap">
                    <span className="tabular-nums">{formatAmericanOdds(row.americanPrice)}</span>{" "}
                    {bookName(row.bookId)}
                    {!mine.has(row.bookId) && (
                      <span className="text-xs text-muted"> (no account)</span>
                    )}
                  </span>
                  <span className="block text-xs text-muted sm:min-w-48">{text}</span>
                  {row.point !== row.pinnaclePoint && row.pinnaclePoint !== null && (
                    <span className="block text-xs text-muted">
                      Pinnacle has{" "}
                      {row.market === "spreads"
                        ? formatPoint(row.pinnaclePoint, "spreads")
                        : row.pinnaclePoint}
                    </span>
                  )}
                  {also && <span className="block text-xs text-muted">{also}</span>}
                </td>
                <td data-label="No value at" className="px-3 py-2 text-right tabular-nums">
                  {formatAmericanOdds(Math.round(decimalToAmerican(zero)))}
                </td>
                <td
                  data-label="Value (estimate)"
                  className="px-3 py-2 text-right font-semibold tabular-nums phone-key"
                >
                  +{(100 * row.lastValue).toFixed(1)}%
                  {!proven && (
                    <span className="block text-xs font-normal text-warn">Not proven yet</span>
                  )}
                </td>
                {sizes && (
                  <td
                    data-label="Bet size"
                    className="px-3 py-2 text-right font-semibold tabular-nums"
                  >
                    {!sizes.has(row.id)
                      ? "–"
                      : sizes.get(row.id) === 0
                        ? "Under $1"
                        : `$${sizes.get(row.id)!.toLocaleString("en-US")}`}
                  </td>
                )}
                <td data-label="In the app?" className="px-4 py-2 phone-wide">
                  <form
                    action={markAlert}
                    className="flex flex-col items-end gap-2 max-sm:mt-1 max-sm:flex-row lg:flex-row lg:justify-end"
                  >
                    <input type="hidden" name="id" value={row.id} />
                    {(["there", "gone"] as const).map((seen) => (
                      <button
                        key={seen}
                        type="submit"
                        name="seen"
                        value={seen}
                        aria-pressed={row.appCheck === seen}
                        className="whitespace-nowrap rounded border border-line px-2 py-1 text-xs text-muted hover:text-fg aria-pressed:border-accent aria-pressed:text-fg max-sm:min-h-11 max-sm:flex-1 max-sm:text-sm"
                      >
                        {seen === "there" ? "Still there" : "Gone"}
                      </button>
                    ))}
                  </form>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
