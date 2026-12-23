import { eq } from "drizzle-orm";
import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { bookmakers, events, ingestionRuns, lineMoves, nflGames, nflTeams } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  collectionHealth,
  databaseBytes,
  datasetFreshness,
  healthProblems,
  type CollectionHealth,
  type DatasetFreshness,
} from "./health";

const { db, sql, close } = openTestDb();
afterAll(() => close());
beforeEach(() => resetDatabase(sql));

const NOW = new Date("2026-10-22T12:00:00Z");

async function seed() {
  await db.insert(nflTeams).values(
    ["BUF", "MIA", "NYJ", "NE"].map((abbr) => ({
      abbr,
      franchise: abbr,
      fullName: abbr,
      nickname: abbr,
      conference: "AFC",
      division: "AFC East",
    })),
  );
  await db
    .insert(bookmakers)
    .values({ key: "pinnacle", displayName: "Pinnacle" })
    .onConflictDoNothing();
  const [a, b] = await db
    .insert(events)
    .values(
      ["e1", "e2"].map((id, i) => ({
        providerEventId: id,
        sportKey: "americanfootball_nfl",
        season: 2026,
        homeTeam: `H${i}`,
        awayTeam: `A${i}`,
        commenceTimeUtc: "2026-10-18T17:00:00Z",
      })),
    )
    .returning({ id: events.id });
  const game = (gameId: string, home: string, away: string, kickoffUtc: string) => ({
    gameId,
    season: 2026,
    gameType: "REG",
    week: 7,
    kickoffUtc,
    homeTeam: home,
    awayTeam: away,
    neutralSite: false,
    divisionGame: true,
  });
  await db.insert(nflGames).values([
    {
      ...game("2026_07_MIA_BUF", "BUF", "MIA", "2026-10-18T17:00:00Z"),
      homeScore: 24,
      awayScore: 20,
      eventId: a!.id,
    },
    {
      ...game("2026_07_NE_NYJ", "NYJ", "NE", "2026-10-18T17:00:00Z"),
      homeScore: 10,
      awayScore: 13,
      eventId: b!.id,
    },
  ]);
  return { a: a!.id, b: b!.id };
}

describe("datasetFreshness", () => {
  it("reports an empty database as ok", async () => {
    const f = await datasetFreshness(db, NOW);
    expect(f.lineMoves).toMatchObject({ status: "ok", partialImports: 0, finalsWithoutMoves: 0 });
    expect(f.results).toMatchObject({ status: "ok", pastKickoffWithoutScore: 0 });
  });

  it("finds final games without moves even when every job succeeded", async () => {
    const { a } = await seed();
    await db.insert(lineMoves).values({
      eventId: a,
      bookmakerKey: "pinnacle",
      marketType: "spreads",
      changedAt: "2026-10-17T12:00:00Z",
      point: -3,
      price1: -110,
      price2: -110,
      source: "oddspapi",
    });
    await db.insert(ingestionRuns).values({
      jobKey: "oddspapi-moves:x:v2",
      provider: "oddspapi",
      requestType: "historical",
      startedAt: "2026-10-19T08:00:00Z",
      finishedAt: "2026-10-19T08:05:00Z",
      status: "completed",
    });
    const f = await datasetFreshness(db, NOW);
    expect(f.lineMoves).toMatchObject({
      status: "gaps",
      finalsWithoutMoves: 1,
      oldestMissingKickoff: "2026-10-18T17:00:00.000Z",
      latestImportAt: "2026-10-19T08:05:00.000Z",
    });
    // inside the grace window the same game is not yet a gap
    expect(
      (await datasetFreshness(db, new Date("2026-10-19T12:00:00Z"))).lineMoves.finalsWithoutMoves,
    ).toBe(0);
  });

  it("counts partial imports, including pre-ADR-071 completed runs with a too_large issue", async () => {
    await db.insert(ingestionRuns).values([
      {
        jobKey: "oddspapi-moves-ex:a:v1",
        provider: "oddspapi",
        requestType: "historical",
        startedAt: "2026-10-19T08:00:00Z",
        status: "partial",
        issueCounts: { too_large_kalshi: 1 },
      },
      {
        jobKey: "oddspapi-moves-ex:b:v1",
        provider: "oddspapi",
        requestType: "historical",
        startedAt: "2026-10-19T08:00:00Z",
        status: "completed",
        issueCounts: { too_large_kalshi: 1, moves_novig: 4 },
      },
      {
        jobKey: "oddspapi-moves-ex:c:v1",
        provider: "oddspapi",
        requestType: "historical",
        startedAt: "2026-10-19T08:00:00Z",
        status: "completed",
        issueCounts: { moves_novig: 4 },
      },
    ]);
    const f = await datasetFreshness(db, NOW);
    expect(f.lineMoves).toMatchObject({ status: "gaps", partialImports: 2 });
  });

  it("finds games past kickoff without a score", async () => {
    await seed();
    await db
      .update(nflGames)
      .set({ homeScore: null, awayScore: null })
      .where(eq(nflGames.gameId, "2026_07_NE_NYJ"));
    const f = await datasetFreshness(db, NOW);
    expect(f.results).toMatchObject({ status: "gaps", pastKickoffWithoutScore: 1 });
  });
});

