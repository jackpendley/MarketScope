// "Why this price" on the game page (MS-175, ADR-183): how Pinnacle has moved since our first price of the game, whether
// it held, and which books moved with it. Context, with the registered test's result beside it.
import { AppLink as Link } from "@/components/app-link";
import { firstSeen, LEAN_TEST, moveRow } from "@/lib/pinnacle-move-view";
import type { GameMoves } from "@/lib/server/pinnacle-move";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

const HEAD = "px-3 py-2 font-medium";
const CELL = "px-3 py-2 sm:whitespace-nowrap";
const NOTE = "block text-xs text-muted";

export async function PinnacleMovePanel({
  moves,
  game,
}: {
  moves: GameMoves;
  game: { homeTeam: string; awayTeam: string };
}) {
  const zone = await viewerZone();
  const { finished, books } = moves;
  const found = moves.markets.flatMap(({ market, move }) => (move ? [{ market, move }] : []));
  // An old game without Pinnacle's prices has nothing to explain.
  if (found.length === 0 && finished) return null;
  const rows = found.map(({ market, move }) =>
    moveRow(market, move, { ...game, finished }, books, zone),
  );
  const line = finished ? "Pinnacle, first to last" : "Pinnacle, first to now";
  const latest = found
    .map((f) => f.move.lastAt)
    .sort()
    .at(-1);

  return (
    <section aria-labelledby="why-this-price" className="space-y-2">
      <h2 id="why-this-price" className="text-sm font-medium uppercase tracking-wide text-muted">
        Why this price
      </h2>
      <p className="max-w-3xl text-sm text-muted">
        How Pinnacle, the book we compare the others with, moved since the first price we saw
        {finished ? ", up to kickoff" : ""}, and which books moved the same way.
      </p>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">
          We need at least two looks at Pinnacle&apos;s prices for this game. They appear here once
          we have them.
        </p>
      ) : (
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[640px] text-sm phone-cards phone-cols-2 tight tighter">
            <caption className="sr-only">How Pinnacle moved, by market</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Market
                </th>
                <th scope="col" className={HEAD}>
                  Moved toward
                </th>
                <th scope="col" className={HEAD}>
                  {line}
                </th>
                <th scope="col" className={HEAD}>
                  Biggest step
                </th>
                <th scope="col" className={HEAD}>
                  Did it hold?
                </th>
                <th scope="col" className={HEAD}>
                  Other books
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.market} className="border-t border-line/60 align-top">
                  <th scope="row" className="px-4 py-2 text-left font-medium">
                    {r.label}
                  </th>
                  <td data-label="Moved toward" className={CELL}>
                    {r.toward ?? "Neither side"}
                    {r.size && <span className={NOTE}>{r.size}</span>}
                  </td>
                  <td data-label={line} className={CELL}>
                    {r.line}
                  </td>
                  <td data-label="Biggest step" className={CELL}>
                    {r.step ?? "–"}
                    {r.when.map((text) => (
                      <span key={text} className={NOTE}>
                        {text}
                      </span>
                    ))}
                  </td>
                  <td data-label="Did it hold?" className={CELL}>
                    {r.held}
                    <span className={NOTE}>{r.heldNote}</span>
                    {r.heldSince && <span className={NOTE}>{r.heldSince}</span>}
                  </td>
                  <td data-label="Other books" className="px-3 py-2 phone-wide">
                    {r.followed}
                    {[...(r.circa ? [`Circa: ${r.circa}`] : []), ...r.rest].map((text) => (
                      <span key={text} className={NOTE}>
                        {text}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="max-w-3xl text-xs text-subtle">
        Context only. In our test on {LEAN_TEST.seasons} games, taking the side Pinnacle had moved
        toward by noon Eastern on game day was worth {LEAN_TEST.followed} against its last price
        before kickoff, no better than the other side ({LEAN_TEST.otherSide}; {LEAN_TEST.prices}{" "}
        prices;{" "}
        <Link href="/research" className="underline hover:text-muted">
          research
        </Link>
        ). By then the move was already in the price.
      </p>
      <p className="max-w-3xl text-xs text-subtle">
        {found.length > 0 && <>The first price we saw is from {firstSeen(found, zone)}. </>}
        {latest && !finished && <>The last look is from {formatTimestamp(latest, zone)}. </>}
        Points are percentage points of Pinnacle&apos;s no-vig chance at its{" "}
        {finished ? "last" : "present"} line, so a move in the line and one in the price count
        alike.{" "}
        {finished
          ? "Pinnacle, Circa and the books here are followed to the minute."
          : "That first price isn't the opening line, and a brief move between two looks can be missed. Circa's prices reach us only after a game, so they show then."}
      </p>
    </section>
  );
}
