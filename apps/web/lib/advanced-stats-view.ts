// Season stats from Next Gen Stats, Pro Football Reference, play-by-play, lineups and charting (MS-160, MS-161,
// ADR-168 and 169): labels, formatting, rows and the player-stats page's query.
import type { AdvancedRole, AdvancedStat, AdvancedStatsRow } from "@marketscope/db";

type StatDef = {
  key: string;
  label: string;
  /** Column heading on the player-stats page. */
  short: string;
  /** What it measures, in one line. */
  meaning: string;
  format: (v: number) => string;
  /** Also on the game page, which has room for a few. */
  game?: true;
};

const plain =
  (digits: number, unit = "") =>
  (v: number) =>
    `${v.toFixed(digits)}${unit}`;
const signed =
  (digits: number, unit = "") =>
  (v: number) =>
    `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(digits)}${unit}`;

export const ROLES: {
  id: AdvancedRole;
  label: string;
  volume: string;
  minimums: number[];
  positions: string[];
  stats: StatDef[];
}[] = [
  {
    id: "passing",
    label: "Passing",
    volume: "attempts",
    minimums: [100, 200, 300, 400],
    positions: ["QB"],
    stats: [
      {
        key: "epaPerDropback",
        label: "Expected points per dropback",
        short: "EPA/dropback",
        meaning:
          "points added per pass play, scrambles and sacks included; receivers' fumbles aren't his",
        format: signed(2),
        game: true,
      },
      {
        key: "successRate",
        label: "Success rate",
        short: "Success",
        meaning: "share of his pass plays that improved his team's expected points",
        format: plain(1, "%"),
      },
      {
        key: "explosiveRate",
        label: "Explosive plays",
        short: "20+ yd",
        meaning: "share of his pass plays that gained 20 yards or more",
        format: plain(1, "%"),
      },
      {
        key: "cpoe",
        label: "Completions over expected",
        short: "CPOE",
        meaning: "completion rate minus what the difficulty of his throws implies",
        format: signed(1, " pts"),
        game: true,
      },
      {
        key: "catchable",
        label: "Catchable throws",
        short: "Catchable",
        meaning: "share of throws a charter called catchable, throwaways aside (since 2022)",
        format: plain(1, "%"),
      },
      {
        key: "turnoverWorthy",
        label: "Turnover-worthy throws",
        short: "TO-worthy",
        meaning: "share of throws a charter thought deserved to be intercepted (since 2022)",
        format: plain(1, "%"),
      },
      {
        key: "sackRate",
        label: "Sack rate",
        short: "Sacked",
        meaning: "share of his pass plays that ended in a sack",
        format: plain(1, "%"),
      },
      {
        key: "timeToThrow",
        label: "Time to throw",
        short: "Time to throw",
        meaning: "seconds from the snap to the throw",
        format: plain(2, " s"),
        game: true,
      },
      {
        key: "airYards",
        label: "Air yards per throw",
        short: "Air yards",
        meaning: "how far downfield he aims",
        format: plain(1),
        game: true,
      },
      {
        key: "tightWindow",
        label: "Tight-window throws",
        short: "Tight window",
        meaning: "share of throws with a defender within a yard of the receiver",
        format: plain(1, "%"),
        game: true,
      },
    ],
  },
  {
    id: "rushing",
    label: "Rushing",
    volume: "carries",
    minimums: [50, 100, 150, 200],
    positions: ["RB", "QB"],
    stats: [
      {
        key: "ryoe",
        label: "Yards over expected per carry",
        short: "RYOE/carry",
        meaning: "yards gained beyond what the blockers and defenders implied",
        format: signed(2),
        game: true,
      },
      {
        key: "epaPerCarry",
        label: "Expected points per carry",
        short: "EPA/carry",
        meaning: "points added per carry; scrambles count as passing plays",
        format: signed(2),
      },
      {
        key: "successRate",
        label: "Success rate",
        short: "Success",
        meaning: "share of his carries that improved his team's expected points",
        format: plain(1, "%"),
        game: true,
      },
      {
        key: "explosiveRate",
        label: "Explosive runs",
        short: "10+ yd",
        meaning: "share of his carries that gained 10 yards or more",
        format: plain(1, "%"),
      },
      {
        key: "afterContact",
        label: "Yards after contact per carry",
        short: "After contact",
        meaning: "yards gained after the first defender reached him",
        format: plain(2),
        game: true,
      },
      {
        key: "yardsPerTouch",
        label: "Yards per touch",
        short: "Yds/touch",
        meaning: "rushing and receiving yards per carry or catch",
        format: plain(1),
        game: true,
      },
      {
        key: "stackedBox",
        label: "Stacked boxes",
        short: "Stacked box",
        meaning: "share of carries against eight or more defenders near the line",
        format: plain(1, "%"),
        game: true,
      },
      {
        key: "timeToLine",
        label: "Time to the line",
        short: "Time to line",
        meaning: "seconds from the handoff to crossing the line",
        format: plain(2, " s"),
      },
    ],
  },
  {
    id: "receiving",
    label: "Receiving",
    volume: "targets",
    minimums: [50, 75, 100, 125],
    positions: ["WR", "TE", "RB"],
    stats: [
      {
        key: "yardsPerRoute",
        label: "Yards per route run",
        short: "Yds/route",
        meaning: "receiving yards per estimated route",
        format: plain(2),
        game: true,
      },
      {
        key: "targetsPerRoute",
        label: "Targets per route run",
        short: "Tgt/route",
        meaning: "how often he is thrown to when he runs a route",
        format: plain(1, "%"),
      },
      {
        key: "routes",
        label: "Routes run",
        short: "Routes",
        meaning: "estimated from who was on the field for each pass play",
        format: plain(0),
      },
      {
        key: "routeShare",
        label: "Route share",
        short: "Route share",
        meaning: "routes as a share of his team's pass plays in the games he played",
        format: plain(1, "%"),
      },
      {
        key: "targetShare",
        label: "Target share",
        short: "Tgt share",
        meaning: "his part of his team's targets in the games he played",
        format: plain(1, "%"),
        game: true,
      },
      {
        key: "epaPerTarget",
        label: "Expected points per target",
        short: "EPA/target",
        meaning: "points added when he is thrown to",
        format: signed(2),
      },
      {
        key: "successRate",
        label: "Success rate",
        short: "Success",
        meaning: "share of his targets that improved his team's expected points",
        format: plain(1, "%"),
      },
      {
        key: "separation",
        label: "Separation",
        short: "Separation",
        meaning:
          "yards to the nearest defender when the ball arrives; short routes get more of it than deep ones",
        format: plain(1, " yd"),
        game: true,
      },
      {
        key: "cushion",
        label: "Cushion",
        short: "Cushion",
        meaning: "yards the nearest defender gives him at the snap",
        format: plain(1, " yd"),
      },
      {
        key: "airYards",
        label: "Air yards per target",
        short: "Air yards",
        meaning: "how far downfield he is targeted",
        format: plain(1),
        game: true,
      },
      {
        key: "airShare",
        label: "Share of team air yards",
        short: "Air share",
        meaning: "his part of the distance his team throws",
        format: plain(1, "%"),
        game: true,
      },
      {
        key: "yacOverExpected",
        label: "Yards after catch over expected",
        short: "YAC over exp.",
        meaning: "yards per catch beyond what the catch point implied",
        format: signed(1),
        game: true,
      },
      {
        key: "dropRate",
        label: "Drop rate",
        short: "Drops",
        meaning: "drops as a share of catchable targets (since 2022)",
        format: plain(1, "%"),
      },
    ],
  },
];

