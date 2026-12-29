// SYNTHETIC player values for demo/e2e databases, so /players and the team pages' "Players by value" can be built
// and tested without real data: two made-up players per position on each synthetic team, a current value and a
// season-to-date value for the synthetic season, and season values for the two seasons before. Not real players
// and not real values.

import { nflAdvancedStats, nflGames, nflPlayerValues, type Database } from "@marketscope/db";
import { sql } from "drizzle-orm";

const GROUPS = ["QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"] as const;

export async function seedSyntheticPlayerValues(db: Database, now: Date): Promise<number> {
  const [{ season } = { season: now.getUTCFullYear() }] = await db
    .select({ season: sql<number>`max(${nflGames.season})` })
    .from(nflGames);
  const teams = (await db.selectDistinct({ team: nflGames.homeTeam }).from(nflGames)).map(
    (r) => r.team,
  );
  const rows: (typeof nflPlayerValues.$inferInsert)[] = [];
  const asOf = now.toISOString();
  teams.sort().forEach((team, t) => {
    GROUPS.forEach((group, g) => {
      for (let n = 1; n <= 2; n++) {
        const gsisId = `SYN-${team}-${group}-${n}`;
        const base = (group === "QB" ? 2 : 0.6) * (1 - 0.1 * t) * (n === 1 ? 1 : 0.4) + 0.01 * g;
        const common = {
          gsisId,
          playerName: `Synthetic ${team} ${group} ${n}`,
          positionGroup: group,
          team,
          asOf,
        };
        rows.push({
          ...common,
          season,
          kind: "current",
          plays: 700,
          games: 12,
          pointsPerGame: base,
          qualityPerPlay: base / 60,
          expectedPlays: 60,
          model: "MS-106",
        });
        for (const back of [0, 1, 2])
          rows.push({
            ...common,
            season: season - back,
            kind: "season",
            plays: back === 0 ? 700 : 900,
            games: back === 0 ? 12 : 17,
            pointsPerGame: base * (1 + 0.2 * back),
            war: (base * (1 + 0.2 * back) * (back === 0 ? 12 : 17)) / 35,
            qualityPerPlay: (base * (1 + 0.2 * back)) / 60,
            components: { [group === "QB" ? "PE:off" : "PE:tgt"]: base * 10, PEN: -0.4 },
            model: "MS-106",
          });
      }
    });
  });
  // Rank within (season, kind, group) by points per game, as the football job does.
  const groups = new Map<string, (typeof rows)[number][]>();
  for (const r of rows) {
    const k = `${r.season}|${r.kind}|${r.positionGroup}`;
    groups.set(k, [...(groups.get(k) ?? []), r]);
  }
  for (const list of groups.values())
    list
      .sort((a, b) => b.pointsPerGame - a.pointsPerGame)
      .forEach((r, i) => {
        r.rankInGroup = i + 1;
      });
  await db.delete(nflPlayerValues);
  if (rows.length) await db.insert(nflPlayerValues).values(rows);
  return rows.length;
}

/** SYNTHETIC season stats for the same made-up players (MS-160, MS-161): QB passing, RB rushing, WR and TE receiving. */
export async function seedSyntheticAdvancedStats(db: Database, now: Date): Promise<number> {
  const [{ season } = { season: now.getUTCFullYear() }] = await db
    .select({ season: sql<number>`max(${nflGames.season})` })
    .from(nflGames);
  const teams = (await db.selectDistinct({ team: nflGames.homeTeam }).from(nflGames))
    .map((r) => r.team)
    .sort();
  const receiving = [
    "yardsPerRoute",
    "targetsPerRoute",
    "routes",
    "routeShare",
    "targetShare",
    "epaPerTarget",
    "successRate",
    "separation",
    "cushion",
    "airYards",
    "airShare",
    "yacOverExpected",
    "dropRate",
  ];
  const roles: Record<string, { role: string; keys: string[] }> = {
    QB: {
      role: "passing",
      keys: [
        "epaPerDropback",
        "successRate",
        "explosiveRate",
        "cpoe",
        "catchable",
        "turnoverWorthy",
        "sackRate",
        "timeToThrow",
        "airYards",
        "tightWindow",
      ],
    },
    RB: {
      role: "rushing",
      keys: [
        "ryoe",
        "epaPerCarry",
        "successRate",
        "explosiveRate",
        "afterContact",
        "yardsPerTouch",
        "stackedBox",
        "timeToLine",
      ],
    },
    WR: { role: "receiving", keys: receiving },
    TE: { role: "receiving", keys: receiving },
  };
  // As the real rows: a rank only where more is better.
  const unranked = new Set([
    "timeToThrow",
    "airYards",
    "tightWindow",
    "sackRate",
    "turnoverWorthy",
    "stackedBox",
    "timeToLine",
    "cushion",
    "routes",
    "dropRate",
  ]);
  const of = teams.length * 2;
  const rows: (typeof nflAdvancedStats.$inferInsert)[] = teams.flatMap((team, t) =>
    Object.entries(roles).flatMap(([position, { role, keys }]) =>
      [1, 2].flatMap((n) =>
        [0, 1].map((back) => ({
          gsisId: `SYN-${team}-${position}-${n}`,
          season: season - back,
          role,
          playerName: `Synthetic ${team} ${position} ${n}`,
          position,
          team,
          games: back === 0 ? 12 : 17,
          volume: n === 1 ? 180 : 60,
          metrics: Object.fromEntries(
            keys.map((k, i) => {
              const rank = 2 * t + n;
              return [
                k,
                {
                  v: 3 + i - 0.1 * rank - 0.2 * back,
                  avg: 3 + i - 0.05 * (of + 1),
                  of,
                  ...(!unranked.has(k) && { rank }),
                },
              ];
            }),
          ),
          asOf: now.toISOString(),
        })),
      ),
    ),
  );
  await db.delete(nflAdvancedStats);
  if (rows.length) await db.insert(nflAdvancedStats).values(rows);
  return rows.length;
}
