import { describe, expect, it } from "vitest";
import { STRATEGIES } from "./portfolio-view";
import { F10_EFFECTS, SYSTEM_GUIDES, systemGuide } from "./systems-guide";

describe("system guide", () => {
  it("describes every paper strategy, in the portfolio's order", () => {
    expect(SYSTEM_GUIDES.map((g) => g.id)).toEqual(STRATEGIES.map((s) => s.id));
    for (const g of SYSTEM_GUIDES)
      for (const text of [g.rule, g.idea, g.evidence]) expect(text.length).toBeGreaterThan(20);
  });

  it("takes its numbers from the generated backtests", () => {
    expect(systemGuide("F1")!.evidence).toBe(
      "50.8% of 992 bets won in 2016–25 (52.4% needed at −110), a return of −2.9%.",
    );
    expect(systemGuide("wong-V0")!.evidence).toContain("75.7% of 687 legs");
  });

  it("lists F10's effects largest first", () => {
    const size = F10_EFFECTS.map((e) => Math.abs(e.points));
    expect(size).toEqual([...size].sort((a, b) => b - a));
    expect(size).toHaveLength(14);
  });
});
