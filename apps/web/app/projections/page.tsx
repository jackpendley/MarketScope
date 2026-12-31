import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import {
  projectionsForWeek,
  projectionWeeks,
  ratingFreshness,
  ratingVersion,
  seasonOutcomes,
  type PlayoffResult,
} from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { PhoneIntro } from "@/components/phone-intro";
import { PhoneAutoSelect } from "@/components/phone-auto-select";
import { PlayoffBadge, PlayoffLegend } from "@/components/playoff-badge";
import { SeasonWeekPicker } from "@/components/season-week-picker";
import {
  groupByConference,
  oddsText,
  oddsTone,
  winRange,
  type DivisionGroup,
} from "@/lib/projections-view";
import {
  ARCHIVE_LAST_SEASON,
  isSyntheticVersion,
  parseRatingsQuery,
  record,
  resolveWeek,
  seasonOptions,
  signed,
  weekLabel,
  freshnessText,
} from "@/lib/ratings-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { viewerZone } from "@/lib/server/zone";

export const metadata: Metadata = { title: "Season projections" };

const ODDS: {
  key: "playoffP" | "divisionP" | "seed1P" | "confP" | "sbP";
  label: string;
  title: string;
}[] = [
  {
    key: "playoffP",
    label: "Playoffs",
    title: "Share of simulated seasons in which the team made the playoffs",
  },
  { key: "divisionP", label: "Division", title: "Won the division" },
  {
    key: "seed1P",
    label: "#1 seed",
    title: "Earned the conference's top seed (the only bye since 2020)",
  },
  { key: "confP", label: "Conf.", title: "Won the conference (reached the Super Bowl)" },
  { key: "sbP", label: "Super Bowl", title: "Won the Super Bowl" },
];

