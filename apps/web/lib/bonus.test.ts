import type { Market, NormalizedQuote, Selection } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import { bonusForm, bonusPlans, hedge, parseOffer, typedHedge, type BonusOffer } from "./bonus";

const offer = (over: Partial<BonusOffer> = {}): BonusOffer => ({
  type: "bonus",
  amount: 100,
  conversion: 0.65,
  boost: 0.5,
  ...over,
});
const q = (
  bookmakerKey: string,
  selection: Selection,
  americanPrice: number,
  over: Partial<NormalizedQuote> & { market?: Market } = {},
): NormalizedQuote => ({
  providerEventId: "e",
  bookmakerKey,
  market: "h2h",
  selection,
  point: null,
  americanPrice,
  bookmakerUpdatedAt: null,
  observedAt: "2026-12-24T12:00:00.000Z",
  isLive: false,
  ...over,
});

describe("hedge", () => {
  it("bonus bet: $100 at +300 against −400 locks in $60", () => {
    // Wins 300, less the 240 hedge. Loses nothing, and the hedge pays 240 × 0.25.
    const h = hedge(offer(), 4, 1.25);
    expect(h.hedgeStake).toBeCloseTo(240, 10);
    expect(h.profit).toBeCloseTo(60, 10);
    expect(h.hedgeStake * 0.25).toBeCloseTo(h.profit, 10);
  });

  it("refunded first bet: the same profit whether it wins, or loses and returns a bonus bet", () => {
    const h = hedge(offer({ type: "refund" }), 3, 1.5);
    expect(200 - h.hedgeStake).toBeCloseTo(h.profit, 10);
    expect(-100 + 65 + h.hedgeStake * 0.5).toBeCloseTo(h.profit, 10);
    expect(h.profit).toBeGreaterThan(0);
  });

  it("profit boost: raises the winnings only, and can still lose money", () => {
    const h = hedge(offer({ type: "boost" }), 2, 1.9);
    expect(150 - h.hedgeStake).toBeCloseTo(h.profit, 10);
    expect(-100 + h.hedgeStake * 0.9).toBeCloseTo(h.profit, 10);
    expect(hedge(offer({ type: "boost", boost: 0.01 }), 1.9, 1.9).profit).toBeLessThan(0);
  });
});

describe("bonusPlans", () => {
  const quotes = [
    q("draftkings", "AWAY", 300),
    q("draftkings", "HOME", -380),
    q("fanduel", "HOME", -400),
    q("betmgm", "HOME", -350),
    q("fanduel", "AWAY", 290),
  ];
  const books = new Set(["draftkings", "fanduel", "betmgm"]);

  it("uses the offer's book on one side and the best other book on the other", () => {
    const [best, ...rest] = bonusPlans(quotes, offer(), "draftkings", books);
    expect(best).toMatchObject({
      side: { selection: "AWAY" },
      use: { bookId: "draftkings" },
      against: { bookId: "betmgm" },
    });
    expect(rest.every((p) => p.profit <= best!.profit)).toBe(true);
    expect([best!, ...rest].every((p) => p.against.bookId !== "draftkings")).toBe(true);
  });

  it("never hedges at a different line or an unchosen book", () => {
    const spread = { market: "spreads" as const };
    const crossed = [
      q("draftkings", "AWAY", -110, { ...spread, point: 3.5 }),
      q("fanduel", "HOME", -110, { ...spread, point: -3 }),
    ];
    expect(bonusPlans(crossed, offer(), "draftkings", books)).toEqual([]);
    expect(bonusPlans(quotes, offer(), "draftkings", new Set(["draftkings"]))).toEqual([]);
  });
});

describe("the form", () => {
  it("falls back to defaults and reports bad input", () => {
    expect(bonusForm({ type: "nonsense", book: "bet365" })).toMatchObject({
      type: "bonus",
      book: "draftkings",
    });
    expect(parseOffer(bonusForm({})).ok).toBe(true);
    expect(parseOffer(bonusForm({ amount: "-5" })).ok).toBe(false);
    expect(parseOffer(bonusForm({ type: "boost", boost: "x" })).ok).toBe(false);
  });

  it("works out typed prices, for books without live prices", () => {
    expect(typedHedge(bonusForm({}), offer())).toBeNull();
    expect(typedHedge(bonusForm({ price: "+300" }), offer())).toMatchObject({ ok: false });
    const typed = typedHedge(bonusForm({ price: "+300", hedgePrice: "-400" }), offer());
    expect(typed).toMatchObject({ ok: true });
    if (typed?.ok) expect(typed.value.profit).toBeCloseTo(60, 10);
  });
});
