// Player value pages (MS-106, ADR-127): labels, formatting and query parsing.

export const POSITION_GROUPS = [
  { id: "QB", label: "Quarterbacks" },
  { id: "RB", label: "Running backs" },
  { id: "WR", label: "Wide receivers" },
  { id: "TE", label: "Tight ends" },
  { id: "OL", label: "Offensive line" },
  { id: "DL", label: "Defensive line" },
  { id: "LB", label: "Linebackers" },
  { id: "DB", label: "Defensive backs" },
] as const;

export type GroupId = (typeof POSITION_GROUPS)[number]["id"];
export type ValueKind = "season" | "current";

export const KINDS: { id: ValueKind; label: string; description: string }[] = [
  {
    id: "season",
    label: "Season value",
    description:
      "What he did that season: points above a replacement-level player, added up over the games he played, so missed games count as nothing. Ranked by wins above replacement among players with at least 200 plays. Seasons 2016–25 come from who was on the field on every play; the current season is a box-score estimate until lineups are published after the season.",
  },
  {
    id: "current",
    label: "Current value",
    description:
      "What he is worth next game: his expected quality per play (recent seasons updated by this season, small samples pulled toward the position average) above replacement, times the plays he is expected to get, from his recent games. Ranked among players who played in one of their team's last three games.",
  },
];

/** Component keys (season points by part of the game) and their labels; the side decides the wording. */
export const COMPONENTS: Record<string, string> = {
  "PE:off": "Passing and routes",
  "PE:tgt": "Receiving",
  "RU:car": "Rushing",
  "RU:off": "Run game (blocking)",
  "PR:off": "Pass protection",
  "PR:def": "Pass rush",
  "PE:def": "Coverage",
  "RU:def": "Run defense",
  PEN: "Penalties",
};

/** The largest components by size, labeled, best first by absolute points. */
export function topComponents(
  c: Record<string, number> | null,
  n = 3,
): { label: string; points: number }[] {
  if (!c) return [];
  return Object.entries(c)
    .filter(([k]) => k in COMPONENTS)
    .map(([k, v]) => ({ label: COMPONENTS[k]!, points: v }))
    .sort((a, b) => Math.abs(b.points) - Math.abs(a.points))
    .slice(0, n);
}

/** Season points, signed, one decimal. */
export function points(x: number): string {
  return `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(1)}`;
}

/** Points per play above replacement, shown per 100 plays. */
export function per100(x: number | null): string {
  return x === null ? "–" : ppg(100 * x);
}

export const ATTRIBUTION =
  "Model estimates (MS-106). Offensive linemen and defenders are measured least well: lineups separate players who share the field mostly when one of them misses snaps. Lineups 2023–25: FTN Data via nflverse (CC-BY-SA 4.0); player values derived from them are published under CC-BY-SA 4.0. Other inputs: nflverse play-by-play and player statistics, Pro Football Reference and Next Gen Stats via nflverse.";

export function isGroup(v: string | undefined): v is GroupId {
  return POSITION_GROUPS.some((g) => g.id === v);
}

export function groupLabel(id: string): string {
  return POSITION_GROUPS.find((g) => g.id === id)?.label ?? id;
}

/** Points per game above replacement, signed, two decimals. */
export function ppg(x: number): string {
  return `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(2)}`;
}

export function war(x: number | null): string {
  return x === null ? "–" : `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(1)}`;
}

/** The /players query: kind (season value by default), position group (QB by default) and season (the newest
 *  one held for that kind when missing or not held). */
export function parsePlayersQuery(
  sp: Record<string, string | string[] | undefined>,
  seasons: Record<ValueKind, number[]>,
): { kind: ValueKind; group: GroupId; season: number | null } {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const kind: ValueKind = one(sp.kind) === "current" ? "current" : "season";
  const g = one(sp.group)?.toUpperCase();
  const group: GroupId = isGroup(g) ? g : "QB";
  const held = seasons[kind];
  const asked = Number(one(sp.season));
  const season = held.includes(asked) ? asked : (held[0] ?? null);
  return { kind, group, season };
}
