import type { CrossedPriceRow } from "@marketscope/db";
import { CROSSED, formatAmericanOdds } from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import { GameAndTime } from "@/components/phone-short";
import {
  agoText,
  bothSides,
  crossedSide,
  limitFor,
  LIMITS_NEEDED,
  type UsualLimits,
} from "@/lib/crossed-view";
import { bookName } from "@/lib/live-prices";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";

/** Prices crossed against Pinnacle right now (MS-174, ADR-182). Owner only: the page has checked. Never a size. */
export async function CrossedPrices({
  rows,
  mine,
  limits,
  lastCheck,
  now,
}: {
  rows: readonly CrossedPriceRow[];
  mine: ReadonlySet<string>;
  limits: UsualLimits;
  lastCheck: string | null;
  now: Date;
}) {
  const zone = await viewerZone();
  return (
    <section
      id="crossed"
      aria-labelledby="crossed-title"
      className="scroll-mt-4 space-y-2 max-sm:scroll-mt-0"
    >
      <h2 id="crossed-title" className="font-medium">
        Crossed with Pinnacle <span className="text-muted">({rows.length})</span>{" "}
        <span className="whitespace-nowrap text-sm font-normal text-warn">Not proven yet</span>
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        Player props, team totals, first halves and alternate lines where a book&apos;s price and
        Pinnacle&apos;s price on the other side would together return more than they cost.{" "}
        {lastCheck === null
          ? "These aren't being checked yet."
          : `Last checked ${agoText(lastCheck, now)}.`}
      </p>
      {rows.length > 0 ? (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full text-sm sm:min-w-[680px] phone-cards">
            <caption className="sr-only">Prices crossed with Pinnacle</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Side
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Price
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  First seen by us
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Pinnacle&apos;s other side
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Other side at your books
                </th>
                <th scope="col" className="px-4 py-2 text-right font-medium">
                  Usually allows
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const { who, bet } = crossedSide(r);
                const other = bothSides(r, mine);
                const limit = limitFor(limits, r);
                return (
                  <tr key={r.id} className="border-t border-line/60 align-top">
                    <th scope="row" className="px-4 py-2 text-left font-normal">
                      <span className="font-medium">
                        {who && <span className="block">{who}</span>}
                        {bet}
                      </span>
                      <Link
                        href={`/nfl/games/${r.eventId}`}
                        className="block text-xs text-muted hover:text-accent max-sm:py-1"
                      >
                        <GameAndTime
                          away={r.awayTeam}
                          home={r.homeTeam}
                          time={formatKickoff(r.kickoff, zone)}
                        />
                      </Link>
                    </th>
                    <td data-label="Price" className="px-3 py-2 phone-2">
                      <span className="sm:whitespace-nowrap">
                        <span className="tabular-nums">{formatAmericanOdds(r.americanPrice)}</span>{" "}
                        {bookName(r.bookId)}
                        {!mine.has(r.bookId) && (
                          <span className="text-xs text-muted"> (no account)</span>
                        )}
                      </span>
                      <span className="block text-xs text-muted">
                        Read {agoText(r.quotesUpdatedAt, now)}
                      </span>
                    </td>
                    <td
                      data-label="First seen by us"
                      className="px-3 py-2 text-right sm:whitespace-nowrap"
                    >
                      {agoText(r.firstSeenAt, now)}
                    </td>
                    <td
                      data-label="Pinnacle's other side"
                      className="px-3 py-2 text-right tabular-nums"
                    >
                      {formatAmericanOdds(r.oppositePrice)}
                      <span className="block text-xs text-muted">
                        +{(100 * r.locked).toFixed(1)}% on both
                      </span>
                    </td>
                    <td
                      data-label="Other side at your books"
                      className="px-3 py-2 text-right tabular-nums"
                    >
                      {other ? (
                        <>
                          <span className="sm:whitespace-nowrap">{other.price}</span>
                          <span className="block text-xs text-muted">
                            {other.book}, {other.percent} on both
                          </span>
                        </>
                      ) : (
                        "–"
                      )}
                    </td>
                    <td
                      data-label="Usually allows"
                      className="px-4 py-2 text-right tabular-nums sm:whitespace-nowrap"
                    >
                      {limit ? (
                        <>
                          ${Math.round(limit.dollars).toLocaleString("en-US")}
                          <span className="block text-xs text-muted">{limit.bets} bets</span>
                        </>
                      ) : (
                        "–"
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        lastCheck !== null && <p className="text-sm">None right now.</p>
      )}
      <details className="max-w-3xl text-sm">
        <summary className="cursor-pointer text-accent">
          What this is, and what we don&apos;t know
        </summary>
        <div className="mt-2 space-y-2 text-muted">
          <p>
            <strong className="font-medium text-fg">Why it isn&apos;t proven.</strong> On 2023–24
            these prices were worth +2.9% per unit at Pinnacle&apos;s last price (+2.3% to +3.4%,
            546 prices), and actual results were +7.9% (+0.8% to +14.9%, 877 prices). The rule was
            chosen on those seasons, so both numbers flatter it. It gets one test, on 2025 and 2026,
            after this season. Until then it has no bet size and no alert.
          </p>
          <p>
            <strong className="font-medium text-fg">How often we look.</strong> Every 4 hours from
            48 hours before kickoff, every 2 from 24 hours, every 30 minutes from 6 hours, and every
            15 in the last 90 minutes. A price leaves this list {CROSSED.freshMinutes} minutes after
            the feed last read it, so the list is empty between the early looks. The price may have
            been there for some time before we first saw it.
          </p>
          <p>
            <strong className="font-medium text-fg">Which prices.</strong> DraftKings, FanDuel,
            BetMGM, Caesars and Hard Rock, from −200 to +400, on the same line as Pinnacle. A gap
            above {100 * CROSSED.most}% is left out, because it is more likely a mistake.
          </p>
          <p>
            <strong className="font-medium text-fg">Other side at your books.</strong> Shown when
            taking both sides would return at least {100 * CROSSED.worthBothSides}% more than they
            cost. That needs both prices to still be there, and a stake on each side to match.
          </p>
          <p>
            <strong className="font-medium text-fg">Usually allows.</strong> The middle of the
            limits you noted in{" "}
            <Link href="/portfolio/bets" className="underline">
              your bet log
            </Link>
            , for player props and touchdowns apart, once a book has {LIMITS_NEEDED}. Books keep
            these limits low.
          </p>
        </div>
      </details>
    </section>
  );
}