describe("databaseBytes", () => {
  it("returns the database's size", async () => {
    expect(await databaseBytes(db)).toBeGreaterThan(1_000_000);
  });
});

describe("collectionHealth", () => {
  const run = (
    jobKey: string,
    startedAt: string,
    status: "completed" | "failed" = "completed",
  ) => ({
    jobKey,
    provider: "the-odds-api",
    requestType: "live" as const,
    startedAt,
    status,
  });

  it("counts what ran on schedule, not only what failed", async () => {
    await seed();
    await db
      .insert(ingestionRuns)
      .values([
        run("live:nfl:a", "2026-10-21T18:00:00Z"),
        run("live:nfl:b", "2026-10-22T06:00:00Z"),
        run("live:nfl:c", "2026-10-22T10:00:00Z", "failed"),
        run("live:kickoff:x:last", "2026-10-22T09:00:00Z"),
        run("live:nfl:old", "2026-10-10T06:00:00Z"),
      ]);
    const c = await collectionHealth(db, NOW);
    expect(c.slotsCollected).toBe(2);
    expect(c.oddsAgeHours).toBeCloseTo(3);
    expect(c.newsAgeHours).toBeNull();
    expect(c.bytes).toBeGreaterThan(0);
  });
});

describe("healthProblems", () => {
  const good: CollectionHealth = {
    oddsAgeHours: 5,
    slotsCollected: 16,
    newsAgeHours: 3,
    inSeason: true,
    bytes: 300_000_000,
  };
  const fresh = {
    lineMoves: { finalsWithoutMoves: 0 },
    results: { pastKickoffWithoutScore: 0 },
  } as DatasetFreshness;

  it("is quiet when all is well, and out of season", () => {
    expect(healthProblems(good, fresh)).toEqual([]);
    const idle = {
      ...good,
      inSeason: false,
      oddsAgeHours: 900,
      slotsCollected: 0,
      newsAgeHours: null,
    };
    expect(healthProblems(idle, fresh)).toEqual([]);
  });

  it("names each problem", () => {
    const bad = {
      ...good,
      oddsAgeHours: null,
      slotsCollected: 4,
      newsAgeHours: 50,
      bytes: 420_000_000,
    };
    const gaps = {
      lineMoves: { finalsWithoutMoves: 2 },
      results: { pastKickoffWithoutScore: 1 },
    } as DatasetFreshness;
    expect(healthProblems(bad, gaps)).toEqual([
      "Odds were last collected never.",
      "Only 4 of the last 28 scheduled odds collections ran.",
      "Injury news was last checked 50 hours ago.",
      "The database is 420 MB; the plan's limit is 500 MB.",
      "2 finished games have no line history.",
      "1 games that should be over have no score.",
    ]);
  });
});
