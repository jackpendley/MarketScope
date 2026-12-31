"use client";

import { BookName, PhoneShort } from "@/components/phone-short";
import { useMemo, useState } from "react";
import { BOARD_BOOKS, formatAmericanOdds, formatPoint, type Market } from "@marketscope/shared";
import { HistoryCharts, type ChartSeries } from "@/components/history-charts";
import { buildReplayView, snapshotTimes, type ReplayCell } from "@/lib/replay-view";
import { useZone } from "@/components/time-zone";
import { formatTime } from "@/lib/time";
import type { NamedMovement, ReplaySelectionData } from "@/lib/server/replay";

function formatAge(minutes: number): string {
  if (minutes < 60) return `${Math.round(minutes)}m`;
  const h = Math.floor(minutes / 60);
  return h < 48 ? `${h}h` : `${Math.floor(h / 24)}d ${h % 24}h`;
}

export interface MarketReplayProps {
  market: Market;
  selections: ReplaySelectionData[];
  series: ChartSeries[];
  movements: NamedMovement[];
  homeTeamShort: string;
  awayTeamShort: string;
  pointLabel: string;
  priceLabel: string;
  freshnessMinutes: number;
  /** Start the cursor at the last snapshot at or before this time (deep links from signals). */
  initialAt?: string;
}

