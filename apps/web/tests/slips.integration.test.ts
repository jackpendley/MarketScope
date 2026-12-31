import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import {
  authUsers,
  boostPriceChecks,
  events,
  liveQuotes,
  nflPlayerValues,
  nflTeams,
  type LiveQuote,
} from "@marketscope/db";
import { openTestDb, resetDatabase } from "@marketscope/db/testing";
import { ProviderError } from "@marketscope/shared/odds-api";
import { BOOST_LIMITS } from "@/lib/server/boosts";
import { checkSlipPrice, slipFromScreenshot } from "@/lib/server/slips";
import type { Slip, SlipReading } from "@/lib/slip";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const NOW = new Date("2027-01-03T17:00:00Z");
const ago = (minutes: number) => new Date(NOW.getTime() - minutes * 60_000).toISOString();
const [HOME, AWAY] = ["Detroit Lions", "Green Bay Packers"];
const rows = () => db.select().from(boostPriceChecks).orderBy(boostPriceChecks.id);

function quotes(minutes = 5): LiveQuote[] {
  const q = (
    bookmakerKey: string,
    market: LiveQuote["market"],
    selection: LiveQuote["selection"],
    point: number | null,
    americanPrice: number,
    win?: number,
  ): LiveQuote => ({
    ...{ bookmakerKey, market, selection, point, americanPrice, bookmakerUpdatedAt: ago(minutes) },
    ...(win !== undefined && { win, push: 0, value: 0 }),
  });
  return [
    q("pinnacle", "h2h", "HOME", null, -150),
    q("pinnacle", "h2h", "AWAY", null, 138),
    q("pinnacle", "spreads", "HOME", -2.5, -105),
    q("pinnacle", "spreads", "AWAY", 2.5, -105),
    q("pinnacle", "totals", "OVER", 45.5, -105),
    q("pinnacle", "totals", "UNDER", 45.5, -105),
    q("draftkings", "spreads", "HOME", -2.5, -110, 0.51),
    q("draftkings", "spreads", "AWAY", 2.5, -110, 0.49),
  ];
}
const show = (list: LiveQuote[], observed: number) =>
  db
    .update(liveQuotes)
    .set({ quotes: list, observedAt: ago(observed) })
    .returning({ id: liveQuotes.eventId });

beforeEach(async () => {
  await resetDatabase(sql);
  await db
    .insert(authUsers)
    .values({ id: "a", name: "a", email: "a@example.test", emailVerified: true });
  await sql`TRUNCATE nfl_teams, nfl_player_values CASCADE`;
  await db.insert(nflTeams).values(
    [
      ["DET", HOME],
      ["GB", AWAY],
    ].map(([abbr, name]) => ({
      ...{ abbr: abbr!, franchise: abbr!, fullName: name!, nickname: name!.split(" ").at(-1)! },
      ...{ oddsApiName: name!, conference: "NFC", division: "NFC North" },
    })),
  );
  const player = (gsisId: string, playerName: string, positionGroup: string, team = "DET") => ({
    ...{ gsisId, playerName, positionGroup, team, season: 2026, kind: "current" },
    ...{ plays: 1, games: 1, pointsPerGame: 0, qualityPerPlay: 0, asOf: ago(60), model: "test" },
  });
  await db
    .insert(nflPlayerValues)
    .values([
      player("1", "Synthetic Passer", "QB"),
      player("2", "Synthetic Receiver", "WR"),
      player("3", "Synthetic Back", "RB"),
      player("4", "Synthetic Twin", "WR"),
      player("5", "Synthetic Twin", "TE", "GB"),
      player("6", "Synthetic Tackle", "OL"),
    ]);
  const [event] = await db
    .insert(events)
    .values({
      ...{ providerEventId: "g1", sportKey: "americanfootball_nfl", season: 2026 },
      ...{ homeTeam: HOME!, awayTeam: AWAY!, commenceTimeUtc: "2027-01-04T18:00:00Z" },
    })
    .returning();
  await db.insert(liveQuotes).values({ eventId: event!.id, observedAt: ago(4), quotes: quotes() });
});

