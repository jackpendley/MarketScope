// Text for the matchup injuries view (MS-061): statuses, the IR arithmetic and each absence's term in
// the model estimate. Pure functions over nfl_game_availability rows, so they're unit-tested.
import type { AvailabilityRow } from "@marketscope/db";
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

/**
 * What the rules say about a return, never a forecast: injured reserve's four-game minimum, or how
 * long he has been out. Free data has no "out for the season" flag.
 */
export function returnText(r: AvailabilityRow): string | null {
  if (r.gamesUntilEligible !== null) {
    const missed = r.gamesMissed !== null ? `Missed ${games(r.gamesMissed)}; ` : "";
    if (r.gamesUntilEligible === 0)
      return `${missed}eligible to return${r.rosterCode === "R48" ? " (practising)" : ""}`;
    const n = r.gamesUntilEligible;
    return `${missed}eligible after ${n} more game${n === 1 ? "" : "s"}${r.pastRegularSeason ? ", not before the playoffs" : ""}`;
  }
  if (r.gamesMissed !== null) return `Out ${games(r.gamesMissed)}`;
  return null;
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
  /** Significant absences other than the QB: regular starters who are out, on a reserve list or gone. */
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
    startersOut: mine.filter((r) => r.significant && r.qbRole === null),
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
