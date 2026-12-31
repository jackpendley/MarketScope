import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import {
  playerAdvancedStats,
  playerValueHistory,
  type AdvancedStatsRow,
  type PlayerValueRow,
} from "@marketscope/db";
import { PlayerAdvancedStats } from "@/components/advanced-stats";
import { DataUnavailable } from "@/components/data-states";
import {
  ATTRIBUTION,
  groupLabel,
  KINDS,
  per100,
  points,
  ppg,
  topComponents,
  war,
} from "@/lib/players-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Player value" };

export default async function PlayerPage(props: PageProps<"/players/[id]">) {
  const zone = await viewerZone();
  await connection();
  const { id } = await props.params;
  let rows: PlayerValueRow[];
  let advanced: AdvancedStatsRow[];
  try {
    const playerId = decodeURIComponent(id);
    [rows, advanced] = await Promise.all([
      playerValueHistory(getDb(), playerId),
      playerAdvancedStats(getDb(), playerId),
    ]);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  // A player can have season stats before he has a value (a rookie's first games).
  const name = rows[0]?.playerName ?? advanced[0]?.playerName;
  if (name === undefined) notFound();
  const group = rows[0]?.positionGroup ?? advanced[0]!.position;
  const team = rows[0] ? rows[0].team : advanced[0]!.team;
  const current = rows.find((r) => r.kind === "current");
  const seasons = rows.filter((r) => r.kind === "season");

  return (
    <div className="space-y-5">
      <header className="space-y-1">
        <p className="text-sm text-muted">
          <Link href={`/players?group=${group}`} className="hover:text-accent max-sm:py-3.5">
            {groupLabel(group)}
          </Link>
          {team && (
            <>
              {" · "}
              <Link href={`/teams/${team}`} className="hover:text-accent max-sm:py-3.5">
                {team}
              </Link>
            </>
          )}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">{name}</h1>
      </header>

      <section aria-labelledby="current" className="space-y-2">
        <h2 id="current" className="text-sm font-medium uppercase tracking-wide text-muted">
          {KINDS[1]!.label} (model estimate)
        </h2>
        {current ? (
          <div className="space-y-1">
            <p>
              <span className="text-2xl font-semibold tabular-nums">
                {ppg(current.pointsPerGame)}
              </span>{" "}
              <span className="text-sm text-muted">
                points per game above replacement, {current.season}
                {current.rankInGroup !== null &&
                  `; ${current.rankInGroup} among ${groupLabel(current.positionGroup).toLowerCase()}`}
              </span>
            </p>
            <p className="text-xs text-subtle">
              Quality {per100(current.qualityPerPlay)} points per 100 plays above replacement ×{" "}
              {current.expectedPlays === null ? "–" : Math.round(current.expectedPlays)} expected
              plays · {current.games} games and {current.plays} plays this season
              {current.rankInGroup === null &&
                " · not ranked: no snaps in his team's last three games"}{" "}
              · as of {formatTimestamp(current.asOf, zone)}
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted">No snaps this season.</p>
        )}
        <p className="max-w-3xl text-sm text-muted">{KINDS[1]!.description}</p>
      </section>

      <section aria-labelledby="seasons" className="space-y-2">
        <h2 id="seasons" className="text-sm font-medium uppercase tracking-wide text-muted">
          {KINDS[0]!.label} by season
        </h2>
        {seasons.length === 0 ? (
          <p className="text-sm text-muted">No season with at least 100 plays on the field.</p>
        ) : (
          <div className="overflow-x-auto max-sm:rounded-lg max-sm:border max-sm:border-line">
            <table className="min-w-full text-sm phone-cards">
              <caption className="sr-only">Season value by season</caption>
              <thead className="text-left text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2">
                    Season
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Team
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Plays
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Points per game above replacement
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    WAR
                  </th>
                  <th scope="col" className="px-3 py-2 text-right">
                    Rank in position
                  </th>
                  <th scope="col" className="px-3 py-2">
                    Largest parts (season points)
                  </th>
                </tr>
              </thead>
              <tbody>
                {seasons.map((r) => (
                  <tr key={r.season} className="border-t border-line">
                    <td className="px-3 py-2 tabular-nums">{r.season}</td>
                    <td data-label="Team" className="px-3 py-2">
                      {r.team ?? "–"}
                    </td>
                    <td data-label="Plays" className="px-3 py-2 text-right tabular-nums">
                      {r.plays}
                    </td>
                    <td
                      data-label="Pts/game over replacement"
                      className="px-3 py-2 text-right tabular-nums"
                    >
                      {ppg(r.pointsPerGame)}
                    </td>
                    <td data-label="WAR" className="px-3 py-2 text-right tabular-nums phone-key">
                      {war(r.war)}
                    </td>
                    <td data-label="Rank in position" className="px-3 py-2 text-right tabular-nums">
                      {r.rankInGroup ?? "–"}
                    </td>
                    <td
                      data-label="Largest parts (season points)"
                      className="px-3 py-2 text-muted phone-2"
                    >
                      {topComponents(r.components)
                        .map((c) => `${c.label} ${points(c.points)}`)
                        .join(" · ") || "–"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="max-w-3xl text-sm text-muted">{KINDS[0]!.description}</p>
      </section>
      <PlayerAdvancedStats rows={advanced} />
      <p className="max-w-3xl text-xs text-subtle">{ATTRIBUTION}</p>
    </div>
  );
}