export default async function ProjectionsPage(props: PageProps<"/projections">) {
  const zone = await viewerZone();
  await connection();
  const q = parseRatingsQuery(await props.searchParams);

  let data;
  try {
    const db = getDb();
    const version = await ratingVersion(db);
    if (!version) data = null;
    else {
      const weeks = await projectionWeeks(db, version);
      const at = resolveWeek(weeks, q);
      const [rows, fresh, outcomes] = await Promise.all([
        at ? projectionsForWeek(db, { version, ...at }) : Promise.resolve([]),
        ratingFreshness(db, version),
        at ? seasonOutcomes(db, at.season) : Promise.resolve(new Map()),
      ]);
      data = { version, weeks, at, rows, fresh, outcomes };
    }
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  if (!data || !data.at) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight">Season projections</h1>
        <Notice title="No projections yet.">
          The projections job has not written any simulated seasons to this database.
        </Notice>
      </div>
    );
  }

  const { version, weeks, at, rows, fresh, outcomes } = data;
  const conferences = groupByConference(rows, q.conference);
  const sims = rows[0]?.sims ?? 0;

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">Season projections</h1>
        <PhoneIntro lines={3} className="max-w-3xl text-sm text-muted">
          Playoff, division, top-seed, conference and Super Bowl odds from {sims.toLocaleString()}{" "}
          simulated seasons. Every number is a <strong className="text-fg">model estimate</strong>:
          the rest of the schedule is played from the{" "}
          <Link href="/ratings" className="text-accent hover:underline">
            MarketScope Ratings
          </Link>{" "}
          as of the week shown, with their uncertainty, then the NFL tiebreakers and the playoff
          bracket. In a 2016–24 backtest the odds were well calibrated (teams given 70–80% made the
          playoffs 69% of the time), but they are not certainties. Not betting advice.
        </PhoneIntro>
      </div>

      {isSyntheticVersion(version) && (
        <Notice tone="warn" title="Synthetic projections: demo data, not real model output.">
          This database holds generated projections for development and testing.
        </Notice>
      )}

      {at.season <= ARCHIVE_LAST_SEASON && (
        <Notice title="Archive season: simulated from the ratings alone.">
          Seasons 2003–{ARCHIVE_LAST_SEASON} replay the same frozen ratings from 2002. Quarterbacks,
          injury reports and resting starters aren&apos;t modeled here (those data start in
          2009–12), and the simulation was backtested on 2016–24, not on these seasons. At the end
          of each regular season it reproduces every real playoff field.
        </Notice>
      )}

      <FilterForm
        action="/projections"
        className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm max-sm:grid max-sm:grid-cols-3 max-sm:gap-x-2 max-sm:gap-y-2 max-sm:p-3"
      >
        <SeasonWeekPicker
          options={seasonOptions(weeks, (s) => resolveWeek(weeks, { season: s, week: null })?.week)}
          season={at.season}
          week={at.week}
          weekLabel="Projection after"
        />
        <label className="flex flex-col gap-1">
          <span className="text-xs text-muted">Conference</span>
          <PhoneAutoSelect
            key={q.conference ?? ""}
            name="conf"
            defaultValue={q.conference ?? ""}
            className="rounded border border-line bg-canvas px-2 py-1"
          >
            <option value="">All</option>
            <option value="AFC">AFC</option>
            <option value="NFC">NFC</option>
          </PhoneAutoSelect>
        </label>
        <button
          type="submit"
          className="rounded border border-line bg-surface-raised px-3 py-1 hover:border-accent max-sm:hidden"
        >
          Show
        </button>
        <span className="text-xs text-subtle max-sm:col-span-3">
          {at.season} · {weekLabel(at.season, at.week)} · {rows[0]?.gamesPlayed ?? 0} games final ·
          model {version}
          {freshnessText(fresh.projectionsAt, fresh.through, zone) && (
            <> · {freshnessText(fresh.projectionsAt, fresh.through, zone)}</>
          )}
        </span>
      </FilterForm>

      {outcomes.size > 0 && (
        <PlayoffLegend season={at.season} asOf={weekLabel(at.season, at.week)} />
      )}

      {/* Side by side only where both conferences fit whole; a finished season's badges need more room. */}
      <div
        className={`space-y-6 max-sm:space-y-4 ${conferences.length < 2 ? "" : outcomes.size > 0 ? "min-[1680px]:mx-[calc((100%-min(100vw-3rem,112rem))/2)] min-[1680px]:grid min-[1680px]:grid-cols-2 min-[1680px]:gap-6 min-[1680px]:space-y-0" : "2xl:mx-[calc((100%-min(100vw-3rem,112rem))/2)] 2xl:grid 2xl:grid-cols-2 2xl:gap-6 2xl:space-y-0"}`}
      >
        {conferences.map((c) => (
          <section key={c.name} aria-labelledby={`conf-${c.name}`} className="space-y-4">
            <h2 id={`conf-${c.name}`} className="text-sm font-semibold max-sm:sr-only">
              {c.name}
            </h2>
            {c.divisions.map((g) => (
              <DivisionTable key={g.division} group={g} at={at} outcomes={outcomes} />
            ))}
          </section>
        ))}
      </div>

      <details className="max-w-3xl text-sm text-muted">
        <summary className="cursor-pointer text-fg">How the simulation works</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>
            Each simulated season draws every team&apos;s true strength from the ratings and their
            uncertainty, so a team that is better than its rating is better in all its games. The
            strength then drifts week to week the way the rating model expects.
          </li>
          <li>
            Next week&apos;s games use the full model estimate (ratings, home field, expected
            quarterbacks, injury reports, as on{" "}
            <Link href="/matchups" className="text-accent hover:underline">
              Matchups
            </Link>
            ). Later games use ratings, home field and each team&apos;s current quarterback
            situation. A team that has clinched the top seed rests its starter in the final week two
            times in three.
          </li>
          <li>
            Standings use the NFL tiebreakers through strength of schedule (then a coin flip); on
            the real results they reproduce every playoff field of 2016–24. The bracket re-seeds
            after the Wild Card round, and the Super Bowl is neutral.
          </li>
          <li>
            &ldquo;100%&rdquo; means every simulated season, not a clinch; &ldquo;0%&rdquo; means
            none. Methodology and backtest: <code>apps/football/reports/season-sim.md</code>.
          </li>
        </ul>
      </details>
    </div>
  );
}

/**
 * Column widths, the same in every table so the columns line up down the page. In a box under 60rem (a
 * tablet, or two conferences side by side) they are just wide enough for their longest value.
 */