/** Pinnacle on three stats, a perfect half each unless `lines` says otherwise. */
function client(
  over: { left?: number; updated?: number; lines?: Record<string, number[]>; fail?: boolean } = {},
) {
  const { left = 300, updated = 2, fail } = over;
  const lines = { pass: [245.5], rec: [59.5], ...over.lines };
  const answer = (data: unknown, last: number) => ({
    data,
    usage: { requestsLast: last, requestsRemaining: left, requestsUsed: null },
    ...{ httpStatus: 200, durationMs: 1, receivedAt: NOW.toISOString(), attempts: 1 },
  });
  const pair = (player: string, list: number[]) =>
    list.flatMap((point) =>
      ["Over", "Under"].map((name) => ({ name, description: player, price: -110, point })),
    );
  const markets: Record<string, unknown[]> = {
    player_pass_yds: pair("Synthetic Passer", lines.pass!),
    player_reception_yds: pair("Synthetic Receiver", lines.rec!),
    player_anytime_td: ["Yes", "No"].map((name) => ({
      ...{ name, description: "Synthetic Back", price: name === "Yes" ? 120 : -150 },
    })),
  };
  return {
    fetchEvents: vi.fn(async () => answer([], 0)),
    fetchEventOdds: vi.fn(async (r: { markets: readonly string[] }) => {
      if (fail) throw new ProviderError("NETWORK", "GET /x failed", null, true);
      return answer(
        {
          ...{ id: "g1", sport_key: "americanfootball_nfl", home_team: HOME, away_team: AWAY },
          commence_time: "2027-01-04T18:00:00Z",
          bookmakers: [
            {
              ...{ key: "pinnacle", title: "Pinnacle" },
              markets: r.markets.map((key) => ({
                ...{ key, last_update: ago(updated), outcomes: markets[key] },
              })),
            },
          ],
        },
        r.markets.length,
      );
    }),
  };
}

const none = { team: null, player: null, side: null, line: null };
type Leg = Slip["legs"][number];
const PASS: Leg = {
  ...{ ...none, bet: "passing_yards", player: "Synthetic Passer", side: "over", line: 245.5 },
};
const CATCH: Leg = {
  ...{ ...none, bet: "receiving_yards", player: "synthetic receiver", side: "over", line: 59.5 },
};
const SPREAD: Leg = { ...none, bet: "spread", team: "home", line: -2.5 };
const slip = (legs: Slip["legs"], price = 300, over: Partial<Slip> = {}): Slip => ({
  ...{ book: "draftkings", game: "g1", price, boostedPrice: null, stake: 10, legs, ...over },
});
const check = (s: Slip, c = client()) =>
  checkSlipPrice(db, "a", s, { now: NOW, client: c as never });

describe("judging a slip", () => {
  it("knows a passer and his receiver go together, and prices the slip for two credits", async () => {
    const c = client();
    const got = await check(slip([PASS, CATCH], 300), c);
    if (got.status !== "judged") throw new Error(JSON.stringify(got));
    expect(got.chances).toEqual([0.5, 0.5]);
    expect(got.multiplied).toBeCloseTo(0.25);
    expect(got.chance).toBeGreaterThan(0.27);
    expect(got.cautiousChance).toBeLessThan(got.chance);
    expect(got.average).toBeCloseTo(got.chance * 30 - (1 - got.chance) * 10, 6);
    expect(got).toMatchObject({ credits: 2, win: 30, pricedAt: ago(2) });
    expect(c.fetchEventOdds.mock.calls[0]![0]).toMatchObject({
      eventId: "g1",
      bookmakers: ["pinnacle"],
      markets: ["player_pass_yds", "player_reception_yds"],
    });
    expect(await rows()).toMatchObject([{ kind: "prices", creditsUsed: 2, outcome: "ok" }]);
    expect((await rows())[0]!.prices).toBeNull(); // so the boosts keep their own last check
  });

  it("calls it good value only at the cautious estimate, and at the boosted price", async () => {
    const plain = await check(slip([PASS, CATCH], 200));
    expect(plain).toMatchObject({ status: "judged", good: false, price: 200 });
    const boosted = await check(slip([PASS, CATCH], 200, { boostedPrice: 500 }));
    expect(boosted).toMatchObject({ status: "judged", good: true, price: 500, win: 50 });
  });

  it("uses stored prices for game bets, at no cost", async () => {
    const c = client();
    const got = await check(slip([SPREAD, { ...none, bet: "total", side: "over", line: 44.5 }]), c);
    if (got.status !== "judged") throw new Error(JSON.stringify(got));
    expect(got.chances[0]).toBe(0.51); // the slip's book has this exact line
    expect(got.chances[1]).toBeGreaterThan(0.5); // a point easier than Pinnacle's
    expect(got.chances[1]).toBeLessThan(0.56);
    expect(got.credits).toBe(0);
    expect(c.fetchEventOdds).not.toHaveBeenCalled();
    expect(await rows()).toEqual([]);
  });

  it("takes the touchdown correction off a scorer's chance", async () => {
    const got = await check(
      slip([SPREAD, { ...none, bet: "anytime_td", player: "Synthetic Back" }]),
    );
    if (got.status !== "judged") throw new Error(JSON.stringify(got));
    const raw = 100 / 220;
    expect(got.chances[1]).toBeCloseTo(0.96 * (raw - 0.6098 * (raw + 0.6 - 1)), 6);
  });
});

