import type { GameRow, LatestQuoteRow, PaperPositionRow, SystemPickRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import { SHOP_BOOKS } from "./shop";
import { openModelEdges, teaserPicks, weekBoard } from "./week-board";

const AT = "2026-12-24T12:00:00.000Z";
const NOW = new Date("2026-12-24T12:05:00.000Z");
const game = (id: string, kickoff = "2026-12-26T18:00:00.000Z"): GameRow => ({
  id,
  providerEventId: id,
  sportKey: "americanfootball_nfl",
  season: 2026,
  week: 16,
  homeTeam: "Chicago Bears",
  awayTeam: "Green Bay Packers",
  commenceTime: kickoff,
});
const quote = (
  eventId: string,
  bookmakerKey: string,
  selection: LatestQuoteRow["selection"],
  point: number,
  americanPrice: number,
): LatestQuoteRow => ({
  eventId,
  bookmakerKey,
  market: selection === "OVER" || selection === "UNDER" ? "totals" : "spreads",
  selection,
  point,
  americanPrice,
  bookmakerUpdatedAt: AT,
  observedAt: AT,
  isLive: false,
  source: "the-odds-api",
});
const pick = (over: Partial<SystemPickRow>): SystemPickRow => ({
  strategy: "F1",
  gameId: "g1",
  eventId: "e1",
  kickoffUtc: "2026-12-26T18:00:00.000Z",
  homeTeam: "CHI",
  awayTeam: "GB",
  market: "spread",
  side: "CHI",
  line: 3.5,
  teasedLine: null,
  bookmakerKey: "draftkings",
  quoteObservedAt: AT,
  estimate: null,
  ...over,
});
const quotes = (e: string) => [
  quote(e, "pinnacle", "HOME", 3.5, -110),
  quote(e, "pinnacle", "AWAY", -3.5, -110),
  quote(e, "draftkings", "HOME", 3.5, -115),
  quote(e, "draftkings", "AWAY", -3.5, -105),
  quote(e, "betrivers", "HOME", 3.5, 104),
];
const board = (picks: SystemPickRow[], edges: PaperPositionRow[] = [], ids = ["e1"]) =>
  weekBoard({
    picks,
    edges,
    games: ids.map((id) => ({ game: game(id), quotes: quotes(id) })),
    eventIds: new Map([
      ["g1", "e1"],
      ["g2", "e2"],
    ]),
    mine: new Set(["draftkings"]),
    any: new Set(SHOP_BOOKS.map((b) => b.id)),
    now: NOW,
  });

describe("this week's board", () => {
  it("groups systems on one side and values it at my books and at any book", () => {
    const rows = board([pick({}), pick({ strategy: "F3", line: 3 })]);
    expect(rows).toHaveLength(1);
    expect(rows[0]!.systems).toEqual([
      { id: "F1", line: 3.5 },
      { id: "F3", line: 3 },
    ]);
    // Pinnacle is even at this line, so fair is 50%.
    expect(rows[0]!.mine!.value).toBeCloseTo(0.5 * (1 + 100 / 115) - 1);
    expect(rows[0]!.any!.offer.bookId).toBe("betrivers");
    expect(rows[0]!.any!.value).toBeCloseTo(0.5 * 2.04 - 1);
  });

  it("puts the best value first, keeps opposite sides apart and leaves teaser legs to their own list", () => {
    const rows = board([
      pick({}),
      pick({ strategy: "F10", side: "GB", line: -3.5 }),
      pick({ strategy: "wong-V0", market: "teaser_leg", line: 2.5, teasedLine: 8.5 }),
    ]);
    expect(rows.map((r) => r.side)).toEqual(["GB", "CHI"]);
  });

  it("shows no value where Pinnacle has no price on that market, and skips games without odds", () => {
    const [row] = board([pick({ strategy: "F7", market: "total", side: "under", line: 44.5 })]);
    expect([row!.side, row!.mine, row!.any]).toEqual(["Under", null, null]);
    expect(board([pick({ gameId: "g2", eventId: "e2" })])).toEqual([]);
  });

  it("keeps only open model-edge positions on games still to come", () => {
    const p = (over: Partial<PaperPositionRow>) =>
      ({
        strategy: "model-edge-open-3",
        result: null,
        kickoffUtc: "2026-12-26T18:00:00.000Z",
        ...over,
      }) as PaperPositionRow;
    const rows = [p({}), p({ result: "win" }), p({ strategy: "F1" }), p({ kickoffUtc: AT })];
    expect(openModelEdges(rows, NOW.toISOString())).toEqual([rows[0]]);
  });

  it("lists one row per teaser leg in kickoff order", () => {
    const leg = (over: Partial<SystemPickRow>) =>
      pick({ strategy: "wong-V0", market: "teaser_leg", line: 2.5, teasedLine: 8.5, ...over });
    const rows = teaserPicks([
      leg({ gameId: "late", kickoffUtc: "2026-12-27T18:00:00.000Z" }),
      leg({}),
      leg({ strategy: "wong-V1" }),
      pick({}),
    ]);
    expect(rows.map((r) => [r.gameId, r.systems])).toEqual([
      ["g1", ["wong-V0", "wong-V1"]],
      ["late", ["wong-V0"]],
    ]);
  });
});
