import type { PriceAlertRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import {
  alertSide,
  alertStatus,
  isStale,
  orderAlerts,
  priceKind,
  topLive,
  topStored,
} from "./live-prices";
import { pushSubscriptionSchema } from "./push-form";

const NOW = new Date("2026-12-27T19:00:00Z");
const row = (over: Partial<PriceAlertRow>): PriceAlertRow => ({
  id: 1,
  eventId: "e",
  homeTeam: "Synthetic Hawks",
  awayTeam: "Synthetic Owls",
  kickoff: "2026-12-28T01:15:00Z",
  bookId: "draftkings",
  market: "spreads",
  selection: "AWAY",
  point: 3.5,
  americanPrice: -105,
  pinnaclePoint: 3,
  fairProbability: 0.52,
  firstValue: 0.02,
  lastValue: 0.02,
  firstSeenAt: "2026-12-27T18:47:00Z",
  lastSeenAt: "2026-12-27T18:59:30Z",
  endedAt: null,
  endReason: null,
  appCheck: null,
  ...over,
});

describe("live prices", () => {
  it("never calls a price standing once the checks have stopped", () => {
    expect(alertStatus(row({}), NOW)).toEqual({ status: "there", text: "Standing for 13m" });
    expect(alertStatus(row({}), new Date("2026-12-27T22:00:00Z"))).toEqual({
      status: "unknown",
      text: "Not checked for 3h",
    });
  });

  it("says how long a price lasted and what ended it", () => {
    const gone = row({ endedAt: "2026-12-27T19:00:00Z", endReason: "price" });
    expect(alertStatus(gone, NOW).text).toBe("Lasted 13m: the book moved");
    const brief = row({ ...gone, lastSeenAt: gone.firstSeenAt, endReason: "value" });
    expect(alertStatus(brief, NOW).text).toBe("Lasted under a minute: no longer better");
  });

  it("puts standing prices first, best first", () => {
    const rows = [
      row({ id: 1, endedAt: "2026-12-27T19:00:00Z", endReason: "missing" }),
      row({ id: 2, lastValue: 0.012 }),
      row({ id: 3, lastValue: 0.04 }),
    ];
    const { there, earlier } = orderAlerts(rows, NOW);
    expect(there.map((x) => x.row.id)).toEqual([3, 2]);
    expect(earlier.map((x) => x.row.id)).toEqual([1]);
  });

  it("names each side as that side sees it", () => {
    expect(alertSide(row({}))).toBe("Owls +3.5");
    expect(alertSide(row({ market: "totals", selection: "UNDER", point: 44.5 }))).toBe(
      "Under 44.5",
    );
    expect(alertSide(row({ market: "h2h", selection: "HOME", point: null }))).toBe("Hawks to win");
  });
});

describe("prices 3% and up", () => {
  const MINE = new Set(["draftkings", "fanduel"]);
  const strong = { lastValue: 0.031, point: 3, firstSeenAt: "2026-12-27T18:44:30Z" };

  it("lists the owner's books from 3%, the alert's kind first", () => {
    const rows = [
      row({ id: 1, lastValue: 0.029, point: 3 }),
      row({ ...strong, id: 2, lastValue: 0.05, point: 3.5 }),
      row({ ...strong, id: 3 }),
      row({ ...strong, id: 4, bookId: "ballybet" }),
      row({ ...strong, id: 5, endedAt: "2026-12-27T19:00:00Z", endReason: "price" }),
      row({ ...strong, id: 6, lastSeenAt: "2026-12-27T18:40:00Z" }), // not checked for 20 minutes
    ];
    const top = topLive(rows, MINE, NOW);
    expect(top.map((p) => p.value)).toEqual([0.031, 0.05]);
    expect(top.map((p) => priceKind(p))).toEqual(["Strongest kind", "Different line"]);
    const far = row({ ...strong, point: 3.5, kickoff: "2027-01-02T18:00:00Z" });
    expect(priceKind({ ...far, value: 0.03 })).toBe("Different line, Early");
  });

  it("falls back to each game's newest stored prices, and never says they lasted", () => {
    const at = "2026-12-27T16:00:00Z";
    const q = (book: string, side: "HOME" | "AWAY", price: number, observedAt = at) => ({
      providerEventId: "e",
      bookmakerKey: book,
      market: "h2h" as const,
      selection: side,
      point: null,
      americanPrice: price,
      bookmakerUpdatedAt: observedAt,
      observedAt,
      isLive: false,
    });
    const pinnacle = [q("pinnacle", "HOME", -108), q("pinnacle", "AWAY", -108)];
    const game = {
      id: "g",
      homeTeam: "Synthetic Hawks",
      awayTeam: "Synthetic Owls",
      commenceTime: "2026-12-28T01:15:00Z",
    };
    const quotes = [
      ...pinnacle,
      q("fanduel", "HOME", 107),
      q("fanduel", "AWAY", -130),
      q("kalshi", "HOME", 108),
      q("kalshi", "AWAY", -130),
      q("draftkings", "HOME", 108, "2026-12-27T10:00:00Z"), // an older snapshot
      q("draftkings", "AWAY", -130, "2026-12-27T10:00:00Z"),
    ];
    const top = topStored([{ game, quotes }], new Set([...MINE, "kalshi"]));
    expect(top).toHaveLength(1);
    expect(top[0]).toMatchObject({ bookId: "fanduel", americanPrice: 107, lastSeenAt: at });
    expect(priceKind(top[0]!, true)).toBe("Exact line, under 3 days");
  });

  it("calls the checker off after 12 minutes of silence", () => {
    expect(isStale(null, NOW)).toBe(true);
    expect(isStale("2026-12-27T18:49:00Z", NOW)).toBe(false);
    expect(isStale("2026-12-27T18:47:00Z", NOW)).toBe(true);
  });
});

describe("push subscriptions", () => {
  const keys = { p256dh: "BNc_abc-123", auth: "tBHI_x-1" };
  it("accepts a browser's subscription and nothing that points elsewhere", () => {
    const ok = { endpoint: "https://web.push.apple.com/QAbc", expirationTime: null, keys };
    expect(pushSubscriptionSchema.parse(ok)).toEqual({ endpoint: ok.endpoint, keys });
    for (const endpoint of [
      "http://web.push.apple.com/x",
      "https://localhost/x",
      "https://10.0.0.1/x",
    ])
      expect(pushSubscriptionSchema.safeParse({ ...ok, endpoint }).success).toBe(false);
    expect(pushSubscriptionSchema.safeParse({ ...ok, keys: { p256dh: "a b" } }).success).toBe(
      false,
    );
  });
});
