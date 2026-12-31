import type { PaperPositionRow, PaperTeaserRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import {
  equityByDay,
  settleTeasers,
  straightBook,
  straightUnits,
  evaluable,
  onTrial,
  STRATEGIES,
  strategyInfo,
  summarize,
} from "./portfolio-view";

let id = 0;
const row = (over: Partial<PaperPositionRow>): PaperPositionRow => ({
  id: ++id,
  strategy: "F1",
  mode: "live",
  gameId: `g${id}`,
  season: 2026,
  week: 8,
  kickoffUtc: "2026-10-25T17:00:00.000Z",
  homeTeam: "BUF",
  awayTeam: "KC",
  homeScore: null,
  awayScore: null,
  market: "spread",
  side: "BUF",
  line: 2.5,
  teasedLine: null,
  price: -110,
  bookmakerKey: "williamhill_us",
  quoteObservedAt: "2026-10-25T12:07:00.000Z",
  placedAt: "2026-10-25T12:20:00.000Z",
  stake: 1,
  result: null,
  closeLine: null,
  closeSource: null,
  clv: null,
  ...over,
});
const ticket = (
  legs: [string, PaperPositionRow["result"]][],
  over: Partial<PaperTeaserRow> = {},
): PaperTeaserRow => ({
  id: ++id,
  strategy: "wong-V0",
  mode: "live",
  season: 2026,
  week: 8,
  bookmakerKey: "draftkings",
  quoteObservedAt: "2026-10-25T12:07:00.000Z",
  placedAt: "2026-10-25T12:20:00.000Z",
  legs: legs.map(([kickoffUtc, result], i) => ({
    gameId: `t${id}-${i}`,
    kickoffUtc,
    homeTeam: "BUF",
    awayTeam: "KC",
    side: "BUF",
    line: 2.5,
    teasedLine: 8.5,
    result,
  })) as PaperTeaserRow["legs"],
  ...over,
});

describe("portfolio view", () => {
  it("prices straight positions at their recorded price", () => {
    expect(straightUnits({ result: "win", price: -110 })).toBeCloseTo(100 / 110);
    expect(straightUnits({ result: "push", price: -110 })).toBe(0);
    expect(straightUnits({ result: "loss", price: 120 })).toBe(-1);
    expect(straightUnits({ result: null, price: -110 })).toBeNull();
    // An edge-proportional stake scales the result (ADR-089).
    expect(straightUnits({ result: "win", price: -110, stake: 1.5 })).toBeCloseTo(
      1.5 * (100 / 110),
    );
    expect(straightUnits({ result: "loss", price: -110, stake: 2 })).toBe(-2);
  });

  it("settles a teaser as one bet: at its first lost game, otherwise at the second game", () => {
    const early = "2026-10-25T17:00:00Z";
    const late = "2026-10-25T20:25:00Z";
    const s = settleTeasers(
      [
        ticket([
          [early, "win"],
          [late, "win"],
        ]),
        ticket([
          [early, "loss"],
          [late, null],
        ]),
        ticket([
          [early, "win"],
          [late, null],
        ]),
      ],
      -125,
    );
    expect(s.map((x) => [x.at, x.units])).toEqual([
      [early, -1],
      [late, 0.8],
    ]);
  });

  it("summarizes teasers by ticket, with the legs and any without a partner beside them", () => {
    const t = ticket([
      ["2026-10-25T17:00:00Z", "win"],
      ["2026-10-25T20:25:00Z", "win"],
    ]);
    const leg = (gameId: string, result: PaperPositionRow["result"]) =>
      row({
        strategy: "wong-V0",
        market: "teaser_leg",
        price: null,
        teasedLine: 8.5,
        gameId,
        result,
      });
    const [s] = summarize({
      rows: [leg(t.legs[0].gameId, "win"), leg(t.legs[1].gameId, "win"), leg("alone", "loss")],
      teasers: [t],
      teaserPrice: -120,
    });
    expect([s!.positions, s!.wins, s!.losses, s!.settled]).toEqual([1, 1, 0, 1]);
    expect(s!.units).toBeCloseTo(100 / 120);
    expect(s!.legs).toEqual({ won: 2, decided: 3, unpaired: 1 });
  });

  it("summarizes record, units, return and CLV per strategy, in catalog order", () => {
    const s = summarize(
      straightBook([
        row({ strategy: "F2", result: "win", clv: 0.5 }),
        row({ strategy: "F1", result: "loss", clv: -0.5 }),
        row({ strategy: "F1", result: "win", clv: 1.5 }),
        row({ strategy: "F1" }),
      ]),
    );
    expect(s.map((x) => x.info.id)).toEqual(["F1", "F2"]);
    const f1 = s[0]!;
    expect([f1.positions, f1.open, f1.wins, f1.losses, f1.settled]).toEqual([3, 1, 1, 1, 2]);
    expect(f1.units).toBeCloseTo(100 / 110 - 1);
    expect(f1.roi).toBeCloseTo((100 / 110 - 1) / 2);
    expect(f1.meanClv).toBe(0.5);
  });

  it("builds a cumulative curve by day, starting each strategy at its first settlement", () => {
    const { points, strategies } = equityByDay(
      straightBook([
        row({ strategy: "F1", result: "win", kickoffUtc: "2026-10-18T17:00:00Z" }),
        row({ strategy: "F2", result: "loss", kickoffUtc: "2026-10-25T17:00:00Z" }),
        row({ strategy: "F1", result: "loss", kickoffUtc: "2026-10-26T00:20:00Z" }), // Sunday night
      ]),
      "America/Phoenix",
    );
    expect(strategies).toEqual(["F1", "F2"]);
    expect(points).toEqual([
      { day: "2026-10-18", F1: 0.91, F2: null },
      { day: "2026-10-25", F1: -0.09, F2: -1 },
    ]);
  });

  it("knows every pre-registered strategy", () => {
    expect(STRATEGIES.map((s) => s.id)).toEqual([
      "wong-V0",
      "wong-V1",
      "wong-V2",
      "wong-model",
      "model-edge-open-3",
      "model-edge-open-5",
      "model-edge-open-prop",
      "rain-under",
      "F1",
      "F2",
      "F3",
      "F4",
      "F5",
      "F6",
      "F7",
      "F8",
      "F9",
      "F10",
    ]);
    expect(strategyInfo("unknown").label).toBe("unknown");
    // Only systems that passed on history reach the owner's "This week".
    const trial = onTrial(STRATEGIES.map((s) => ({ strategy: s.id })));
    expect(trial).toEqual([{ strategy: "rain-under" }]);
    expect(strategyInfo("rain-under").evidence).toBe(2);
  });

  it("counts live positions placed within 12 hours of their quote, and every reconstructed one (ADR-089)", () => {
    expect(
      evaluable(
        row({ quoteObservedAt: "2026-12-21T00:00:00.000Z", placedAt: "2026-12-21T06:00:00.000Z" }),
      ),
    ).toBe(true);
    expect(
      evaluable(
        row({ quoteObservedAt: "2026-12-09T03:40:00.000Z", placedAt: "2026-12-21T05:00:00.000Z" }),
      ),
    ).toBe(false);
    expect(
      evaluable({
        mode: "reconstructed",
        placedAt: "2026-10-21T00:00:00Z",
        quoteObservedAt: "2026-09-10T12:00:00Z",
      }),
    ).toBe(true);
  });
});