const COLUMNS = [
  "", // the team takes the rest
  "sm:w-[3.6rem] sm:@min-[60rem]:w-[8%]",
  "sm:w-[4.4rem] sm:@min-[60rem]:w-[9%]",
  "sm:w-[5.2rem] sm:@min-[60rem]:w-[10%]",
  ...ODDS.map((o) =>
    o.key === "sbP"
      ? "sm:w-[5.4rem] sm:@min-[60rem]:w-[9%]"
      : "sm:w-[3.9rem] sm:@min-[60rem]:w-[8.5%]",
  ),
];
const HEAD = "px-2 py-1.5 text-right font-medium sm:last:pr-3 sm:@max-[60rem]:px-1.5";
const CELL = "px-2 py-1 text-right sm:last:pr-3 sm:@max-[60rem]:px-1.5";

function DivisionTable({
  group,
  at,
  outcomes,
}: {
  group: DivisionGroup;
  at: { season: number; week: number };
  outcomes: ReadonlyMap<string, PlayoffResult>;
}) {
  const badges = outcomes.size > 0;
  const id = `div-${group.division.replace(" ", "-")}`;
  return (
    <div className="@container overflow-x-auto rounded-lg border border-line bg-surface">
      <table
        className={`own-widths wide-scroll w-full whitespace-nowrap text-sm phone-sticky sm:table-fixed sm:@max-[60rem]:text-[0.8125rem] ${badges ? "sm:min-w-[43rem]" : "sm:min-w-[37rem]"}`}
      >
        <caption
          id={id}
          className="px-3 pt-2 text-left text-xs font-medium uppercase tracking-wide text-muted"
        >
          {group.division}
        </caption>
        <colgroup>
          {COLUMNS.map((width, i) => (
            <col key={i} className={width} />
          ))}
        </colgroup>
        <thead className="text-xs text-muted">
          <tr>
            <th scope="col" className="px-3 py-1.5 text-left font-medium">
              Team
            </th>
            <th scope="col" className={HEAD}>
              W-L
            </th>
            <th scope="col" className={HEAD} title="AdjEM and rank after the week shown">
              AdjEM
            </th>
            <th
              scope="col"
              className={HEAD}
              title="Mean simulated regular-season wins (middle 80% range)"
            >
              Proj. W
            </th>
            {ODDS.map((o) => (
              <th key={o.key} scope="col" title={o.title} className={HEAD}>
                {o.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {group.rows.map((r) => {
            const range = winRange(r.winDist);
            return (
              <tr key={r.team} className="border-t border-line/50 hover:bg-surface-raised">
                <td className="px-3 py-1">
                  <Link
                    href={`/teams/${r.team}?season=${at.season}&week=${at.week}`}
                    className="hover:text-accent"
                  >
                    <TeamName full={r.fullName} abbr={r.team} badges={badges} />
                  </Link>{" "}
                  <PlayoffBadge result={outcomes.get(r.team)} />
                </td>
                <td className={`${CELL} tabular-nums`}>
                  {r.wins === null
                    ? "–"
                    : record({ wins: r.wins, losses: r.losses ?? 0, ties: r.ties ?? 0 })}
                </td>
                <td className={`${CELL} tabular-nums`}>
                  {signed(r.adjEm)} <span className="text-xs text-muted">{r.adjEmRank ?? "–"}</span>
                </td>
                <td className={`${CELL} tabular-nums`}>
                  {r.meanWins.toFixed(1)}{" "}
                  <span className="text-xs text-subtle">
                    {range.low}–{range.high}
                  </span>
                </td>
                {ODDS.map((o) => (
                  <td key={o.key} className={`${CELL} tabular-nums ${oddsTone(r[o.key])}`}>
                    {oddsText(r[o.key])}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/**
 * "Washington Commanders" where it fits, "Commanders" where it doesn't, "WAS" in the narrowest boxes and
 * on phones. The playoff badges of a finished season need room beside the name, so names are cut earlier.
 * Screen readers always get the full name.
 */
function TeamName({ full, abbr, badges }: { full: string; abbr: string; badges: boolean }) {
  const [name, nickname, short] = badges
    ? ["sm:@max-[51rem]:sr-only", "sm:@min-[45rem]:@max-[51rem]:inline", "sm:@min-[45rem]:hidden"]
    : ["sm:@max-[45rem]:sr-only", "sm:@min-[42rem]:@max-[45rem]:inline", "sm:@min-[42rem]:hidden"];
  return (
    <>
      <span className={`max-sm:sr-only ${name}`}>{full}</span>
      <span aria-hidden className={`hidden ${nickname}`}>
        {full.split(" ").at(-1)}
      </span>
      <span aria-hidden className={short}>
        {abbr}
      </span>
    </>
  );
}
