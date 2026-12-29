import { describe, expect, it } from "vitest";
import {
  isStrong,
  LIVE_EVERY_MINUTES,
  LIVE_GAP_MINUTES,
  minutesStood,
  weaknesses,
  type LivePrice,
} from "./live-prices";

const price = (over: Partial<LivePrice> = {}): LivePrice => ({
  value: 0.031,
  point: -3,
  pinnaclePoint: -3,
  kickoff: "2026-12-30T18:00:00Z",
  firstSeenAt: "2026-12-27T18:45:00Z",
  lastSeenAt: "2026-12-27T19:00:00Z",
  ...over,
});

describe("which live prices earn an alert", () => {
  it("needs 3%, Pinnacle's line, 3 days and 15 minutes", () => {
    expect(isStrong(price())).toBe(true);
    expect(isStrong(price({ value: 0.029 }))).toBe(false);
    expect(isStrong(price({ point: null, pinnaclePoint: null }))).toBe(true); // a moneyline
    expect(weaknesses(price({ point: -2.5 }))).toEqual(["different line"]);
    expect(weaknesses(price({ kickoff: "2026-12-30T19:00:00Z" }))).toEqual([]); // 3 days exactly
    expect(weaknesses(price({ kickoff: "2026-12-31T19:00:00Z" }))).toEqual(["early"]);
    expect(weaknesses(price({ firstSeenAt: "2026-12-27T18:50:00Z" }))).toEqual(["new"]);
  });

  it("counts to the nearest minute", () => {
    expect(minutesStood(price({ firstSeenAt: "2026-12-27T18:45:01Z" }))).toBe(15);
    expect(isStrong(price({ firstSeenAt: "2026-12-27T18:46:00Z" }))).toBe(false);
  });

  it("lets one failed check pass without losing a price", () => {
    expect(LIVE_GAP_MINUTES).toBeGreaterThan(2 * LIVE_EVERY_MINUTES);
  });
});
