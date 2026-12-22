import { randomUUID } from "node:crypto";
import {
  authUsers,
  createDb,
  events,
  liveCheckDays,
  listPriceAlerts,
  lastLiveCheck,
  markPriceAlert,
  priceAlerts,
  pushSubscriptions,
  replaceUserBooks,
  savePushSubscription,
  setAccountRole,
} from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { alertMessage, isQuiet, sendDueAlerts } from "./live-alerts";
import { CHECK_COST, checkPrices, LiveCostError, liveRefusal } from "./live-check";
import { ProviderError } from "./providers/the-odds-api/client";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const START = Date.parse("2026-12-27T19:00:00Z"); // noon in Arizona
const KICKOFF = "2026-12-28T01:15:00Z";
const config = { LIVE_CREDIT_CAP: 400_000, LIVE_MIN_REMAINING: 5_000 };
const at = (minute: number) => new Date(START + minute * 60_000).toISOString();

type Prices = Record<string, [line: number, home: number, away: number]>;
function client(minute: number, prices: Prices, cost = 3) {
  const now = at(minute);
  const data = [
    {
      id: "synthetic-1",
      sport_key: "americanfootball_nfl",
      commence_time: KICKOFF,
      home_team: "Synthetic Hawks",
      away_team: "Synthetic Owls",
      bookmakers: Object.entries(prices).map(([key, [line, home, away]]) => ({
        key,
        title: key,
        markets: [
          {
            key: "spreads",
            last_update: now,
            outcomes: [
              { name: "Synthetic Hawks", price: home, point: line },
              { name: "Synthetic Owls", price: away, point: -line },
            ],
          },
        ],
      })),
    },
  ];
  return {
    fetchEvents: vi.fn(),
    fetchOdds: vi.fn(async () => ({
      data: data as unknown,
      usage: { requestsRemaining: 4_000_000, requestsUsed: 1, requestsLast: cost },
      httpStatus: 200,
      durationMs: 5,
      receivedAt: now,
      attempts: 1,
    })),
  };
}
const check = (minute: number, prices: Prices) =>
  checkPrices({ db, client: client(minute, prices), config });
const PIN = { pinnacle: [-3, -108, -108] } satisfies Prices;
const GOOD = { ...PIN, draftkings: [-3, 105, -125] } satisfies Prices;
const alerts = () => db.select().from(priceAlerts).orderBy(priceAlerts.id);

beforeEach(async () => {
  await resetDatabase(sql);
  await db.insert(events).values({
    providerEventId: "synthetic-1",
    sportKey: "americanfootball_nfl",
    season: 2026,
    homeTeam: "Synthetic Hawks",
    awayTeam: "Synthetic Owls",
    commenceTimeUtc: KICKOFF,
  });
});