export const NOT_A_FORECAST =
  "Context, not a forecast: these describe what has happened. Tested on the 2022–26 seasons, they didn't make our player forecasts more accurate, and the game estimates don't use them.";

export const ADVANCED_ATTRIBUTION =
  "Regular season only; players without enough plays are left out. Routes are our estimate, not a chart: who was on the field for each pass play, or snap counts in the current season. Sources: NFL Next Gen Stats, Pro Football Reference (yards after contact, snap counts), play-by-play and player statistics via nflverse (CC-BY 4.0); FTN Data via nflverse (CC-BY-SA 4.0) for lineups since 2023, drops, catchable and turnover-worthy throws, and rates derived from them are published under CC-BY-SA 4.0; route rates by position from the NFL Big Data Bowl (NGS tracking, PFF charting) via Kaggle.";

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
    return players.length === 0 ? [] : [{ role, stats: role.stats.filter((d) => d.game), players }];
  });
}

export type StatsQuery = {
  role: (typeof ROLES)[number];
  season: number | null;
  position: string | null;
  min: number;
  /** A stat's key, or "volume". */
  sort: string;
  dir: "asc" | "desc";
};

/** The /players/stats query. The first stat of a role leads by default; anything unknown falls back. */
export function parseStatsQuery(
  sp: Record<string, string | string[] | undefined>,
  seasons: number[],
): StatsQuery {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const role = ROLES.find((r) => r.id === one(sp.role)) ?? ROLES[ROLES.length - 1]!;
  const season = Number(one(sp.season));
  const position = one(sp.position);
  const min = Number(one(sp.min));
  const sort = one(sp.sort);
  return {
    role,
    season: seasons.includes(season) ? season : (seasons[0] ?? null),
    position: position && role.positions.includes(position) ? position : null,
    min: role.minimums.includes(min) ? min : 0,
    sort: sort === "volume" || role.stats.some((d) => d.key === sort) ? sort! : role.stats[0]!.key,
    dir: one(sp.dir) === "asc" ? "asc" : "desc",
  };
}

/** The page's address for a query, with `change` applied. Changing the role drops what belongs to the old one. */
export function statsHref(q: StatsQuery, change: Partial<Record<string, string | number>>): string {
  const p = new URLSearchParams({ role: q.role.id });
  if (q.season !== null) p.set("season", String(q.season));
  if (change.role === undefined || change.role === q.role.id) {
    if (q.position) p.set("position", q.position);
    if (q.min) p.set("min", String(q.min));
    p.set("sort", q.sort);
    if (q.dir === "asc") p.set("dir", "asc");
  }
  for (const [k, v] of Object.entries(change)) p.set(k, String(v));
  if (p.get("dir") === "desc") p.delete("dir");
  return `/players/stats?${p}`;
}

/** Rows ordered by a column. Players without that stat go last either way. */
export function sortStats(rows: AdvancedStatsRow[], sort: string, dir: "asc" | "desc") {
  const value = (r: AdvancedStatsRow) => (sort === "volume" ? r.volume : r.metrics[sort]?.v);
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const [x, y] = [value(a), value(b)];
    if (x === undefined || y === undefined)
      return Number(x === undefined) - Number(y === undefined);
    return sign * (x - y) || b.volume - a.volume;
  });
}