describe("when it can't be judged", () => {
  const td = (player: string) => ({ ...none, bet: "anytime_td", player }) satisfies Leg;
  it.each<[string, Leg[], RegExp]>([
    ["two scorers", [td("Synthetic Back"), td("Synthetic Receiver")], /wasn't good enough/],
    [
      "four bets",
      [PASS, CATCH, SPREAD, { ...none, bet: "total", side: "over", line: 45.5 }],
      /4 bets in one game/,
    ],
    ["another kind of bet", [PASS, { ...none, bet: "other" }], /never measured/],
    ["an unknown player", [PASS, { ...CATCH, player: "Nobody Known" }], /Nobody Known/],
    ["a lineman", [PASS, { ...CATCH, player: "Synthetic Tackle" }], /Synthetic Tackle/],
    ["two players with one name", [PASS, { ...CATCH, player: "Synthetic Twin" }], /Two players/],
    ["a line that can tie", [PASS, { ...SPREAD, line: -3 }], /can push/],
    [
      "team points",
      [PASS, { ...none, bet: "team_points", team: "home", side: "over", line: 24.5 }],
      /no fair price for team points/,
    ],
    ["a spread far from Pinnacle's", [PASS, { ...SPREAD, line: -9.5 }], /too far to judge/],
  ])("says why, before spending anything: %s", async (_, legs, reason) => {
    const c = client();
    const got = await check(slip(legs), c);
    expect(got).toMatchObject({ status: "cannot", credits: 0 });
    expect((got as { reason: string }).reason).toMatch(reason);
    expect(c.fetchEventOdds).not.toHaveBeenCalled();
    expect(await rows()).toEqual([]);
  });

  it("needs Pinnacle's own line, updated lately", async () => {
    const reason = async (c: ReturnType<typeof client>) => {
      const got = await check(slip([PASS, CATCH]), c);
      expect(got.status).toBe("cannot");
      return (got as { reason: string }).reason;
    };
    expect(await reason(client({ lines: { rec: [62.5] } }))).toMatch(/62.5, not 59.5/);
    expect(await reason(client({ lines: { rec: [] } }))).toMatch(/doesn't post both sides/);
    expect(await reason(client({ updated: 25 }))).toMatch(/too old/);
  });

  it("never uses a stored price older than 30 minutes, or a game that started", async () => {
    const legs: Leg[] = [SPREAD, { ...none, bet: "total", side: "over", line: 45.5 }];
    await show(quotes(32), 31);
    expect(await check(slip(legs))).toMatchObject({
      status: "cannot",
      reason: expect.stringMatching(/30 minutes/),
    });
    await db.update(events).set({ commenceTimeUtc: ago(1) });
    expect(await check(slip(legs))).toMatchObject({ status: "cannot" });
  });
});

describe("its credits", () => {
  it("never pass the month's limit or go under what the key must keep", async () => {
    const low = client({ left: BOOST_LIMITS.creditsKept + 1 });
    expect(await check(slip([PASS, CATCH]), low)).toMatchObject({ status: "failed" });
    expect(low.fetchEventOdds).not.toHaveBeenCalled();
    expect(await rows()).toMatchObject([{ creditsUsed: 0, outcome: "failed" }]);

    await db.insert(boostPriceChecks).values({
      ...{ userId: "a", kind: "prices", creditsUsed: BOOST_LIMITS.creditsPerMonth - 1 },
    });
    const c = client();
    expect(await check(slip([PASS, CATCH]), c)).toMatchObject({
      status: "failed",
      reason: expect.stringMatching(/used up/),
    });
    expect(c.fetchEvents).not.toHaveBeenCalled();
  });

  it("counts a request that failed as spent", async () => {
    expect(await check(slip([PASS, CATCH]), client({ fail: true }))).toMatchObject({
      status: "failed",
    });
    expect(await rows()).toMatchObject([{ creditsUsed: 2, outcome: "failed" }]);
  });
});

describe("a slip's picture", () => {
  const reading: SlipReading = {
    ...{ book: "fanduel", sameGame: true, teams: ["Lions", "Packers"], price: 300 },
    ...{ boostedPrice: null, stake: null, legs: [{ ...none, bet: "moneyline", team: "Lions" }] },
  };
  const read = (r: SlipReading) =>
    slipFromScreenshot(db, "a", new Uint8Array([0xff, 0xd8]), {
      now: NOW,
      read: async () => ({ ok: true, reading: r }),
    });

  it("becomes a form to correct, counted like any screenshot", async () => {
    expect(await read(reading)).toMatchObject({
      ok: true,
      draft: { book: "fanduel", game: "g1", legs: [{ bet: "moneyline", team: "home" }] },
    });
    expect(await rows()).toMatchObject([{ kind: "screenshot", creditsUsed: 0, outcome: "ok" }]);
  });

  it("is refused when its bets are from several games, or there are none", async () => {
    expect(await read({ ...reading, sameGame: false })).toMatchObject({ ok: false });
    expect(await read({ ...reading, legs: [] })).toMatchObject({ ok: false });
  });
});
