import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { lineMoveHistory, type LineMoveRow } from "@marketscope/db";
import {
  formatAmericanOdds,
  formatPoint,
  getBookmakerInfo,
  isMarket,
  LINE_MOVE_ONLY_BOOKMAKERS,
  REFERENCE_BOOKMAKERS,
  MARKET_LABELS,
  type Market,
  type Selection,
} from "@marketscope/shared";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { LineMovesPanel, type LineMoveBook } from "@/components/line-moves-panel";
import { MarketReplay } from "@/components/market-replay";
import { PhoneFilters } from "@/components/phone-filters";
import { PhoneIntro } from "@/components/phone-intro";
import {
  defaultSelection,
  gameIdSchema,
  HISTORY_RANGES,
  historyRangeStart,
  type HistoryRange,
} from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import {
  loadMarketReplay,
  REPLAY_GAP_MINUTES,
  selectionLabel,
  type MarketReplayData,
} from "@/lib/server/replay";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff, formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Market replay" };

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const VALID: Record<Market, Selection[]> = {
  spreads: ["HOME", "AWAY"],
  h2h: ["HOME", "AWAY"],
  totals: ["OVER", "UNDER"],
};
const RANGE_LABELS: Record<HistoryRange, string> = {
  "24h": "Last 24 hours",
  "3d": "Last 3 days",
  "7d": "Last 7 days",
  all: "All history",
};
const shortName = (team: string) => team.split(" ").at(-1) ?? team;
const EXCHANGE_KEYS = ["novig", "prophetx", "kalshi"];
const REFERENCE_KEYS = [...REFERENCE_BOOKMAKERS, ...LINE_MOVE_ONLY_BOOKMAKERS]
  .map((b) => b.key)
  .filter((k) => !EXCHANGE_KEYS.includes(k));
const LINE_MOVE_BOOK_ORDER = [
  ...REFERENCE_KEYS,
  "draftkings",
  "fanduel",
  "williamhill_us",
  "hardrockbet",
  ...EXCHANGE_KEYS,
];

/** Books present in a game's line moves: market makers first, then retail. */
function lineMoveBooks(rows: readonly LineMoveRow[]): LineMoveBook[] {
  const keys = [...new Set(rows.map((r) => r.bookmakerKey))];
  const rank = (k: string) => {
    const i = LINE_MOVE_BOOK_ORDER.indexOf(k);
    return i === -1 ? LINE_MOVE_BOOK_ORDER.length : i;
  };
  return keys
    .sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))
    .map((key) => ({
      key,
      displayName: (getBookmakerInfo(key)?.displayName ?? key)
        .replace(/ \(reference\)$/, "")
        .replace(/ \(IN feed\)$/, ""),
      reference: REFERENCE_KEYS.includes(key),
      exchange: EXCHANGE_KEYS.includes(key),
    }));
}

