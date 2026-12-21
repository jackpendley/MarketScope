import { describe, expect, it } from "vitest";
import { groupLabel, KINDS, parsePlayersQuery, ppg, war } from "./players-view";

const seasons = { forecast: [2026], season: [2025, 2024] };

describe("players view", () => {
  it("defaults to quarterbacks' forecast value in the newest season held", () => {
    expect(parsePlayersQuery({}, seasons)).toEqual({ kind: "forecast", group: "QB", season: 2026 });
    expect(parsePlayersQuery({ kind: "season", group: "wr" }, seasons)).toEqual({
      kind: "season",
      group: "WR",
      season: 2025,
    });
    expect(parsePlayersQuery({ kind: "season", season: "2024" }, seasons).season).toBe(2024);
    expect(parsePlayersQuery({ kind: "season", season: "1999", group: "K" }, seasons)).toEqual({
      kind: "season",
      group: "QB",
      season: 2025,
    });
    expect(parsePlayersQuery({}, { forecast: [], season: [] }).season).toBeNull();
  });

  it("formats values with a true minus sign", () => {
    expect(ppg(1.234)).toBe("+1.23");
    expect(ppg(-0.5)).toBe("−0.50");
    expect(war(null)).toBe("–");
    expect(war(-1.25)).toBe("−1.3");
    expect(groupLabel("OL")).toBe("Offensive line");
  });

  it("explains both kinds without wagering language", () => {
    const text = JSON.stringify(KINDS).toLowerCase();
    for (const w of [/\bbet(s|ting)?\b/, /\bpicks?\b/, /\blocks?\b/, /\bedge\b/])
      expect(text).not.toMatch(w);
    expect(text).toContain("compare players within a position");
  });
});
