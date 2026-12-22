import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { playerValueHistory, type PlayerValueRow } from "@marketscope/db";
import { DataUnavailable } from "@/components/data-states";
import { ATTRIBUTION, groupLabel, KINDS, ppg, war } from "@/lib/players-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Player value" };

export default async function PlayerPage(props: PageProps<"/players/[id]">) {
  await connection();
  const { id } = await props.params;
  let rows: PlayerValueRow[];
  try {
    rows = await playerValueHistory(getDb(), decodeURIComponent(id));
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  if (rows.length === 0) notFound();
  const latest = rows[0]!;
  const forecast = rows.find((r) => r.kind === "forecast");
  const seasons = rows.filter((r) => r.kind === "season");

  return (
    <div className="space-y-5">
      <header className="space-y-1">
        <p className="text-sm text-muted">
          <Link href={`/players?group=${latest.positionGroup}`} className="hover:text-accent">
            {groupLabel(latest.positionGroup)}
          </Link>
          {latest.team && (
            <>
              {" · "}
              <Link href={`/teams/${latest.team}`} className="hover:text-accent">
                {latest.team}
              </Link>
            </>
          )}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">{latest.playerName}</h1>
      </header>

      <section aria-labelledby="forecast" className="space-y-2">
        <h2 id="forecast" className="text-sm font-medium uppercase tracking-wide text-muted">
          {KINDS[0]!.label} (model estimate)
        </h2>
        {forecast ? (
          <div className="space-y-1">
            <p>
              <span className="text-2xl font-semibold tabular-nums">
                {ppg(forecast.pointsPerGame)}
              </span>{" "}
              <span className="text-sm text-muted">
                points per game above replacement, {forecast.season}
                {forecast.rankInGroup !== null &&
                  `; ${forecast.rankInGroup} among ${groupLabel(forecast.positionGroup).toLowerCase()}`}
              </span>
            </p>
            <p className="text-xs text-subtle">
              {forecast.plays} snaps over {forecast.games} games in the past year · as of{" "}
              {formatTimestamp(forecast.asOf)}
            </p>
          </div>
        ) : (
          <p className="text-sm text-muted">No snaps in the past year.</p>
        )}
        <p className="max-w-3xl text-sm text-muted">{KINDS[0]!.description}</p>
      </section>

      <section aria-labelledby="seasons" className="space-y-2">
        <h2 id="seasons" className="text-sm font-medium uppercase tracking-wide text-muted">
          {KINDS[1]!.label} by season
        </h2>
        {seasons.length === 0 ? (
          <p className="text-sm text-muted">No season with at least 100 plays on the field.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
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
                </tr>
              </thead>
              <tbody>
                {seasons.map((r) => (
                  <tr key={r.season} className="border-t border-line">
                    <td className="px-3 py-2 tabular-nums">{r.season}</td>
                    <td className="px-3 py-2">{r.team ?? "–"}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{r.plays}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{ppg(r.pointsPerGame)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{war(r.war)}</td>
                    <td className="px-3 py-2 text-right tabular-nums">{r.rankInGroup ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="max-w-3xl text-sm text-muted">{KINDS[1]!.description}</p>
      </section>
      <p className="max-w-3xl text-xs text-subtle">{ATTRIBUTION}</p>
    </div>
  );
}
