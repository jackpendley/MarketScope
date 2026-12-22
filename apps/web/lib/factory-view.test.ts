import type { FactoryRunRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import {
  betsNeeded,
  factoryHref,
  funnelTotals,
  parseFactoryParams,
  ruleText,
  signedPct,
  sourceLabel,
  verdict,
  whenLabel,
} from "./factory-view";

const parse = (o: Record<string, string>) => parseFactoryParams((k) => o[k]);
const run = (slate: string, passed: number, validated: number) =>
  ({ slate, info: { generated: 100, systems: 10, passed, validated } }) as FactoryRunRow;

describe("factory view", () => {
  it("accepts known filters and drops the rest", () => {
    expect(parse({ slate: "prices", family: "model", page: "3", q: "  home " })).toEqual({
      slate: "prices",
      family: "model",
      market: undefined,
      stage: undefined,
      q: "home",
      page: 3,
    });
    expect(parse({ slate: "toString", family: "x", market: "h2h", page: "-1" })).toMatchObject({
      slate: undefined,
      family: undefined,
      market: undefined,
      page: 1,
    });
  });

  it("builds links that parse back", () => {
    const p = parse({ slate: "openers", q: "a & b", page: "2" });
    expect(factoryHref(p)).toBe("/portfolio?slate=openers&q=a+%26+b&page=2");
    expect(factoryHref({ page: 1 })).toBe("/portfolio");
  });

  it("states a rule in words", () => {
    const rule = { market: "spreads", conditions: ["home", "underdog"] } as const;
    expect(
      ruleText({
        ...rule,
        conditions: [...rule.conditions],
        slate: "prices",
        source: "best",
        hours: 72,
      }),
    ).toBe(
      "Take the point spread 3 days before kickoff, at the best of four books, on any side where all of these are true: home; underdog.",
    );
    expect(
      ruleText({
        market: "totals",
        conditions: ["under"],
        slate: "closing",
        source: "standard",
        hours: null,
      }),
    ).toContain("Take the total at the closing line");
    expect(whenLabel(1)).toBe("1 hour before");
    expect(sourceLabel("draftkings")).toBe("DraftKings");
    expect(sourceLabel("williamhill_us")).toBe("Caesars");
  });

  it("counts the bets an edge needs, and none without an edge", () => {
    // 15% per bet and a 3% edge: (2.8 x 0.15 / 0.03)^2 = 196.
    expect(betsNeeded({ estimate: 0.03, se: 0.015, bets: 100 })).toBe(196);
    expect(betsNeeded({ estimate: -0.01, se: 0.015, bets: 100 })).toBeNull();
  });

  it("never counts the control group as a success", () => {
    const t = funnelTotals([run("prices", 0, 0), run("closing", 4, 2)]);
    expect(t).toEqual({ generated: 200, systems: 20, passed: 0, validated: 0 });
    expect(verdict(t)).toBe("None of them beats luck so far.");
    expect(verdict({ ...t, passed: 5 })).toMatch(/none held up/);
    expect(verdict({ ...t, passed: 5, validated: 1 })).toMatch(/It is a candidate/);
  });

  it("signs percentages, without a signed zero", () => {
    expect([signedPct(0.0123), signedPct(-0.0123), signedPct(-0.0001)]).toEqual([
      "+1.2%",
      "−1.2%",
      "0.0%",
    ]);
  });
});
