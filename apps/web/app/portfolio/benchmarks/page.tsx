import type { Metadata } from "next";
import { PhoneScroll } from "@/components/phone-scroll";
import { PhoneAutoSelect } from "@/components/phone-auto-select";
import { PhoneJump } from "@/components/phone-jump";
import { PhoneIntro } from "@/components/phone-intro";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import { Suspense } from "react";
import {
  listPaperPositionQuotes,
  listPaperPositions,
  listPaperTeasers,
  listUserBooks,
  paperSeasons,
  type PaperPositionQuote,
  type PaperPositionRow,
  type PaperTeaserRow,
} from "@marketscope/db";
import { formatAmericanOdds, getBookmakerInfo } from "@marketscope/shared";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { PortfolioCharts } from "@/components/portfolio-charts";
import { PriceComparisonTable } from "@/components/price-comparison";
import { RiskFan } from "@/components/risk-fan";
import { SystemGuideBody } from "@/components/system-guide";
import { TeaserSection } from "@/components/teaser-section";
import { WeekBoard } from "@/components/week-board";
import { myBookIds } from "@/lib/my-books";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import {
  equityByDay,
  evaluable,
  isModeKey,
  isTeaser,
  MODES,
  signed,
  STRATEGIES,
  strategyInfo,
  summarize,
  type ModeKey,
  type PaperBook,
} from "@/lib/portfolio-view";
import {
  comparePrices,
  indexQuotes,
  parsePriceChoice,
  priceLabel,
  reprice,
} from "@/lib/portfolio-prices";
import {
  KELLY_CAP,
  KELLY_FRACTION,
  MIN_SETTLED,
  MIN_WEEKS,
  RESAMPLES,
  SIZING_LEVEL,
  strategyRisks,
  type StrategyRisk,
} from "@/lib/portfolio-risk";
import { systemGuide } from "@/lib/systems-guide";
import { DEFAULT_TEASER_PRICE, parseTeaserPrice } from "@/lib/teasers";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";
import { positionText } from "@/lib/game-brief";

export const metadata: Metadata = { title: "Benchmarks" };

const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
const RECENT = 60;

