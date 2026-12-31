import {
  listPaperPositions,
  listSystemPicks,
  listUserBooks,
  type PaperPositionRow,
  type SystemPickRow,
} from "@marketscope/db";
import { formatAge, formatAmericanOdds, formatPoint } from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import { GameAndTime } from "@/components/phone-short";
import { Notice } from "@/components/data-states";
import { MAX_GAMES } from "@/lib/params";
import { myBookIds } from "@/lib/my-books";
import { getDb } from "@/lib/server/db";
import { loadGamesWithQuotes } from "@/lib/server/games";
import { currentOwnerId } from "@/lib/server/owner";
import { SHOP_BOOKS } from "@/lib/shop";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";
import { MIN_VALUE, RECHECK_MINUTES, type ValueRow } from "@/lib/value-finder";
import { openModelEdges, teaserPicks, weekBoard, type WeekPick } from "@/lib/week-board";

const DAYS_AHEAD = 8;
const SHOWN = 12;

const pct = (x: number) => `${x < 0 ? "−" : "+"}${Math.abs(100 * x).toFixed(1)}%`;
const at = (point: number | null, market: WeekPick["market"]) =>
  market === "totals" ? String(point) : formatPoint(point, "spreads");

/** What the systems pick this week, valued at current prices. Owner only (ADR-108): checked here. */
export async function WeekBoard({ season }: { season: number }) {
  const now = new Date();
  const owner = await currentOwnerId();
  if (!owner) return null;
  const db = getDb();
  const [picks, live, marked, games] = await Promise.all([
    listSystemPicks(db, now.toISOString()),
    listPaperPositions(db, { season, modes: ["live"] }),
    listUserBooks(db, owner),
    loadGamesWithQuotes(db, {
      from: now.toISOString(),
      to: new Date(now.getTime() + DAYS_AHEAD * 86_400_000).toISOString(),
      limit: MAX_GAMES,
    }),
  ]);
  return (
    <WeekBoardView picks={picks} live={live} mine={myBookIds(marked)} games={games} now={now} />
  );
}

async function WeekBoardView({
  picks,
  live,
  mine,
  games,
  now,
}: {
  picks: SystemPickRow[];
  live: PaperPositionRow[];
  mine: string[];
  games: Awaited<ReturnType<typeof loadGamesWithQuotes>>;
  now: Date;
}) {
  const zone = await viewerZone();
  // Every open position's game also has catalog picks or not; picks carry the odds event id.
  const eventIds = new Map(picks.flatMap((p) => (p.eventId ? [[p.gameId, p.eventId]] : [])));
  const board = weekBoard({
    picks,
    edges: openModelEdges(live, now.toISOString()),
    games,
    eventIds,
    mine: new Set(mine),
    any: new Set(SHOP_BOOKS.map((b) => b.id)),
  });
  const legs = teaserPicks(picks);
  const newest = games
    .flatMap((g) => g.quotes)
    .reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const age = newest ? (now.getTime() - Date.parse(newest)) / 60_000 : null;
  const good = board.filter((p) => (p.mine?.value ?? -1) >= MIN_VALUE).length;

  return (
    <section aria-labelledby="this-week" className="space-y-3">
      <div className="space-y-1">
        <h2 id="this-week" className="text-lg font-semibold tracking-tight">
          This week
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          What each system picks in the next {DAYS_AHEAD} days, and what the best price on that side
          is worth against Pinnacle&apos;s fair price.{" "}
          <strong className="text-fg">
            {board.length === 0
              ? "No picks to show."
              : good === 0
                ? "None of these prices beats the fair price by 1% right now."
                : `${good} of ${board.length} ${good === 1 ? "beats" : "beat"} the fair price by at least 1% at your books.`}
          </strong>{" "}
          Only you can see this section.
        </p>
      </div>
      {age !== null && age > RECHECK_MINUTES && board.length > 0 && (
        <Notice tone="warn" title={`These prices are ${formatAge(age)} old.`}>
          Check the line and price in the app before relying on one. For prices that beat fair value
          on any side, see the{" "}
          <Link href="/nfl?view=value" className="underline">
            value finder
          </Link>
          .
        </Notice>
      )}
      {board.length > 0 && <PicksTable rows={board.slice(0, SHOWN)} caption="This week's picks" />}
      {board.length > SHOWN && (
        <details>
          <summary className="cursor-pointer text-sm text-accent">
            {board.length - SHOWN} more picks
          </summary>
          <div className="mt-2">
            <PicksTable rows={board.slice(SHOWN)} caption="More picks this week" />
          </div>
        </details>
      )}
      {legs.length > 0 && (
        <div className="space-y-1">
          <h3 className="text-sm font-medium">Teaser legs that qualify now</h3>
          <ul className="space-y-0.5 text-sm">
            {legs.map((l) => (
              <li key={`${l.gameId}-${l.side}`}>
                <span className="font-mono tabular-nums">
                  {l.side} {formatPoint(l.line, "spreads")} → {formatPoint(l.teasedLine, "spreads")}
                </span>{" "}
                <span className="text-muted">
                  <GameAndTime
                    away={l.awayTeam}
                    home={l.homeTeam}
                    time={formatKickoff(l.kickoffUtc, zone)}
                  />
                </span>
              </li>
            ))}
          </ul>
          <p className="text-xs text-subtle">
            {legs.length < 2
              ? "A teaser needs two legs, so there is no ticket yet."
              : "A ticket is any two of these at one book, placed before the earlier game starts. See the teaser prices below: at −135 the average leg only breaks even."}
          </p>
        </div>
      )}
      <p className="max-w-3xl text-xs text-subtle">
        Several systems on one side is not extra evidence: many use the same facts, and none has a
        proven profit. Value is the expected profit per unit at Pinnacle&apos;s price with its
        margin removed, an estimate. Lines are DraftKings&apos; at the last collection; model-edge
        lines are the ones recorded when the position was placed. A blank value means no book has
        Pinnacle&apos;s exact line.
      </p>
    </section>
  );
}

