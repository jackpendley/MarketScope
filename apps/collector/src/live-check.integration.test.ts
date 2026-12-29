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
import { loadConfig } from "./config";
import { alertMessage, isQuiet, sendDueAlerts } from "./live-alerts";
import { CHECK_COST, checkPrices, LiveCostError, liveRefusal } from "./live-check";
import { ProviderError } from "./providers/the-odds-api/client";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const START = Date.parse("2026-12-27T19:00:00Z"); // noon in Arizona
const KICKOFF = "2026-12-28T01:15:00Z";
const config = loadConfig({}); // the defaults the workflow runs with
const at = (minute: number) => new Date(START + minute * 60_000).toISOString();

type Prices = Record<string, [line: number, home: number, away: number]>;
function client(minute: number, prices: Prices, cost = 3, kickoff = KICKOFF) {
  const now = at(minute);
  const data = [
    {
      id: "synthetic-1",
      sport_key: "americanfootball_nfl",
      commence_time: kickoff,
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
    await check(14, GOOD); // 12 minutes later: one failed check or a hand-over
    await check(27, GOOD);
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
    await db.insert(liveCheckDays).values({ day: today, creditsUsed: 29_998 });
    expect(await liveRefusal(db, config, 4_000_000)).toMatch(/29998 of 30000/);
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
  const body = (send: ReturnType<typeof sender>) =>
    JSON.parse(send.mock.calls[0]![1]).body as string;
  /** Checks every 5 minutes, each followed by the alert step, as the watcher does. Returns when it sent. */
  const replay = async (
    send: ReturnType<typeof sender>,
    from: number,
    to: number,
    prices: Prices | ((minute: number) => Prices),
    kickoff = KICKOFF,
  ) => {
    const sentAt: number[] = [];
    for (let m = from; m <= to; m += 5) {
      const now = typeof prices === "function" ? prices(m) : prices;
      await checkPrices({ db, client: client(m, now, 3, kickoff), config });
      if ((await sendDueAlerts(db, at(m), send)) > 0) sentAt.push(m);
    }
    return sentAt;
  };
  // Worth 3.08% and 2.91% at Pinnacle's fair price.
  const STRONG = { pinnacle: [-3.5, -111, -115], draftkings: [-3.5, 108, -130] } satisfies Prices;
  const NEARLY = { pinnacle: [-3.5, -114, -110], draftkings: [-3.5, 104, -126] } satisfies Prices;

  it("tells the owner once, after fifteen minutes at 3.1%, and never a member", async () => {
    await user("owner", { draftkings: "registered" });
    await user("member", { draftkings: "registered" });
    const send = sender();
    expect(await replay(send, 0, 120, STRONG)).toEqual([15]);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0]![0].endpoint).toBe("https://push.example.test/owner");
    expect(JSON.parse(send.mock.calls[0]![1])).toEqual({
      title: "Price worth checking",
      body: "Hawks -3.5, +108 at DraftKings: about 3.1% better than fair\nEstimate, unproven. Still there at 12:15 PM.",
      url: "/nfl?view=value#three-percent",
    });
    // The same bet at another price or book, even a day later, stays quiet.
    const again = { ...STRONG, draftkings: [-3.5, 109, -131] } satisfies Prices;
    expect(await replay(send, 125, 200, again)).toEqual([]);
    expect(await replay(send, 205, 260, { ...STRONG, fanduel: [-3.5, 110, -132] })).toEqual([]);
  });

  it("counts fifteen minutes to the nearest one, because checks drift by a second", async () => {
    await user("owner", { draftkings: "registered" });
    const send = sender();
    for (const m of [0.02, 5, 10, 15]) await check(m, STRONG);
    expect(await sendDueAlerts(db, at(15), send)).toBe(1);
  });

  it("stays quiet at 2.9%, after ten minutes, on another line and at an exchange", async () => {
    await user("owner", { draftkings: "registered", kalshi: "registered" });
    const send = sender();
    const { pinnacle } = STRONG;
    expect(await replay(send, 0, 60, NEARLY)).toEqual([]);
    expect(await replay(send, 65, 120, (m) => (m <= 75 ? STRONG : PIN))).toEqual([]);
    const offLine: Prices = { pinnacle, draftkings: [-3, 100, -120] };
    expect(await replay(send, 125, 180, offLine)).toEqual([]);
    const spells = await alerts();
    expect(spells.at(-1)).toMatchObject({ point: -3, pinnaclePoint: -3.5, endedAt: null });
    expect(spells.at(-1)!.lastValue).toBeGreaterThan(0.03); // it was the line that kept it quiet
    expect(await replay(send, 185, 240, { pinnacle, kalshi: [-3.5, 108, -130] })).toEqual([]);
    expect(send).not.toHaveBeenCalled();
  });

  it("stays quiet four days out, and speaks if the price is still there at three", async () => {
    await user("owner", { draftkings: "registered" });
    const send = sender();
    const kickoff = at(3 * 24 * 60 + 32); // 3 days away 32 minutes in
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    expect(await replay(send, 0, 60, STRONG, kickoff)).toEqual([35]);
  });

  it("starts the fifteen minutes when an old price first reaches 3% on Pinnacle's line", async () => {
    await user("owner", { draftkings: "registered" });
    const send = sender();
    const { draftkings } = STRONG;
    // Good for half an hour, then Pinnacle moves and leaves the same price worth 3%.
    const before: Prices = { pinnacle: [-3.5, -109, -117], draftkings };
    expect(await replay(send, 0, 60, (m) => (m < 30 ? before : STRONG))).toEqual([45]);
    expect((await alerts()).map((a) => a.endReason)).toEqual(["stronger", null]);
  });

  it("holds an alert through quiet hours and sends it at 7 am if the price is still there", async () => {
    await user("owner", { draftkings: "registered" });
    const kickoff = at(3 * 24 * 60);
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    const send = sender();
    const night = 11 * 60; // 11 pm in Arizona
    expect(await replay(send, night - 10, night + 8 * 60, STRONG, kickoff)).toEqual([night + 480]);
    expect(body(send)).toContain("Still there at 7:00 AM");
  });

  it("forgets a price that went during quiet hours", async () => {
    await user("owner", { draftkings: "registered" });
    const kickoff = at(3 * 24 * 60);
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    const [send, night] = [sender(), 11 * 60];
    const gone = (m: number) => (m < night + 475 ? STRONG : PIN);
    expect(await replay(send, night, night + 540, gone, kickoff)).toEqual([]);
  });

  it("skips books the owner doesn't use, quiet hours, and prices that just went", async () => {
    const id = await user("owner", { fanduel: "registered" });
    const send = sender();
    expect(await replay(send, 0, 20, STRONG)).toEqual([]);
    await replaceUserBooks(db, id, { draftkings: "registered" });
    expect(await replay(send, 25, 25, PIN)).toEqual([]);
    expect(send).not.toHaveBeenCalled();
    expect(["05:59", "06:00", "13:59", "14:00"].map((t) => isQuiet(`2026-12-27T${t}:00Z`))).toEqual(
      [false, true, true, false],
    ); // 10:59 pm, 11 pm, 6:59 am and 7 am in Arizona
  });

  it("forgets a device that unsubscribed, and tries again after other failures", async () => {
    await user("owner", { draftkings: "registered" });
    for (const m of [0, 5, 10, 15]) await check(m, STRONG);
    const send = sender();
    send.mockRejectedValueOnce({ statusCode: 500 });
    expect(await sendDueAlerts(db, at(15), send)).toBe(0);
    expect(await db.select().from(pushSubscriptions)).toHaveLength(1);
    send.mockRejectedValueOnce({ statusCode: 410 });
    expect(await sendDueAlerts(db, at(15), send)).toBe(0);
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
      lastSeenAt: at(0),
    };
    const m = alertMessage([a, a, a, a, a]);
    expect(m.title).toBe("5 prices worth checking");
    expect(m.body.split("\n")).toEqual([
      ...Array(3).fill("Owls at Hawks under 44.5, -102 at Caesars: about 2.1% better than fair"),
      "and 2 more",
      "Estimate, unproven. Still there at 12:00 PM.",
    ]);
  });

  it("lists prices for the page and keeps what the owner saw in the app", async () => {
    for (const m of [0, 1]) await check(m, GOOD);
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
    // However many ended since, a standing one is never cut off by the limit.
    await check(2, { ...GOOD, fanduel: [-3, 103, -124] });
    await check(3, GOOD);
    expect((await listPriceAlerts(db, at(0), 1))[0]).toMatchObject({ id: row!.id, endedAt: null });
  });
});