export default async function MarketReplayPage(props: PageProps<"/nfl/games/[id]/history">) {
  const zone = await viewerZone();
  await connection();
  const { id } = await props.params;
  if (!gameIdSchema.safeParse(id).success) notFound();

  const sp = await props.searchParams;
  const marketParam = first(sp.market) ?? "spreads";
  const market: Market = isMarket(marketParam) ? marketParam : "spreads";
  const selectionParam = first(sp.selection) as Selection | undefined;
  const selection =
    selectionParam && VALID[market].includes(selectionParam)
      ? selectionParam
      : defaultSelection(market);
  const rangeParam = (first(sp.range) ?? "all") as HistoryRange;
  const range: HistoryRange = rangeParam in HISTORY_RANGES ? rangeParam : "all";
  const atParam = first(sp.at);
  const initialAt =
    atParam && !Number.isNaN(Date.parse(atParam)) ? new Date(atParam).toISOString() : undefined;

  const now = new Date();
  let data: MarketReplayData | null;
  let moves: LineMoveRow[];
  try {
    const db = getDb();
    [data, moves] = await Promise.all([
      loadMarketReplay(db, id, {
        market,
        chartSelection: selection,
        from: historyRangeStart(range, now),
      }),
      lineMoveHistory(db, id, market),
    ]);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  if (!data) notFound();

  const { game, series, sources, truncated, selections, movements } = data;
  const side = selectionLabel(selection, game);
  const started = Date.parse(game.commenceTime) <= now.getTime();
  const observations = selections.reduce((n, s) => n + s.observations.length, 0);
  const orientation =
    market === "spreads"
      ? `${side} spread (${selection === "HOME" ? "home" : "away"} team, as posted)`
      : market === "totals"
        ? "Total points line"
        : "";
  const gaps = series.flatMap((s) => s.gaps.map((g) => ({ ...g, displayName: s.displayName })));

  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-1">
        <Link
          href={`/nfl/games/${game.id}`}
          className="text-sm text-muted hover:text-accent max-sm:-mt-2 max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
        >
          ← Game odds
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">
          Market replay: {game.awayTeam} <span className="text-muted">@</span> {game.homeTeam}
        </h1>
        <p className="text-sm text-muted">
          Kickoff <time dateTime={game.commenceTime}>{formatKickoff(game.commenceTime, zone)}</time>
          {started && " (started)"} · Pregame observations only · changes are detected between
          snapshots, so each one happened somewhere in the interval shown
          {moves.length > 0 && (
            <>
              {" "}
              ·{" "}
              <a href="#line-moves" className="text-accent underline">
                Minute-level line moves
              </a>{" "}
              below
            </>
          )}
        </p>
      </div>

      {sources.includes("oddspapi") && (
        <Notice title="Historical data from OddsPapi line-move history.">
          Shown as derived snapshots every 6 hours (00/06/12/18 UTC) over the 30 days before
          kickoff, plus a near-close snapshot 5 minutes before kickoff. Each book&apos;s main line
          is the one priced closest to even. BetMGM is excluded (its history failed validation);
          Pinnacle is a reference book outside the consensus.
        </Notice>
      )}

      {sources.includes("synthetic") && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <PhoneFilters summary={`${MARKET_LABELS[market]} · ${side} · ${RANGE_LABELS[range]}`}>
        <FilterForm
          action={`/nfl/games/${game.id}/history`}
          className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm max-sm:grid max-sm:gap-3 max-sm:p-3"
        >
          <label className="flex flex-col gap-1">
            <span className="text-xs text-muted">Market</span>
            <select
              key={market}
              name="market"
              defaultValue={market}
              className="rounded border border-line bg-canvas px-2 py-1 text-fg"
            >
              {(["spreads", "h2h", "totals"] as const).map((m) => (
                <option key={m} value={m}>
                  {MARKET_LABELS[m]}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-muted">Charted side</span>
            <select
              key={`${market}|${selection}`}
              name="selection"
              defaultValue={selection}
              className="rounded border border-line bg-canvas px-2 py-1 text-fg"
            >
              {VALID[market].map((s) => (
                <option key={s} value={s}>
                  {selectionLabel(s, game)}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-xs text-muted">Range</span>
            <select
              key={range}
              name="range"
              defaultValue={range}
              className="rounded border border-line bg-canvas px-2 py-1 text-fg"
            >
              {Object.entries(RANGE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <button
            type="submit"
            className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90 phone-button"
          >
            Apply
          </button>
        </FilterForm>
      </PhoneFilters>

      {observations === 0 ? (
        <Notice title="No pregame observations for this market in this range." />
      ) : (
        <>
          {truncated && (
            <Notice tone="warn" title="History truncated.">
              Too many observations to show at once; narrow the range.
            </Notice>
          )}
          <MarketReplay
            key={`${market}-${selection}-${range}-${initialAt ?? "latest"}`}
            initialAt={initialAt}
            market={market}
            selections={selections}
            series={series}
            movements={movements}
            homeTeamShort={shortName(game.homeTeam)}
            awayTeamShort={shortName(game.awayTeam)}
            pointLabel={orientation}
            priceLabel={`${side} price (American odds)`}
            freshnessMinutes={REPLAY_GAP_MINUTES}
          />

          <section className="space-y-2">
            <h2 className="text-sm font-medium uppercase tracking-wide text-muted">
              By sportsbook: {side}
            </h2>
            <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
              <table className="w-full min-w-[640px] text-sm phone-cards">
                <thead>
                  <tr className="text-left text-xs text-muted">
                    <th scope="col" className="px-4 py-2 font-medium">
                      Feed
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      First observed
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      {started ? "Last observed pregame" : "Last observed"}
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Snapshots
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Changes
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Gaps
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {series.map((s) => {
                    const firstPt = s.points[0];
                    const lastPt = s.points.at(-1);
                    return (
                      <tr key={s.bookmakerKey} className="border-t border-line/60">
                        <td className="whitespace-nowrap px-4 py-2">{s.displayName}</td>
                        <td
                          data-label="First observed"
                          className="px-3 py-2 font-mono tabular-nums phone-wide"
                        >
                          {firstPt && quote(firstPt.point, firstPt.americanPrice, market)}
                          <span className="ml-2 font-sans text-xs text-subtle sm:max-lg:ml-0 sm:max-lg:block">
                            {s.firstObservedAt && formatTimestamp(s.firstObservedAt, zone)}
                          </span>
                        </td>
                        <td
                          data-label={started ? "Last observed pregame" : "Last observed"}
                          className="px-3 py-2 font-mono tabular-nums phone-wide"
                        >
                          {lastPt && quote(lastPt.point, lastPt.americanPrice, market)}
                          <span className="ml-2 font-sans text-xs text-subtle sm:max-lg:ml-0 sm:max-lg:block">
                            {s.lastObservedAt && formatTimestamp(s.lastObservedAt, zone)}
                          </span>
                        </td>
                        <td data-label="Snapshots" className="px-3 py-2 text-right tabular-nums">
                          {s.observations}
                        </td>
                        <td data-label="Changes" className="px-3 py-2 text-right tabular-nums">
                          {s.changes.length}
                        </td>
                        <td data-label="Gaps" className="px-3 py-2 text-right tabular-nums">
                          {s.gaps.length}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-subtle">
              &ldquo;First observed&rdquo; is MarketScope&apos;s earliest snapshot, not necessarily
              the opening line. &ldquo;Last observed{started ? " pregame" : ""}&rdquo; is not
              necessarily the closing line.
            </p>
          </section>

          {gaps.length > 0 && (
            <section className="space-y-1 text-sm">
              <h2 className="text-sm font-medium uppercase tracking-wide text-muted">Data gaps</h2>
              <ul className="space-y-0.5 text-muted">
                {gaps.map((g, i) => (
                  <li key={i}>
                    {g.displayName}: not observed for {Math.round(g.minutes / 60)} h (
                    {formatTimestamp(g.from, zone)} – {formatTimestamp(g.to, zone)})
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {moves.length > 0 && (
        <section id="line-moves" className="space-y-3 scroll-mt-4 max-sm:scroll-mt-0">
          <div className="space-y-1">
            <h2 className="text-sm font-medium uppercase tracking-wide text-muted">
              Minute-level line moves: {side}
            </h2>
            <PhoneIntro className="text-sm text-muted">
              Every change to each book&apos;s main line, at the time the book made it (OddsPapi
              change logs), including the market makers Pinnacle, Circa and Bookmaker.eu. A line
              stays in effect until that book&apos;s next change. Gaps mean the book had the market
              off the board for at least a minute; changes less than a second apart are merged. The
              last 14 days before kickoff are kept.
            </PhoneIntro>
          </div>
          {sources.includes("synthetic") && (
            <Notice tone="warn" title="Synthetic line moves: not real odds.">
              Generated from the demo snapshots; the reference books are copies that move first.
            </Notice>
          )}
          <LineMovesPanel
            key={`${market}-${selection}`}
            rows={moves}
            books={lineMoveBooks(moves)}
            market={market}
            selection={selection}
            end={started ? game.commenceTime : now.toISOString()}
            pointLabel={orientation}
            priceLabel={`${side} price (American odds)`}
          />
        </section>
      )}
    </div>
  );
}

function quote(point: number | null, price: number, market: Market) {
  const p = formatPoint(point, market);
  return (
    <>
      {p && <span className="mr-1.5">{p}</span>}
      <span>{formatAmericanOdds(price)}</span>
    </>
  );
}
