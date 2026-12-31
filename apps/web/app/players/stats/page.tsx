import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import { advancedStatBoard, advancedStatSeasons, type AdvancedStatsRow } from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { PhoneAutoSelect } from "@/components/phone-auto-select";
import { PhoneIntro } from "@/components/phone-intro";
import {
  ADVANCED_ATTRIBUTION,
  NOT_A_FORECAST,
  parseStatsQuery,
  rankText,
  ROLES,
  sortStats,
  statsHref,
  type StatsQuery,
} from "@/lib/advanced-stats-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Player stats" };

const FIELD = "rounded border border-line bg-canvas px-2 py-1";

export default async function PlayerStatsPage(props: PageProps<"/players/stats">) {
  const zone = await viewerZone();
  await connection();
  const sp = await props.searchParams;
  let rows: AdvancedStatsRow[] = [];
  let seasons: number[];
  let q: StatsQuery;
  try {
    const db = getDb();
    seasons = await advancedStatSeasons(db);
    q = parseStatsQuery(sp, seasons);
    if (q.season !== null)
      rows = await advancedStatBoard(db, {
        season: q.season,
        role: q.role.id,
        position: q.position,
        minVolume: q.min,
      });
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const { role } = q;
  const sorted = sortStats(rows, q.sort, q.dir);
  // A column nobody has (charting before 2022, contact before 2018) is left out.
  const stats = role.stats.filter((d) => rows.some((r) => r.metrics[d.key]));
  const volumeLabel = role.volume[0]!.toUpperCase() + role.volume.slice(1);

  const heading = (key: string, label: string, meaning?: string) => {
    const on = q.sort === key;
    const dir = on && q.dir === "desc" ? "asc" : "desc";
    return (
      <th
        key={key}
        scope="col"
        aria-sort={on ? (q.dir === "asc" ? "ascending" : "descending") : undefined}
        title={meaning}
        className={`whitespace-nowrap px-2 py-2 text-right font-medium ${on ? "bg-surface-raised text-fg" : ""}`}
      >
        <Link href={statsHref(q, { sort: key, dir })} className="hover:text-accent">
          {label}
          {on && <span aria-hidden> {q.dir === "asc" ? "↑" : "↓"}</span>}
        </Link>
      </th>
    );
  };

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Player stats</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          {NOT_A_FORECAST} Choose a column to sort by it. The small number under a stat is the
          player&apos;s rank among listed players at his position, shown only where more is better.
        </PhoneIntro>
      </header>

      <nav aria-label="Role" className="flex flex-wrap gap-2 text-sm phone-strip">
        {ROLES.map((r) => (
          <Link
            key={r.id}
            href={statsHref(q, { role: r.id })}
            aria-current={r.id === role.id ? "page" : undefined}
            className={`rounded border px-2 py-1 ${
              r.id === role.id
                ? "border-accent text-fg"
                : "border-line text-muted hover:text-accent"
            }`}
          >
            {r.label}
          </Link>
        ))}
      </nav>

      <FilterForm
        action="/players/stats"
        className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm max-sm:grid max-sm:grid-cols-3 max-sm:gap-x-2 max-sm:gap-y-2 max-sm:p-3"
      >
        <input type="hidden" name="role" value={role.id} />
        <input type="hidden" name="sort" value={q.sort} />
        {q.dir === "asc" && <input type="hidden" name="dir" value="asc" />}
        <label className="flex flex-col gap-1">
          <span className="text-xs text-muted">Season</span>
          <PhoneAutoSelect
            key={q.season}
            name="season"
            defaultValue={q.season ?? ""}
            className={FIELD}
          >
            {seasons.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </PhoneAutoSelect>
        </label>
        {role.positions.length > 1 && (
          <label className="flex flex-col gap-1">
            <span className="text-xs text-muted">Position</span>
            <PhoneAutoSelect
              key={`${role.id}-${q.position}`}
              name="position"
              defaultValue={q.position ?? ""}
              className={FIELD}
            >
              <option value="">All</option>
              {role.positions.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </PhoneAutoSelect>
          </label>
        )}
        <label className="flex flex-col gap-1">
          <span className="text-xs text-muted">At least</span>
          <PhoneAutoSelect
            key={`${role.id}-${q.min}`}
            name="min"
            defaultValue={q.min}
            className={FIELD}
          >
            <option value={0}>Everyone listed</option>
            {role.minimums.map((m) => (
              <option key={m} value={m}>
                {m} {role.volume}
              </option>
            ))}
          </PhoneAutoSelect>
        </label>
        <button
          type="submit"
          className="rounded border border-line bg-surface-raised px-3 py-1 hover:border-accent max-sm:hidden"
        >
          Show
        </button>
      </FilterForm>

      {sorted.length === 0 ? (
        <Notice title={seasons.length === 0 ? "No player stats yet." : "No players match."}>
          {seasons.length === 0
            ? "The daily football job writes them (`ingest advanced-stats`)."
            : `Lower the minimum ${role.volume}.`}
        </Notice>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="min-w-full text-sm phone-sticky phone-sticky-2 wide-scroll wide-scroll-2">
            <caption className="sr-only">
              {role.label} stats, {q.season}
            </caption>
            <thead className="text-xs text-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-left font-medium">
                  #
                </th>
                <th scope="col" className="px-3 py-2 text-left font-medium">
                  Player
                </th>
                {heading("volume", volumeLabel)}
                {stats.map((d) => heading(d.key, d.short, `${d.label}: ${d.meaning}`))}
              </tr>
            </thead>
            <tbody>
              {sorted.map((r, i) => (
                <tr key={r.gsisId} className="border-t border-line/60">
                  <td className="px-3 py-2 tabular-nums text-muted">{i + 1}</td>
                  <th scope="row" className="px-3 py-2 text-left font-normal">
                    <Link
                      href={`/players/${encodeURIComponent(r.gsisId)}`}
                      className="whitespace-nowrap hover:text-accent"
                    >
                      {r.playerName}
                    </Link>
                    <span className="block whitespace-nowrap text-xs text-muted">
                      {r.team} {r.position}
                    </span>
                  </th>
                  <td
                    className={`px-2 py-2 text-right tabular-nums ${q.sort === "volume" ? "bg-surface-raised" : ""}`}
                  >
                    {r.volume}
                  </td>
                  {stats.map((d) => {
                    const s = r.metrics[d.key];
                    const rank = rankText(s);
                    return (
                      <td
                        key={d.key}
                        className={`whitespace-nowrap px-2 py-2 text-right tabular-nums ${
                          q.sort === d.key ? "bg-surface-raised font-medium" : ""
                        }`}
                      >
                        {s ? d.format(s.v) : "–"}
                        {rank && (
                          <span className="block text-xs font-normal text-subtle">
                            {rank.split(" ")[0]}
                          </span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <details className="max-w-3xl text-sm">
        <summary className="cursor-pointer text-muted hover:text-accent">
          What each column means
        </summary>
        <dl className="mt-2 space-y-1">
          {stats.map((d) => (
            <div key={d.key}>
              <dt className="inline font-medium">{d.label}: </dt>
              <dd className="inline text-muted">{d.meaning}.</dd>
            </div>
          ))}
        </dl>
      </details>
      <p className="max-w-3xl text-xs text-subtle">
        {ADVANCED_ATTRIBUTION}
        {rows[0] && ` Updated ${formatTimestamp(rows[0].asOf, zone)}.`}
      </p>
    </div>
  );
}
