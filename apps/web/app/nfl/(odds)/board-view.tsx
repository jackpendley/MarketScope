import { latestCompletedRun } from "@marketscope/db";
import { DataUnavailable, Notice, SnapshotMeta } from "@/components/data-states";
import { EventOddsTable } from "@/components/event-odds-table";
import { OddsFilters } from "@/components/odds-filters";
import { PhoneIntro } from "@/components/phone-intro";
import { type EventBoard, newestPrices } from "@/lib/odds-board";
import { matchesTeamSearch, parseOddsFilters, type SearchParams } from "@/lib/odds-filters";
import { MAX_GAMES } from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb, quoteFreshnessMinutes } from "@/lib/server/db";
import { hasSyntheticData, loadGamesWithQuotes, toBoard } from "@/lib/server/games";
import { viewerZone } from "@/lib/server/zone";
import { formatDateHeading } from "@/lib/time";

const HOUR = 3_600_000;

async function loadBoard(days: number, now: Date) {
  const db = getDb();
  const [games, latestRun] = await Promise.all([
    loadGamesWithQuotes(db, {
      from: new Date(now.getTime() - 4 * HOUR).toISOString(),
      to: new Date(now.getTime() + days * 24 * HOUR).toISOString(),
      limit: MAX_GAMES,
    }),
    latestCompletedRun(db),
  ]);
  const boards = games.map(toBoard);
  const newest = newestPrices(latestRun?.startedAt ?? null, boards);
  return { boards, newest, synthetic: hasSyntheticData(games) };
}

function groupByDate(boards: EventBoard[], zone: string): [string, EventBoard[]][] {
  const groups = new Map<string, EventBoard[]>();
  for (const board of boards) {
    const heading = formatDateHeading(board.commenceTime, zone);
    groups.set(heading, [...(groups.get(heading) ?? []), board]);
  }
  return [...groups];
}

/** The board books side by side for every game (MS-007). */
export async function BoardView({ params }: { params: SearchParams }) {
  const zone = await viewerZone();
  const filters = parseOddsFilters(params, null);
  const now = new Date();

  let data: Awaited<ReturnType<typeof loadBoard>>;
  try {
    data = await loadBoard(filters.days, now);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err)) {
      return <DataUnavailable />;
    }
    throw err;
  }

  const visible = data.boards.filter((b) => matchesTeamSearch(b, filters.q));

  return (
    <div className="space-y-5 max-sm:space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">NFL Odds Board</h1>
          <p className="text-sm text-muted">
            {data.newest ? (
              <SnapshotMeta
                observedAt={data.newest}
                recentMinutes={quoteFreshnessMinutes()}
                now={now}
              />
            ) : (
              "No snapshots collected yet"
            )}
            {" · "}Source: The Odds API, collected periodically (not live odds)
          </p>
        </div>
        <PhoneIntro lines={1} className="max-w-md text-xs text-muted">
          <span className="font-semibold text-best">Green</span> = best price among books offering
          the <em>identical</em> line in the latest snapshot. <span className="italic">Italic</span>{" "}
          = last-seen price from a book missing from the latest snapshot.
        </PhoneIntro>
      </div>

      {data.synthetic && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <OddsFilters filters={filters} hasMine={false} />

      {!data.newest ? (
        <Notice title="No odds collected yet.">
          Run <code>pnpm collect:nfl</code> to store the first snapshot.
        </Notice>
      ) : data.boards.length === 0 ? (
        <Notice title={`No games kicking off in the next ${filters.days} day(s).`} />
      ) : visible.length === 0 ? (
        <Notice title={`No games match “${filters.q}”.`} />
      ) : (
        groupByDate(visible, zone).map(([heading, group]) => (
          <section key={heading} data-day className="space-y-3">
            <h2 className="text-sm font-medium uppercase tracking-wide text-muted">{heading}</h2>
            {group.map((board) => (
              <EventOddsTable
                key={board.providerEventId}
                board={board}
                visibleBookIds={filters.books}
                market={filters.market ?? undefined}
                linkToDetail
              />
            ))}
          </section>
        ))
      )}
    </div>
  );
}
