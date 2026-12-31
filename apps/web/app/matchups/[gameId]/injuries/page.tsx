import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import {
  earlierQbGames,
  gameAvailability,
  gameNews,
  matchupForGame,
  ratingVersion,
  teamPlayerValues,
  type AvailabilityRow,
  type Matchup,
  type NewsRow,
} from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import { PhoneIntro } from "@/components/phone-intro";
import { QbLine } from "@/components/quarterbacks";
import {
  effectText,
  espnFor,
  espnText,
  newsSince,
  playsOrOut,
  returnText,
  scenarioText,
  shareText,
  statusText,
  teamAvailability,
  unitLabel,
  valueBesideText,
  valueText,
  type TeamAvailability,
} from "@/lib/injuries-view";
import { marginDist } from "@/lib/margin-dist";
import { favoriteText } from "@/lib/model-view";
import {
  gameQuarterbacks,
  resultText,
  shownEstimate,
  type GameQbs,
  type TeamQb,
} from "@/lib/quarterbacks";
import { isSyntheticVersion, signed, weekLabel } from "@/lib/ratings-view";
import { isConnectionError } from "@/lib/server/api";
import { loadConsensus } from "@/lib/server/games";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { newsTime } from "@/lib/server/quarterbacks";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff, formatTimestamp } from "@/lib/time";

export async function generateMetadata(
  props: PageProps<"/matchups/[gameId]/injuries">,
): Promise<Metadata> {
  const { gameId } = await props.params;
  return { title: `Injuries · ${gameId.replaceAll("_", " ")}` };
}

type Restate = Omit<Parameters<typeof playsOrOut>[1], "dist"> & {
  dist: ReturnType<typeof marginDist>;
  /** "with DeVito": whose quarterback the restated estimate assumes, when one is out or in doubt. */
  label: string | null;
};

/** One team's quarterback: his line, his term in the stored estimate, and a depth chart that disagrees. */
function TeamQuarterback({
  qb,
  other,
  m,
  name,
  points,
}: {
  qb: TeamQb;
  other: TeamQb;
  m: Matchup;
  name: string;
  points: number;
}) {
  return (
    <section
      className="space-y-2 rounded-lg border border-line bg-surface p-4 text-sm"
      aria-label={`${name} quarterback`}
    >
      <h3 className="text-sm font-medium">{name}</h3>
      <QbLine t={qb} other={other} m={m} />
      {qb.sleeperQb1 && m.homeFinal === null && (
        <p className="text-warn">
          Sleeper&apos;s depth chart has {qb.sleeperQb1} at QB1; the estimate expects {qb.used.name}
          .
        </p>
      )}
      <p className="text-xs text-subtle">
        In the stored estimate, {qb.used.name} against the team&apos;s recent quarterback play is
        worth {signed(points)} points of {qb.team}&apos;s margin.
      </p>
    </section>
  );
}

