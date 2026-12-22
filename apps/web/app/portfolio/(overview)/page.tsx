import type { Metadata } from "next";
import { connection } from "next/server";
import {
  latestFactoryRuns,
  listFactorySystems,
  type FactoryRunRow,
  type FactorySystemRow,
} from "@marketscope/db";
import { AppLink as Link } from "@/components/app-link";
import { DataUnavailable, Notice } from "@/components/data-states";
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
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { formatTimestamp } from "@/lib/time";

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
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const totals = funnelTotals(runs);

  return (
    <div className="space-y-6">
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
          <div className="rounded-lg border border-line bg-surface px-4 py-3 text-sm">
            <p className="font-medium">Nothing qualifies this week.</p>
            <p className="mt-1 text-muted">
              Positions appear here only from systems on a paper trial or confirmed, and none has
              got that far. The older systems&apos; picks are under{" "}
              <Link href="/portfolio/benchmarks" className="text-accent underline">
                Benchmarks
              </Link>
              .
            </p>
          </div>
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

function Funnel({ runs }: { runs: FactoryRunRow[] }) {
  return (
    <section aria-labelledby="funnel" className="space-y-2">
      <h2 id="funnel" className="text-sm font-medium uppercase tracking-wide text-muted">
        From rules to candidates
      </h2>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[860px] text-sm">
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
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.games)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.generated)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.systems)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.above_2)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.luck_above_2)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.passed)}</td>
                <td className="px-3 py-2 text-right tabular-nums">{n(r.info.validated)}</td>
                <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums">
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
        run (Addendum AJ). Last run {formatTimestamp(runs[0]!.ranAt)}.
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
      <form method="get" action="/portfolio" className="flex flex-wrap items-end gap-3 text-sm">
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
        <div className="flex flex-col gap-1">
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
        <button type="submit" className="rounded border border-line px-3 py-1 hover:text-accent">
          Apply
        </button>
        <Link href="/portfolio" className="py-1 text-accent underline">
          Clear
        </Link>
      </form>
      {rows.length === 0 ? (
        <Notice title="No systems match." />
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[860px] text-sm">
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
                  <td className="whitespace-nowrap px-3 py-2 text-muted">
                    {FAMILIES[s.family]?.label ?? s.family}
                  </td>
                  <td className="px-3 py-2 text-right font-medium tabular-nums">
                    {signedPct(s.estimate)}
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{signedPct(s.mean)}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums">
                    {signedPct(s.early)} <span className="text-muted">({s.gamesEarly})</span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-right tabular-nums">
                    {signedPct(s.later)} <span className="text-muted">({s.gamesLater})</span>
                  </td>
                  <td className="whitespace-nowrap px-3 py-2">{STAGES[s.stage]!.label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <nav aria-label="Pages" className="flex items-center gap-4 text-sm">
        {params.page > 1 && (
          <Link
            href={factoryHref({ ...params, page: params.page - 1 })}
            className="text-accent underline"
          >
            Previous page
          </Link>
        )}
        <span className="text-muted">
          {n(total)} system{total === 1 ? "" : "s"} · page {params.page} of {pages}
        </span>
        {params.page < pages && (
          <Link
            href={factoryHref({ ...params, page: params.page + 1 })}
            className="text-accent underline"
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
