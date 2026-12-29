import { afterAll, beforeEach, describe, expect, it } from "vitest";
import {
  nflGameAvailability,
  nflGames,
  nflInjuryReports,
  nflNewsPolls,
  nflNewsStatus,
  nflPlayerGameSnaps,
  nflTeams,
} from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import { earlierQbGames, gameAvailability, gameNews, significantAbsences } from "./availability";

const { db, sql, close } = openTestDb();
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
    row({ playerId: "QB1", playerName: "Malik Willis", unit: "qb", qbRole: "previous starter" }),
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
      ["MIA", "Malik Willis"],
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

  it("returns significant absences and every quarterback, per game and for the version each card shows", async () => {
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
      "Malik Willis",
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

  it("returns each news source's entries as of each game's own time", async () => {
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
        firstSeenAt: at(9),
        lastSeenAt: at(9),
      }),
    ]);
    await db.insert(nflNewsPolls).values([
      { source: "espn", polledAt: at(10), entries: 1 },
      { source: "espn", polledAt: at(12), entries: 2 },
      { source: "sleeper", polledAt: at(9), entries: 1 },
    ]);
    const news = await gameNews(db, [
      { gameId: "now", teams: ["MIA", "GB"], at: at(13) },
      { gameId: "earlier", teams: ["MIA"], at: "2026-12-20T10:30:00.000Z" },
      { gameId: "before", teams: ["MIA"], at: at(8) },
    ]);
    const states = (id: string) =>
      news.get(id)!.map((n) => [n.source, n.status, n.depthOrder, n.polledAt]);
    expect(states("now")).toEqual([
      ["espn", "Active", null, at(12)],
      ["sleeper", "Active", 1, at(9)],
    ]);
    expect(news.get("now")![0]!.firstSeenAt).toBe(at(11));
    // A kickoff at 10:30 sees the poll before it, never the later change.
    expect(states("earlier")).toEqual([
      ["espn", "Questionable", null, at(10)],
      ["sleeper", "Active", 1, at(9)],
    ]);
    expect(states("before")).toEqual([]);
    expect((await gameNews(db, [])).size).toBe(0);
    const qbs = await gameNews(db, [{ gameId: "now", teams: ["MIA"], at: at(13) }], {
      position: "QB",
    });
    expect(qbs.get("now")).toEqual([]); // no entry here has a position
  });

  it("shows a returned state's newest change when both cover the time", async () => {
    const at = (h: number) => `2026-12-20T${String(h).padStart(2, "0")}:00:00.000Z`;
    const entry = {
      source: "espn",
      playerKey: "1",
      playerName: "Geno Smith",
      team: "NYJ",
      status: "Questionable",
      contentHash: "q",
      firstSeenAt: at(8),
      lastSeenAt: at(12), // seen again at 12, after an hour as Active
    };
    await db.insert(nflNewsStatus).values([
      entry,
      {
        ...entry,
        status: "Active",
        contentHash: "a",
        firstSeenAt: at(10),
        lastSeenAt: at(11),
      },
    ]);
    await db
      .insert(nflNewsPolls)
      .values([8, 10, 11, 12].map((h) => ({ source: "espn", polledAt: at(h), entries: 1 })));
    const news = await gameNews(
      db,
      [8, 11, 12].map((h) => ({ gameId: String(h), teams: ["NYJ"], at: at(h) })),
    );
    expect([8, 11, 12].map((h) => news.get(String(h))!.map((n) => n.status))).toEqual([
      ["Questionable"],
      ["Active"],
      ["Questionable"],
    ]);
  });

  it("lists each team's earlier games that season with its starter and the QB with most snaps", async () => {
    await seed();
    const game = (week: number, over: Partial<typeof nflGames.$inferInsert> = {}) => ({
      gameId: `2026_${week}_GB_MIA`,
      season: 2026,
      gameType: "REG",
      week,
      kickoffUtc: `2026-12-${week}T18:00:00Z`,
      homeTeam: "MIA",
      awayTeam: "GB",
      neutralSite: false,
      divisionGame: false,
      ...over,
    });
    await db.insert(nflGames).values([
      game(13, { homeStarterQbId: "QB1", awayStarterQbId: "LOVE" }),
      game(14),
      game(16, { kickoffUtc: "2026-12-27T18:00:00Z" }), // later than the game asked about
    ]);
    const snap = (id: string, offenseSnaps: number) => ({
      gameId: "2026_13_GB_MIA",
      season: 2026,
      week: 13,
      pfrPlayerId: id,
      gsisId: id,
      player: id,
      position: "QB",
      team: "MIA",
      offenseSnaps,
      defenseSnaps: 0,
      stSnaps: 0,
    });
    await db.insert(nflPlayerGameSnaps).values([snap("QB1", 10), snap("QB2", 50)]);
    const rows = (await earlierQbGames(db, ["2026_15_MIA_GB"])).get("2026_15_MIA_GB")!;
    expect(
      rows.map((r) => [r.team, r.kickoffUtc.slice(8, 10), r.starterId, r.mostSnapsId]),
    ).toEqual([
      ["GB", "14", null, null],
      ["GB", "13", "LOVE", null],
      ["MIA", "14", null, null],
      ["MIA", "13", "QB1", "QB2"],
    ]);
    expect((await earlierQbGames(db, [])).size).toBe(0);
  });
});
