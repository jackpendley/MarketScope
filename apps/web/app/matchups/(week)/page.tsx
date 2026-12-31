import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import {
  currentWeek,
  matchupsForWeek,
  matchupWeeks,
  ratingVersion,
  type AvailabilityRow,
  type Matchup,
} from "@marketscope/db";
import type { ConsensusResult } from "@marketscope/shared";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { PhoneIntro } from "@/components/phone-intro";
import { SeasonWeekPicker } from "@/components/season-week-picker";
import { ConsensusValue, ContributionBars, ExpectedQbs } from "@/components/model-estimate";
import { Quarterbacks, StoredEstimate } from "@/components/quarterbacks";
import { cardText, teamAvailability } from "@/lib/injuries-view";
import {
  excitement,
  favoriteText,
  gameQuality,
  parseWeekQuery,
  percent,
  resolveMatchupWeek,
  spreadText,
} from "@/lib/model-view";
import { shownEstimate } from "@/lib/quarterbacks";
import { isSyntheticVersion, seasonOptions, signed, weekLabel } from "@/lib/ratings-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { loadConsensus } from "@/lib/server/games";
import { loadGamePeople, type GamePeople } from "@/lib/server/quarterbacks";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff, formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Matchups" };

function TeamLabel({
  abbr,
  name,
  rank,
  adjEm,
}: {
  abbr: string;
  name: string;
  rank: number | null;
  adjEm: number | null;
}) {
  return (
    <span>
      {rank !== null && <span className="text-xs text-muted">#{rank} </span>}
      <Link href={`/teams/${abbr}`} className="font-medium hover:text-accent max-sm:py-3.5">
        {name}
      </Link>
      {adjEm !== null && <span className="text-xs text-subtle"> {signed(adjEm)}</span>}
    </span>
  );
}

function Score({
  label,
  note = null,
  value,
}: {
  label: string;
  note?: string | null;
  value: React.ReactNode;
}) {
  return (
    <div>
      <dt className="text-xs text-muted">
        {label}
        {note && <span className="text-warn"> {note}</span>}
      </dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}

function Absences({ m, rows }: { m: Matchup; rows: AvailabilityRow[] }) {
  const lines = [m.awayTeam, m.homeTeam]
    .map((t) => [t, cardText(teamAvailability(rows, t))] as const)
    .filter(([, text]) => text !== null);
  return (
    <div className="text-sm">
      <p className="text-xs uppercase tracking-wide text-muted">
        Significant absences{" "}
        <Link
          href={`/matchups/${m.gameId}/injuries`}
          className="normal-case tracking-normal text-accent hover:underline"
        >
          Injuries →
        </Link>
      </p>
      {lines.length ? (
        <ul className="mt-0.5 space-y-0.5">
          {lines.map(([t, text]) => (
            <li key={t}>
              <span className="font-medium">{t}</span> <span className="text-muted">{text}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-0.5 text-muted">
          {rows === NO_BREAKDOWN ? "No injury breakdown stored for this game." : "None."}
        </p>
      )}
    </div>
  );
}

const NO_BREAKDOWN: AvailabilityRow[] = [];

async function MatchupCard({
  m,
  consensus,
  version,
  people,
}: {
  m: Matchup;
  consensus: ConsensusResult | undefined;
  version: string;
  people: GamePeople | undefined;
}) {
  const zone = await viewerZone();
  const e = m.estimate;
  const qbs = people?.qbs ?? null;
  // With a quarterback out, the numbers beside the market are the replacement's (ADR-173).
  const shown = e && shownEstimate(e, qbs);
  const quality = gameQuality(m.homeRank, m.awayRank, m.teams);
  const thrill = excitement(quality, shown?.pHome ?? null);
  const final = m.homeFinal !== null && m.awayFinal !== null;
  const actualMargin = final ? m.homeFinal! - m.awayFinal! : null;

  return (
    <article
      className="space-y-3 rounded-lg border border-line bg-surface p-4 max-sm:p-3"
      aria-label={`${m.awayTeam} at ${m.homeTeam}`}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm">
          <TeamLabel abbr={m.awayTeam} name={m.awayName} rank={m.awayRank} adjEm={m.awayAdjEm} />
          <span className="text-muted"> {m.neutralSite ? "vs" : "@"} </span>
          <TeamLabel abbr={m.homeTeam} name={m.homeName} rank={m.homeRank} adjEm={m.homeAdjEm} />
        </h2>
        <span className="text-xs text-muted">
          <time dateTime={m.kickoffUtc}>{formatKickoff(m.kickoffUtc, zone)}</time>
          {m.neutralSite && " · neutral site"}
        </span>
      </header>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-4">
        <Score
          label="Model score"
          note={shown?.label}
          value={
            shown && shown.homeScore !== null && shown.awayScore !== null
              ? `${m.awayTeam} ${shown.awayScore.toFixed(1)} – ${m.homeTeam} ${shown.homeScore.toFixed(1)}`
              : "–"
          }
        />
        <Score
          label="Win probability"
          note={shown?.label}
          value={shown && shown.pHome !== null ? `${m.homeTeam} ${percent(shown.pHome)}` : "–"}
        />
        <Score
          label={final ? "Close (nflverse)" : "Consensus now"}
          value={
            final ? (
              m.closeHomeSpread !== null ? (
                spreadText(m.homeTeam, m.awayTeam, m.closeHomeSpread)
              ) : (
                "–"
              )
            ) : (
              <ConsensusValue consensus={consensus} home={m.homeTeam} away={m.awayTeam} />
            )
          }
        />
        <Score
          label="Quality · excitement"
          value={quality === null ? "–" : `${quality} · ${thrill ?? "–"}`}
        />
      </dl>

      {final && (
        <p className="text-sm">
          <span className="text-xs uppercase tracking-wide text-muted">Final </span>
          <span className="tabular-nums">
            {m.awayTeam} {m.awayFinal} – {m.homeTeam} {m.homeFinal}
          </span>
          {e && actualMargin !== null && (
            <span className="text-muted">
              {" "}
              · model estimate {favoriteText(m.homeTeam, m.awayTeam, e.expectedMargin)}, missed by{" "}
              {Math.abs(e.expectedMargin - actualMargin).toFixed(1)}
            </span>
          )}
        </p>
      )}

      {e ? (
        <>
          {qbs ? (
            <Quarterbacks qbs={qbs} m={m} />
          ) : (
            <ExpectedQbs estimate={e} home={m.homeTeam} away={m.awayTeam} />
          )}
          <StoredEstimate qbs={qbs} m={m} />
          <ContributionBars estimate={e} home={m.homeTeam} away={m.awayTeam} />
          <Absences m={m} rows={people?.absences ?? NO_BREAKDOWN} />
          <p className="text-xs text-subtle">
            Last model estimate before kickoff ({e.version}), made{" "}
            {formatTimestamp(e.predictedAt, zone)}.
            {e.version !== version && (
              <>
                {" "}
                {version} went live after this estimate, so the one shown is from {e.version}.
              </>
            )}
            {m.eventId && (
              <>
                {" "}
                <Link href={`/nfl/games/${m.eventId}`} className="text-accent hover:underline">
                  Odds and line history →
                </Link>
              </>
            )}
          </p>
        </>
      ) : (
        <p className="text-sm text-muted">
          No stored model estimate for this game. Estimates are written before kickoff from the live
          forward test onward; earlier games are covered by the 2023–25 evaluation.
        </p>
      )}
    </article>
  );
}

export default async function MatchupsPage(props: PageProps<"/matchups">) {
  await connection();
  const q = parseWeekQuery(await props.searchParams);

  let data;
  try {
    const db = getDb();
    const now = new Date();
    const version = await ratingVersion(db);
    if (!version) data = null;
    else {
      const [weeks, current] = await Promise.all([
        matchupWeeks(db, version),
        currentWeek(db, now.toISOString()),
      ]);
      const at = resolveMatchupWeek(weeks, q, current);
      const games = at ? await matchupsForWeek(db, { version, ...at }) : [];
      const [consensus, people] = await Promise.all([
        loadConsensus(
          db,
          games.filter((g) => g.eventId && g.homeFinal === null).map((g) => g.eventId!),
        ),
        loadGamePeople(db, games, now, await viewerZone()),
      ]);
      data = { version, weeks, current, at, games, consensus, people };
    }
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  if (!data || !data.at) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight">Matchups</h1>
        <Notice title="No matchups yet.">
          The football jobs have not written games or ratings to this database.
        </Notice>
      </div>
    );
  }

  const { version, weeks, current, at, games, consensus, people } = data;
  // Closeness as the cards show it: with the replacement when a quarterback is out.
  const thrill = (m: Matchup) =>
    excitement(
      gameQuality(m.homeRank, m.awayRank, m.teams),
      m.estimate && shownEstimate(m.estimate, people.get(m.gameId)?.qbs ?? null).pHome,
    );
  const byExcitement = [...games].sort((a, b) => (thrill(b) ?? -1) - (thrill(a) ?? -1));
  const top = byExcitement[0];

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">Matchups</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          Each game&apos;s <strong className="text-fg">model estimate</strong>: predicted score, win
          probability and what drives the margin (team ratings, home field, quarterbacks, other
          absences), next to the market. The model is less accurate than the market: in the 2025
          test it missed by 10.1 points per game on average, the closing line by 9.7 (
          <Link href="/model" className="text-accent hover:underline">
            scorecard
          </Link>
          ). Not betting advice.
        </PhoneIntro>
      </div>

      {isSyntheticVersion(version) && (
        <Notice tone="warn" title="Synthetic estimates: demo data, not real model output.">
          This database holds generated games, ratings and estimates for development and testing.
        </Notice>
      )}

      <FilterForm
        action="/matchups"
        className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm max-sm:grid max-sm:grid-cols-2 max-sm:gap-x-2 max-sm:gap-y-2 max-sm:p-3"
      >
        <SeasonWeekPicker
          options={seasonOptions(
            weeks,
            (s) => resolveMatchupWeek(weeks, { season: s, week: null }, current)?.week,
          )}
          season={at.season}
          week={at.week}
        />
        <button
          type="submit"
          className="rounded border border-line bg-surface-raised px-3 py-1 hover:border-accent max-sm:hidden"
        >
          Show
        </button>
        <span className="text-xs text-subtle max-sm:col-span-2">
          {at.season} · {weekLabel(at.season, at.week)} · {games.length} games · model {version}
        </span>
      </FilterForm>

      {top && top.estimate && (
        <p className="text-sm text-muted">
          Most exciting on paper: <span className="text-fg">{top.awayName}</span> at{" "}
          <span className="text-fg">{top.homeName}</span> (quality{" "}
          {gameQuality(top.homeRank, top.awayRank, top.teams)}, excitement {thrill(top) ?? "–"}).
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {games.map((m) => (
          <MatchupCard
            key={m.gameId}
            m={m}
            consensus={m.eventId ? consensus.get(m.eventId) : undefined}
            version={version}
            people={people.get(m.gameId)}
          />
        ))}
      </div>

      <details className="max-w-3xl text-sm text-muted">
        <summary className="cursor-pointer text-fg">How to read a matchup</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>
            <strong className="text-fg">Model score</strong> comes from each offense against the
            other defense, pace and home field, so margin and total share one structure.
          </li>
          <li>
            <strong className="text-fg">Contributions</strong> add up to the expected margin: team
            ratings (opponent-adjusted offense, defense and special teams), home field, the expected
            quarterbacks against each team&apos;s usual level, and other expected absences from
            injury reports.
          </li>
          <li>
            <strong className="text-fg">Quarterbacks</strong>: the model reads the official reports
            and depth charts, and ESPN&apos;s word that a quarterback is out. A starter who left his
            last game hurt gets the measured chance that such starters play the next one. When ESPN
            has ruled out the quarterback since the estimate, the score and win probability above
            are the same model with the likely replacement entered, and the stored estimate is shown
            under it, unchanged. When a starter is in doubt, both results are listed.
          </li>
          <li>
            <strong className="text-fg">Quality</strong> (0–100) is the average league percentile of
            the two teams&apos; ratings going in; <strong className="text-fg">excitement</strong>{" "}
            scales it by how close the game is expected to be. Both are descriptive.
          </li>
          <li>
            <strong className="text-fg">Consensus now</strong> is the median home spread across our
            board&apos;s books in the latest snapshot; once a game is final the page shows the
            nflverse closing line instead (a labeled benchmark).
          </li>
        </ul>
      </details>
    </div>
  );
}
