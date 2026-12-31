import type { Metadata } from "next";
import { connection } from "next/server";
import {
  latestFactoryRuns,
  listFactorySystems,
  listSystemPicks,
  type FactoryRunRow,
  type FactorySystemRow,
  type SystemPickRow,
} from "@marketscope/db";
import { formatAge, getBookmakerInfo } from "@marketscope/shared";
import { PhoneFilters } from "@/components/phone-filters";
import { AppLink as Link } from "@/components/app-link";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm, FilterReset } from "@/components/filter-form";
import {
  FAMILIES,
  factoryHref,
  funnelTotals,
  PAGE_SIZE,
  parseFactoryParams,
  signedPct,
  SLATES,
  sourceLabel,
  STAGES,
  verdict,
  whenLabel,
  type FactoryParams,
} from "@/lib/factory-view";
import { onTrial, strategyInfo } from "@/lib/portfolio-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff, formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Portfolio" };

const n = (x: number) => Math.round(x).toLocaleString("en-US");
const TH = "px-3 py-2 font-medium";

export default async function PortfolioPage(props: PageProps<"/portfolio">) {
  await connection();
  const sp = await props.searchParams;
  const params = parseFactoryParams((k) => (Array.isArray(sp[k]) ? sp[k][0] : sp[k]));
  let runs: FactoryRunRow[];
  let found: { rows: FactorySystemRow[]; total: number };
  let owner: string | null;
  let picks: SystemPickRow[] = [];
  const now = new Date();
  try {
    const db = getDb();
    [runs, found, owner] = await Promise.all([
      latestFactoryRuns(db),
      listFactorySystems(db, {
        ...params,
        limit: PAGE_SIZE,
        offset: (params.page - 1) * PAGE_SIZE,
      }),
      currentOwnerId(),
    ]);
    if (owner) picks = onTrial(await listSystemPicks(db, now.toISOString()));
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const totals = funnelTotals(runs);

  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">Portfolio</h1>
        <p className="max-w-3xl text-sm text-muted">
          We build every combination of up to three conditions from stored prices, line moves and
          our ratings, then ask which ones did better than luck. All results are{" "}
          <strong className="text-fg">hypothetical</strong> and for analysis, not betting advice.
        </p>
        {runs.length > 0 && (
          <p className="max-w-3xl text-base">
            {n(totals.generated)} rules generated, {n(totals.systems)} distinct systems with enough
            games. <strong>{verdict(totals)}</strong>
          </p>
        )}
      </div>

      {runs.some((r) => r.info.synthetic) && (
        <Notice tone="warn" title="Synthetic results: not real.">
          This database contains generated demo systems for development and testing.
        </Notice>
      )}

      {owner && (
        <section aria-labelledby="this-week" className="space-y-2">
          <h2 id="this-week" className="text-sm font-medium uppercase tracking-wide text-muted">
            This week
          </h2>
          <ThisWeek picks={picks} now={now} />
        </section>
      )}

      {runs.length === 0 ? (
        <Notice title="No results yet.">
          They appear after the first nightly run of the system factory.
        </Notice>
      ) : (
        <>
          <Funnel runs={runs} />
          <Systems params={params} rows={found.rows} total={found.total} />
        </>
      )}
    </div>
  );
}

/** Games that fit a system on a paper trial. Owner only (ADR-108): the page checks before it asks. */
async function ThisWeek({ picks, now }: { picks: SystemPickRow[]; now: Date }) {
  const zone = await viewerZone();
  const benchmarks = (
    <Link href="/portfolio/benchmarks" className="text-accent underline">
      Benchmarks
    </Link>
  );
  if (picks.length === 0)
    return (
      <div className="rounded-lg border border-line bg-surface px-4 py-3 text-sm">
        <p className="font-medium">Nothing qualifies this week.</p>
        <p className="mt-1 text-muted">
          Games appear here only from systems on a paper trial or confirmed. The one on trial,{" "}
          <Link href="/systems#guide-rain-under" className="text-accent underline">
            the under when rain is forecast
          </Link>
          , needs the forecast from the day before a game. The older systems&apos; picks are under{" "}
          {benchmarks}.
        </p>
      </div>
    );
  return (
    <div className="space-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm">
      <ul className="space-y-2">
        {picks.map((p) => (
          <li key={`${p.strategy}-${p.gameId}`}>
            <p className="font-medium">
              {p.awayTeam} @ {p.homeTeam}: {p.side} <span className="tabular-nums">{p.line}</span>
            </p>
            <p className="text-muted">
              {formatKickoff(p.kickoffUtc, zone)}. Highest total at your books:{" "}
              {getBookmakerInfo(p.bookmakerKey)?.displayName ?? p.bookmakerKey}, seen{" "}
              {formatAge((now.getTime() - Date.parse(p.quoteObservedAt)) / 60_000)} ago.{" "}
              <Link href={`/systems#guide-${p.strategy}`} className="text-accent underline">
                {strategyInfo(p.strategy).label}
              </Link>
              .
            </p>
          </li>
        ))}
      </ul>
      <p className="text-muted">
        On a paper trial: {strategyInfo(picks[0]!.strategy).backtest}. Check the total in the app
        first, because it moves with the forecast. The older systems&apos; picks are under{" "}
        {benchmarks}.
      </p>
    </div>
  );
}

