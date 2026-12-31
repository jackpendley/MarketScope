import type { PaperTeaserRow, TeaserLeg } from "@marketscope/db";
import { formatPoint, getBookmakerInfo } from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import wong from "@/lib/generated/wong-teasers.json";
import { signed, strategyInfo } from "@/lib/portfolio-view";
import {
  legBreakEven,
  TEASER_BOOKS,
  TEASER_PRICES,
  ticketResult,
  ticketUnits,
} from "@/lib/teasers";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

const pct = (x: number) => `${(100 * x).toFixed(1)}%`;
const american = (p: number) => (p < 0 ? `−${-p}` : `+${p}`);
const RESULT = { win: "won", loss: "lost", push: "stake returned" } as const;
const LEG_RESULT: Record<string, string> = { win: "won", loss: "lost", push: "pushed" };
const LEG_RATE = wong.primary.rate;

/** The tickets themselves, and what each book charges for one. */
export async function TeaserSection({
  tickets,
  price,
  hrefFor,
}: {
  tickets: readonly PaperTeaserRow[];
  price: number;
  hrefFor: (price: number) => string;
}) {
  const zone = await viewerZone();
  const newestFirst = [...tickets].reverse();
  return (
    <section aria-labelledby="teasers" className="space-y-3">
      <h2 id="teasers" className="text-sm font-medium uppercase tracking-wide text-muted">
        Teasers
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        Each ticket is one bet on two legs, at {american(price)}. Both lines come from the same
        book&apos;s prices at the same moment, before either game starts, so every ticket could
        really have been placed.
      </p>
      <nav
        aria-label="Teaser price"
        className="flex flex-wrap items-center gap-1 text-sm phone-strip"
      >
        <span className="mr-1 text-muted">Price paid</span>
        {TEASER_PRICES.map((p) => (
          <Link
            key={p}
            href={hrefFor(p)}
            aria-current={p === price ? "page" : undefined}
            className={`rounded border px-2 py-1 tabular-nums ${p === price ? "border-accent text-fg" : "border-line text-muted hover:text-fg"}`}
          >
            {american(p)}
          </Link>
        ))}
      </nav>
      {tickets.length === 0 ? (
        <p className="text-sm text-muted">No tickets here yet.</p>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-label="Teaser tickets"
          className="relative max-h-[28rem] overflow-auto rounded-lg border border-line bg-surface"
        >
          <table className="w-full min-w-[760px] text-sm phone-cards phone-cols-2">
            <caption className="sr-only">Teaser tickets, newest first</caption>
            <thead className="sticky top-0 bg-surface">
              <tr className="text-left text-xs text-muted">
                {["Week", "Strategy", "First leg", "Second leg", "Lines from"].map((h) => (
                  <th key={h} scope="col" className="px-3 py-2 font-medium first:px-4">
                    {h}
                  </th>
                ))}
                <th scope="col" className="px-3 py-2 font-medium">
                  Ticket
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Units
                </th>
              </tr>
            </thead>
            <tbody>
              {newestFirst.map((t) => {
                const result = ticketResult(t.legs);
                return (
                  <tr key={t.id} className="border-t border-line/60">
                    <td data-label="Week" className="px-4 py-1.5 tabular-nums">
                      {t.week}
                    </td>
                    <td
                      data-label="Strategy"
                      className="phone-wide whitespace-nowrap px-3 py-1.5 text-muted"
                    >
                      {strategyInfo(t.strategy).label.split(":")[0]}
                    </td>
                    <Leg label="First leg" leg={t.legs[0]} />
                    <Leg label="Second leg" leg={t.legs[1]} />
                    <td
                      data-label="Lines from"
                      className="whitespace-nowrap px-3 py-1.5 text-xs text-muted"
                    >
                      {getBookmakerInfo(t.bookmakerKey)?.displayName ?? t.bookmakerKey},{" "}
                      {formatTimestamp(t.quoteObservedAt, zone)}
                    </td>
                    <td data-label="Ticket" className="whitespace-nowrap px-3 py-1.5">
                      {result ? RESULT[result] : <span className="text-muted">open</span>}
                    </td>
                    <td
                      data-label="Units"
                      className="px-3 py-1.5 text-right tabular-nums phone-key"
                    >
                      {result ? signed(ticketUnits(result, price)) : "–"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <h3 className="text-sm font-medium">What a teaser costs in Arizona</h3>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[760px] text-sm phone-cards">
          <caption className="sr-only">Two-team, six-point NFL teaser prices by book</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                Book
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Price
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Leg rate needed
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Notes
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                If a leg pushes
              </th>
              <th scope="col" className="px-3 py-2 font-medium">
                Source
              </th>
            </tr>
          </thead>
          <tbody>
            {TEASER_BOOKS.map((b) => {
              const need = b.price === null ? null : legBreakEven(b.price);
              return (
                <tr key={b.book} className="border-t border-line/60 align-top">
                  <th scope="row" className="px-4 py-2 text-left font-normal">
                    {b.book}
                  </th>
                  <td data-label="Price" className="px-3 py-2 text-right tabular-nums phone-key">
                    {b.price === null ? "by leg" : american(b.price)}
                  </td>
                  <td
                    data-label="Leg rate needed"
                    className={`px-3 py-2 text-right tabular-nums ${need !== null && need < LEG_RATE - 0.005 ? "text-best" : ""}`}
                  >
                    {need === null ? "–" : pct(need)}
                  </td>
                  <td data-label="Notes" className="px-3 py-2 text-xs text-muted phone-wide">
                    {b.detail}
                  </td>
                  <td
                    data-label="If a leg pushes"
                    className="px-3 py-2 text-xs text-muted phone-wide"
                  >
                    {b.push}
                  </td>
                  <td
                    data-label="Source"
                    className="px-3 py-2 text-xs phone-wide lg:whitespace-nowrap"
                  >
                    <a href={b.href} className="text-accent underline">
                      {b.source}
                    </a>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="max-w-3xl text-xs text-subtle">
        Wong legs won {pct(LEG_RATE)} of the time in 2016–25 ({pct(wong.primary.low)} to{" "}
        {pct(wong.primary.high)}, 687 legs), so −120 leaves a small margin and −135 leaves none. No
        odds feed carries teaser prices: these were published on the dates shown, some are old, and
        none is confirmed for Arizona. Check the price on the bet slip. Building the same bet from
        alternate spreads costs more: about −137 to −174 at any one book, ProphetX and Kalshi
        included (39 legs, weeks 1–9 of 2026, an hour before kickoff, after exchange fees).
      </p>
    </section>
  );
}

function Leg({ label, leg }: { label: string; leg: TeaserLeg }) {
  return (
    <td data-label={label} className="px-3 py-1.5">
      <span className="whitespace-nowrap font-mono tabular-nums">
        {leg.side} {formatPoint(leg.line, "spreads")} → {formatPoint(leg.teasedLine, "spreads")}
      </span>
      <span className="block text-xs text-muted">
        {leg.awayTeam} @ {leg.homeTeam}, {leg.result ? LEG_RESULT[leg.result] : "open"}
      </span>
    </td>
  );
}
