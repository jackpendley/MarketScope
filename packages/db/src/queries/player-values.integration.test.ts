import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { nflPlayerValues } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  playerValueBoard,
  playerValueHistory,
  playerValueSeasons,
  teamPlayerValues,
} from "./player-values";

const { db, sql, close } = openTestDb();
afterAll(() => close());
beforeEach(() => resetDatabase(sql));

// Synthetic players (not real values).
const row = (over: Partial<typeof nflPlayerValues.$inferInsert>) => ({
  gsisId: "00-1",
  season: 2025,
  kind: "season",
  playerName: "Synthetic QB",
  positionGroup: "QB",
  team: "MIA",
  plays: 900,
  games: 17,
  pointsPerGame: 2.5,
  war: 1.2,
  rankInGroup: 1,
  qualityPerPlay: 0.08,
  components: { "PE:off": 40.5, PEN: -1.2 },
  model: "MS-106",
  asOf: "2026-12-21T12:00:00Z",
  ...over,
});

describe("player values", () => {
  it("ranks a group's board, lists a player's history and a team's current values", async () => {
    await db.insert(nflPlayerValues).values([
      row({}),
      row({
        gsisId: "00-2",
        playerName: "Synthetic QB 2",
        pointsPerGame: 1.0,
        rankInGroup: 2,
        team: "GB",
      }),
      row({ gsisId: "00-3", playerName: "Backup", plays: 40, rankInGroup: null }),
      row({
        kind: "current",
        season: 2026,
        pointsPerGame: 1.8,
        war: null,
        expectedPlays: 61.5,
        components: null,
      }),
      row({
        gsisId: "00-4",
        kind: "current",
        season: 2026,
        positionGroup: "WR",
        playerName: "Synthetic WR",
        pointsPerGame: 0.9,
        war: null,
      }),
    ]);
    const board = await playerValueBoard(db, { season: 2025, kind: "season", group: "QB" });
    expect(board.map((r) => r.playerName)).toEqual(["Synthetic QB", "Synthetic QB 2"]); // unranked backup left out
    expect(board[0]).toMatchObject({ pointsPerGame: 2.5, war: 1.2, plays: 900, rankInGroup: 1 });
    expect(board[0]!.components).toEqual({ "PE:off": 40.5, PEN: -1.2 });
    const hist = await playerValueHistory(db, "00-1");
    expect(hist.map((r) => [r.season, r.kind])).toEqual([
      [2026, "current"],
      [2025, "season"],
    ]);
    expect(hist[0]).toMatchObject({ expectedPlays: 61.5, components: null });
    const team = await teamPlayerValues(db, { team: "MIA", season: 2026, kind: "current" });
    expect(team.map((r) => r.positionGroup)).toEqual(["QB", "WR"]);
    expect(await playerValueSeasons(db, "season")).toEqual([2025]);
  });

  it("refuses an unknown kind or position group", async () => {
    await expect(db.insert(nflPlayerValues).values(row({ kind: "career" }))).rejects.toThrow();
    await expect(db.insert(nflPlayerValues).values(row({ positionGroup: "K" }))).rejects.toThrow();
  });
});