async function Funnel({ runs }: { runs: FactoryRunRow[] }) {
  const zone = await viewerZone();
  return (
    <section aria-labelledby="funnel" className="space-y-2">
      <h2 id="funnel" className="text-sm font-medium uppercase tracking-wide text-muted">
        From rules to candidates
      </h2>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[860px] text-sm phone-cards">
          <caption className="sr-only">From rules to candidates, by group of bets</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                Bets
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Games
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Rules
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Systems
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Look good early
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Luck alone
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Passed luck
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Validated
              </th>
              <th scope="col" className={`${TH} text-right`}>
                Best 1% early → later
              </th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.slate} className="border-t border-line/60 align-top">
                <th scope="row" className="max-w-xs px-4 py-2 text-left font-normal">
                  <Link href={factoryHref({ slate: r.slate })} className="hover:text-accent">
                    {SLATES[r.slate].label}
                  </Link>
                  <span className="block text-xs text-muted">{SLATES[r.slate].about}</span>
                </th>
                <td data-label="Games" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.games)}
                </td>
                <td data-label="Rules" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.generated)}
                </td>
                <td data-label="Systems" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.systems)}
                </td>
                <td data-label="Look good early" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.above_2)}
                </td>
                <td data-label="Luck alone" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.luck_above_2)}
                </td>
                <td data-label="Passed luck" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.passed)}
                </td>
                <td data-label="Validated" className="px-3 py-2 text-right tabular-nums">
                  {n(r.info.validated)}
                </td>
                <td
                  data-label="Best 1% early → later"
                  className="whitespace-nowrap px-3 py-2 text-right tabular-nums phone-2"
                >
                  {signedPct(r.info.top_early)} → {signedPct(r.info.top_later)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="max-w-3xl text-xs text-subtle">
        &ldquo;Look good early&rdquo; counts systems whose early average is at least two standard
        errors above zero. &ldquo;Luck alone&rdquo; is how many would look that good if every system
        only broke even, averaged over 200 simulated worlds. Fewer real ones than that means the
        average system is losing to the sportsbook&apos;s margin. Rules were fixed before the first
        run (Addendum AJ). Last run {formatTimestamp(runs[0]!.ranAt, zone)}.
      </p>
    </section>
  );
}

function Choice({
  id,
  label,
  value,
  options,
}: {
  id: string;
  label: string;
  value: string | undefined;
  options: [string, string][];
}) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-xs text-muted">
        {label}
      </label>
      <select
        key={value ?? ""}
        id={id}
        name={id}
        defaultValue={value ?? ""}
        className="rounded border border-line bg-canvas px-2 py-1 text-fg"
      >
        <option value="">All</option>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}

