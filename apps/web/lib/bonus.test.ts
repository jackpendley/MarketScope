import {
  meetsMinimum,
  type Market,
  type NormalizedQuote,
  type Selection,
} from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import {
  alonePlans,
  bonusForm,
  bonusPlans,
  expectedAlone,
  hedge,
  parseMinimum,
  parseOffer,
  typedPlan,
  type BonusOffer,
} from "./bonus";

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
    expect(typedPlan(bonusForm({}), offer())).toBeNull();
    expect(typedPlan(bonusForm({ price: "+300" }), offer())).toMatchObject({ ok: false });
    const typed = typedPlan(bonusForm({ price: "+300", hedgePrice: "-400" }), offer());
    expect(typed).toMatchObject({ ok: true });
    if (typed?.ok) expect(typed.value.profit).toBeCloseTo(60, 10);
  });
});

describe("with no hedge", () => {
  it("values each type of offer at a fair chance", () => {
    // A 50% boost on a fair coin flip at +100: wins 150 or loses 100.
    expect(expectedAlone(offer({ type: "boost" }), 2, 0.5)).toBeCloseTo(25, 10);
    expect(expectedAlone(offer(), 4, 0.25)).toBeCloseTo(75, 10);
    expect(expectedAlone(offer({ type: "refund" }), 2, 0.5)).toBeCloseTo(32.5, 10);
    expect(expectedAlone(offer({ type: "special" }), 2.5, 0.4)).toBeCloseTo(0, 10);
  });

  const at = { bookmakerUpdatedAt: "2026-12-24T11:58:00.000Z" };
  const quotes = [
    q("pinnacle", "AWAY", 290, at),
    q("pinnacle", "HOME", -340, at),
    q("draftkings", "AWAY", 270, at),
    q("draftkings", "HOME", -350, at),
    q("draftkings", "AWAY", -110, { market: "spreads", point: 7.5, ...at }),
    q("pinnacle", "AWAY", -110, { market: "spreads", point: 7, ...at }),
    q("pinnacle", "HOME", -110, { market: "spreads", point: -7, ...at }),
  ];

  it("ranks only prices Pinnacle posts at the same line, best first", () => {
    const plans = alonePlans(quotes, offer({ type: "boost" }), "draftkings");
    expect(plans.map((p) => [p.market, p.side.selection])).toEqual([
      ["h2h", "AWAY"],
      ["h2h", "HOME"],
    ]);
    const [away] = plans;
    expect(away!.chance).toBeGreaterThan(0.23);
    expect(away!.chance).toBeLessThan(0.26);
    expect(away!.win).toBeCloseTo(405, 10);
    expect(away!.expected).toBeCloseTo(away!.chance * 405 - (1 - away!.chance) * 100, 10);
    expect(alonePlans(quotes, offer(), "fanduel")).toEqual([]);
  });

  it("leaves out a Pinnacle price over an hour old", () => {
    const old = quotes.map((x) =>
      x.bookmakerKey === "pinnacle" ? { ...x, bookmakerUpdatedAt: "2026-12-24T10:30:00.000Z" } : x,
    );
    expect(alonePlans(old, offer(), "draftkings")).toEqual([]);
  });

  it("applies an offer's minimum odds", () => {
    expect([-250, -200, -110, 150].map((x) => meetsMinimum(x, -200))).toEqual([
      false,
      true,
      true,
      true,
    ]);
    expect(meetsMinimum(-110, 100)).toBe(false);
    expect(meetsMinimum(-1000, null)).toBe(true);
    expect(parseMinimum(bonusForm({ minOdds: "-200" }))).toEqual({ ok: true, value: -200 });
    expect(parseMinimum(bonusForm({}))).toEqual({ ok: true, value: null });
    expect(parseMinimum(bonusForm({ minOdds: "50" })).ok).toBe(false);
  });

  it("values a boosted price from the normal prices, never from the boost itself", () => {
    const special = offer({ type: "special" });
    const form = { type: "special", price: "+150", hedgePrice: "-120" };
    const full = typedPlan(bonusForm({ ...form, regular: "+100" }), special);
    if (!full?.ok) throw new Error("expected a result");
    expect(full.value.chance!).toBeGreaterThan(0.47);
    expect(full.value.chance!).toBeLessThan(0.49);
    expect(full.value.expected!).toBeCloseTo(full.value.chance! * 250 - 100, 10);
    const missing = typedPlan(bonusForm(form), special);
    expect(missing).toMatchObject({ ok: true, value: { chance: null, expected: null } });
  });
});
