import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { nflAdvancedStats } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  advancedStatBoard,
  advancedStatSeasons,
  gameAdvancedStats,
  playerAdvancedStats,
} from "./advanced-stats";

const { db, sql, close } = openTestDb();
afterAll(() => close());
beforeEach(() => resetDatabase(sql));

// Synthetic players (not real stats).
const row = (over: Partial<typeof nflAdvancedStats.$inferInsert>) => ({
  gsisId: "00-1",
  season: 2026,
  role: "rushing",
  playerName: "Synthetic RB",
  position: "RB",
  team: "MIA",
  games: 12,
  volume: 200,
  metrics: { ryoe: { v: 0.4, avg: 0.1, rank: 3, of: 46 } },
  asOf: "2026-12-27T12:00:00Z",
  ...over,
});

describe("advanced stats", () => {
  it("lists a player's seasons newest first", async () => {
    await db
      .insert(nflAdvancedStats)
      .values([row({ season: 2025 }), row({}), row({ gsisId: "00-2" })]);
    const rows = await playerAdvancedStats(db, "00-1");
    expect(rows.map((r) => r.season)).toEqual([2026, 2025]);
    expect(rows[0]).toMatchObject({
      volume: 200,
      metrics: { ryoe: { v: 0.4, avg: 0.1, rank: 3, of: 46 } },
      asOf: "2026-12-27T12:00:00.000Z",
    });
  });

  it("keeps a game's busiest players: one passer, two rushers and four receivers a team", async () => {
    const many = (role: string, team: string, n: number) =>
      Array.from({ length: n }, (_, i) =>
        row({ gsisId: `${team}-${role}-${i}`, role, team, volume: 10 + i }),
      );
    await db
      .insert(nflAdvancedStats)
      .values([
        ...many("passing", "MIA", 2),
        ...many("rushing", "MIA", 3),
        ...many("receiving", "GB", 6),
        ...many("rushing", "KC", 1),
        row({ gsisId: "old", season: 2025, team: "GB" }),
      ]);
    const rows = await gameAdvancedStats(db, { season: 2026, teams: ["MIA", "GB"] });
    expect(rows.map((r) => r.gsisId)).toEqual([
      "GB-receiving-5",
      "GB-receiving-4",
      "GB-receiving-3",
      "GB-receiving-2",
      "MIA-passing-1",
      "MIA-rushing-2",
      "MIA-rushing-1",
    ]);
  });

  it("lists a season's role, filtered by position and volume, busiest first", async () => {
    await db
      .insert(nflAdvancedStats)
      .values([
        row({ volume: 50 }),
        row({ gsisId: "00-2", volume: 90 }),
        row({ gsisId: "00-3", position: "QB", volume: 70 }),
        row({ gsisId: "00-4", volume: 20 }),
        row({ gsisId: "00-5", role: "receiving" }),
        row({ gsisId: "00-6", season: 2024 }),
      ]);
    expect(await advancedStatSeasons(db)).toEqual([2026, 2024]);
    const ids = async (position: string | null) =>
      (await advancedStatBoard(db, { season: 2026, role: "rushing", position, minVolume: 50 })).map(
        (r) => r.gsisId,
      );
    expect(await ids(null)).toEqual(["00-2", "00-3", "00-1"]);
    expect(await ids("QB")).toEqual(["00-3"]);
  });

  it("refuses an unknown role", async () => {
    await expect(db.insert(nflAdvancedStats).values(row({ role: "kicking" }))).rejects.toThrow();
  });
});
