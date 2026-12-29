// Season stats from Next Gen Stats and Pro Football Reference (MS-160, ADR-168): labels, formatting and rows.
import type { AdvancedRole, AdvancedStat, AdvancedStatsRow } from "@marketscope/db";

type StatDef = {
  key: string;
  label: string;
  /** What it measures, in one line. */
  meaning: string;
  format: (v: number) => string;
};

const plain =
  (digits: number, unit = "") =>
  (v: number) =>
    `${v.toFixed(digits)}${unit}`;
const signed =
  (digits: number, unit = "") =>
  (v: number) =>
    `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(digits)}${unit}`;

export const ROLES: { id: AdvancedRole; label: string; volume: string; stats: StatDef[] }[] = [
  {
    id: "passing",
    label: "Passing",
    volume: "attempts",
    stats: [
      {
        key: "cpoe",
        label: "Completions over expected",
        meaning: "completion rate minus what the difficulty of his throws implies",
        format: signed(1, " pts"),
      },
      {
        key: "timeToThrow",
        label: "Time to throw",
        meaning: "seconds from the snap to the throw",
        format: plain(2, " s"),
      },
      {
        key: "airYards",
        label: "Air yards per throw",
        meaning: "how far downfield he aims",
        format: plain(1),
      },
      {
        key: "tightWindow",
        label: "Tight-window throws",
        meaning: "share of throws with a defender within a yard of the receiver",
        format: plain(1, "%"),
      },
    ],
  },
  {
    id: "rushing",
    label: "Rushing",
    volume: "carries",
    stats: [
      {
        key: "ryoe",
        label: "Yards over expected per carry",
        meaning: "yards gained beyond what the blockers and defenders implied",
        format: signed(2),
      },
      {
        key: "afterContact",
        label: "Yards after contact per carry",
        meaning: "yards gained after the first defender reached him",
        format: plain(2),
      },
      {
        key: "yardsPerTouch",
        label: "Yards per touch",
        meaning: "rushing and receiving yards per carry or catch",
        format: plain(1),
      },
      {
        key: "stackedBox",
        label: "Stacked boxes",
        meaning: "share of carries against eight or more defenders near the line",
        format: plain(1, "%"),
      },
      {
        key: "timeToLine",
        label: "Time to the line",
        meaning: "seconds from the handoff to crossing the line",
        format: plain(2, " s"),
      },
    ],
  },
  {
    id: "receiving",
    label: "Receiving",
    volume: "targets",
    stats: [
      {
        key: "separation",
        label: "Separation",
        meaning:
          "yards to the nearest defender when the ball arrives; short routes get more of it than deep ones",
        format: plain(1, " yd"),
      },
      {
        key: "cushion",
        label: "Cushion",
        meaning: "yards the nearest defender gives him at the snap",
        format: plain(1, " yd"),
      },
      {
        key: "airYards",
        label: "Air yards per target",
        meaning: "how far downfield he is targeted",
        format: plain(1),
      },
      {
        key: "airShare",
        label: "Share of team air yards",
        meaning: "his part of the distance his team throws",
        format: plain(1, "%"),
      },
      {
        key: "yacOverExpected",
        label: "Yards after catch over expected",
        meaning: "yards per catch beyond what the catch point implied",
        format: signed(1),
      },
    ],
  },
];

export const NOT_A_FORECAST =
  "Context, not a forecast: these describe what has happened. Tested on the 2022–26 seasons, they didn't make our player forecasts more accurate, and the game estimates don't use them.";

export const ADVANCED_ATTRIBUTION =
  "Regular season only. Players without enough plays to be listed are left out. Sources: NFL Next Gen Stats and Pro Football Reference (yards after contact) via nflverse; yards per touch from nflverse player statistics.";

/** "2nd of 46", or null where more isn't better or too few players are listed. */
export function rankText(s: AdvancedStat | undefined): string | null {
  if (s?.rank === undefined || s.of === undefined) return null;
  const tens = s.rank % 100;
  const end = tens >= 11 && tens <= 13 ? "th" : (["th", "st", "nd", "rd"][s.rank % 10] ?? "th");
  return `${s.rank}${end} of ${s.of}`;
}

export type StatLine = {
  key: string;
  label: string;
  meaning: string;
  value: string;
  average: string;
  rank: string | null;
  previous: string;
};

/** A player's newest season, role by role, with the season before beside it. */
export function playerStatTables(rows: AdvancedStatsRow[]) {
  const season = rows[0]?.season;
  return ROLES.flatMap((role) => {
    const now = rows.find((r) => r.role === role.id && r.season === season);
    if (!now) return [];
    const before = rows.find((r) => r.role === role.id && r.season === now.season - 1);
    const lines: StatLine[] = role.stats.flatMap((d) => {
      const s = now.metrics[d.key];
      if (!s) return [];
      const p = before?.metrics[d.key];
      return [
        {
          key: d.key,
          label: d.label,
          meaning: d.meaning,
          value: d.format(s.v),
          average: s.avg === undefined ? "–" : d.format(s.avg),
          rank: rankText(s),
          previous: p ? d.format(p.v) : "–",
        },
      ];
    });
    return [{ role, row: now, lines }];
  });
}

/** A game's players by role, the away team first and the busiest player first within a team. */
export function gameStatTables(rows: AdvancedStatsRow[], teams: [string, string]) {
  return ROLES.flatMap((role) => {
    const players = teams.flatMap((t) => rows.filter((r) => r.role === role.id && r.team === t));
    return players.length === 0 ? [] : [{ role, players }];
  });
}
