import type { AdvancedStatsRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import { gameStatTables, playerStatTables, rankText } from "./advanced-stats-view";

// Synthetic players (not real stats).
const row = (over: Partial<AdvancedStatsRow>): AdvancedStatsRow => ({
  gsisId: "00-1",
  season: 2026,
  role: "rushing",
  playerName: "Synthetic RB",
  position: "RB",
  team: "BUF",
  games: 12,
  volume: 200,
  metrics: { ryoe: { v: -0.25, avg: 0.1, rank: 32, of: 46 }, stackedBox: { v: 21.46 } },
  asOf: "2026-12-27T12:00:00.000Z",
  ...over,
});

describe("rankText", () => {
  it("writes the ordinal, teens included", () => {
    const at = (rank: number) => rankText({ v: 1, rank, of: 120 });
    expect([1, 2, 3, 4, 11, 12, 13, 21, 111, 112].map(at)).toEqual(
      ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "111th", "112th"].map(
        (r) => `${r} of 120`,
      ),
    );
  });
  it("is null without a rank", () => expect(rankText({ v: 1, avg: 2, of: 46 })).toBeNull());
});

describe("playerStatTables", () => {
  it("shows the newest season beside the one before, and only stats that exist", () => {
    const [t, ...rest] = playerStatTables([
      row({}),
      row({ season: 2025, metrics: { ryoe: { v: 0.4 } } }),
    ]);
    expect(rest).toEqual([]);
    expect(t!.lines.map((l) => [l.key, l.value, l.average, l.rank, l.previous])).toEqual([
      ["ryoe", "−0.25", "+0.10", "32nd of 46", "+0.40"],
      ["stackedBox", "21.5%", "–", null, "–"],
    ]);
  });
  it("doesn't call an older season the season before", () => {
    const [t] = playerStatTables([row({}), row({ season: 2023 })]);
    expect(t!.lines[0]!.previous).toBe("–");
  });
  it("is empty without rows", () => expect(playerStatTables([])).toEqual([]));
});

describe("gameStatTables", () => {
  it("groups by role with the away team first", () => {
    const tables = gameStatTables(
      [
        row({}),
        row({ gsisId: "00-2", team: "KC" }),
        row({ gsisId: "00-3", team: "KC", role: "receiving" }),
      ],
      ["KC", "BUF"],
    );
    expect(tables.map((t) => [t.role.id, t.players.map((p) => p.gsisId)])).toEqual([
      ["rushing", ["00-2", "00-1"]],
      ["receiving", ["00-3"]],
    ]);
  });
});
