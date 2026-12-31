import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import {
  authUsers,
  boostPriceChecks,
  boostUsage,
  listUserBoosts,
  saveUserBoosts,
} from "@marketscope/db";
import { openTestDb, resetDatabase } from "@marketscope/db/testing";
import { boostSchema } from "@marketscope/shared";
import { ProviderError, type TheOddsApiClient } from "@marketscope/shared/odds-api";
import * as actions from "@/app/portfolio/bonuses/actions";
import { matchKey, type Reading } from "@/lib/boosts-view";
import { BOOST_LIMITS, boostPage, checkBoostPrices, readBoosts } from "@/lib/server/boosts";

let owner: string | null = "a";
vi.mock("@/lib/server/owner", () => ({ currentOwnerId: async () => owner }));
vi.mock("next/cache", () => ({ revalidatePath: () => {} }));

const { db, sql, close } = openTestDb();
afterAll(() => close());

const NOW = new Date();
const boost = boostSchema.parse({
  id: "read",
  book: "draftkings",
  percent: 25,
  title: "Synthetic",
});
const save = () =>
  saveUserBoosts(db, "a", [{ matchKey: matchKey(boost, 1), asRead: boost, terms: boost }]);
const rows = () => db.select().from(boostPriceChecks).orderBy(boostPriceChecks.id);

beforeEach(async () => {
  owner = "a";
  vi.unstubAllEnvs();
  await resetDatabase(sql);
  await db
    .insert(authUsers)
    .values({ id: "a", name: "a", email: "a@example.test", emailVerified: true });
});

describe("who may use it", () => {
  it("refuses every action to anyone but the owner, before anything is read or spent", async () => {
    await save();
    owner = null;
    const form = new FormData();
    form.set("id", "1");
    for (const action of Object.values(actions))
      await expect((action as (f: FormData) => Promise<unknown>)(form)).rejects.toThrow(
        "Not allowed.",
      );
    expect(await listUserBoosts(db, "a")).toHaveLength(1);
    expect(await rows()).toEqual([]);
  });

  it("covers all of the page's actions", () => {
    expect(Object.keys(actions).sort()).toEqual([
      "checkPrices",
      "checkSlip",
      "correctBoost",
      "readBoostScreenshot",
      "readSlipScreenshot",
      "removeBoost",
      "saveBoosts",
    ]);
  });
});

describe("without keys", () => {
  it("says so and spends nothing", async () => {
    vi.stubEnv("ANTHROPIC_API_KEY", "");
    vi.stubEnv("ODDS_API_KEY_BOOSTS", "");
    await save();
    expect(await actions.readBoostScreenshot(new FormData())).toMatchObject({ ok: false });
    expect(await actions.readSlipScreenshot(new FormData())).toMatchObject({ ok: false });
    expect(await actions.checkPrices(new FormData())).toEqual({
      failed: true,
      message: "Checking prices isn't set up yet.",
    });
    expect(await rows()).toEqual([]);
  });
});

describe("pictures", () => {
  it("refuses anything that isn't a JPEG before it is counted", async () => {
    vi.stubEnv("ANTHROPIC_API_KEY", "test");
    const send = (bytes: number[], zone = "America/Phoenix") => {
      const form = new FormData();
      form.set("image", new File([new Uint8Array(bytes)], "x.jpg"));
      form.set("zone", zone);
      return actions.readBoostScreenshot(form);
    };
    expect(await send([1, 2, 3])).toEqual({ ok: false, error: "That picture can't be used." });
    expect(await send([0xff, 0xd8], "Mars/Base")).toMatchObject({ ok: false });
    const slip = new FormData();
    slip.set("image", new File([new Uint8Array([1, 2, 3])], "x.jpg"));
    expect(await actions.readSlipScreenshot(slip)).toMatchObject({ ok: false });
    for (const bad of [null, {}, { book: "draftkings", game: "g", legs: "x" }])
      expect(await actions.checkSlip(bad)).toMatchObject({ status: "failed" });
    expect(await rows()).toEqual([]);
  });

  const reading: Reading = {
    boosts: [
      {
        ...boost,
        maxStake: 40,
        expires: null,
      } as unknown as Reading["boosts"][number],
    ],
    skipped: [],
  };
  const read = (
    answer: () => Promise<{ ok: true; reading: Reading } | { ok: false; failure: "busy" }>,
  ) =>
    readBoosts(db, "a", new Uint8Array([0xff, 0xd8]), {
      zone: "America/Phoenix",
      now: NOW,
      read: answer,
    });

  it("matches a boost that is already saved, and saves nothing itself", async () => {
    await save();
    const result = await read(async () => ({ ok: true, reading }));
    expect(result).toMatchObject({
      ok: true,
      boosts: [{ saved: true, terms: { maxStake: 40 } }],
    });
    expect((await listUserBoosts(db, "a"))[0]!.terms).toMatchObject({ maxStake: null });
  });

  it("counts failed reads too, and stops at the month's limit", async () => {
    const answer = vi.fn(async () => ({ ok: false as const, failure: "busy" as const }));
    for (let i = 0; i < BOOST_LIMITS.readsPerMonth; i++) await read(answer);
    expect(await read(answer)).toMatchObject({
      ok: false,
      error: expect.stringMatching(/used up/),
    });
    expect(answer).toHaveBeenCalledTimes(BOOST_LIMITS.readsPerMonth);
    expect((await rows())[0]).toMatchObject({ kind: "screenshot", outcome: "busy", prices: null });
  });
});