function Price({ row, market }: { row: ValueRow | null; market: WeekPick["market"] }) {
  if (!row) return <span className="text-muted">–</span>;
  return (
    <span className="sm:whitespace-nowrap">
      <span className="tabular-nums">
        {at(row.point, market)} ({formatAmericanOdds(row.offer.americanPrice)})
      </span>{" "}
      {row.offer.bookName}
    </span>
  );
}

async function PicksTable({ rows, caption }: { rows: WeekPick[]; caption: string }) {
  const zone = await viewerZone();
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full min-w-[760px] text-sm phone-cards phone-cols-2">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Pick
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Systems (their line)
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Best at your books
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Value
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Best at any book
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((p) => {
            const value = p.mine?.value ?? null;
            const better = p.any && (value === null || p.any.value > value + 0.0005) ? p.any : null;
            return (
              <tr key={p.key} className="border-t border-line/60 align-top">
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  <span className="font-medium">
                    {p.side} {at(p.systems[0]!.line, p.market)}
                  </span>
                  <Link
                    href={`/nfl/games/${p.game.id}`}
                    className="block text-xs text-muted hover:text-accent sm:whitespace-nowrap"
                  >
                    <GameAndTime
                      away={p.awayTeam}
                      home={p.homeTeam}
                      time={formatKickoff(p.game.commenceTime, zone)}
                    />
                  </Link>
                </th>
                <td
                  data-label="Systems (their line)"
                  className="px-3 py-2 text-xs text-muted phone-wide"
                >
                  {p.systems.map((s, i) => (
                    <span key={s.id}>
                      {i > 0 && ", "}
                      <Link href={`/systems#guide-${s.id}`} className="hover:text-accent">
                        {s.id}
                      </Link>
                      {s.line !== p.systems[0]!.line && ` (${at(s.line, p.market)})`}
                    </span>
                  ))}
                </td>
                <td data-label="Best at your books" className="px-3 py-2 sm:whitespace-nowrap">
                  <Price row={p.mine} market={p.market} />
                </td>
                <td
                  data-label="Value"
                  className={`phone-key px-3 py-2 text-right tabular-nums ${value !== null && value >= MIN_VALUE ? "font-semibold text-best" : ""}`}
                >
                  {value === null ? "–" : pct(value)}
                </td>
                <td data-label="Best at any book" className="px-3 py-2 sm:whitespace-nowrap">
                  {better ? (
                    <>
                      <Price row={better} market={p.market} />{" "}
                      <span className="tabular-nums text-muted sm:max-lg:block">
                        {pct(better.value)}
                      </span>
                    </>
                  ) : (
                    <span className="text-muted">{p.any ? "Same" : "–"}</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