async function TeamSignificant({
  t,
  name,
  news,
  restate,
  values,
}: {
  t: TeamAvailability;
  name: string;
  news: NewsRow[];
  restate: Restate | null;
  values: Map<string, number>;
}) {
  const zone = await viewerZone();
  return (
    <section
      className="space-y-2 rounded-lg border border-line bg-surface p-4"
      aria-label={`${name} significant absences`}
    >
      <h3 className="text-sm font-medium">{name}</h3>
      {t.startersOut.length > 0 ? (
        <ul className="space-y-1 text-sm">
          {t.startersOut.map((r) => (
            <li key={r.playerId} className="space-y-0.5">
              <div className="flex flex-wrap justify-between gap-x-3">
                <span>
                  <span className="text-xs text-muted">{r.position ?? "–"} </span>
                  {r.playerName}
                  <span className="text-muted"> · {statusText(r)}</span>
                  {returnText(r) && <span className="text-subtle"> · {returnText(r)}</span>}
                </span>
                <span className="tabular-nums text-muted">
                  {shareText(r)}
                  {valueText(r) && <> · {valueText(r)}</>} · in this estimate: {effectText(r)}
                </span>
              </div>
              {espnFor(news, r) && (
                <p className="text-xs text-subtle">{espnText(espnFor(news, r)!, zone)}</p>
              )}
              <IfPlays r={r} restate={restate} value={values.get(r.playerId) ?? null} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted">No regular starter missing.</p>
      )}
      <p className="text-xs text-subtle">
        {t.startersOut.length} starter{t.startersOut.length === 1 ? "" : "s"} out. In the estimate,
        absences other than the quarterback are worth {signed(t.absencePoints)} points of {t.team}
        &apos;s margin.
      </p>
    </section>
  );
}

/** "If he plays / if he's out" under one absence (ADR-132), with his player value beside it. */
function IfPlays({
  r,
  restate,
  value,
}: {
  r: AvailabilityRow;
  restate: Restate | null;
  value: number | null;
}) {
  const s = restate ? playsOrOut(r, restate) : null;
  const beside = valueBesideText(value);
  if (!s && !beside) return null;
  return (
    <div className="text-xs text-muted" data-testid="if-plays">
      {s && (
        <p>
          <span className="text-fg">If he plays:</span> {r.team}{" "}
          {scenarioText(s.plays, s.teamSpread)}
          {" · "}
          <span className="text-fg">if he&apos;s out:</span> {scenarioText(s.out, s.teamSpread)}{" "}
          <span className="text-subtle">
            (model estimate{restate?.label && `, ${restate.label}`})
          </span>
        </p>
      )}
      {beside && <p className="text-subtle">{beside}.</p>}
    </div>
  );
}

function NewsSince({ items, name }: { items: NewsRow[]; name: string }) {
  return (
    <section className="space-y-1" aria-label={`${name} news since the estimate`}>
      <h3 className="text-sm font-medium">{name}</h3>
      {items.length === 0 ? (
        <p className="text-sm text-muted">Nothing new.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {items.slice(0, 8).map((n) => (
            <li key={`${n.gsisId ?? n.playerName}-${n.firstSeenAt}`}>
              <span className="text-xs text-muted">{n.position ?? "–"} </span>
              {n.playerName}
              <span className="text-muted"> · {n.status ?? "listed"}</span>
              {n.returnDate && <span className="text-subtle"> · est. return {n.returnDate}</span>}
              {n.note && <span className="block text-xs text-subtle">{n.note}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

async function TeamReport({
  rows,
  name,
  news,
}: {
  rows: AvailabilityRow[];
  name: string;
  news: NewsRow[];
}) {
  const zone = await viewerZone();
  return (
    <section className="space-y-2" aria-label={`${name} injury report`}>
      <h3 className="text-sm font-medium">{name}</h3>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">Nobody listed.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full text-sm phone-cards">
            <thead className="text-left text-xs text-muted">
              <tr className="border-b border-line">
                <th scope="col" className="px-3 py-2 font-normal">
                  Player
                </th>
                <th scope="col" className="px-3 py-2 font-normal">
                  Status
                </th>
                <th scope="col" className="px-3 py-2 font-normal">
                  Injury
                </th>
                <th scope="col" className="px-3 py-2 font-normal">
                  Practice
                </th>
                <th scope="col" className="px-3 py-2 font-normal">
                  Return
                </th>
                <th scope="col" className="px-3 py-2 text-right font-normal">
                  Snaps
                </th>
                <th scope="col" className="px-3 py-2 text-right font-normal">
                  In the estimate
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.playerId} className="border-b border-line/50 last:border-0">
                  <th scope="row" className="whitespace-nowrap px-3 py-1.5 text-left font-normal">
                    <span className="text-xs text-muted">{r.position ?? unitLabel(r.unit)} </span>
                    {r.playerName}
                    {r.significant && !r.qbRole && (
                      <span className="ml-1 text-xs text-accent" title="Significant absence">
                        ●<span className="sr-only"> significant</span>
                      </span>
                    )}
                  </th>
                  <td data-label="Status" className="whitespace-nowrap px-3 py-1.5">
                    {statusText(r)}
                    {r.qbRole && (
                      <span className="text-xs text-muted">
                        {" "}
                        ({r.qbRole === "expected" ? "used by the estimate" : r.qbRole})
                      </span>
                    )}
                    {r.qbRole && espnFor(news, r) && (
                      <span className="block text-xs text-subtle">
                        {espnText(espnFor(news, r)!, zone)}
                      </span>
                    )}
                  </td>
                  <td data-label="Injury" className="whitespace-nowrap px-3 py-1.5 text-muted">
                    {r.injury ?? "–"}
                  </td>
                  <td data-label="Practice" className="whitespace-nowrap px-3 py-1.5 text-muted">
                    {r.practiceStatus?.replace(" in Practice", "").replace(" Participation", "") ??
                      "–"}
                  </td>
                  <td data-label="Return" className="px-3 py-1.5 text-muted phone-2">
                    {returnText(r) ?? "–"}
                    {espnFor(news, r)?.returnDate && (
                      <span className="block text-xs text-subtle">
                        ESPN est. {espnFor(news, r)!.returnDate}
                      </span>
                    )}
                  </td>
                  <td
                    data-label="Snaps"
                    className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums text-muted"
                  >
                    {r.starterShare === null ? "–" : `${Math.round(100 * r.starterShare)}%`}
                  </td>
                  <td
                    data-label="In the estimate"
                    className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums phone-key"
                  >
                    {effectText(r)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default async function InjuriesPage(props: PageProps<"/matchups/[gameId]/injuries">) {
  const zone = await viewerZone();
  await connection();
  const { gameId } = await props.params;

  let data: {
    m: Matchup;
    rows: AvailabilityRow[];
    version: string;
    news: NewsRow[];
    homeSpread: number | null;
    values: Map<string, number>;
    qbs: GameQbs | null;
  } | null;
  try {
    const db = getDb();
    const shown = await ratingVersion(db);
    const m = shown ? await matchupForGame(db, { version: shown, gameId }) : null;
    if (!m) notFound();
    // The breakdown behind the estimate the matchup shows (an older version may stand in, ADR-077).
    const version = m.estimate?.version ?? shown!;
    const upcoming = m.homeFinal === null && m.eventId !== null;
    const at = newsTime(m, new Date());
    const [rows, news, games, consensus, homeValues, awayValues] = await Promise.all([
      gameAvailability(db, { gameId, version }),
      gameNews(db, [{ gameId, teams: [m.awayTeam, m.homeTeam], at }]).then((n) => n.get(gameId)!),
      earlierQbGames(db, [gameId]).then((g) => g.get(gameId)!),
      upcoming ? loadConsensus(db, [m.eventId!]) : Promise.resolve(new Map()),
      teamPlayerValues(db, { team: m.homeTeam, season: m.season, kind: "current" }),
      teamPlayerValues(db, { team: m.awayTeam, season: m.season, kind: "current" }),
    ]);
    const homeSpread = upcoming ? (consensus.get(m.eventId!)?.homePoint ?? null) : null;
    const values = new Map([...homeValues, ...awayValues].map((v) => [v.gsisId, v.pointsPerGame]));
    const qbs =
      m.estimate &&
      gameQuarterbacks({
        ...m,
        final: m.homeFinal !== null,
        estimate: m.estimate,
        rows,
        news,
        games,
        at,
        zone,
      });
    data = { m, version, rows, news, homeSpread, values, qbs };
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  const { m, rows, version, news, homeSpread, values, qbs } = data;
  const e = m.estimate;
  // The restated chances stand beside the spread, so they start from the quarterback who is expected now.
  const shown = e && shownEstimate(e, qbs);
  const restate: Restate | null =
    e && shown && shown.margin !== null && shown.pHome !== null
      ? {
          homeTeam: m.homeTeam,
          expectedMargin: shown.margin,
          pHome: shown.pHome,
          dist: marginDist(e.version),
          homeSpread,
          label: shown.label,
        }
      : null;
  // Healthy backups are stored for their ratings only: there is nothing to report about them.
  const listed = (team: string) =>
    rows.filter((r) => r.team === team && (r.qbRole !== "backup" || r.reportStatus));
  const predictedAt = rows[0]?.predictedAt;
  const polled = news.find((n) => n.source === "espn")?.polledAt;
  const away = teamAvailability(rows, m.awayTeam);
  const home = teamAvailability(rows, m.homeTeam);
  const net = home.qbPoints + home.absencePoints - (away.qbPoints + away.absencePoints);
  const back = `/matchups?season=${m.season}&week=${m.week}`;

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <Link
          href={back}
          className="text-sm text-accent hover:underline max-sm:-mt-2 max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
        >
          ← Matchups, {weekLabel(m.season, m.week)}
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">
          Injuries: {m.awayName} {m.neutralSite ? "vs" : "at"} {m.homeName}
        </h1>
        <p className="text-sm text-muted">
          <time dateTime={m.kickoffUtc}>{formatKickoff(m.kickoffUtc, zone)}</time>
          {rows[0] && (
            <>
              {" "}
              · as used by the model estimate made {formatTimestamp(rows[0].predictedAt, zone)} (
              {version})
            </>
          )}
        </p>
      </div>

      {isSyntheticVersion(version) && (
        <Notice
          tone="warn"
          title="Synthetic injuries: demo data, not real players or model output."
        >
          This database holds generated games, players and estimates for development and testing.
        </Notice>
      )}

      {rows.length === 0 ? (
        <Notice title="No injury breakdown stored for this game.">
          Breakdowns are written beside each model estimate before kickoff, from 20 December 2026
          on. Earlier games have the estimate&apos;s totals only.
        </Notice>
      ) : (
        <>
          <PhoneIntro className="max-w-3xl text-sm text-muted">
            Statuses come from the official NFL injury report and weekly rosters (via nflverse),
            which update about twice a day. A ruling reported between official reports isn&apos;t
            here until the next one. A quarterback&apos;s line also reads ESPN&apos;s news: when the
            estimate used one who is now out or in doubt, the same model is restated with the likely
            replacement entered. <strong className="text-fg">Significant</strong> means a regular
            starter other than the quarterback (at least half the snaps in his last three games) is
            out, on a reserve list or gone; they are listed by what each is worth when he plays (the
            model&apos;s weight for his position group times his share of snaps). &ldquo;In this
            estimate&rdquo; is his term in the model estimate, in points of his own team&apos;s
            margin. The model stops counting an absence after three games, when the team&apos;s
            ratings have mostly learned it; testing found counting longer helps only a little
            (ADR-080). Under an absence the estimate counts, &ldquo;if he plays / if he&apos;s
            out&rdquo; restates the same model estimate with his term at zero or at full, as win and
            cover chances against the current consensus spread (ADR-132). His player value is shown
            beside it, separate from the estimate, with how far news like this has moved the line
            after the opener (MS-114). ESPN and Sleeper notes are shown, attributed; the stored
            estimate uses only ESPN&apos;s word that a quarterback is out.
          </PhoneIntro>

          {qbs && (
            <section className="space-y-3" aria-labelledby="quarterbacks">
              <h2 id="quarterbacks" className="text-lg font-semibold tracking-tight">
                Quarterbacks
              </h2>
              <div className="grid gap-4 lg:grid-cols-2">
                <TeamQuarterback
                  qb={qbs.away}
                  other={qbs.home}
                  m={m}
                  name={m.awayName}
                  points={away.qbPoints}
                />
                <TeamQuarterback
                  qb={qbs.home}
                  other={qbs.away}
                  m={m}
                  name={m.homeName}
                  points={home.qbPoints}
                />
              </div>
              {qbs.lead && e && (
                <p className="text-sm text-muted" data-testid="stored-estimate">
                  The stored estimate was made with{" "}
                  {[qbs.away, qbs.home]
                    .filter((t) => t.state === "out")
                    .map((t) => t.used.name)
                    .join(" and ")}
                  : {resultText({ margin: e.expectedMargin, pHome: e.pHome }, qbs.home, m)}. It
                  isn&apos;t changed.
                </p>
              )}
            </section>
          )}

          <section className="space-y-3" aria-labelledby="significant">
            <h2 id="significant" className="text-lg font-semibold tracking-tight">
              Significant absences
            </h2>
            <div className="grid gap-4 lg:grid-cols-2">
              <TeamSignificant
                t={away}
                name={m.awayName}
                news={news}
                restate={restate}
                values={values}
              />
              <TeamSignificant
                t={home}
                name={m.homeName}
                news={news}
                restate={restate}
                values={values}
              />
            </div>
            <p className="text-sm text-muted">
              Together, quarterbacks and absences move the stored model estimate{" "}
              {Math.abs(net) < 0.05
                ? "by less than a tenth of a point"
                : `${Math.abs(net).toFixed(1)} points toward ${net > 0 ? m.homeTeam : m.awayTeam}`}
              {m.estimate && (
                <> (estimate: {favoriteText(m.homeTeam, m.awayTeam, m.estimate.expectedMargin)})</>
              )}
              .
            </p>
          </section>

          {predictedAt && polled && (
            <section className="space-y-3" aria-labelledby="news">
              <h2 id="news" className="text-lg font-semibold tracking-tight">
                News since this estimate
              </h2>
              <p className="max-w-3xl text-sm text-muted">
                ESPN&apos;s injury list, checked hourly (last {formatTimestamp(polled, zone)}):
                entries that changed after the estimate was made. The stored estimate doesn&apos;t
                use them; they are here so a late ruling is visible before the next official report.
              </p>
              <div className="grid gap-4 lg:grid-cols-2">
                <NewsSince items={newsSince(news, predictedAt, m.awayTeam)} name={m.awayName} />
                <NewsSince items={newsSince(news, predictedAt, m.homeTeam)} name={m.homeName} />
              </div>
            </section>
          )}

          <section className="space-y-3" aria-labelledby="report">
            <h2 id="report" className="text-lg font-semibold tracking-tight">
              Everyone listed
            </h2>
            <TeamReport rows={listed(m.awayTeam)} name={m.awayName} news={news} />
            <TeamReport rows={listed(m.homeTeam)} name={m.homeName} news={news} />
            <p className="max-w-3xl text-xs text-subtle">
              Return status is what the rules allow, not a forecast: a player on injured reserve
              must miss at least four games, then be designated to return before he can play.
              Percentages are how often players in the same spot since 2022 played the next game.
              Estimated return dates are ESPN&apos;s. Reserve-list labels are the NFL&apos;s roster
              codes as nflverse publishes them. Not betting advice.
            </p>
          </section>
        </>
      )}
    </div>
  );
}
