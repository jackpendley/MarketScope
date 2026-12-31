import { randomUUID } from "node:crypto";
import { betSizes } from "@marketscope/shared";
import {
  authUsers,
  bookmakers,
  createDb,
  currentQuotesForEvents,
  liveGames,
  events,
  alertRecord,
  ingestionRuns,
  liveCheckDays,
  liveSnapshots,
  oddsObservations,
  listPriceAlerts,
  lastLiveCheck,
  markPriceAlert,
  priceAlerts,
  pushSubscriptions,
  replaceUserBooks,
  savePushSubscription,
  saveTimeZone,
  setAccountRole,
  setBankroll,
} from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { loadConfig } from "./config";
import { alertMessage, alertZone, isQuiet, sendDueAlerts } from "./live-alerts";
import {
  CHECK_COST,
  checkPrices,
  LiveCostError,
  liveRefusal,
  loadMemory,
  type LiveMemory,
} from "./live-check";
import { ProviderError } from "./providers/the-odds-api/client";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const START = Date.parse("2026-12-27T19:00:00Z"); // noon in Arizona
const KICKOFF = "2026-12-28T01:15:00Z";
const config = loadConfig({}); // the defaults the workflow runs with
const at = (minute: number) => new Date(START + minute * 60_000).toISOString();