function Systems({
  params,
  rows,
  total,
}: {
  params: FactoryParams;
  rows: FactorySystemRow[];
  total: number;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const labels = (o: Record<string, { label: string }>) =>
    Object.entries(o).map(([k, v]): [string, string] => [k, v.label]);
  const summary =
    [
      params.slate && SLATES[params.slate as keyof typeof SLATES]?.label,
      params.family && FAMILIES[params.family]?.label,
      params.market && (params.market === "spreads" ? "Spreads" : "Totals"),
      params.stage && STAGES[params.stage]?.label,
      params.q && `“${params.q}”`,
    ]
      .filter(Boolean)
      .join(" · ") || "All systems";
  return (
    <section aria-labelledby="systems" className="space-y-3">
      <div className="space-y-1">
        <h2 id="systems" className="text-sm font-medium uppercase tracking-wide text-muted">
          Best systems
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          Ranked by estimate: each system&apos;s average, pulled toward similar systems by how noisy
          it is. The top of a long list is mostly luck, so expect the estimate, not the raw average.
        </p>
      </div>
      <PhoneFilters summary={summary}>
        <FilterForm
          action="/portfolio"
          className="flex flex-wrap items-end gap-3 text-sm max-sm:grid max-sm:grid-cols-2 max-sm:rounded-lg max-sm:border max-sm:border-line max-sm:bg-surface max-sm:p-3"
        >
          <Choice id="slate" label="Bets" value={params.slate} options={labels(SLATES)} />
          <Choice id="family" label="Kind" value={params.family} options={labels(FAMILIES)} />
          <Choice
            id="market"
            label="Market"
            value={params.market}
            options={[
              ["spreads", "Spreads"],
              ["totals", "Totals"],
            ]}
          />
          <Choice id="stage" label="Stage" value={params.stage} options={labels(STAGES)} />
          <div className="flex flex-col gap-1 max-sm:col-span-2">
            <label htmlFor="q" className="text-xs text-muted">
              Contains
            </label>
            <input
              key={params.q ?? ""}
              id="q"
              name="q"
              type="search"
              maxLength={80}
              defaultValue={params.q ?? ""}
              placeholder="underdog, Pinnacle…"
              className="rounded border border-line bg-canvas px-2 py-1 text-fg"
            />
          </div>
          <button
            type="submit"
            className="rounded border border-line px-3 py-1 hover:text-accent phone-button"
          >
            Apply
          </button>
          <FilterReset
            href="/portfolio"
            className="py-1 text-accent underline max-sm:flex max-sm:min-h-11 max-sm:items-center max-sm:justify-center"
          >
            Clear
          </FilterReset>
        </FilterForm>
      </PhoneFilters>
      {rows.length === 0 ? (
        <Notice title="No systems match." />
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[860px] text-sm phone-cards">
            <caption className="sr-only">Best systems by estimate</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  System
                </th>
                <th scope="col" className={TH}>
                  Kind
                </th>
                <th scope="col" className={`${TH} text-right`}>
                  Estimate
                </th>
                <th scope="col" className={`${TH} text-right`}>
                  Raw average
                </th>
                <th scope="col" className={`${TH} text-right`}>
                  Early (games)
                </th>
                <th scope="col" className={`${TH} text-right`}>
                  Later (games)
                </th>
                <th scope="col" className={TH}>
                  Stage
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id} className="border-t border-line/60 align-top">
                  <th scope="row" className="px-4 py-2 text-left font-normal">
                    <Link href={`/portfolio/systems/${s.id}`} className="hover:text-accent">
                      {s.conditions.join(" + ")}
                    </Link>
                    <span className="block text-xs text-muted">
                      {[
                        SLATES[s.slate].label,
                        s.market === "spreads" ? "Spreads" : "Totals",
                        sourceLabel(s.source),
                        whenLabel(s.hours),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </span>
                  </th>
                  <td data-label="Kind" className="whitespace-nowrap px-3 py-2 text-muted">
                    {FAMILIES[s.family]?.label ?? s.family}
                  </td>
                  <td
                    data-label="Estimate"
                    className="px-3 py-2 text-right font-medium tabular-nums phone-key"
                  >
                    {signedPct(s.estimate)}
                  </td>
                  <td data-label="Raw average" className="px-3 py-2 text-right tabular-nums">
                    {signedPct(s.mean)}
                  </td>
                  <td
                    data-label="Early (games)"
                    className="whitespace-nowrap px-3 py-2 text-right tabular-nums"
                  >
                    {signedPct(s.early)} <span className="text-muted">({s.gamesEarly})</span>
                  </td>
                  <td
                    data-label="Later (games)"
                    className="whitespace-nowrap px-3 py-2 text-right tabular-nums"
                  >
                    {signedPct(s.later)} <span className="text-muted">({s.gamesLater})</span>
                  </td>
                  <td data-label="Stage" className="whitespace-nowrap px-3 py-2">
                    {STAGES[s.stage]!.label}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <nav
        aria-label="Pages"
        className="flex items-center gap-4 text-sm max-sm:flex-wrap max-sm:gap-y-0"
      >
        {params.page > 1 && (
          <Link
            href={`${factoryHref({ ...params, page: params.page - 1 })}#systems`}
            className="text-accent underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
          >
            Previous page
          </Link>
        )}
        <span className="text-muted">
          {n(total)} system{total === 1 ? "" : "s"} · page {params.page} of {pages}
        </span>
        {params.page < pages && (
          <Link
            href={`${factoryHref({ ...params, page: params.page + 1 })}#systems`}
            className="text-accent underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
          >
            Next page
          </Link>
        )}
      </nav>
      <p className="max-w-3xl text-xs text-subtle">
        The site keeps the best 1,000 systems of each group and any that passed. The rest are scored
        every night but not listed.
      </p>
    </section>
  );
}
