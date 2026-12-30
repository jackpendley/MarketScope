import type { PriceAlertRow } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import {
  alertSide,
  alertStatus,
  bySide,
  isStale,
  orderAlerts,
  othersText,
  recordText,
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
  notifiedAt: null,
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
    expect(alertStatus(brief, NOW).text).toBe("Lasted under a minute: no longer worth it");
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

  it("shows one line per side at its best price, and calls it proven only with a tested book", () => {
    const sides = bySide(
      orderAlerts(
        [
          row({ id: 1, bookId: "fanatics", market: "h2h", point: null, lastValue: 0.05 }),
          row({ id: 2, bookId: "draftkings", lastValue: 0.012 }),
          row({ id: 3, bookId: "thescore", americanPrice: 100, lastValue: 0.03 }),
          row({ id: 4, bookId: "betmgm", point: 3, americanPrice: 112, lastValue: 0.02 }),
        ],
        NOW,
      ).there,
    );
    expect(sides.map((s) => [s.row.id, s.proven, s.others.map((o) => o.id)])).toEqual([
      [3, true, [4, 2]],
      [1, false, []],
    ]);
    expect(othersText(sides[0]!, new Set(["draftkings"]))).toBe(
      "Also -105 DraftKings, +3 at +112 BetMGM",
    );
    expect(othersText(sides[1]!, new Set())).toBeNull();
  });

  it("moves on to the next book when the best price was gone in the app", () => {
    const rows = [
      row({ id: 1, bookId: "caesars", lastValue: 0.04, appCheck: "gone" }),
      row({ id: 2, bookId: "betmgm", lastValue: 0.02 }),
    ];
    const [side] = bySide(orderAlerts(rows, NOW).there);
    expect([side!.row.id, side!.others]).toEqual([2, []]);
  });

  it("names each side as that side sees it", () => {
    expect(alertSide(row({}))).toBe("Owls +3.5");
    expect(alertSide(row({ market: "totals", selection: "UNDER", point: 44.5 }))).toBe(
      "Under 44.5",
    );
    expect(alertSide(row({ market: "h2h", selection: "HOME", point: null }))).toBe("Hawks to win");
  });
});

it("calls the checker off after 12 minutes of silence", () => {
  expect(isStale(null, NOW)).toBe(true);
  expect(isStale("2026-12-27T18:49:00Z", NOW)).toBe(false);
  expect(isStale("2026-12-27T18:47:00Z", NOW)).toBe(true);
});

describe("the alerts' own record", () => {
  it("compares the close with the prediction, and says when it is too early", () => {
    const none = { sent: 1, closed: 0, predicted: null, value: null, spread: null };
    expect(recordText(none)).toBe("1 alert sent so far. None has reached kickoff yet.");
    const few = { sent: 6, closed: 4, predicted: 0.016, value: -0.004, spread: 0.05 };
    expect(recordText(few)).toBe(
      "6 alerts sent so far. At the close, 4 averaged −0.4%, against +1.6% predicted. Too few to judge.",
    );
    expect(recordText({ ...few, sent: 110, closed: 100 })).toContain("(−1.4% to +0.6%)");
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