export default async function PortfolioPage(props: PageProps<"/portfolio/benchmarks">) {
  await connection();
  const sp = await props.searchParams;
  const modeParam = first(sp.mode);
  const mode: ModeKey = isModeKey(modeParam) ? modeParam : "all";
  const strategyParam = first(sp.strategy);
  const strategy = STRATEGIES.some((s) => s.id === strategyParam) ? strategyParam! : null;

  let recorded: PaperPositionRow[];
  let quotes: PaperPositionQuote[];
  let teasers: PaperTeaserRow[];
  let mine: Set<string> | null;
  let season: number;
  try {
    const db = getDb();
    const seasons = await paperSeasons(db);
    season = Number(first(sp.season)) || seasons[0] || new Date().getUTCFullYear();
    const query = { season, modes: MODES[mode].modes };
    [recorded, quotes, teasers, mine] = await Promise.all([
      listPaperPositions(db, query),
      listPaperPositionQuotes(db, query),
      listPaperTeasers(db, query),
      currentOwnerId().then(async (owner) =>
        owner ? new Set(myBookIds(await listUserBooks(db, owner))) : null,
      ),
    ]);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  const price = parsePriceChoice(first(sp.price), mine !== null);
  const byPosition = indexQuotes(quotes);
  const { rows, unpriced } = reprice(recorded, byPosition, price, mine ?? undefined);
  const comparison = comparePrices(
    recorded.filter((r) => evaluable(r) && (!strategy || r.strategy === strategy)),
    byPosition,
    mine,
  );

  // Positions placed long after the quote they used don't count in the forward test (ADR-089 amendment).
  const late = rows.filter((r) => !evaluable(r));
  const teaserPrice = parseTeaserPrice(first(sp.teaser));
  const book: PaperBook = { rows: rows.filter(evaluable), teasers, teaserPrice };
  const summaries = summarize(book);
  const { points, strategies } = equityByDay(book, await viewerZone());
  const risks = strategyRisks(book);
  const guide = strategy ? systemGuide(strategy) : undefined;
  const labels = Object.fromEntries(STRATEGIES.map((s) => [s.id, s.label]));
  const synthetic = rows.some((r) => r.mode === "synthetic");
  const reconstructed = rows.some((r) => r.mode === "reconstructed");
  // Teaser legs are listed as tickets, never as bets of their own.
  const shown = rows.filter(
    (r) => r.market !== "teaser_leg" && (!strategy || r.strategy === strategy),
  );
  const open = shown.filter((r) => r.result === null);
  const graded = shown
    .filter((r) => r.result !== null)
    .slice(-RECENT)
    .reverse();
  const clv = summaries
    .filter((s) => s.meanClv !== null)
    .map((s) => ({
      id: s.info.id,
      label: s.info.label,
      meanClv: Math.round(s.meanClv! * 100) / 100,
      count: s.clvCount,
    }));
  const href = (over: Record<string, string | null>) => {
    const p = new URLSearchParams();
    const next = { mode, strategy, price, teaser: String(teaserPrice), ...over };
    if (next.mode && next.mode !== "all") p.set("mode", next.mode);
    if (next.strategy) p.set("strategy", next.strategy);
    if (next.price && next.price !== "recorded") p.set("price", next.price);
    if (next.teaser && next.teaser !== String(DEFAULT_TEASER_PRICE)) p.set("teaser", next.teaser);
    const q = p.toString();
    return q ? `/portfolio/benchmarks?${q}` : "/portfolio/benchmarks";
  };

  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">Benchmarks</h1>
        <PhoneIntro lines={4} className="max-w-3xl text-sm text-muted">
          The hand-picked systems that came before the system factory, teasers included, kept as a
          yardstick. This is a live, <strong className="text-fg">hypothetical</strong> forward test
          of every pre-registered system on the{" "}
          <Link href="/systems" className="text-accent underline">
            Systems
          </Link>{" "}
          page, whatever its backtest verdict. Before each kickoff the paper job records the
          position at Caesars&apos; posted line and price (DraftKings if Caesars has none), and
          grades it after the game against the result and Pinnacle&apos;s closing line. Wong teasers
          are two-leg tickets, settled as one bet. No money is wagered; this is analysis, not
          betting advice. {season} season.
        </PhoneIntro>
        {mine && (
          <p className="text-sm">
            <Link
              href="/portfolio/bets"
              className="text-accent underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
            >
              My real bets
            </Link>{" "}
            <span className="text-muted">(only you can see this)</span>
          </p>
        )}
      </div>

      {mine && (
        <Suspense fallback={<p className="text-sm text-muted">Loading this week&apos;s picks…</p>}>
          <WeekBoard season={season} />
        </Suspense>
      )}

      {synthetic && (
        <Notice tone="warn" title="Synthetic positions: not real odds or results.">
          This database contains generated demo positions for development and testing.
        </Notice>
      )}
      {reconstructed && mode !== "live" && (
        <Notice title="Includes reconstructed positions.">
          Games played before the paper job started were filled in afterward by the same rules,
          using only snapshots stored at least 10 minutes before kickoff. Live positions are placed
          before kickoff by the scheduled job.
        </Notice>
      )}

      {late.length > 0 && (
        <Notice title={`${late.length} position${late.length === 1 ? "" : "s"} not counted.`}>
          These were placed more than 12 hours after the quote they use (the first model-edge
          positions on 2026-12-21 used quotes seen before the strategy existed), so they are listed
          but left out of the summaries and the equity curve (ADR-089).
        </Notice>
      )}

      <nav aria-label="Position source" className="flex gap-1 text-sm phone-strip">
        {(Object.keys(MODES) as ModeKey[]).map((k) => (
          <Link
            key={k}
            href={href({ mode: k })}
            aria-current={mode === k ? "page" : undefined}
            className={`rounded border px-3 py-1 ${mode === k ? "border-accent text-fg" : "border-line text-muted hover:text-fg"}`}
          >
            {MODES[k].label}
          </Link>
        ))}
      </nav>

      {comparison.length > 0 && (
        <FilterForm
          action="/portfolio/benchmarks"
          className="flex flex-wrap items-center gap-2 text-sm"
        >
          {mode !== "all" && <input type="hidden" name="mode" value={mode} />}
          {strategy && <input type="hidden" name="strategy" value={strategy} />}
          {teaserPrice !== DEFAULT_TEASER_PRICE && (
            <input type="hidden" name="teaser" value={teaserPrice} />
          )}
          <label htmlFor="price" className="text-muted">
            Show results at
          </label>
          <PhoneAutoSelect
            key={price}
            id="price"
            name="price"
            defaultValue={price}
            className="rounded border border-line bg-canvas px-2 py-1 text-fg"
          >
            {[...new Set(["recorded", ...comparison.map((c) => c.choice), price])].map((c) => (
              <option key={c} value={c}>
                {priceLabel(c)}
              </option>
            ))}
          </PhoneAutoSelect>
          <button
            type="submit"
            className="rounded border border-line px-3 py-1 hover:text-accent max-sm:hidden"
          >
            Apply
          </button>
        </FilterForm>
      )}
      {price !== "recorded" && (
        <Notice title={`Showing: ${priceLabel(price)}.`}>
          Everything below uses this price instead of the recorded one.{" "}
          {unpriced > 0 &&
            `${unpriced} position${unpriced === 1 ? " had" : "s had"} no such price and ${unpriced === 1 ? "is" : "are"} left out. `}
          The recorded positions themselves never change.{" "}
          <Link href={href({ price: null })} className="text-accent underline">
            Back to recorded
          </Link>
        </Notice>
      )}

      {rows.length === 0 ? (
        <Notice title={recorded.length ? "No positions at this price." : "No paper positions yet."}>
          {recorded.length
            ? "No book in this choice offered these positions."
            : "Positions appear once the paper job runs after the next odds collection."}
        </Notice>
      ) : (
        <>
          {guide && (
            <section
              aria-labelledby="about-strategy"
              className="space-y-2 rounded-lg border border-line bg-surface px-4 py-3"
            >
              <h2 id="about-strategy" className="text-sm font-medium">
                {strategyInfo(guide.id).label}
              </h2>
              <SystemGuideBody guide={guide} />
            </section>
          )}
          <PhoneJump
            links={[
              ["by-strategy", "By strategy"],
              ...(comparison.length > 0 ? [["shopping", "Prices"] as const] : []),
              ...(!strategy || isTeaser(strategy) ? [["teasers", "Teasers"] as const] : []),
              ["risk", "Sizing and luck"],
              ["positions", "Positions"],
            ]}
          />
          <PortfolioCharts
            points={points}
            strategies={strategies}
            labels={labels}
            initiallyShown={strategies.filter((id) =>
              ["wong-V0", "wong-V1", "F8", "F10"].includes(id),
            )}
            clv={clv}
            equitySummary={summaries
              .filter((s) => s.settled > 0)
              .map((s) => `${s.info.id} ${signed(s.units, 1)} units over ${s.settled}`)
              .join("; ")}
            clvSummary={clv.map((c) => `${c.id} ${signed(c.meanClv)} points`).join("; ")}
          />

          <section aria-labelledby="by-strategy" className="space-y-2">
            <h2 id="by-strategy" className="text-sm font-medium uppercase tracking-wide text-muted">
              By strategy
            </h2>
            <p className="text-sm text-muted">
              Choose a system to see what it picks, why it might work and its record, or read{" "}
              <Link href="/systems#guide" className="text-accent underline">
                all the descriptions
              </Link>
              .
            </p>
            <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
              <table className="w-full min-w-[760px] text-sm phone-cards">
                <caption className="sr-only">Paper results by strategy</caption>
                <thead>
                  <tr className="text-left text-xs text-muted">
                    <th scope="col" className="px-4 py-2 font-medium">
                      Strategy
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Backtest
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Positions
                    </th>
                    <th scope="col" className="px-3 py-2 font-medium">
                      Won–lost–pushed
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Settled
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Units
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Return
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Mean CLV
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {summaries.map((s) => (
                    <tr key={s.info.id} className="border-t border-line/60">
                      <th scope="row" className="px-4 py-2 text-left font-normal">
                        <Link href={href({ strategy: s.info.id })} className="hover:text-accent">
                          {s.info.label}
                        </Link>
                      </th>
                      <td
                        data-label="Backtest"
                        className="whitespace-nowrap px-3 py-2 text-xs text-muted phone-wide"
                      >
                        {s.info.backtest}
                      </td>
                      <td data-label="Positions" className="px-3 py-2 text-right tabular-nums">
                        {s.positions}
                        {s.open > 0 && <span className="text-xs text-muted"> ({s.open} open)</span>}
                      </td>
                      <td data-label="Won–lost–pushed" className="px-3 py-2 tabular-nums">
                        {s.wins}–{s.losses}–{s.pushes}
                        {s.legs && s.legs.decided > 0 && (
                          <span className="block text-xs text-muted">
                            legs {s.legs.won} of {s.legs.decided}
                          </span>
                        )}
                      </td>
                      <td data-label="Settled" className="px-3 py-2 text-right tabular-nums">
                        {s.settled}
                        {s.legs && <span className="text-xs text-muted"> tickets</span>}
                      </td>
                      <td
                        data-label="Units"
                        className="px-3 py-2 text-right tabular-nums phone-key"
                      >
                        {signed(s.units, 1)}
                      </td>
                      <td data-label="Return" className="px-3 py-2 text-right tabular-nums">
                        {s.roi === null ? "–" : `${signed(100 * s.roi, 1)}%`}
                      </td>
                      <td data-label="Mean CLV" className="px-3 py-2 text-right tabular-nums">
                        {s.meanClv === null ? "–" : signed(s.meanClv)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-subtle">
              A Wong ticket is one bet: it wins only if both legs win, and a push returns the stake.
              Its legs are counted underneath, including any that found no partner that week. Return
              is units per unit staked, with tickets at −{-teaserPrice}. CLV compares the line taken
              with Pinnacle&apos;s last line before kickoff, in points (the nflverse close where
              Pinnacle has none). One season is far too short to judge a system by its units; CLV
              settles faster.
            </p>
          </section>

          {comparison.length > 0 && (
            <PriceComparisonTable rows={comparison} hrefFor={(c) => href({ price: c })} />
          )}

          {(!strategy || isTeaser(strategy)) && (
            <TeaserSection
              tickets={teasers.filter((t) => t.strategy === (strategy ?? "wong-V0"))}
              price={teaserPrice}
              hrefFor={(p) => href({ teaser: String(p) })}
            />
          )}

          <RiskSection risks={risks} teaserPrice={teaserPrice} />

          <section aria-labelledby="positions" className="space-y-2">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="positions" className="text-sm font-medium uppercase tracking-wide text-muted">
                Positions{strategy && `: ${strategyInfo(strategy).label}`}
              </h2>
              {strategy && (
                <Link href={href({ strategy: null })} className="text-sm text-accent underline">
                  Show all strategies
                </Link>
              )}
            </div>
            {strategy && isTeaser(strategy) ? (
              <p className="text-sm text-muted">
                These are the tickets listed under Teasers above.
              </p>
            ) : (
              <>
                <PositionTable title={`Open (${open.length})`} rows={open} />
                <PositionTable title={`Latest graded (${graded.length})`} rows={graded} />
                <p className="text-xs text-subtle">
                  Live positions use Caesars where our odds feed has it and DraftKings otherwise.
                </p>
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}

async function PositionTable({ title, rows }: { title: string; rows: PaperPositionRow[] }) {
  const zone = await viewerZone();
  return (
    <div className="space-y-1">
      <h3 className="text-sm font-medium">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">None.</p>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-label={title}
          className="relative max-h-[28rem] overflow-auto rounded-lg border border-line bg-surface"
        >
          <table className="w-full min-w-[760px] text-sm phone-cards tight tighter">
            <caption className="sr-only">{title}</caption>
            <thead className="sticky top-0 bg-surface">
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Kickoff
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Game
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Strategy
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Position
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Price
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Book (quote time)
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Result
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  CLV
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="border-t border-line/60">
                  <td className="whitespace-nowrap px-4 py-1.5 text-xs text-muted">
                    {formatTimestamp(p.kickoffUtc, zone)}
                  </td>
                  <td data-label="Game" className="whitespace-nowrap px-3 py-1.5">
                    {p.awayTeam} <span className="text-muted">@</span> {p.homeTeam}
                  </td>
                  <td
                    data-label="Strategy"
                    className="whitespace-nowrap px-3 py-1.5 text-muted sm:max-lg:text-[0.6875rem]"
                  >
                    {p.strategy}
                  </td>
                  <td
                    data-label="Position"
                    className="whitespace-nowrap px-3 py-1.5 font-mono tabular-nums"
                  >
                    {positionText(p)}
                  </td>
                  <td data-label="Price" className="px-3 py-1.5 text-right tabular-nums">
                    {p.price === null ? "–" : formatAmericanOdds(p.price)}
                  </td>
                  <td
                    data-label="Book (quote time)"
                    className="whitespace-nowrap px-3 py-1.5 text-xs text-muted phone-2 sm:max-lg:text-[0.6875rem]"
                  >
                    {getBookmakerInfo(p.bookmakerKey)?.displayName ?? p.bookmakerKey}{" "}
                    <span className="sm:max-lg:block">
                      ({formatTimestamp(p.quoteObservedAt, zone)})
                    </span>
                  </td>
                  <td data-label="Result" className="px-3 py-1.5">
                    {p.result ?? <span className="text-muted">open</span>}
                  </td>
                  <td data-label="CLV" className="px-3 py-1.5 text-right tabular-nums">
                    {p.clv === null ? "–" : signed(p.clv)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const pct = (x: number | null, digits = 1) => (x === null ? "–" : `${(100 * x).toFixed(digits)}%`);

function RiskSection({ risks, teaserPrice }: { risks: StrategyRisk[]; teaserPrice: number }) {
  const fans = risks
    .filter((r) => r.risk !== null)
    .map((r) => ({
      id: r.info.id,
      label: r.info.label,
      fan: r.risk!.fan,
      observed: r.observed,
      summary:
        `${r.info.label}: recorded ${signed(r.risk!.observed, 1)} units over ${r.risk!.weeks} weeks. ` +
        `Resampled, the median ends at ${signed(r.risk!.final.median, 1)}, 90% between ` +
        `${signed(r.risk!.final.p05, 1)} and ${signed(r.risk!.final.p95, 1)}; ` +
        `${Math.round(100 * r.risk!.belowStart)}% end below the start.`,
    }));
  const initial =
    fans.find((f) => f.id === "wong-V0")?.id ??
    [...risks].sort((a, b) => (b.risk?.settled ?? 0) - (a.risk?.settled ?? 0))[0]?.info.id ??
    "";
  return (
    <section aria-labelledby="risk" className="space-y-2">
      <h2 id="risk" className="text-sm font-medium uppercase tracking-wide text-muted">
        Sizing and luck (hypothetical)
      </h2>
      <PhoneIntro lines={3} className="max-w-3xl text-sm text-muted">
        How large a stake each record would justify, and how much of it could be luck. Sizes are
        quarter-Kelly capped at {pct(KELLY_CAP, 0)} of a bankroll, first at the hit rate observed
        (shrunk toward 50%), then at the rate the record can defend (the low end of its 95%
        interval). MarketScope sizes only results confirmed out of sample (level {SIZING_LEVEL} on
        the{" "}
        <Link href="/research" className="text-accent underline">
          evidence ladder
        </Link>
        ). No paper strategy is there, so every size it would use is zero. The ranges come from
        resampling the season&apos;s own weeks {RESAMPLES.toLocaleString("en-US")} times: they show
        luck within this record, not what the future holds. Analysis only, not betting advice.
      </PhoneIntro>
      {fans.length > 0 ? (
        <RiskFan series={fans} initial={initial} />
      ) : (
        <p className="text-sm text-muted">
          No strategy has enough settled weeks to resample yet (at least {MIN_WEEKS} weeks and{" "}
          {MIN_SETTLED} results).
        </p>
      )}
      <PhoneScroll
        label="Sizing by strategy"
        className="relative overflow-x-auto rounded-lg border border-line bg-surface"
      >
        <table className="w-full min-w-[860px] text-sm phone-sticky wide-scroll">
          <caption className="sr-only">Hypothetical sizing and bootstrap range by strategy</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                Strategy
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Hit rate (break-even)
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Defensible rate
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                ¼-Kelly at record
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                ¼-Kelly defensible
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Sized
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Units, 90% range
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Worst drawdown (1 in 20)
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Ends below start
              </th>
            </tr>
          </thead>
          <tbody>
            {risks.map((r) => (
              <tr key={r.info.id} className="border-t border-line/60">
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  {r.info.label}
                </th>
                <td className="px-3 py-2 text-right tabular-nums">
                  {pct(r.sizing.wins / r.sizing.decided)}{" "}
                  <span className="text-xs text-muted">({pct(r.sizing.breakEven)})</span>
                </td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(r.sizing.defensible)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(r.sizing.atRecord)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(r.sizing.atDefensible)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{pct(r.sizing.sized)}</td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {r.risk
                    ? `${signed(r.risk.final.p05, 1)} to ${signed(r.risk.final.p95, 1)}`
                    : "too few"}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {r.risk
                    ? `${r.risk.drawdown.p95.toFixed(1)} (recorded ${r.risk.observedDrawdown.toFixed(1)})`
                    : "–"}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {r.risk ? pct(r.risk.belowStart, 0) : "–"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </PhoneScroll>
      <p className="text-xs text-subtle">
        Hit rate counts decided results (pushes left out); break-even comes from the prices taken
        (teasers at −{-teaserPrice}). The defensible rate is the Wilson 95% lower bound. Ranges need
        at least 4 weeks and 20 settled results. Weeks are resampled whole, because positions in one
        week share news, weather and market moves. ¼-Kelly is {KELLY_FRACTION} of the full Kelly
        fraction.
      </p>
    </section>
  );
}