describe("a price check", () => {
  const usage = (last: number) => ({
    requestsLast: last,
    requestsRemaining: 300,
    requestsUsed: null,
  });
  const answer = (data: unknown, last: number) => ({
    data,
    usage: usage(last),
    httpStatus: 200,
    durationMs: 1,
    receivedAt: NOW.toISOString(),
    attempts: 1,
  });
  const game = {
    id: "g1",
    sport_key: "americanfootball_nfl",
    commence_time: new Date(NOW.getTime() + 3_600_000).toISOString(),
    home_team: "Detroit Lions",
    away_team: "Green Bay Packers",
  };
  const winner = (key: string, home: number, away: number) => ({
    key,
    title: key,
    markets: [
      {
        key: "h2h",
        last_update: NOW.toISOString(),
        outcomes: [
          { name: game.home_team, price: home },
          { name: game.away_team, price: away },
        ],
      },
    ],
  });
  const client = (over: object = {}) =>
    ({
      fetchEvents: async () => answer([game], 0),
      fetchOdds: async () =>
        answer(
          [
            {
              ...game,
              bookmakers: [winner("pinnacle", -150, 135), winner("draftkings", -145, 130)],
            },
          ],
          3,
        ),
      fetchEventOdds: async () => answer({ ...game, bookmakers: [] }, 1),
      ...over,
    }) as unknown as TheOddsApiClient;
  const check = (c = client()) =>
    checkBoostPrices(db, "a", { yardage: false, now: NOW, client: c });

  it("records what it cost and keeps the prices for the page", async () => {
    expect(await check()).toEqual({ failed: true, message: "Save a boost first." });
    await save();
    expect(await check()).toEqual({ failed: false, message: "Checked 1 game for 4 credits." });
    expect(await rows()).toMatchObject([
      { kind: "prices", creditsUsed: 4, creditsRemaining: 300, outcome: "ok" },
    ]);
    const page = await boostPage(db, "a", NOW);
    expect(page.boosts).toHaveLength(1);
    expect(page.legs.map((l) => l.price).sort()).toEqual([-145, 130]);
  });

  it("keeps the last good prices when a check fails", async () => {
    await save();
    await check();
    const down = async () => {
      throw new ProviderError("NETWORK", "GET /x failed", null, true);
    };
    expect(await check(client({ fetchEvents: down }))).toMatchObject({ failed: true });
    expect(await check(client({ fetchOdds: down, fetchEventOdds: down }))).toMatchObject({
      failed: true,
    });
    expect((await boostPage(db, "a", NOW)).legs).toHaveLength(2);
    // A failed list of games is free; a failed price request may not be.
    expect((await rows()).map((r) => r.creditsUsed)).toEqual([4, 0, 4]);
  });

  it("never passes the month's credits", async () => {
    await save();
    await db.insert(boostPriceChecks).values({
      userId: "a",
      kind: "prices",
      creditsUsed: BOOST_LIMITS.creditsPerMonth - 3,
    });
    expect(await check()).toMatchObject({
      failed: false,
      message: expect.stringMatching(/for 3 credits.*left out/),
    });
    expect((await boostUsage(db)).credits).toBe(BOOST_LIMITS.creditsPerMonth);
    expect(await check()).toMatchObject({ failed: true });
  });
});
