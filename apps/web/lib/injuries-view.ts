// Text for the matchup injuries view (MS-061): statuses, the IR arithmetic and each absence's term in
// the model estimate. Pure functions over nfl_game_availability rows, so they're unit-tested.
import type { AvailabilityRow, NewsRow } from "@marketscope/db";
import { signed } from "@/lib/ratings-view";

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
