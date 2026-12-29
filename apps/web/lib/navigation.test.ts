import { describe, expect, it } from "vitest";
import { HOME, locate, NAV_TABS, sectionHref } from "./navigation";

const at = (pathname: string, view: string | null = null) => {
  const here = locate(pathname, view);
  return here && [here.tab.label, here.tab.sections[here.section]?.label ?? null];
};

describe("the tabs", () => {
  it("open on Ratings, with Odds in the middle", () => {
    expect(NAV_TABS.map((t) => t.label)).toEqual([
      "Ratings",
      "Matchups",
      "Odds",
      "Portfolio",
      "Research",
    ]);
    expect(HOME).toBe(NAV_TABS[0]!.href);
  });
});

describe("locate", () => {
  it("finds every page's tab and section", () => {
    expect(at("/nfl")).toEqual(["Odds", "Board"]);
    expect(at("/nfl", "price")).toEqual(["Odds", "Best price"]);
    expect(at("/nfl", "value")).toEqual(["Odds", "Value finder"]);
    expect(at("/nfl", "nonsense")).toEqual(["Odds", "Board"]);
    expect(at("/nfl/games/abc")).toEqual(["Odds", "Board"]);
    expect(at("/nfl/games/abc/history")).toEqual(["Odds", "Replay"]);
    expect(at("/matchups/2026_16_KC_BUF/injuries")).toEqual(["Matchups", null]);
    expect(at("/teams/KC")).toEqual(["Ratings", "Ratings"]);
    expect(at("/players/00-001")).toEqual(["Ratings", "Players"]);
    expect(at("/players/stats")).toEqual(["Ratings", "Player stats"]);
    expect(at("/portfolio")).toEqual(["Portfolio", "Systems"]);
    expect(at("/portfolio/systems/abc")).toEqual(["Portfolio", "Systems"]);
    expect(at("/portfolio/benchmarks")).toEqual(["Portfolio", "Benchmarks"]);
    expect(at("/portfolio/bets")).toEqual(["Portfolio", "My bets"]);
    expect(at("/model")).toEqual(["Research", "Scorecard"]);
    expect(at("/data")).toBeNull();
    expect(at("/account")).toBeNull();
  });

  it("marks the page itself, and only 'inside' for pages below it", () => {
    expect(locate("/ratings", null)).toMatchObject({ tabCurrent: "page", current: "page" });
    expect(locate("/teams/KC", null)).toMatchObject({ tabCurrent: "true", current: "true" });
    expect(locate("/players", null)).toMatchObject({ tabCurrent: "true", current: "page" });
  });
});

describe("sectionHref", () => {
  const [board, price, , replay] = NAV_TABS.find((t) => t.label === "Odds")!.sections;
  it("keeps the shared odds filters between Board and Best price, but not the books", () => {
    const from = "q=Bills&market=spreads&days=3&books=fanduel&set=custom";
    expect(sectionHref(price!, board, from)).toBe("/nfl?view=price&q=Bills&market=spreads&days=3");
    expect(sectionHref(board!, price, `view=price&${from}`)).toBe(
      "/nfl?q=Bills&market=spreads&days=3",
    );
  });
  it("carries nothing to or from other sections", () => {
    expect(sectionHref(replay!, board, "q=Bills")).toBe("/replay");
    expect(sectionHref(board!, replay, "q=Bills")).toBe("/nfl");
  });
});