export function MarketReplay({
  market,
  selections,
  series,
  movements,
  homeTeamShort,
  awayTeamShort,
  pointLabel,
  priceLabel,
  freshnessMinutes,
  initialAt,
}: MarketReplayProps) {
  const zone = useZone();
  const times = useMemo(() => snapshotTimes(selections), [selections]);
  const [index, setIndex] = useState(() => {
    if (!initialAt) return times.length - 1;
    const i = times.findLastIndex((t) => t <= initialAt);
    return i >= 0 ? i : 0;
  });
  const at = times[Math.min(Math.max(index, 0), times.length - 1)];
  const view = useMemo(
    () =>
      at ? buildReplayView(selections, { at, books: BOARD_BOOKS, market, freshnessMinutes }) : null,
    [selections, at, market, freshnessMinutes],
  );
  if (!at || !view) return null;

  const jumpTo = (iso: string) => {
    const i = times.indexOf(iso);
    if (i >= 0) setIndex(i);
  };
  const isLatest = index === times.length - 1;
  const past = movements.filter((m) => m.intervalEnd <= at);

  return (
    <div className="space-y-5">
      <section
        aria-label="Replay controls"
        className="space-y-3 rounded-lg border border-line bg-surface px-4 py-3"
      >
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">Market as observed at</div>
            <div className="text-lg font-medium tabular-nums" data-testid="replay-time">
              {formatTime("moment", at, zone)}
            </div>
          </div>
          <div className="text-sm text-muted">
            Snapshot {index + 1} of {times.length}
            {isLatest && (
              <span className="ml-2 rounded bg-accent/15 px-1.5 py-0.5 text-xs text-accent">
                latest
              </span>
            )}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setIndex((i) => Math.max(0, i - 1))}
            disabled={index === 0}
            className="rounded border border-line px-2.5 py-1 text-sm disabled:opacity-40 max-sm:min-h-11 max-sm:min-w-11"
            aria-label="Previous snapshot"
          >
            ◀
          </button>
          <input
            type="range"
            min={0}
            max={times.length - 1}
            step={1}
            value={index}
            onChange={(e) => setIndex(Number(e.target.value))}
            aria-label="Replay time"
            aria-valuetext={formatTime("moment", at, zone)}
            className="h-2 flex-1 cursor-pointer accent-accent max-sm:h-11 max-sm:min-w-0"
          />
          <button
            type="button"
            onClick={() => setIndex((i) => Math.min(times.length - 1, i + 1))}
            disabled={isLatest}
            className="rounded border border-line px-2.5 py-1 text-sm disabled:opacity-40 max-sm:min-h-11 max-sm:min-w-11"
            aria-label="Next snapshot"
          >
            ▶
          </button>
          <button
            type="button"
            onClick={() => setIndex(times.length - 1)}
            disabled={isLatest}
            className="rounded border border-line px-2.5 py-1 text-sm disabled:opacity-40 max-sm:min-h-11 max-sm:min-w-11"
          >
            Latest
          </button>
        </div>
        <p className="text-xs text-subtle">
          Each book shows its latest observation at or before this time. Books not observed in the
          previous {freshnessMinutes / 60} hours are shown as stale and excluded from consensus.
          Prices are never carried forward silently.
        </p>
      </section>

      <section
        aria-label="Market state at replay time"
        className="overflow-hidden rounded-lg border border-line bg-surface"
      >
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-line px-4 py-2 text-sm">
          {market === "h2h" ? (
            <span className="text-muted">Moneylines have no line to form a consensus.</span>
          ) : view.consensus ? (
            <>
              <span data-testid="replay-consensus">
                <span className="text-muted">
                  Consensus (median, {view.consensus.books} fresh books):{" "}
                </span>
                <span className="font-mono tabular-nums">
                  {market === "spreads" ? `${homeTeamShort} ` : ""}
                  {formatPoint(view.consensus.point, market)}
                </span>
              </span>
              {view.dispersion && (
                <span className="text-muted">
                  Range {view.dispersion.range} · σ {view.dispersion.stdDev} ·{" "}
                  {view.dispersion.booksOffCenter} book
                  {view.dispersion.booksOffCenter === 1 ? "" : "s"} ≥ 0.5 pts off consensus
                </span>
              )}
            </>
          ) : (
            <span className="text-muted" data-testid="replay-consensus">
              No consensus: {view.freshBooks} fresh book{view.freshBooks === 1 ? "" : "s"} (need 3).
            </span>
          )}
        </div>
        <div className="relative overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm phone-books">
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Side
                </th>
                {view.columns.map((c) => (
                  <th key={c.book.id} scope="col" className="px-3 py-2 text-right font-medium">
                    <div className="text-fg">
                      <BookName id={c.book.id} name={c.book.displayName} />
                    </div>
                    {c.fallbackLabel && (
                      <div className="font-normal text-warn max-sm:text-[0.625rem]">
                        {c.fallbackLabel}
                      </div>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {view.rows.map((row) => (
                <tr key={row.selection} className="border-t border-line/60">
                  <th scope="row" className="whitespace-nowrap px-4 py-2 text-left font-normal">
                    <PhoneShort full={row.label} short={row.label.split(" ").at(-1)!} />
                  </th>
                  {view.columns.map((c) => (
                    <td key={c.book.id} className="px-3 py-2 text-right font-mono tabular-nums">
                      <ReplayCellView cell={row.cells[c.book.id]!} market={market} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <HistoryCharts
        series={series}
        market={market}
        pointLabel={pointLabel}
        priceLabel={priceLabel}
        cursor={Date.parse(at)}
      />

      <section className="space-y-2">
        <h2 className="text-sm font-medium uppercase tracking-wide text-muted">
          Movement timeline ({past.length} of {movements.length} up to the replay time)
        </h2>
        {movements.length === 0 ? (
          <p className="text-sm text-muted">No movements observed.</p>
        ) : (
          <ol className="divide-y divide-line/60 overflow-hidden rounded-lg border border-line bg-surface text-sm max-sm:max-h-[28rem] max-sm:overflow-y-auto">
            {[...movements].reverse().map((m, i) => {
              const future = m.intervalEnd > at;
              const current = m.intervalEnd === at;
              return (
                <li key={`${m.bookmakerKey}-${m.intervalEnd}-${i}`}>
                  <button
                    type="button"
                    onClick={() => jumpTo(m.intervalEnd)}
                    className={`flex w-full flex-wrap items-baseline gap-x-4 gap-y-1 px-4 py-2 text-left hover:bg-surface-raised max-sm:px-3 max-sm:py-2.5 ${
                      future ? "opacity-45" : ""
                    } ${current ? "bg-accent/10" : ""}`}
                    aria-current={current ? "true" : undefined}
                  >
                    <span className="w-40 shrink-0 font-medium max-sm:w-auto">{m.displayName}</span>
                    <span className="font-mono tabular-nums">
                      {quote(m.fromPoint, m.fromPrice, market)}{" "}
                      <span className="text-subtle">→</span> {quote(m.toPoint, m.toPrice, market)}
                    </span>
                    <span className="text-xs text-muted">
                      {directionLabel(m, homeTeamShort, awayTeamShort)}
                    </span>
                    {m.keyNumbers.map((k) => (
                      <span
                        key={`${k.signedKey}-${k.kind}`}
                        className="rounded bg-warn/15 px-1.5 py-0.5 text-xs text-warn"
                        title="NFL key number (most common margins of victory). Descriptive only."
                      >
                        {k.kind === "crossed"
                          ? "crossed"
                          : k.kind === "landed-on"
                            ? "landed on"
                            : "left"}{" "}
                        {formatPoint(k.signedKey, "spreads")}
                      </span>
                    ))}
                    {m.acrossGap && (
                      <span className="rounded bg-warn/15 px-1.5 py-0.5 text-xs text-warn">
                        across gap
                      </span>
                    )}
                    <span className="ml-auto text-xs text-subtle max-sm:ml-0">
                      between{" "}
                      <span className="whitespace-nowrap">
                        {formatTime("moment", m.intervalStart, zone)}
                      </span>{" "}
                      and{" "}
                      <span className="whitespace-nowrap">
                        {formatTime("moment", m.intervalEnd, zone)}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        )}
      </section>
    </div>
  );
}

function quote(point: number | null, price: number, market: Market) {
  const p = formatPoint(point, market);
  return `${p ? `${p} ` : ""}${formatAmericanOdds(price)}`;
}

function directionLabel(m: NamedMovement, homeShort: string, awayShort: string): string {
  switch (m.direction) {
    case "price-only":
      return "price only";
    case "total-up":
      return `total up ${Math.abs(m.pointDelta ?? 0)}`;
    case "total-down":
      return `total down ${Math.abs(m.pointDelta ?? 0)}`;
    case "toward-home":
      return `${Math.abs(m.pointDelta ?? 0)} pt toward ${homeShort}`;
    case "toward-away":
      return `${Math.abs(m.pointDelta ?? 0)} pt toward ${awayShort}`;
  }
}

function ReplayCellView({ cell, market }: { cell: ReplayCell; market: Market }) {
  const zone = useZone();
  if (cell.status === "none" || cell.americanPrice === null) {
    return (
      <span className="font-sans text-xs text-subtle max-sm:text-[0.625rem]">no data yet</span>
    );
  }
  const value = (
    <>
      {cell.point !== null && market !== "h2h" && (
        <span className="mr-1.5 phone-line">{formatPoint(cell.point, market)}</span>
      )}
      {formatAmericanOdds(cell.americanPrice)}
    </>
  );
  if (cell.status === "stale") {
    return (
      <span
        className="italic text-subtle"
        title={
          cell.observedAt ? `Last seen ${formatTime("moment", cell.observedAt, zone)}` : undefined
        }
      >
        {value}
        <span className="ml-1.5 font-sans text-xs not-italic phone-line max-sm:text-[0.625rem]">
          ({formatAge(cell.ageMinutes ?? 0)} old)
        </span>
      </span>
    );
  }
  return <span>{value}</span>;
}
