import {
  gameWeather,
  listPaperPositions,
  listUserBets,
  listUserBooks,
  selectionHistory,
  type GameRow,
  type LatestQuoteRow,
  type Matchup,
} from "@marketscope/db";
import { formatAmericanOdds, formatPoint, MY_BOOK_OPTIONS } from "@marketscope/shared";
import type { ReactNode } from "react";
import { AppLink as Link } from "@/components/app-link";
import { leadText, lineMovement, positionText, weatherText } from "@/lib/game-brief";
import { toNormalizedQuote } from "@/lib/game-data";
import { cardText, teamAvailability } from "@/lib/injuries-view";
import { favoriteText } from "@/lib/model-view";
import { myBookIds } from "@/lib/my-books";
import { strategyInfo } from "@/lib/portfolio-view";
import { qbNote, resultText, shownEstimate } from "@/lib/quarterbacks";
import { getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import type { GamePeople } from "@/lib/server/quarterbacks";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";
import { findValue, RECHECK_MINUTES, type ValueRow } from "@/lib/value-finder";

const short = (team: string) => team.split(" ").at(-1) ?? team;
const bookName = (id: string) => MY_BOOK_OPTIONS.find((b) => b.id === id)?.displayName ?? id;
const TOP = 3;

/**
 * One game on one screen, for the owner: value at their books, how the line has moved, who is out,
 * the weather, which systems have a position and their own bets (MS-095). Renders nothing for anyone
 * else: the check is here, not in the page (ADR-108).
 */
export async function GameBrief({
  game,
  quotes,
  matchup,
  people,
  now,
}: {
  game: GameRow;
  quotes: readonly LatestQuoteRow[];
  matchup: Matchup | null;
  people: GamePeople | undefined;
  now: Date;
}) {
  const zone = await viewerZone();
  const owner = await currentOwnerId();
  if (!owner) return null;
  const db = getDb();
  const gameId = matchup?.gameId;
  const estimate = matchup?.estimate ?? null;
  const absences = people?.absences;
  const qbs = people?.qbs ?? null;
  const shown = estimate && shownEstimate(estimate, qbs);
  const [marked, spreads, totals, weather, positions, bets] = await Promise.all([
    listUserBooks(db, owner),
    selectionHistory(db, { eventId: game.id, market: "spreads", selection: "HOME" }),
    selectionHistory(db, { eventId: game.id, market: "totals", selection: "OVER" }),
    gameId ? gameWeather(db, gameId) : null,
    gameId && matchup
      ? listPaperPositions(db, { season: matchup.season, modes: ["live"], gameId })
      : [],
    gameId ? listUserBets(db, owner).then((all) => all.filter((b) => b.gameId === gameId)) : [],
  ]);

  const newest = quotes.reduce((max, q) => (q.observedAt > max ? q.observedAt : max), "");
  const old = !newest || now.getTime() - Date.parse(newest) > RECHECK_MINUTES * 60_000;
  const values = findValue(
    quotes.map((q) => toNormalizedQuote(game, q)),
    new Set(myBookIds(marked)),
    game.commenceTime,
  ).slice(0, TOP);
  const spread = lineMovement(spreads.rows);
  const total = lineMovement(totals.rows);
  const name = (v: ValueRow) =>
    v.market === "totals"
      ? `${v.selection === "OVER" ? "Over" : "Under"} ${v.point}`
      : `${short(v.selection === "HOME" ? game.homeTeam : game.awayTeam)} ${v.market === "h2h" ? "to win" : formatPoint(v.point, "spreads")}`;

  return (
    <section
      aria-labelledby="game-brief"
      className="space-y-3 rounded-lg border border-line bg-surface p-4 max-sm:p-3"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="game-brief" className="text-sm font-medium uppercase tracking-wide text-muted">
          Your brief
        </h2>
        <span className="text-xs text-subtle">Only your account sees this</span>
      </div>
      <dl className="grid gap-x-8 gap-y-3 text-sm md:grid-cols-2">
        <Item label="Your books against Pinnacle's fair price">
          {values.length === 0 ? (
            <Muted>No price at the same line as Pinnacle in the newest snapshot.</Muted>
          ) : (
            <ul>
              {values.map((v) => (
                <li key={`${v.market}|${v.selection}|${v.point}`}>
                  {name(v)}, {formatAmericanOdds(v.offer.americanPrice)} {v.offer.bookName}:{" "}
                  <span
                    className={`tabular-nums ${v.status === "value" ? "font-semibold text-best" : "text-muted"}`}
                  >
                    {v.value < 0 ? "−" : "+"}
                    {Math.abs(100 * v.value).toFixed(1)}%
                  </span>
                  {v.reason && <span className="text-xs text-muted"> ({v.reason})</span>}
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-subtle">
            {old && "Over 30 minutes old: recheck. "}The rule is unproven.{" "}
            <Link href="/nfl?view=value" className="underline">
              Value finder
            </Link>
          </p>
        </Item>

        <Item label="Line since we first saw it">
          {spread ? (
            <p>
              {short(game.homeTeam)} {formatPoint(spread.first, "spreads")} →{" "}
              <strong>{formatPoint(spread.now, "spreads")}</strong>
            </p>
          ) : (
            <Muted>No spread history yet.</Muted>
          )}
          {total && (
            <p>
              Total {total.first} → <strong>{total.now}</strong>
            </p>
          )}
          {spread && (
            <p className="text-xs text-subtle">
              Median of the board books, since{" "}
              <span className="whitespace-nowrap">{formatTimestamp(spread.firstAt, zone)}</span>.
              Not the opening line.
            </p>
          )}
        </Item>

        <Item label="Model estimate">
          {matchup && estimate && shown ? (
            <>
              <p>
                {shown.margin === null
                  ? "–"
                  : favoriteText(matchup.homeTeam, matchup.awayTeam, shown.margin)}
                {estimate.expectedTotal !== null && `, total ${estimate.expectedTotal.toFixed(1)}`}
                {shown.label && <span className="text-warn"> ({shown.label})</span>}
              </p>
              <p className="text-xs text-subtle">
                An estimate that doesn&apos;t beat the closing line. Details below.
              </p>
            </>
          ) : (
            <Muted>Not made yet.</Muted>
          )}
        </Item>

        <Item label="Who is out">
          {!matchup || !absences ? (
            <Muted>No injury breakdown yet.</Muted>
          ) : (
            <>
              {(qbs ? [qbs.away, qbs.home] : [])
                .filter((t) => t.state !== "set")
                .map((t) => (
                  <p key={`qb-${t.team}`}>
                    <strong>{t.team}</strong> {t.used.name} {qbNote(t, zone)}
                    {t.next.map(
                      (q) =>
                        q.result && (
                          <span key={q.id} className="block text-muted">
                            Model estimate if {q.name}: {resultText(q.result, t, matchup)}
                          </span>
                        ),
                    )}
                  </p>
                ))}
              {[matchup.awayTeam, matchup.homeTeam].map((team) => (
                <p key={team}>
                  <strong>{team}</strong>{" "}
                  {cardText(teamAvailability(absences, team), 4) ?? "no regular starters"}
                </p>
              ))}
              <Link
                href={`/matchups/${gameId}/injuries`}
                className="text-xs text-accent underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center max-sm:text-sm"
              >
                Full injury report
              </Link>
            </>
          )}
        </Item>

        <Item label="Weather">
          <p>{weatherText(weather)}</p>
          {weather?.forecast && (
            <p className="text-xs text-subtle">{leadText(weather.forecast.leadDays)}; Open-Meteo</p>
          )}
        </Item>

        <Item label="Systems with a position">
          {positions.length === 0 ? (
            <Muted>None so far. Most are placed within 6 hours of kickoff.</Muted>
          ) : (
            <ul>
              {positions.map((p) => (
                <li key={p.id}>
                  {positionText(p)}{" "}
                  <span className="text-xs text-muted">
                    {strategyInfo(p.strategy).label} · {strategyInfo(p.strategy).backtest}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Item>

        <Item label="Your bets on this game">
          {bets.length === 0 ? (
            <Muted>None logged.</Muted>
          ) : (
            <ul>
              {bets.map((b) => (
                <li key={b.id}>
                  {b.market === "total"
                    ? `${b.side === "over" ? "Over" : "Under"} ${b.line}`
                    : `${b.side === "home" ? b.homeTeam : b.awayTeam} ${b.market === "moneyline" ? "to win" : formatPoint(b.line, "spreads")}`}
                  , {formatAmericanOdds(b.price)} {bookName(b.bookId)}, ${b.stake.toFixed(2)}
                  {b.bonusBet && " (bonus bet)"}
                </li>
              ))}
            </ul>
          )}
          <Link
            href="/portfolio/bets"
            className="text-xs text-accent underline max-sm:inline-flex max-sm:min-h-11 max-sm:items-center max-sm:text-sm"
          >
            Log a bet
          </Link>
        </Item>
      </dl>
    </section>
  );
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="space-y-0.5">{children}</dd>
    </div>
  );
}

const Muted = ({ children }: { children: ReactNode }) => <p className="text-muted">{children}</p>;
