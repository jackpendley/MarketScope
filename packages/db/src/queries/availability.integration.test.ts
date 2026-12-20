import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { createDb } from "../client";
import {
  nflGameAvailability,
  nflGames,
  nflInjuryReports,
  nflNewsPolls,
  nflNewsStatus,
  nflTeams,
} from "../schema";
import { resetDatabase, TEST_DATABASE_URL } from "../testing";
import { gameAvailability, significantAbsences, teamNews } from "./availability";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 2 });
afterAll(() => close());
beforeEach(() => resetDatabase(sql));

const team = (abbr: string) => ({
  abbr,
  franchise: abbr,
  fullName: `Team ${abbr}`,
  nickname: abbr,
  conference: "AFC",
  division: "AFC East",
});

const row = (over: Partial<typeof nflGameAvailability.$inferInsert>) => ({
  modelVersion: "ratings-v1.1",
  gameId: "2026_15_MIA_GB",
  team: "MIA",
  playerId: "00-1",
  playerName: "Player",
  unit: "ol",
  pMiss: 1,
  impact: 0,
  inModel: false,
  significant: false,
  predictedAt: "2026-12-20T13:42:00Z",
  ...over,
});

async function seed() {
  await db.insert(nflTeams).values([team("MIA"), team("GB")]);
  await db.insert(nflGames).values({
    gameId: "2026_15_MIA_GB",
    season: 2026,
    gameType: "REG",
    week: 15,
    kickoffUtc: "2026-12-20T18:00:00Z",
    homeTeam: "GB",
    awayTeam: "MIA",
    neutralSite: false,
    divisionGame: false,
  });
  await db.insert(nflGameAvailability).values([
    row({
      playerId: "QB2",
      playerName: "Kyle McCord",
      unit: "qb",
      qbRole: "expected",
      pMiss: 0,
      impact: -1.4,
      inModel: true,
      significant: true,
    }),
    row({
      playerId: "T1",
      playerName: "Left Tackle",
      reportStatus: "Out",
      impact: -0.7,
      inModel: true,
      significant: true,
    }),
    row({
      playerId: "W1",
      playerName: "Receiver",
      reportStatus: "Questionable",
      pMiss: 0.323,
      impact: -0.2,
      inModel: true,
    }),
    row({
      playerId: "T1",
      modelVersion: "ratings-v1",
      playerName: "Left Tackle",
      impact: -0.8,
      significant: true,
    }),
    row({
      playerId: "C1",
      team: "GB",
      playerName: "Corner",
      reserveLabel: "Injured reserve",
      gamesMissed: 2,
      gamesUntilEligible: 2,
      significant: true,
    }),
  ]);
  // Two report rows for the tackle that week: the newest injury wins.
  await db.insert(nflInjuryReports).values([
    {
      season: 2026,
      week: 15,
      gameType: "REG",
      team: "MIA",
      gsisId: "T1",
      fullName: "Left Tackle",
      reportStatus: "Questionable",
      reportPrimaryInjury: "Ankle",
      contentHash: "a",
      firstSeenAt: "2026-12-17T07:00:00Z",
    },
    {
      season: 2026,
      week: 15,
      gameType: "REG",
      team: "MIA",
      gsisId: "T1",
      fullName: "Left Tackle",
      reportStatus: "Out",
      reportPrimaryInjury: "Knee",
      contentHash: "b",
      firstSeenAt: "2026-12-19T07:00:00Z",
    },
  ]);
}

describe("availability queries", () => {
  it("lists one version's players per team, significant and largest terms first, with the latest injury", async () => {
    await seed();
    const rows = await gameAvailability(db, { gameId: "2026_15_MIA_GB", version: "ratings-v1.1" });
    expect(rows.map((r) => [r.team, r.playerName])).toEqual([
      ["GB", "Corner"],
      ["MIA", "Kyle McCord"],
      ["MIA", "Left Tackle"],
      ["MIA", "Receiver"],
    ]);
    const tackle = rows.find((r) => r.playerId === "T1")!;
    expect(tackle).toMatchObject({
      injury: "Knee",
      impact: -0.7,
      reportStatus: "Out",
      inModel: true,
    });
    expect(rows.find((r) => r.playerId === "C1")).toMatchObject({
      gamesMissed: 2,
      gamesUntilEligible: 2,
    });
    expect(rows[0]!.predictedAt).toBe("2026-12-20T13:42:00.000Z");
  });

  it("returns only significant absences, per game and for the version each card shows", async () => {
    await seed();
    const byGame = await significantAbsences(db, [
      { gameId: "2026_15_MIA_GB", version: "ratings-v1" },
    ]);
    expect(byGame.get("2026_15_MIA_GB")!.map((r) => [r.playerName, r.impact])).toEqual([
      ["Left Tackle", -0.8],
    ]);
    const v11 = await significantAbsences(db, [
      { gameId: "2026_15_MIA_GB", version: "ratings-v1.1" },
    ]);
    expect(v11.get("2026_15_MIA_GB")!.map((r) => r.playerName)).toEqual([
      "Corner",
      "Kyle McCord",
      "Left Tackle",
    ]);
    expect((await significantAbsences(db, [])).size).toBe(0);
    // A stored breakdown with nobody significant is an empty list; an unknown version has no entry.
    await db
      .insert(nflGameAvailability)
      .values(row({ modelVersion: "ratings-v2", playerId: "W9" }));
    const quiet = await significantAbsences(db, [
      { gameId: "2026_15_MIA_GB", version: "ratings-v2" },
      { gameId: "2026_15_MIA_GB", version: "ratings-v9" },
    ]);
    expect([...quiet.entries()]).toEqual([["2026_15_MIA_GB", []]]);
  });

  it("returns each news source's entries from its latest poll only", async () => {
    const at = (h: number) => `2026-12-20T${String(h).padStart(2, "0")}:00:00.000Z`;
    const entry = (over: Partial<typeof nflNewsStatus.$inferInsert>) => ({
      source: "espn",
      playerKey: "1",
      contentHash: "a",
      playerName: "Malik Willis",
      team: "MIA",
      status: "Questionable",
      firstSeenAt: at(10),
      lastSeenAt: at(10),
      ...over,
    });
    await db.insert(nflNewsStatus).values([
      entry({}), // superseded: not in the latest poll
      entry({ contentHash: "b", status: "Active", firstSeenAt: at(11), lastSeenAt: at(12) }),
      entry({
        playerKey: "2",
        contentHash: "c",
        playerName: "Other",
        team: "NE",
        lastSeenAt: at(12),
      }),
      entry({
        source: "sleeper",
        playerKey: "s1",
        contentHash: "d",
        status: "Active",
        depthOrder: 1,
        returnDate: null,
        lastSeenAt: at(9),
      }),
    ]);
    await db.insert(nflNewsPolls).values([
      { source: "espn", polledAt: at(10), entries: 1 },
      { source: "espn", polledAt: at(12), entries: 2 },
      { source: "sleeper", polledAt: at(9), entries: 1 },
    ]);
    const news = await teamNews(db, ["MIA", "GB"]);
    expect(news.map((n) => [n.source, n.status, n.depthOrder])).toEqual([
      ["espn", "Active", null],
      ["sleeper", "Active", 1],
    ]);
    expect(news[0]!.firstSeenAt).toBe(at(11));
    expect(news[0]!.polledAt).toBe(at(12));
    expect(await teamNews(db, [])).toEqual([]);
  });
});
