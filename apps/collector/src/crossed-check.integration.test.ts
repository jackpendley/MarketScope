import {
  createDb,
  crossedChecks,
  crossedPrices,
  events,
  lastCrossedCheck,
  listCrossedPrices,
  liveCheckDays,
} from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { loadConfig } from "./config";
import { checkCrossed, CROSSED_COST, CrossedCostError } from "./crossed-check";
import { ProviderError } from "./providers/the-odds-api/client";

// Synthetic teams, players and prices.
const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const KICKOFF = "2026-12-27T18:00:00.000Z";
const before = (minutes: number) => new Date(Date.parse(KICKOFF) - minutes * 60_000).toISOString();
const config = loadConfig({}); // the defaults the workflow runs with
const game = (id = "synthetic-1", commence_time = KICKOFF) => ({
  id,
  sport_key: "americanfootball_nfl",
  commence_time,
  home_team: `Synthetic Hawks ${id}`,
  away_team: `Synthetic Owls ${id}`,
});
type Game = ReturnType<typeof game>;

/** Over 4.5 receptions at DraftKings and FanDuel against Pinnacle's under. A null leaves the book out. */
interface Prices {
  draftkings?: number | null;
  fanduel?: number | null;
  under?: number;
  fanduelUnder?: number;
}
function answer(g: Game, p: Prices, at: string) {
  const markets = (over: number | null | undefined, under?: number) => [
    {
      key: "player_receptions",
      last_update: at,
      outcomes: [
        { name: "Over", price: 0, point: 1.5, description: "Synthetic Player" }, // unusable
        ...(over == null
          ? []
          : [{ name: "Over", price: over, point: 4.5, description: "Synthetic Player" }]),
        ...(under === undefined
          ? []
          : [{ name: "Under", price: under, point: 4.5, description: "Synthetic Player" }]),
      ],
    },
  ];
  return {
    ...g,
    bookmakers: [
      { key: "pinnacle", markets: markets(-125, p.under ?? 100) },
      { key: "draftkings", markets: markets(p.draftkings) },
      { key: "fanduel", markets: markets(p.fanduel, p.fanduelUnder) },
    ],
  };
}
const usage = (last: number | null, remaining: number | null = 4_000_000) => ({
  requestsRemaining: remaining,
  requestsUsed: 1,
  requestsLast: last,
});

function look(
  minutes: number,
  prices: Prices,
  { games = [game()], cost = 5, left = 4_000_000 as number | null, cap = 40_000, limit = 99 } = {},
) {
  const now = before(minutes);
  const client = {
    fetchEvents: vi.fn(async () => ({
      data: games,
      usage: usage(0, left),
      httpStatus: 200,
      durationMs: 5,
      receivedAt: now,
      attempts: 1,
    })),
    fetchEventOdds: vi.fn(async ({ eventId }: { eventId: string }) => ({
      data: answer(
        games.find((g) => g.id === eventId)!,
        prices,
        now,
      ) as unknown,
      usage: usage(cost, left),
      httpStatus: 200,
      durationMs: 5,
      receivedAt: now,
      attempts: 1,
    })),
  };
  const deps = {
    db,
    client,
    config: { ...config, CROSSED_CREDIT_CAP: cap },
    now: () => Date.parse(now),
  };
  return { client, run: () => checkCrossed(deps, limit) };
}
const rows = () => db.select().from(crossedPrices).orderBy(crossedPrices.id);
const checks = () => db.select().from(crossedChecks).orderBy(crossedChecks.checkedAt);
const ms = (t: string) => new Date(t).toISOString();
const shown = (minutes: number) =>
  listCrossedPrices(db, before(minutes), before(minutes + 20)).then((all) =>
    all.map((r) => [r.bookId, r.americanPrice, ms(r.firstSeenAt)]),
  );

async function store(...games: Game[]) {
  await db.insert(events).values(
    games.map((g) => ({
      providerEventId: g.id,
      sportKey: g.sport_key,
      season: 2026,
      homeTeam: g.home_team,
      awayTeam: g.away_team,
      commenceTimeUtc: g.commence_time,
    })),
  );
}
beforeEach(async () => {
  await resetDatabase(sql);
  await store(game());
});

