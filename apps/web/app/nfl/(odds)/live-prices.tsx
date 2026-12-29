import type { PriceAlertRow } from "@marketscope/db";
import {
  decimalToAmerican,
  formatAge,
  formatAmericanOdds,
  LIVE_BOOKS,
  LIVE_EVERY_MINUTES,
} from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import { alertSide, isStale, orderAlerts } from "@/lib/live-prices";
import { formatKickoff } from "@/lib/time";
import { markAlert } from "./live-actions";

type Item = ReturnType<typeof orderAlerts>["there"][number];

/** What the live checker sees now, and in the last day (MS-117). Owner only: the page has checked. */
export function LivePrices({
  rows,
  lastCheck,
  now,
}: {
  rows: readonly PriceAlertRow[];
  lastCheck: string | null;
  now: Date;
}) {
  const age = lastCheck === null ? null : (now.getTime() - Date.parse(lastCheck)) / 60_000;
  const stale = isStale(lastCheck, now);
  const { there, earlier } = orderAlerts(rows, now);
  return (
    <section
      id="live"
      aria-labelledby="live-title"
      className="scroll-mt-4 space-y-2 max-sm:scroll-mt-0"
    >
      <h2 id="live-title" className="font-medium">
        Live prices
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        {age === null
          ? "The live checker hasn't run yet."
          : stale
            ? `The live checker isn't running. It last checked ${formatAge(age)} ago.`
            : `Everything from 1%, checked every ${LIVE_EVERY_MINUTES} minutes at nine sportsbooks. A price at another line is converted to Pinnacle's. Prices from 1% showed no edge on 2023–24, so treat this as price shopping.`}
      </p>
      {there.length > 0 && <LiveTable caption="Better than Pinnacle now" items={there} />}
      {there.length === 0 && !stale && (
        <p className="text-sm">No price is better than Pinnacle&apos;s right now.</p>
      )}
      {earlier.length > 0 && (
        <details className="space-y-2">
          <summary className="cursor-pointer text-sm text-accent">
            Earlier in the last day ({earlier.length})
          </summary>
          <LiveTable caption="Earlier live prices" items={earlier} />
        </details>
      )}
    </section>
  );
}

function LiveTable({ caption, items }: { caption: string; items: readonly Item[] }) {
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full sm:min-w-[640px] text-sm phone-cards">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Side
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Price
            </th>
            <th scope="col" className="hidden px-3 py-2 text-right font-medium sm:table-cell">
              Fair price
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Value
            </th>
            <th scope="col" className="px-4 py-2 text-right font-medium">
              In the app?
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map(({ row, text }) => (
            <tr key={row.id} className="border-t border-line/60 align-top">
              <th scope="row" className="px-4 py-2 text-left font-normal">
                <span className="font-medium">{alertSide(row)}</span>
                <Link
                  href={`/nfl/games/${row.eventId}`}
                  className="block text-xs text-muted hover:text-accent max-sm:py-1"
                >
                  {row.awayTeam} @ {row.homeTeam}, {formatKickoff(row.kickoff)}
                </Link>
              </th>
              <td data-label="Price" className="px-3 py-2 phone-2">
                <span className="tabular-nums">{formatAmericanOdds(row.americanPrice)}</span>{" "}
                {LIVE_BOOKS.find((b) => b.id === row.bookId)?.displayName ?? row.bookId}
                <span className="block text-xs text-muted">{text}</span>
              </td>
              <td
                data-label="Fair price"
                className="hidden px-3 py-2 text-right tabular-nums sm:table-cell"
              >
                {formatAmericanOdds(Math.round(decimalToAmerican(1 / row.fairProbability)))}
              </td>
              <td
                data-label="Value"
                className="px-3 py-2 text-right font-semibold tabular-nums phone-key"
              >
                +{(100 * row.lastValue).toFixed(1)}%
              </td>
              <td data-label="In the app?" className="px-4 py-2 phone-wide">
                <form
                  action={markAlert}
                  className="flex flex-col items-end gap-2 max-sm:mt-1 max-sm:flex-row sm:flex-row sm:justify-end"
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
          ))}
        </tbody>
      </table>
    </div>
  );
}
