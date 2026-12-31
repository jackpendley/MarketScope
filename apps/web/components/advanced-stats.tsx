// Season stats (MS-160, MS-161, ADR-168 and 169) on the player and game pages.
import { AppLink as Link } from "@/components/app-link";
import type { AdvancedStatsRow } from "@marketscope/db";
import {
  ADVANCED_ATTRIBUTION,
  gameStatTables,
  NOT_A_FORECAST,
  playerStatTables,
  rankText,
} from "@/lib/advanced-stats-view";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

const HEADING = "text-sm font-medium uppercase tracking-wide text-muted";

export async function PlayerAdvancedStats({ rows }: { rows: AdvancedStatsRow[] }) {
  const zone = await viewerZone();
  const tables = playerStatTables(rows);
  if (tables.length === 0) return null;
  const { season, asOf } = tables[0]!.row;
  return (
    <section aria-labelledby="advanced" className="space-y-3">
      <h2 id="advanced" className={HEADING}>
        Advanced stats, {season}
      </h2>
      <p className="max-w-3xl text-sm text-muted">{NOT_A_FORECAST}</p>
      {tables.map(({ role, row, lines }) => (
        <div key={role.id} className="space-y-2">
          <h3 className="text-sm font-medium">
            {role.label}{" "}
            <span className="font-normal text-muted">
              {row.games} games, {row.volume} {role.volume}
            </span>
          </h3>
          <div className="overflow-x-auto max-sm:rounded-lg max-sm:border max-sm:border-line">
            <table className="min-w-full text-sm phone-cards">
              <caption className="sr-only">
                {role.label} stats, {season}
              </caption>
              <thead className="text-left text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2">
                    Stat
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    {season}
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    {row.position} average
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Rank among listed {row.position}s
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    {season - 1}
                  </th>
                </tr>
              </thead>
              <tbody>
                {lines.map((l) => (
                  <tr key={l.key} className="border-t border-line">
                    <th scope="row" className="px-3 py-2 text-left font-normal">
                      {l.label}
                      <span className="block text-xs text-subtle">{l.meaning}</span>
                    </th>
                    <td
                      data-label={String(season)}
                      className="px-3 py-2 text-right tabular-nums phone-key"
                    >
                      {l.value}
                    </td>
                    <td
                      data-label={`${row.position} average`}
                      className="px-3 py-2 text-right tabular-nums text-muted"
                    >
                      {l.average}
                    </td>
                    <td data-label="Rank" className="px-3 py-2 text-right tabular-nums">
                      {l.rank ?? "–"}
                    </td>
                    <td
                      data-label={String(season - 1)}
                      className="px-3 py-2 text-right tabular-nums text-muted"
                    >
                      {l.previous}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      <p className="max-w-3xl text-xs text-subtle">
        {ADVANCED_ATTRIBUTION} A rank is shown only where more is better. Updated{" "}
        {formatTimestamp(asOf, zone)}.
      </p>
    </section>
  );
}

export async function GameAdvancedStats({
  rows,
  teams,
}: {
  rows: AdvancedStatsRow[];
  teams: [string, string];
}) {
  const zone = await viewerZone();
  const tables = gameStatTables(rows, teams);
  if (tables.length === 0) return null;
  const { season, asOf } = rows[0]!;
  return (
    <section aria-labelledby="advanced" className="space-y-3">
      <div className="space-y-1">
        <h2 id="advanced" className={HEADING}>
          Key players: advanced stats, {season} so far
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          {NOT_A_FORECAST} Injuries aren&apos;t considered: a listed player may not play.
        </p>
      </div>
      {tables.map(({ role, stats, players }) => (
        <div
          key={role.id}
          className="relative overflow-x-auto rounded-lg border border-line bg-surface"
        >
          <table className="w-full min-w-[720px] text-sm phone-cards">
            <caption className="sr-only">{role.label} stats by player</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  {role.label}
                </th>
                {stats.map((d) => (
                  <th
                    key={d.key}
                    scope="col"
                    className="px-3 py-2 text-right font-medium"
                    title={d.meaning}
                  >
                    {d.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {players.map((p) => (
                <tr key={p.gsisId} className="border-t border-line/60">
                  <th scope="row" className="px-4 py-2 text-left font-normal">
                    <Link
                      href={`/players/${encodeURIComponent(p.gsisId)}`}
                      className="hover:text-accent"
                    >
                      {p.playerName}
                    </Link>{" "}
                    <span className="whitespace-nowrap text-xs text-muted">
                      {p.team} {p.position} · {p.volume} {role.volume}
                    </span>
                  </th>
                  {stats.map((d) => {
                    const s = p.metrics[d.key];
                    const rank = rankText(s);
                    return (
                      <td
                        key={d.key}
                        data-label={d.label}
                        className="px-3 py-2 text-right tabular-nums"
                      >
                        {s ? d.format(s.v) : "–"}
                        {rank && (
                          <span className="block whitespace-nowrap text-xs text-subtle">
                            {rank}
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
      ))}
      <p className="max-w-3xl text-xs text-subtle">
        The passer, two rushers and four receivers with the most plays on each team; ranks are among
        listed players at the same position and appear only where more is better.{" "}
        {ADVANCED_ATTRIBUTION} Updated {formatTimestamp(asOf, zone)}.
      </p>
    </section>
  );
}
