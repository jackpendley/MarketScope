import {
  formatAge,
  formatAmericanOdds,
  formatPoint,
  LIVE_BOOKS,
  LIVE_EVERY_MINUTES,
  minutesStood,
  STRONG_PRICE,
} from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import { alertSide, priceKind, type TopPrice } from "@/lib/live-prices";
import { formatKickoff } from "@/lib/time";

const PERCENT = 100 * STRONG_PRICE.minValue;

/** Prices 3% or more better than fair, at the owner's books (MS-164, ADR-172). Owner only: the page has checked. */
export function TopPrices({
  prices,
  lastCheck,
  stale,
  now,
}: {
  prices: readonly TopPrice[];
  lastCheck: string | null;
  /** No recent live check, so `prices` come from the last stored snapshot. */
  stale: boolean;
  now: Date;
}) {
  const age = (at: string) => formatAge((now.getTime() - Date.parse(at)) / 60_000);
  return (
    <section
      id="three-percent"
      aria-labelledby="three-percent-title"
      className="scroll-mt-4 space-y-2 max-sm:scroll-mt-0"
    >
      <h2 id="three-percent-title" className="font-medium">
        {PERCENT}% and up <span className="text-muted">({prices.length})</span>
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        {stale
          ? `${lastCheck === null ? "The live checker hasn't run yet." : `The live checker isn't running. It last checked ${age(lastCheck)} ago.`} These come from our last stored prices, so they may be gone.`
          : `At your books, checked every ${LIVE_EVERY_MINUTES} minutes. Only the strongest kind sends an alert: at Pinnacle's exact line, within 3 days of kickoff, and there for ${STRONG_PRICE.minMinutes} minutes.`}
      </p>
      {prices.length === 0 ? (
        <p className="text-sm">
          None {stale ? "in the last stored prices" : "right now"}. That is the usual result.
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full text-sm sm:min-w-[720px] phone-cards">
            <caption className="sr-only">Prices {PERCENT}% or more better than fair</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Side
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Price
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Value (estimate)
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Price age
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Lasted
                </th>
                <th scope="col" className="px-4 py-2 font-medium">
                  Kind
                </th>
              </tr>
            </thead>
            <tbody>
              {prices.map((p) => {
                const stood = minutesStood(p);
                return (
                  <tr
                    key={`${p.eventId}|${p.bookId}|${p.market}|${p.selection}`}
                    className="border-t border-line/60 align-top"
                  >
                    <th scope="row" className="px-4 py-2 text-left font-normal">
                      <span className="font-medium">{alertSide(p)}</span>
                      <Link
                        href={`/nfl/games/${p.eventId}`}
                        className="block text-xs text-muted hover:text-accent max-sm:py-1"
                      >
                        {p.awayTeam} @ {p.homeTeam}, {formatKickoff(p.kickoff)}
                      </Link>
                    </th>
                    <td data-label="Price" className="px-3 py-2 phone-2">
                      <span className="tabular-nums">{formatAmericanOdds(p.americanPrice)}</span>{" "}
                      {LIVE_BOOKS.find((b) => b.id === p.bookId)?.displayName ?? p.bookId}
                    </td>
                    <td
                      data-label="Value (estimate)"
                      className="px-3 py-2 text-right font-semibold tabular-nums phone-key"
                    >
                      +{(100 * p.value).toFixed(1)}%
                    </td>
                    <td data-label="Price age" className="px-3 py-2 tabular-nums">
                      {age(p.lastSeenAt)}
                    </td>
                    <td data-label="Lasted" className="px-3 py-2 tabular-nums">
                      {stale ? "Seen once" : stood < 1 ? "Just seen" : formatAge(stood)}
                    </td>
                    <td data-label="Kind" className="px-4 py-2 phone-2">
                      {priceKind(p, stale)}
                      {p.point !== p.pinnaclePoint && p.pinnaclePoint !== null && (
                        <span className="block text-xs text-muted">
                          Pinnacle has{" "}
                          {p.market === "spreads"
                            ? formatPoint(p.pinnaclePoint, "spreads")
                            : p.pinnaclePoint}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <details className="max-w-3xl text-sm">
        <summary className="cursor-pointer text-accent">
          Exploratory and unproven: what we know about {PERCENT}% prices
        </summary>
        <div className="mt-2 space-y-2 text-muted">
          <p>
            On 2020–24, {PERCENT}% prices that lasted about 15 minutes were worth +1.2% per unit at
            Pinnacle&apos;s close (+0.4% to +2.1%, 373 prices). The strongest kind did best: +4.4%
            (+2.6% to +6.4%), but on only 66 prices, and that group was picked after seeing the
            results. Prices gone within 15 minutes were worth about nothing.
          </p>
          <p>
            <strong className="font-medium text-fg">Why the value shrinks.</strong> Most {PERCENT}%
            prices appear 3 to 7 days before kickoff, when Pinnacle&apos;s own price is still
            settling. By the close it has usually moved toward the book&apos;s, and those early
            prices were worth +0.4% (−0.6% to +1.5%).
          </p>
          <p>
            The one real test uses the 2025 season, after our other final tests. It has only about
            90 prices, so &quot;not proven&quot; is the likely answer.
          </p>
        </div>
      </details>
    </section>
  );
}
