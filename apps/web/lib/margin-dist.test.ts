import { describe, expect, it } from "vitest";
import { marginDist, pHome, pHomeCover } from "./margin-dist";

// Reference values from the Python model (ratings/margin_dist.py, ratings-v1.1's fitted distribution).
describe("margin distribution", () => {
  const d = marginDist("ratings-v1.1")!;

  it("matches the model's win probability", () => {
    expect(pHome(d, 0)).toBeCloseTo(0.5, 6);
    expect(pHome(d, 3)).toBeCloseTo(0.587608, 5);
    expect(pHome(d, -6.5)).toBeCloseTo(0.315291, 5);
  });

  it("matches cover and push against a home spread as posted", () => {
    // home −3: covers when the margin is above 3, pushes at exactly 3
    const at3 = pHomeCover(d, 3, -3);
    expect(at3.cover).toBeCloseTo(0.453105, 5);
    expect(at3.push).toBeCloseTo(0.090404, 5);
    // a half-point line never pushes
    expect(pHomeCover(d, -6.5, -3.5)).toEqual({ cover: expect.closeTo(0.208649, 5), push: 0 });
  });

  it("has no distribution for an unknown version", () => {
    expect(marginDist("ratings-v9")).toBeNull();
  });
});