type Prices = Record<string, [line: number, home: number, away: number]>;
function client(minute: number, prices: Prices, cost = CHECK_COST, kickoff = KICKOFF) {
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
let memory: LiveMemory = [];
const check = (minute: number, prices: Prices, kickoff = KICKOFF) =>
  checkPrices({ db, client: client(minute, prices, CHECK_COST, kickoff), config, memory });
const PIN = {
  pinnacle: [-3, -108, -108],
  betonlineag: [-3, -110, -110],
  betrivers: [-3, -110, -110],
} satisfies Prices;
/** DraftKings is 4.9% better than Pinnacle on the home side, and predicted to be worth less. */
const GOOD = { ...PIN, draftkings: [-3, 110, -132] } satisfies Prices;
const alerts = () => db.select().from(priceAlerts).orderBy(priceAlerts.id);

beforeEach(async () => {
  await resetDatabase(sql);
  memory = [];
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
      americanPrice: 110,
      checks: 3,
      endReason: "price",
    });
    expect(Date.parse(rows[0]!.lastSeenAt)).toBe(Date.parse(at(2)));
    expect(Date.parse(rows[0]!.endedAt!)).toBe(Date.parse(at(3)));
    const [day] = await db.select().from(liveCheckDays);
    expect(day).toMatchObject({ day: "2026-12-27", checks: 4, creditsUsed: 24 });
    expect(Date.parse((await lastLiveCheck(db))!)).toBe(Date.parse(at(3)));
  });

  it("starts a new spell when a still-good price changes, and says when Pinnacle ended one", async () => {
    await check(0, GOOD);
    await check(1, { ...PIN, draftkings: [-3, 112, -134] });
    const moved: Prices = { pinnacle: [-3, 106, -124], betonlineag: [-3, 105, -125] };
    await check(2, { ...moved, draftkings: [-3, 112, -134] });
    expect((await alerts()).map((a) => [a.americanPrice, a.endReason])).toEqual([
      [110, "price"],
      [112, "value"],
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
    await db.insert(liveCheckDays).values({ day: today, creditsUsed: 99_995 });
    expect(await liveRefusal(db, config, 4_000_000)).toMatch(/99995 of 100000/);
    await expect(checkPrices({ db, client: client(0, GOOD, 9), config, memory })).rejects.toThrow(
      LiveCostError,
    );
  });

  it("asks for every Arizona book in one six-credit request, and keeps the newest prices for the pages", async () => {
    expect(CHECK_COST).toBe(6);
    const c = client(0, { ...GOOD, williamhill_us: [-3, -110, -110] });
    await checkPrices({ db, client: c, config, memory });
    const asked = (c.fetchOdds.mock.calls[0] as unknown as [{ bookmakers: string[] }])[0];
    expect(asked.bookmakers).toEqual(expect.arrayContaining(["williamhill_us", "fanatics"]));
    const [game] = await db.select({ id: events.id }).from(events);
    const now = async () =>
      (await currentQuotesForEvents(db, [game!.id]))
        .filter((q) => q.selection === "HOME")
        .map((q) => [q.bookmakerKey, q.americanPrice, Date.parse(q.observedAt)])
        .sort();
    const first = Date.parse(at(0));
    expect(await now()).toEqual([
      ["betrivers", -110, first],
      ["draftkings", 110, first],
      ["pinnacle", -108, first],
      ["williamhill_us", -110, first],
    ]);
    // A newer stored snapshot wins; an older one only fills in books the checker didn't return.
    const [run] = await db
      .insert(ingestionRuns)
      .values({
        jobKey: "t",
        provider: "the-odds-api",
        requestType: "live",
        status: "completed",
      })
      .returning({ id: ingestionRuns.id });
    await db
      .insert(bookmakers)
      .values(["ballybet", "draftkings"].map((key) => ({ key, displayName: key })))
      .onConflictDoNothing();
    const observe = (bookmakerKey: string, minute: number) =>
      db.insert(oddsObservations).values({
        ingestionRunId: run!.id,
        eventId: game!.id,
        bookmakerKey,
        marketType: "spreads",
        selection: "HOME",
        point: -3,
        americanPrice: -101,
        observedAt: at(minute),
        isLive: false,
        source: "the-odds-api",
      });
    await observe("ballybet", -60);
    await observe("draftkings", -60);
    expect((await now()).slice(0, 3)).toEqual([
      ["ballybet", -101, Date.parse(at(-60))],
      ["betrivers", -110, first],
      ["draftkings", 110, first],
    ]);
    await observe("draftkings", 10);
    expect(await now()).toEqual([
      ["ballybet", -101, Date.parse(at(-60))],
      ["draftkings", -101, Date.parse(at(10))],
    ]);
  });

  it("stores what each price is worth for the owner's parlays, and keeps it off the pages' own quotes", async () => {
    await check(0, { ...GOOD, bovada: [-3, -110, -110] });
    const [game] = await liveGames(db, at(0));
    const home = (feed: string) =>
      game!.quotes.find((q) => q.bookmakerKey === feed && q.selection === "HOME")!;
    const { value, win, push } = home("draftkings");
    expect(value).toBeGreaterThan(0);
    expect(win! * 2.1 + push! - 1).toBeCloseTo(value!, 5);
    expect(home("betrivers").value).toBeLessThan(0);
    expect(home("pinnacle")).not.toHaveProperty("value"); // no one here can bet there
    const [event] = await db.select({ id: events.id }).from(events);
    for (const q of await currentQuotesForEvents(db, [event!.id]))
      expect(Object.keys(q)).not.toEqual(expect.arrayContaining(["value"]));
    expect(await liveGames(db, KICKOFF)).toEqual([]);
  });

  it("counts a request that failed without a price at the full cost", async () => {
    const c = client(0, GOOD);
    c.fetchOdds.mockRejectedValueOnce(new ProviderError("NETWORK", "timed out", null, true));
    await expect(checkPrices({ db, client: c, config, memory })).rejects.toThrow("timed out");
    const [day] = await db.select().from(liveCheckDays);
    expect(day).toMatchObject({ checks: 0, failures: 1, creditsUsed: CHECK_COST });
    expect(day!.lastCheckAt).toBeNull();
  });

  it("remembers a check every 5 minutes for 30 hours, across restarts", async () => {
    for (const m of [0, 1, 4, 5, 6, 10]) await check(m, GOOD);
    expect(memory.map((c) => Date.parse(c.at))).toEqual([0, 5, 10].map((m) => Date.parse(at(m))));
    const stored = await loadMemory(db, at(11));
    expect(stored.map((c) => c.games)).toEqual(memory.map((c) => c.games));
    const [game] = Object.values(memory[0]!.games);
    expect(game!.spreads).toMatchObject({ line: -3, p: 0.5 });
    expect(Object.keys(game!.spreads!.own).sort()).toEqual([
      "betonlineag",
      "betrivers",
      "draftkings",
    ]);
    await check(1811, GOOD, at(3000));
    expect(memory.map((c) => Date.parse(c.at))).toEqual([Date.parse(at(1811))]);
    expect(await db.select().from(liveSnapshots)).toHaveLength(1);
  });

  it("values the same prices lower when Pinnacle has just come down to them", async () => {
    await check(0, GOOD);
    const steady = (await alerts())[0]!.firstValue;
    memory.length = 0;
    await check(20, { ...PIN, pinnacle: [-3, 102, -118], draftkings: [-3, -108, -112] });
    await check(35, GOOD);
    const moved = (await alerts()).at(-1)!;
    expect(moved.firstSeenAt).not.toBe((await alerts())[0]!.firstSeenAt);
    expect(moved.firstValue).not.toBeCloseTo(steady, 4);
  });

  it("scores each price at Pinnacle's last price before kickoff, but not in the last 15 minutes", async () => {
    await check(0, GOOD);
    const kick = (Date.parse(KICKOFF) - START) / 60_000;
    await check(kick - 40, { ...PIN, pinnacle: [-3, -108, -108] });
    await check(kick - 16, { ...PIN, pinnacle: [-3.5, -108, -108] });
    await check(kick - 10, PIN);
    const [row] = await alerts();
    expect(Date.parse(row!.closeAt!)).toBe(Date.parse(at(kick - 16)));
    expect(row!.closePinnaclePoint).toBe(-3.5);
    expect(row!.closeValue).toBeGreaterThan(0.08); // +110 on −3 when Pinnacle has −3.5 at even chances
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
      await check(m, typeof prices === "function" ? prices(m) : prices, kickoff);
      if ((await sendDueAlerts(db, at(m), send)) > 0) sentAt.push(m);
    }
    return sentAt;
  };

  it("tells the owner once, at the first check that sees it, and never a member", async () => {
    await user("owner", { draftkings: "registered" });
    await user("member", { draftkings: "registered" });
    const send = sender();
    expect(await replay(send, 0, 60, GOOD)).toEqual([0]);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0]![0].endpoint).toBe("https://push.example.test/owner");
    const message = JSON.parse(send.mock.calls[0]![1]);
    expect(message).toMatchObject({
      title: "Price worth checking",
      url: "/nfl?view=value#real-value",
    });
    expect(message.body).toMatch(
      /^Hawks -3, \+110 at DraftKings: worth about \+\d\.\d%, nothing at \+10\d\nEstimate\. Seen at 12:00 PM MST: check the app's price first\.$/,
    );
    // The same bet at another price or book stays quiet.
    expect(await replay(send, 65, 90, { ...PIN, draftkings: [-3, 112, -134] })).toEqual([]);
    expect(await replay(send, 95, 120, { ...GOOD, fanduel: [-3, 113, -135] })).toEqual([]);
  });

  it("alerts on another line than Pinnacle's too", async () => {
    await user("owner", { draftkings: "registered" });
    const send = sender();
    expect(await replay(send, 0, 0, { ...PIN, draftkings: [-2.5, -102, -118] })).toEqual([0]);
    expect(body(send)).toContain("Hawks -2.5, -102 at DraftKings");
  });

  it("names a better price at an untested book only once a tested book has the side", async () => {
    await user("owner", { thescore: "registered" });
    const send = sender();
    const better = { espnbet: [-3, 114, -136] } satisfies Prices;
    expect(await replay(send, 0, 5, { ...PIN, ...better })).toEqual([]);
    expect(await replay(send, 10, 15, { ...GOOD, ...better })).toEqual([10]);
    expect(body(send)).toContain("Hawks -3, +114 at theScore Bet");
  });

  it("stays quiet at books the owner hasn't marked, and at books the rule wasn't tested on", async () => {
    await user("owner", { fanduel: "registered", betrivers: "registered" });
    const send = sender();
    expect(await replay(send, 0, 20, GOOD)).toEqual([]);
    expect(await replay(send, 25, 40, { ...PIN, betrivers: [-3, 110, -132] })).toEqual([]);
    expect(send).not.toHaveBeenCalled();
  });

  it("stays quiet four days out, and speaks as soon as kickoff is three days away", async () => {
    await user("owner", { draftkings: "registered" });
    const send = sender();
    const kickoff = at(3 * 24 * 60 + 32); // 3 days away 32 minutes in
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    expect(await replay(send, 0, 60, GOOD, kickoff)).toEqual([35]);
  });

  it("holds an alert through quiet hours, and sends it at 4 am only if the price is still there", async () => {
    await user("owner", { draftkings: "registered" });
    const kickoff = at(3 * 24 * 60);
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    const [gone, kept, night] = [sender(), sender(), 12 * 60]; // midnight in Arizona
    const prices = (m: number) => (m < night + 235 ? GOOD : PIN);
    expect(await replay(gone, night, night + 250, prices, kickoff)).toEqual([]);
    const next = night + 24 * 60;
    expect(await replay(kept, next, next + 250, GOOD, kickoff)).toEqual([next + 240]);
    expect(body(kept)).toContain("Seen at 4:00 AM MST");
    expect(
      ["06:59", "07:00", "10:59", "11:00", "19:00"].map((t) =>
        isQuiet(`2026-12-27T${t}:00Z`, alertZone(null)),
      ),
    ).toEqual([false, true, true, false, false]); // 11:59 pm, midnight, 3:59 am, 4 am and noon in Arizona
  });

  it("keeps the quiet hours of wherever the owner last opened the site", async () => {
    const id = await user("owner", { draftkings: "registered" });
    await saveTimeZone(db, id, "America/New_York");
    const send = sender();
    // 10 pm in Arizona is midnight in New York; 2 am in Arizona is 4 am there.
    const evening = 10 * 60;
    const kickoff = at(3 * 24 * 60);
    await sql`UPDATE events SET commence_time_utc = ${kickoff}`;
    expect(await replay(send, evening, evening + 245, GOOD, kickoff)).toEqual([evening + 240]);
    expect(body(send)).toContain("Seen at 4:00 AM EST");
  });

  it("falls back to Arizona when the saved zone is missing or unusable", () => {
    expect([null, "Nowhere/Land", "Europe/London"].map(alertZone)).toEqual([
      "America/Phoenix",
      "America/Phoenix",
      "Europe/London",
    ]);
    // 2 am in London, in winter and in summer.
    expect(isQuiet("2026-12-27T02:00:00Z", "Europe/London")).toBe(true);
    expect(isQuiet("2026-07-27T03:30:00Z", "Europe/London")).toBe(false);
  });

  it("forgets a device that unsubscribed, and tries again after other failures", async () => {
    await user("owner", { draftkings: "registered" });
    await check(0, GOOD);
    const send = sender();
    send.mockRejectedValueOnce({ statusCode: 500 });
    expect(await sendDueAlerts(db, at(0), send)).toBe(0);
    expect(await db.select().from(pushSubscriptions)).toHaveLength(1);
    send.mockRejectedValueOnce({ statusCode: 410 });
    expect(await sendDueAlerts(db, at(0), send)).toBe(0);
    expect(await db.select().from(pushSubscriptions)).toEqual([]);
  });

  it("groups several prices into one message", () => {
    const a = {
      bookId: "caesars",
      market: "totals" as const,
      selection: "UNDER" as const,
      point: 44.5,
      americanPrice: 100,
      value: 0.021,
      fairProbability: 0.5,
      homeTeam: "Synthetic Hawks",
      awayTeam: "Synthetic Owls",
      lastSeenAt: at(0),
      betSize: null,
    };
    const m = alertMessage([a, a, a, a, a], "America/Phoenix");
    expect(m.title).toBe("5 prices worth checking");
    expect(m.body.split("\n")).toEqual([
      ...Array(3).fill(
        "Owls at Hawks under 44.5, +100 at Caesars: worth about +2.1%, nothing at -104",
      ),
      "and 2 more",
      "Estimate. Seen at 12:00 PM MST: check the app's price first.",
    ]);
  });

  it("names a bet size once the owner has a bankroll", async () => {
    const id = await user("owner", { draftkings: "registered" });
    await setBankroll(db, id, 10_000);
    const send = sender();
    await replay(send, 0, 0, GOOD);
    const [row] = await listPriceAlerts(db, at(0));
    const [dollars] = betSizes(10_000, [{ ...row!, value: row!.lastValue }]);
    expect(dollars).toBeGreaterThan(0);
    expect(body(send)).toContain(`. Bet size: $${dollars}\n`);
  });

  it("lists prices for the page, keeps what the owner saw, and averages how alerts closed", async () => {
    await user("owner", { draftkings: "registered" });
    await replay(sender(), 0, 0, GOOD);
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
    expect(await alertRecord(db)).toMatchObject({ sent: 1, closed: 0, value: null });
    await db.update(priceAlerts).set({ closeValue: 0.01 });
    expect(await alertRecord(db)).toMatchObject({ sent: 1, closed: 1, value: 0.01 });
  });
});
