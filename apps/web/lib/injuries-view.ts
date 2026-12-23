// Text for the matchup injuries view (MS-061): statuses, the IR arithmetic and each absence's term in
// the model estimate. Pure functions over nfl_game_availability rows, so they're unit-tested.
import type { AvailabilityRow, NewsRow } from "@marketscope/db";
import { signed } from "@/lib/ratings-view";
import { pHome, pHomeCover, type MarginDist } from "@/lib/margin-dist";

const UNITS: Record<string, string> = {
  qb: "Quarterback",
  ol: "Offensive line",
  skill: "Receivers and tight ends",
  rb: "Running backs",
  front7: "Front seven",
  db: "Secondary",
  st: "Specialists",
  other: "Other",
};

export const unitLabel = (unit: string) => UNITS[unit] ?? UNITS.other!;

const DEPARTED = new Set(["ABSENT", "CUT", "TRD", "TRC", "TRT", "RET", "EXE"]);

/** This week's status: the report's designation, else his reserve list, else why he's listed. */
export function statusText(r: AvailabilityRow): string {
  if (r.reportStatus) return r.reportStatus;
  if (r.reserveLabel) return r.reserveLabel;
  if (r.rosterStatus && DEPARTED.has(r.rosterStatus)) return "No longer on the roster";
  if (r.qbRole === "previous starter") return "Not expected to start";
  if (r.qbRole) return "Healthy";
  if (r.practiceStatus) return "Practice report only";
  return "Listed";
}

const games = (n: number) => `${n} game${n === 1 ? "" : "s"}`;

const pct = (x: number) => `${Math.round(100 * x)}%`;

/**
 * What the rules allow, never a forecast for him: injured reserve's four-game minimum, then whether
 * he has been designated to return and how often players in that spot played the next game (MS-064
 * Part C, 2022 on). Eligible is not back: a player must be designated first.
 */
export function returnText(r: AvailabilityRow): string | null {
  if (r.gamesUntilEligible !== null) {
    const missed = r.gamesMissed !== null ? `Missed ${games(r.gamesMissed)}; ` : "";
    if (r.gamesUntilEligible === 0) {
      const designated = r.rosterCode === "R48";
      const who = (r.starterShare ?? 0) >= 0.5 ? "starters" : "players";
      const odds =
        r.returnRate !== null && r.returnRateN !== null && r.returnRateN >= 20
          ? ` · ${pct(r.returnRate)} of ${who} in that spot played the next game`
          : "";
      return `${missed}eligible, ${designated ? "designated to return (practicing)" : "not designated to return"}${odds}`;
    }
    const n = r.gamesUntilEligible;
    return `${missed}eligible after ${n} more game${n === 1 ? "" : "s"}${r.pastRegularSeason ? ", not before the playoffs" : ""}`;
  }
  if (r.gamesMissed !== null) return `Out ${games(r.gamesMissed)}`;
  return null;
}

/** "Worth 0.8 pts when he plays": the model's weight for his group times his role (ADR-080). */
export function valueText(r: AvailabilityRow): string | null {
  return r.valueWhenPlaying === null
    ? null
    : `worth ${r.valueWhenPlaying.toFixed(1)} pts when he plays`;
}

