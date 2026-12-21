// Player value pages (MS-067b, ADR-093; ADR-105): labels, formatting and query parsing.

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
export type ValueKind = "forecast" | "season";

export const KINDS: { id: ValueKind; label: string; description: string }[] = [
  {
    id: "forecast",
    label: "Forecast value",
    description:
      "What to expect: points per game above a replacement-level player, from the last three seasons of who was on the field and his box-score rates over the past year. Out of sample, quarterback values of this kind predicted how much an offense changed with its quarterback at about the right size (ADR-091).",
  },
  {
    id: "season",
    label: "Season value",
    description:
      "What he did that season: a one-season plus-minus from who was on the field, read within a position. It understates differences (about 2.8× for quarterbacks, ADR-093), so compare players within a position and season, not across positions.",
  },
];

export const ATTRIBUTION =
  "Model estimates. Lineups 2023–25: FTN Data via nflverse (CC-BY-SA 4.0); player values derived from them are published under CC-BY-SA 4.0. Other inputs: nflverse play-by-play and player statistics, Pro Football Reference and Next Gen Stats via nflverse.";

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

/** The /players query: kind (forecast by default), position group (QB by default) and season (the newest one
 *  held for that kind when missing or not held). */
export function parsePlayersQuery(
  sp: Record<string, string | string[] | undefined>,
  seasons: Record<ValueKind, number[]>,
): { kind: ValueKind; group: GroupId; season: number | null } {
  const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const kind: ValueKind = one(sp.kind) === "season" ? "season" : "forecast";
  const g = one(sp.group)?.toUpperCase();
  const group: GroupId = isGroup(g) ? g : "QB";
  const held = seasons[kind];
  const asked = Number(one(sp.season));
  const season = held.includes(asked) ? asked : (held[0] ?? null);
  return { kind, group, season };
}