describe("the live checker", () => {
  it("records a good price once, how long it stood, and that the book ended it", async () => {
    for (const m of [0, 1, 2]) await check(m, GOOD);
    await check(3, { ...PIN, draftkings: [-3, -108, -112] });
    const rows = await alerts();
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({
      bookId: "draftkings",
      selection: "HOME",
      point: -3,
      americanPrice: 105,
      checks: 3,
      endReason: "price",
    });
    expect(Date.parse(rows[0]!.lastSeenAt)).toBe(Date.parse(at(2)));
    expect(Date.parse(rows[0]!.endedAt!)).toBe(Date.parse(at(3)));
    const [day] = await db.select().from(liveCheckDays);
    expect(day).toMatchObject({ day: "2026-12-27", checks: 4, creditsUsed: 12 });
    expect(Date.parse((await lastLiveCheck(db))!)).toBe(Date.parse(at(3)));
  });

  it("starts a new spell when a still-good price changes, and says when Pinnacle ended one", async () => {
    await check(0, GOOD);
    await check(1, { ...PIN, draftkings: [-3, 108, -130] });
    await check(2, { pinnacle: [-3, 102, -120], draftkings: [-3, 108, -130] });
    expect((await alerts()).map((a) => [a.americanPrice, a.endReason])).toEqual([
      [105, "price"],
      [108, "value"],
    ]);
  });

  it("separates a price that left the feed from one nobody was watching", async () => {
    await check(0, GOOD);
    await check(1, PIN);
    await check(2, GOOD);
    await check(20, GOOD);
    expect((await alerts()).map((a) => a.endReason)).toEqual(["missing", "unwatched", null]);
  });

  it("counts too-good prices as errors, and waits for games the collector hasn't stored", async () => {
    await check(0, { ...PIN, draftkings: [-3, 160, -190] });
    expect(await alerts()).toEqual([]);
    expect((await db.select().from(liveCheckDays))[0]!.errorPrices).toBe(1);
    await sql`UPDATE events SET provider_event_id = 'another'`;
    await check(1, GOOD);
    expect(await alerts()).toEqual([]);
  });

  it("stops at the monthly cap, near the plan's floor, on a free plan, and if a check costs more", async () => {
    expect(await liveRefusal(db, config, 4_000_000)).toBeNull();
    expect(await liveRefusal(db, config, 359)).toMatch(/359 credits remain/);
    expect(await liveRefusal(db, config, null)).toMatch(/didn't say/);
    const today = new Date().toISOString().slice(0, 10);
    await db.insert(liveCheckDays).values({ day: today, creditsUsed: 399_998 });
    expect(await liveRefusal(db, config, 4_000_000)).toMatch(/399998 of 400000/);
    await expect(checkPrices({ db, client: client(0, GOOD, 9), config })).rejects.toThrow(
      LiveCostError,
    );
  });

  it("counts a request that failed without a price at the full cost", async () => {
    const c = client(0, GOOD);
    c.fetchOdds.mockRejectedValueOnce(new ProviderError("NETWORK", "timed out", null, true));
    await expect(checkPrices({ db, client: c, config })).rejects.toThrow("timed out");
    const [day] = await db.select().from(liveCheckDays);
    expect(day).toMatchObject({ checks: 0, failures: 1, creditsUsed: CHECK_COST });
    expect(day!.lastCheckAt).toBeNull();
  });
});

describe("phone alerts", () => {
  const user = async (role: "owner" | "member", books: Record<string, "registered">) => {
    const id = randomUUID();
    await db.insert(authUsers).values({ id, name: role, email: `${id}@example.test` });
    await setAccountRole(db, id, role);
    await replaceUserBooks(db, id, books);
    await savePushSubscription(db, id, {
      endpoint: `https://push.example.test/${role}`,
      p256dh: "k",
      auth: "a",
    });
    return id;
  };
  const sender = () => vi.fn(async (_device: { endpoint: string }, _payload: string) => {});
  const stand = async (from: number, to: number, prices: Prices = GOOD) => {
    for (let m = from; m <= to; m++) await check(m, prices);
  };

  it("tells the owner once, after five minutes, and never a member", async () => {
    await user("owner", { draftkings: "registered" });
    await user("member", { draftkings: "registered" });
    const send = sender();
    await stand(0, 4);
    expect(await sendDueAlerts(db, at(4), send)).toBe(0);
    await stand(5, 5);
    expect(await sendDueAlerts(db, at(5), send)).toBe(1);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0]![0].endpoint).toBe("https://push.example.test/owner");
    expect(JSON.parse(send.mock.calls[0]![1])).toMatchObject({
      title: "Price worth checking",
      body: expect.stringMatching(
        /^Hawks -3, \+105 at DraftKings: about \d\.\d% better than fair$/,
      ),
      url: "/nfl?view=value#live",
    });
    // The same side again within a day, at a new price, stays quiet.
    await stand(6, 12, { ...PIN, draftkings: [-3, 107, -128] });
    expect(await sendDueAlerts(db, at(12), send)).toBe(0);
  });

  it("skips books the owner doesn't use, quiet hours, and prices that just went", async () => {
    const id = await user("owner", { fanduel: "registered" });
    const send = sender();
    await stand(0, 6);
    expect(await sendDueAlerts(db, at(6), send)).toBe(0);
    await replaceUserBooks(db, id, { draftkings: "registered" });
    await check(7, PIN);
    expect(await sendDueAlerts(db, at(7), send)).toBe(0);
    expect(send).not.toHaveBeenCalled();
    expect(["05:59", "06:00", "13:59", "14:00"].map((t) => isQuiet(`2026-12-27T${t}:00Z`))).toEqual(
      [false, true, true, false],
    ); // 10:59 pm, 11 pm, 6:59 am and 7 am in Arizona
  });

  it("forgets a device that unsubscribed, and tries again after other failures", async () => {
    await user("owner", { draftkings: "registered" });
    await stand(0, 5);
    const send = sender();
    send.mockRejectedValueOnce({ statusCode: 500 });
    expect(await sendDueAlerts(db, at(5), send)).toBe(0);
    expect(await db.select().from(pushSubscriptions)).toHaveLength(1);
    send.mockRejectedValueOnce({ statusCode: 410 });
    expect(await sendDueAlerts(db, at(5), send)).toBe(0);
    expect(await db.select().from(pushSubscriptions)).toEqual([]);
  });

  it("groups several prices into one message", () => {
    const a = {
      bookId: "caesars",
      market: "totals" as const,
      selection: "UNDER" as const,
      point: 44.5,
      americanPrice: -102,
      value: 0.021,
      homeTeam: "Synthetic Hawks",
      awayTeam: "Synthetic Owls",
    };
    const m = alertMessage([a, a, a, a, a]);
    expect(m.title).toBe("5 prices worth checking");
    expect(m.body.split("\n")).toEqual([
      ...Array(3).fill("Owls at Hawks under 44.5, -102 at Caesars: about 2.1% better than fair"),
      "and 2 more",
    ]);
  });

  it("lists prices for the page and keeps what the owner saw in the app", async () => {
    await stand(0, 1);
    const [row] = await listPriceAlerts(db, at(0));
    expect(row).toMatchObject({
      homeTeam: "Synthetic Hawks",
      bookId: "draftkings",
      appCheck: null,
    });
    await markPriceAlert(db, row!.id, "gone");
    expect((await listPriceAlerts(db, at(0)))[0]!.appCheck).toBe("gone");
    // A price that is still standing is listed however long ago it started.
    expect(await listPriceAlerts(db, at(500))).toHaveLength(1);
  });
});