/** Most valuable first: value when playing, else the size of his term; ties by name. */
export function byValue(a: AvailabilityRow, b: AvailabilityRow): number {
  const v = (r: AvailabilityRow) => r.valueWhenPlaying ?? Math.abs(r.impact);
  return v(b) - v(a) || a.playerName.localeCompare(b.playerName);
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const day = (iso: string) => `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${Number(iso.slice(8, 10))}`;

/** His current ESPN entry, if the feed lists him. */
export function espnFor(news: NewsRow[], r: AvailabilityRow): NewsRow | null {
  return news.find((n) => n.source === "espn" && n.gsisId === r.playerId) ?? null;
}

/** "ESPN: Injured Reserve, estimated return Jan 10 (Dec 12)": the source's estimate, attributed. */
export function espnText(n: NewsRow): string {
  const ret = n.returnDate ? `, estimated return ${day(n.returnDate)}` : "";
  const when = n.sourceUpdatedAt ? ` (${day(n.sourceUpdatedAt)})` : "";
  return `ESPN: ${n.status ?? "listed"}${ret}${when}`;
}

/** ESPN entries first seen after the estimate was made: news the estimate hasn't used. */
export function newsSince(news: NewsRow[], predictedAt: string, team: string): NewsRow[] {
  return news
    .filter((n) => n.source === "espn" && n.team === team && n.firstSeenAt > predictedAt)
    .sort((a, b) =>
      (b.sourceUpdatedAt ?? b.firstSeenAt).localeCompare(a.sourceUpdatedAt ?? a.firstSeenAt),
    );
}

/** Sleeper's QB1 for a team, when it names one. */
export function sleeperQb1(news: NewsRow[], team: string): NewsRow | null {
  return (
    news
      .filter((n) => n.source === "sleeper" && n.team === team && n.depthOrder !== null)
      .sort((a, b) => a.depthOrder! - b.depthOrder!)[0] ?? null
  );
}

/** "98% of snaps" over his last three games played (who counts as a starter). */
export function shareText(r: AvailabilityRow): string {
  return r.starterShare === null ? "–" : `${Math.round(100 * r.starterShare)}% of snaps`;
}

const MISSING = 0.5;

/**
 * His term in the estimate, in points of his own team's margin. A long absence is already in the
 * team's ratings (the availability layer looks back three games), so it adds nothing here.
 */
export function effectText(r: AvailabilityRow): string {
  if (r.qbRole === "expected") return `${signed(r.impact)} pts`;
  if (r.qbRole) return "–";
  if (r.inModel) return `${signed(r.impact)} pts`;
  if (r.unit === "rb" && r.pMiss >= MISSING) return "Not in the model";
  if (r.pMiss >= MISSING && (r.starterShare ?? 0) > 0) return "In the team ratings";
  return "–";
}

export type TeamAvailability = {
  team: string;
  /** Significant absences other than the QB (regular starters who are out, on a reserve list or gone),
   *  most valuable first. */
  startersOut: AvailabilityRow[];
  /** The expected QB when he isn't the previous starter or might not play; else null. */
  qbExpected: AvailabilityRow | null;
  /** The QB who started last time, when someone else is expected. */
  qbPrevious: AvailabilityRow | null;
  /** The estimate's QB and absence terms for this team (points of its own margin). */
  qbPoints: number;
  absencePoints: number;
};

export function teamAvailability(rows: AvailabilityRow[], team: string): TeamAvailability {
  const mine = rows.filter((r) => r.team === team);
  const expected = mine.find((r) => r.qbRole === "expected") ?? null;
  const previous = mine.find((r) => r.qbRole === "previous starter") ?? null;
  return {
    team,
    startersOut: mine.filter((r) => r.significant && r.qbRole === null).sort(byValue),
    qbExpected: expected?.significant ? expected : null,
    qbPrevious: expected?.significant ? previous : null,
    qbPoints: expected?.impact ?? 0,
    absencePoints: mine.filter((r) => r.qbRole === null).reduce((s, r) => s + r.impact, 0),
  };
}

/** "QB M. Willis (Questionable, 64% to start) for K. McCord" for a card or heading. */
export function qbChangeText(t: TeamAvailability): string | null {
  const e = t.qbExpected;
  if (!e) return null;
  const start = Math.round(100 * (1 - e.pMiss));
  const status = e.reportStatus ? `${e.reportStatus}, ` : "";
  const odds = start < 100 ? ` (${status}${start}% to start)` : "";
  const prev = t.qbPrevious ? ` for ${t.qbPrevious.playerName}` : "";
  return `QB ${e.playerName}${odds}${prev}`;
}

/** Short card line: the QB change, then the starters out, at most `max` names. */
export function cardText(t: TeamAvailability, max = 3): string | null {
  const parts: string[] = [];
  const qb = qbChangeText(t);
  if (qb) parts.push(qb);
  const names = t.startersOut.map((r) => `${r.position ?? ""} ${r.playerName}`.trim());
  parts.push(...names.slice(0, max));
  if (names.length > max) parts.push(`${names.length - max} more`);
  return parts.length ? parts.join(" · ") : null;
}

/**
 * MS-114 C2 (ADR-131, confirmation 2022–25): after the opener, the line moved about this many points per point of
 * player value lost. A lower bound: news known before the opener was posted is already in it.
 */
export const MARKET_MOVE_PER_POINT = 0.33;

export type Scenario = {
  /** His team's expected margin (positive = his team favored). */
  margin: number;
  win: number;
  /** Against the consensus spread from his team's side; null without a consensus. */
  cover: number | null;
  push: number | null;
};

export type PlaysOrOut = { plays: Scenario; out: Scenario; teamSpread: number | null };

/**
 * "If he plays / if he's out" (ADR-132): the same estimate with his term set to what it is when he plays (0) and
 * when he is out. Only for non-QBs the estimate counts with some chance of missing, and only for versions whose
 * breakdown is linear in P(miss) (the ones that store a breakdown: weight x P(miss) x share), so his full term is
 * impact / P(miss). Win and cover come from the version's own margin distribution; null when that distribution
 * doesn't reproduce the stored win probability (then the restatement wouldn't be the estimate's own).
 */
export function playsOrOut(
  r: AvailabilityRow,
  opts: {
    homeTeam: string;
    expectedMargin: number;
    pHome: number;
    dist: MarginDist | null;
    homeSpread: number | null;
  },
): PlaysOrOut | null {
  const { dist } = opts;
  if (r.qbRole !== null || !r.inModel || r.pMiss <= 0 || r.impact === 0 || !dist) return null;
  if (Math.abs(pHome(dist, opts.expectedMargin) - opts.pHome) > 0.005) return null;
  const side = r.team === opts.homeTeam ? 1 : -1;
  const homePlays = opts.expectedMargin - side * r.impact;
  const homeOut = homePlays + (side * r.impact) / r.pMiss;
  const scenario = (homeMargin: number): Scenario => {
    const winHome = pHome(dist, homeMargin);
    if (opts.homeSpread === null)
      return {
        margin: side * homeMargin,
        win: side > 0 ? winHome : 1 - winHome,
        cover: null,
        push: null,
      };
    const c = pHomeCover(dist, homeMargin, opts.homeSpread);
    return {
      margin: side * homeMargin,
      win: side > 0 ? winHome : 1 - winHome,
      cover: side > 0 ? c.cover : 1 - c.cover - c.push,
      push: c.push,
    };
  };
  return {
    plays: scenario(homePlays),
    out: scenario(homeOut),
    teamSpread: opts.homeSpread === null ? null : side * opts.homeSpread,
  };
}

const spreadLabel = (s: number) => (s === 0 ? "pick'em" : s > 0 ? `+${s}` : `${s}`);

/** "58% to win, 54% to cover −3.5" for one scenario. */
export function scenarioText(s: Scenario, teamSpread: number | null): string {
  const win = `${Math.round(100 * s.win)}% to win`;
  if (s.cover === null || teamSpread === null) return win;
  const push = s.push && s.push >= 0.005 ? ` (${Math.round(100 * s.push)}% push)` : "";
  return `${win}, ${Math.round(100 * s.cover)}% to cover ${spreadLabel(teamSpread)}${push}`;
}

/** His player value beside the estimate (MS-106; not used by the estimate) and the market's typical move. */
export function valueBesideText(pointsPerGame: number | null): string | null {
  if (pointsPerGame === null || !Number.isFinite(pointsPerGame)) return null;
  const move = MARKET_MOVE_PER_POINT * Math.max(pointsPerGame, 0);
  return (
    `Player value ${pointsPerGame.toFixed(1)} pts per game above replacement (separate from this estimate); ` +
    `news like this has moved the line about ${move.toFixed(1)} pts after the opener`
  );
}
