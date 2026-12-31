import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import { listGames, observationSummaries } from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import { PhoneIntro } from "@/components/phone-intro";
import { TabletShort } from "@/components/phone-short";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Market Replay" };

const DAY = 24 * 3_600_000;

export default async function ReplayIndexPage() {
  const zone = await viewerZone();
  await connection();
  const now = new Date();
  let rows;
  try {
    const db = getDb();
    const games = await listGames(db, {
      from: new Date(now.getTime() - 14 * DAY).toISOString(),
      to: new Date(now.getTime() + 14 * DAY).toISOString(),
      limit: 100,
    });
    const summaries = await observationSummaries(
      db,
      games.map((g) => g.id),
    );
    rows = games
      .map((game) => ({ game, stats: summaries.get(game.id) }))
      .filter((r) => r.stats && r.stats.observations > 0);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Market Replay</h1>
        <PhoneIntro className="text-sm text-muted">
          Step through every stored snapshot of a game&apos;s market: what each book showed, how the
          consensus moved, and when lines crossed key numbers. Games from the last and next two
          weeks with stored history.
        </PhoneIntro>
      </div>

      {rows.length === 0 ? (
        <Notice title="No stored history yet.">
          Snapshots appear here after the collector runs.
        </Notice>
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[640px] text-sm phone-cards phone-cols-2 tight tighter lg:max-xl:text-[0.8125rem] lg:max-xl:[&_:is(th,td)]:px-2">
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Game
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Kickoff
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Snapshots
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  First observed
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Last observed
                </th>
                <th scope="col" className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.map(({ game, stats }) => (
                <tr key={game.id} className="border-t border-line/60">
                  <td className="whitespace-nowrap px-4 py-2">
                    <TabletShort full={game.awayTeam} /> <span className="text-muted">@</span>{" "}
                    <TabletShort full={game.homeTeam} />
                  </td>
                  <td
                    data-label="Kickoff"
                    className="whitespace-nowrap px-3 py-2 text-muted sm:max-xl:text-xs sm:max-lg:text-[0.6875rem]"
                  >
                    {formatTimestamp(game.commenceTime, zone)}
                  </td>
                  <td data-label="Snapshots" className="px-3 py-2 text-right tabular-nums">
                    {stats!.snapshots}
                  </td>
                  <td
                    data-label="First observed"
                    className="whitespace-nowrap px-3 py-2 text-xs text-muted sm:max-lg:text-[0.6875rem]"
                  >
                    {stats!.firstObservedAt && formatTimestamp(stats!.firstObservedAt, zone)}
                  </td>
                  <td
                    data-label="Last observed"
                    className="whitespace-nowrap px-3 py-2 text-xs text-muted sm:max-lg:text-[0.6875rem]"
                  >
                    {stats!.lastObservedAt && formatTimestamp(stats!.lastObservedAt, zone)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2 text-right phone-wide">
                    <Link
                      href={`/nfl/games/${game.id}/history`}
                      className="text-accent hover:underline phone-button max-sm:border max-sm:border-line"
                    >
                      Replay →
                    </Link>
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
