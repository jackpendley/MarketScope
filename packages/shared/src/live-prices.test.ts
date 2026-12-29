import { describe, expect, it } from "vitest";
import { minutesStood, nextCheckSeconds } from "./live-prices";

const NOW = Date.parse("2027-01-03T12:00:00Z");
const inHours = (h: number) => new Date(NOW + h * 3_600_000).toISOString();

describe("nextCheckSeconds", () => {
  it("checks every minute in the last 6 hours, and every 5 before", () => {
    expect(nextCheckSeconds([inHours(5.9), inHours(50)], NOW)).toBe(60);
    expect(nextCheckSeconds([inHours(6.1)], NOW)).toBe(300);
    expect(nextCheckSeconds([inHours(72)], NOW)).toBe(300);
  });

  it("keeps going to kickoff, to record closing values, but no longer every minute", () => {
    expect(nextCheckSeconds([inHours(0.5)], NOW)).toBe(300);
  });

  it("stops when no game is within 3 days or all have started", () => {
    expect(nextCheckSeconds([inHours(72.1), inHours(-1)], NOW)).toBeNull();
    expect(nextCheckSeconds([], NOW)).toBeNull();
  });
});

it("rounds how long a price stood to the nearest minute", () => {
  expect(
    minutesStood({ firstSeenAt: "2027-01-03T12:00:00Z", lastSeenAt: "2027-01-03T12:14:58Z" }),
  ).toBe(15);
});
