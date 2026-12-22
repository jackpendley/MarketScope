import { describe, expect, it } from "vitest";
import {
  groupLabel,
  KINDS,
  parsePlayersQuery,
  per100,
  points,
  ppg,
  topComponents,
  war,
} from "./players-view";

const seasons = { current: [2026], season: [2026, 2025, 2024] };

describe("players view", () => {
  it("defaults to quarterbacks' season value in the newest season held", () => {
    expect(parsePlayersQuery({}, seasons)).toEqual({ kind: "season", group: "QB", season: 2026 });
    expect(parsePlayersQuery({ kind: "current", group: "wr" }, seasons)).toEqual({
      kind: "current",
      group: "WR",
      season: 2026,
    });
    expect(parsePlayersQuery({ kind: "season", season: "2024" }, seasons).season).toBe(2024);
    expect(parsePlayersQuery({ kind: "season", season: "1999", group: "K" }, seasons)).toEqual({
      kind: "season",
      group: "QB",
      season: 2026,
    });
    expect(parsePlayersQuery({ kind: "forecast" }, seasons).kind).toBe("season"); // old links land on season
    expect(parsePlayersQuery({}, { current: [], season: [] }).season).toBeNull();
  });

  it("formats values with a true minus sign", () => {
    expect(ppg(1.234)).toBe("+1.23");
    expect(ppg(-0.5)).toBe("−0.50");
    expect(war(null)).toBe("–");
    expect(war(-1.25)).toBe("−1.3");
    expect(groupLabel("OL")).toBe("Offensive line");
    expect(per100(0.0315)).toBe("+3.15");
    expect(per100(null)).toBe("–");
    expect(points(-2.14)).toBe("−2.1");
  });

  it("labels the largest components first", () => {
    expect(topComponents({ "PE:tgt": 12.4, PEN: -2.1, "RU:off": 0.6, junk: 99 }, 2)).toEqual([
      { label: "Receiving", points: 12.4 },
      { label: "Penalties", points: -2.1 },
    ]);
    expect(topComponents(null)).toEqual([]);
  });

  it("explains both kinds without wagering language", () => {
    const text = JSON.stringify(KINDS).toLowerCase();
    for (const w of [/\bbet(s|ting)?\b/, /\bpicks?\b/, /\blocks?\b/, /\bedge\b/])
      expect(text).not.toMatch(w);
    expect(text).toContain("missed games count as nothing");
  });
});
