// SYNTHETIC player values for demo/e2e databases, so /players and the team pages' "Players by value" can be built
// and tested without real data: two made-up players per position on each synthetic team, a forecast value for the
// synthetic season and season values for the two seasons before. Not real players and not real values.

import { nflGames, nflPlayerValues, type Database } from "@marketscope/db";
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
          kind: "forecast",
          plays: 700,
          games: 16,
          pointsPerGame: base,
        });
        for (const back of [1, 2])
          rows.push({
            ...common,
            season: season - back,
            kind: "season",
            plays: 900,
            games: 17,
            pointsPerGame: base * (1 + 0.2 * back),
            war: (base * (1 + 0.2 * back) * 17) / 35,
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
