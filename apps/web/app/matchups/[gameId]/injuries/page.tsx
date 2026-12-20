import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import {
  gameAvailability,
  matchupForGame,
  ratingVersion,
  type AvailabilityRow,
  type Matchup,
} from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import {
  effectText,
  qbChangeText,
  returnText,
  shareText,
  statusText,
  teamAvailability,
  unitLabel,
  type TeamAvailability,
} from "@/lib/injuries-view";
import { favoriteText } from "@/lib/model-view";
import { isSyntheticVersion, signed, weekLabel } from "@/lib/ratings-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { formatKickoff, formatTimestamp } from "@/lib/time";

export async function generateMetadata(
  props: PageProps<"/matchups/[gameId]/injuries">,
): Promise<Metadata> {
  const { gameId } = await props.params;
  return { title: `Injuries · ${gameId.replaceAll("_", " ")}` };
}

function TeamSignificant({ t, name }: { t: TeamAvailability; name: string }) {
  const qb = qbChangeText(t);
  return (
    <section
      className="space-y-2 rounded-lg border border-line bg-surface p-4"
      aria-label={`${name} significant absences`}
    >
      <h3 className="text-sm font-medium">{name}</h3>
      {qb && (
        <p className="text-sm">
          <span className="text-xs uppercase tracking-wide text-muted">Quarterback </span>
          {qb.replace(/^QB /, "")}
          <span className="text-muted"> · QB effect {signed(t.qbPoints)} pts</span>
        </p>
      )}
      {t.startersOut.length > 0 ? (
        <ul className="space-y-1 text-sm">
          {t.startersOut.map((r) => (
            <li key={r.playerId} className="flex flex-wrap justify-between gap-x-3">
              <span>
                <span className="text-xs text-muted">{r.position ?? "–"} </span>
                {r.playerName}
                <span className="text-muted"> · {statusText(r)}</span>
                {returnText(r) && <span className="text-subtle"> · {returnText(r)}</span>}
              </span>
              <span className="tabular-nums text-muted">
                {shareText(r)} · {effectText(r)}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        !qb && <p className="text-sm text-muted">No regular starter missing.</p>
      )}
      <p className="text-xs text-subtle">
        {t.startersOut.length} starter{t.startersOut.length === 1 ? "" : "s"} out
        {t.qbExpected && t.qbPrevious ? ", plus a change at quarterback" : ""}. In the estimate:
        quarterback {signed(t.qbPoints)}, other absences {signed(t.absencePoints)} points of{" "}
        {t.team}&apos;s margin.
      </p>
    </section>
  );
}

function TeamReport({ rows, name }: { rows: AvailabilityRow[]; name: string }) {
  return (
    <section className="space-y-2" aria-label={`${name} injury report`}>
      <h3 className="text-sm font-medium">{name}</h3>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">Nobody listed.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full text-sm">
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
                  Return (rules)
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
                    {r.significant && (
                      <span className="ml-1 text-xs text-accent" title="Significant absence">
                        ●<span className="sr-only"> significant</span>
                      </span>
                    )}
                  </th>
                  <td className="whitespace-nowrap px-3 py-1.5">
                    {statusText(r)}
                    {r.qbRole && <span className="text-xs text-muted"> ({r.qbRole})</span>}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-muted">{r.injury ?? "–"}</td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-muted">
                    {r.practiceStatus?.replace(" in Practice", "").replace(" Participation", "") ??
                      "–"}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-muted">
                    {returnText(r) ?? "–"}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums text-muted">
                    {r.starterShare === null ? "–" : `${Math.round(100 * r.starterShare)}%`}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums">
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
  await connection();
  const { gameId } = await props.params;

  let data: { m: Matchup; rows: AvailabilityRow[]; version: string } | null;
  try {
    const db = getDb();
    const shown = await ratingVersion(db);
    const m = shown ? await matchupForGame(db, { version: shown, gameId }) : null;
    if (!m) notFound();
    // The breakdown behind the estimate the matchup shows (an older version may stand in, ADR-077).
    const version = m.estimate?.version ?? shown!;
    data = { m, version, rows: await gameAvailability(db, { gameId, version }) };
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  const { m, rows, version } = data;
  const away = teamAvailability(rows, m.awayTeam);
  const home = teamAvailability(rows, m.homeTeam);
  const net = home.qbPoints + home.absencePoints - (away.qbPoints + away.absencePoints);
  const back = `/matchups?season=${m.season}&week=${m.week}`;

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <Link href={back} className="text-sm text-accent hover:underline">
          ← Matchups, {weekLabel(m.season, m.week)}
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">
          Injuries: {m.awayName} {m.neutralSite ? "vs" : "at"} {m.homeName}
        </h1>
        <p className="text-sm text-muted">
          <time dateTime={m.kickoffUtc}>{formatKickoff(m.kickoffUtc)}</time>
          {rows[0] && (
            <>
              {" "}
              · as used by the model estimate made {formatTimestamp(rows[0].predictedAt)} ({version}
              )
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
          <p className="max-w-3xl text-sm text-muted">
            Statuses come from the official NFL injury report and weekly rosters (via nflverse),
            which update about twice a day. A ruling reported between official reports isn&apos;t
            here until the next one. <strong className="text-fg">Significant</strong> means the
            quarterback changed or might not start, or a regular starter (at least half the snaps in
            his last three games) is out, on a reserve list or gone. &ldquo;In the estimate&rdquo;
            is each player&apos;s term in the model estimate, in points of his own team&apos;s
            margin; an absence longer than three games is already in the team&apos;s ratings.
          </p>

          <section className="space-y-3" aria-labelledby="significant">
            <h2 id="significant" className="text-lg font-semibold tracking-tight">
              Significant absences
            </h2>
            <div className="grid gap-4 lg:grid-cols-2">
              <TeamSignificant t={away} name={m.awayName} />
              <TeamSignificant t={home} name={m.homeName} />
            </div>
            <p className="text-sm text-muted">
              Together, quarterbacks and absences move the model estimate{" "}
              {Math.abs(net) < 0.05
                ? "by less than a tenth of a point"
                : `${Math.abs(net).toFixed(1)} points toward ${net > 0 ? m.homeTeam : m.awayTeam}`}
              {m.estimate && (
                <> (estimate: {favoriteText(m.homeTeam, m.awayTeam, m.estimate.expectedMargin)})</>
              )}
              .
            </p>
          </section>

          <section className="space-y-3" aria-labelledby="report">
            <h2 id="report" className="text-lg font-semibold tracking-tight">
              Everyone listed
            </h2>
            <TeamReport rows={rows.filter((r) => r.team === m.awayTeam)} name={m.awayName} />
            <TeamReport rows={rows.filter((r) => r.team === m.homeTeam)} name={m.homeName} />
            <p className="max-w-3xl text-xs text-subtle">
              Return dates are what the rules allow, not forecasts: a player on injured reserve must
              miss at least four games. Free data has no &ldquo;out for the season&rdquo; flag.
              Reserve-list labels are the NFL&apos;s roster codes as nflverse publishes them. Not
              betting advice.
            </p>
          </section>
        </>
      )}
    </div>
  );
}
