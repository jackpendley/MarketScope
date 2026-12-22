import type { HistoryRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import { leadText, lineMovement, positionText, weatherText } from "./game-brief";

const row = (bookmakerKey: string, observedAt: string, point: number): HistoryRow => ({
  bookmakerKey,
  observedAt,
  point,
  americanPrice: -110,
  bookmakerUpdatedAt: null,
  isLive: false,
  source: "the-odds-api",
});

describe("lineMovement", () => {
  it("compares the board books' median in the first and newest usable snapshots", () => {
    const rows = [
      row("draftkings", "2026-12-20T00:00:00Z", -9), // one book only: not enough
      row("draftkings", "2026-12-21T00:00:00Z", -3),
      row("fanduel", "2026-12-21T00:00:00Z", -2.5),
      row("betmgm", "2026-12-21T00:00:00Z", -3),
      row("pinnacle", "2026-12-21T00:00:00Z", -7), // never part of the consensus
      row("kalshi", "2026-12-21T00:00:00Z", -7),
      row("draftkings", "2026-12-22T00:00:00Z", -4),
      row("hardrockbet", "2026-12-22T00:00:00Z", -4.5),
    ];
    expect(lineMovement(rows)).toEqual({
      first: -3,
      firstAt: "2026-12-21T00:00:00Z",
      now: -4.25,
      nowAt: "2026-12-22T00:00:00Z",
    });
    expect(lineMovement(rows.slice(0, 1))).toBeNull();
  });
});

describe("weatherText", () => {
  const forecast = {
    leadDays: 2,
    temperatureF: 24.4,
    windMph: 17.6,
    gustMph: 31,
    precipIn: 0,
  };
  it("reads as one line, and never invents a forecast", () => {
    expect(weatherText({ roof: "outdoors", forecast })).toBe("24°F, wind 18 mph (gusts 31), dry");
    expect(weatherText({ roof: "outdoors", forecast: { ...forecast, precipIn: 0.1 } })).toContain(
      "0.10 in of rain or snow",
    );
    expect(weatherText({ roof: "dome", forecast: null })).toBe("Indoors");
    expect(weatherText({ roof: null, forecast: null })).toBe("No forecast stored yet");
    expect(weatherText(null)).toBe("No forecast stored yet");
    expect(leadText(0)).toBe("forecast made within a day");
    expect(leadText(1)).toBe("forecast made at least 1 day ahead");
  });
});

it("names a system position's side", () => {
  const p = { market: "spread", side: "BUF", line: 2.5, teasedLine: null };
  expect(positionText(p)).toBe("BUF +2.5");
  expect(positionText({ ...p, market: "total", side: "under", line: 44.5 })).toBe("Under 44.5");
  expect(positionText({ ...p, market: "teaser_leg", line: 2, teasedLine: 8 })).toBe(
    "BUF +2 → +8 (teaser leg)",
  );
});