describe("checkCrossed", () => {
  it("asks for 16 markets at six books, which costs at most 16 credits", async () => {
    const { client, run } = look(360, { draftkings: 110 });
    expect(await run()).toMatchObject({ checked: 1, failed: 0, refusal: null });
    const asked = client.fetchEventOdds.mock.calls[0]![0] as unknown as Record<string, string[]>;
    expect(asked.markets).toHaveLength(16);
    expect(asked.bookmakers).toHaveLength(6);
    expect(CROSSED_COST).toBe(16);
    expect(config.CROSSED_CREDIT_CAP).toBe(40_000);
  });

  it("finds a planted price, keeps its first sighting, and drops it when it goes", async () => {
    expect(await lastCrossedCheck(db)).toBeNull();
    await look(360, { draftkings: 110 }).run();
    expect(await shown(359)).toEqual([["draftkings", 110, before(360)]]);
    await look(330, { draftkings: 110, under: 102 }).run();
    expect(await shown(329)).toEqual([["draftkings", 110, before(360)]]);
    expect(await rows()).toMatchObject([{ checks: 2, oppositePrice: 102, line: 4.5 }]);
    await look(300, { draftkings: -110 }).run();
    expect(await shown(299)).toEqual([]);
    expect(await checks()).toMatchObject([{ found: 1 }, { found: 1 }, { found: 0 }]);
    expect(ms((await lastCrossedCheck(db))!)).toBe(before(300));
    // Back again: a new spell, because nobody saw it in between.
    await look(270, { draftkings: 110 }).run();
    expect(await shown(269)).toEqual([["draftkings", 110, before(270)]]);
  });

  it("starts again at a new price, and after a missed look", async () => {
    await look(360, { draftkings: 110 }).run();
    await look(330, { draftkings: 112 }).run();
    expect(await shown(329)).toEqual([["draftkings", 112, before(330)]]);
    await look(270, { draftkings: 112 }).run(); // the look at 300 never ran
    expect(await shown(269)).toEqual([["draftkings", 112, before(270)]]);
  });

  it("shows nothing read over 20 minutes ago, or once the game has started", async () => {
    await look(360, { draftkings: 110 }).run();
    expect(await shown(340)).toHaveLength(1);
    expect(await shown(339)).toEqual([]);
    await look(15, { draftkings: 110 }).run();
    expect(await shown(1)).toHaveLength(1);
    expect(await shown(0)).toEqual([]);
  });

  it("stores the other side at another of the five books when both would return 1%", async () => {
    await look(360, { draftkings: 110, fanduelUnder: -102 }).run();
    expect(await rows()).toMatchObject([{ otherBookId: "fanduel", otherPrice: -102 }]);
    await look(330, { draftkings: 110, fanduelUnder: -108 }).run();
    expect(await rows()).toMatchObject([{ otherBookId: null, otherPrice: null }]);
  });

  it("pays for each look once, whatever restarts", async () => {
    await look(360, {}).run();
    const again = look(355, {});
    expect(await again.run()).toMatchObject({ checked: 0 });
    expect(again.client.fetchEventOdds).not.toHaveBeenCalled();
    expect(await checks()).toMatchObject([{ look: 360, creditsUsed: 5 }]);
  });

  it("skips games too far off, already started, unknown, or with the sides swapped", async () => {
    const far = game("far", before(-2881 + 360));
    const swapped = { ...game("swapped"), home_team: "Synthetic Owls swapped" };
    await store(far, game("swapped"));
    const games = [far, game("old", before(400)), game("unknown"), swapped];
    const { client, run } = look(360, {}, { games });
    expect(await run()).toMatchObject({ checked: 0, failed: 0 });
    expect(client.fetchEventOdds).not.toHaveBeenCalled();
  });

  it("checks only one game for a trial, the soonest", async () => {
    const later = game("later", before(-60));
    await store(later);
    const { client, run } = look(60, {}, { games: [later, game()], limit: 1 });
    expect(await run()).toMatchObject({ checked: 1 });
    expect(client.fetchEventOdds.mock.calls.map(([c]) => c.eventId)).toEqual(["synthetic-1"]);
  });

  it("stops at its own cap, below the floor, and when credits are unknown", async () => {
    await db.insert(liveCheckDays).values({ day: "2026-12-26", creditsUsed: 99_999 });
    await look(360, {}, { cap: 16, cost: 16 }).run(); // the live checker's credits don't count
    expect(await checks()).toHaveLength(1);
    for (const [options, reason] of [
      [{ cap: 31 }, /16 of 31/],
      [{ left: 5_015 }, /only 5015/],
      [{ left: null }, /didn't say/],
    ] as const) {
      const { client, run } = look(330, {}, options);
      expect((await run()).refusal).toMatch(reason);
      expect(client.fetchEventOdds).not.toHaveBeenCalled();
    }
    expect(await look(330, {}, { cap: 32, left: 5_016 }).run()).toMatchObject({ checked: 1 });
  });

  it("counts a failed look at full price, doesn't repeat it, and shows nothing from it", async () => {
    const { client, run } = look(360, {});
    client.fetchEventOdds.mockRejectedValueOnce(
      new ProviderError("NETWORK", "GET failed: timed out", null, true),
    );
    expect(await run()).toMatchObject({ checked: 0, failed: 1 });
    expect(await run()).toMatchObject({ checked: 0, failed: 0 });
    expect(await checks()).toMatchObject([{ creditsUsed: 16, found: null }]);
    expect(await lastCrossedCheck(db)).toBeNull();
  });

  it("stops everything when a look costs more than planned", async () => {
    await expect(look(360, {}, { cost: 32 }).run()).rejects.toThrow(CrossedCostError);
    expect(await checks()).toMatchObject([{ creditsUsed: 32 }]);
  });
});
