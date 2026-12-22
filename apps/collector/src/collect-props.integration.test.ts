import {
  createDb,
  ingestionPayloads,
  ingestionRuns,
  latestCompletedRun,
  oddsObservations,
  recentRuns,
} from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, expect, it, vi } from "vitest";
import { collectPropSnapshots, oddsReserve } from "./collect-props";
import { ProviderError } from "./providers/the-odds-api/client";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());
beforeEach(() => resetDatabase(sql));

const NOW = new Date("2026-12-27T12:07:00Z");
const config = { MONTHLY_CREDIT_BUDGET: 400, MAX_CREDITS_PER_RUN: 3, MIN_CREDITS_REMAINING: 25 };
const reply = <T>(data: T, requestsLast = 1) => ({
  data,
  usage: { requestsRemaining: 300, requestsUsed: 200, requestsLast },
  httpStatus: 200,
  durationMs: 5,
  receivedAt: NOW.toISOString(),
  attempts: 1,
});
const event = (id: string, commence_time: string) => ({
  id,
  sport_key: "americanfootball_nfl",
  commence_time,
  home_team: "Synthetic Home",
  away_team: "Synthetic Away",
});
const client = () => ({
  fetchEvents: vi.fn(async () =>
    reply([
      event("started", "2026-12-27T12:00:00Z"),
      event("soon", "2026-12-27T18:00:00Z"),
      event("later", "2026-12-28T01:15:00Z"),
    ]),
  ),
  fetchEventOdds: vi.fn(async (q: { eventId: string }) =>
    reply<unknown>({ id: q.eventId, bookmakers: [] }),
  ),
});

it("stores one raw response per game near kickoff, once, outside the live runs", async () => {
  const c = client();
  expect(await collectPropSnapshots({ db, client: c, config, now: NOW })).toMatchObject({
    stored: 1,
    failed: 0,
  });
  expect(await collectPropSnapshots({ db, client: c, config, now: NOW })).toMatchObject({
    stored: 0,
    already: 1,
  });
  expect(c.fetchEventOdds.mock.calls.map(([q]) => q.eventId)).toEqual(["soon"]);
  const [run] = await db.select().from(ingestionRuns);
  expect(run).toMatchObject({ requestType: "props", status: "completed", creditsUsed: 1 });
  expect(await db.select().from(ingestionPayloads)).toHaveLength(1);
  expect(await db.select().from(oddsObservations)).toEqual([]);
  expect(await latestCompletedRun(db)).toBeNull();
  expect(await recentRuns(db, 5)).toEqual([]);
});

it("leaves the credits the month's odds runs still need", async () => {
  expect(oddsReserve(NOW)).toBe(60); // Dec 27-31
  expect(oddsReserve(new Date("2027-01-01T00:07:00Z"))).toBe(372);
  await db.insert(ingestionRuns).values({
    jobKey: "manual:x",
    provider: "the-odds-api",
    requestType: "live",
    status: "completed",
    creditsUsed: 340,
  });
  const c = client();
  // The guard counts this calendar month's spending, which the row above dates to today.
  expect(await collectPropSnapshots({ db, client: c, config, now: NOW })).toMatchObject({
    stored: 0,
    skipped: 1,
  });
  expect(c.fetchEventOdds).not.toHaveBeenCalled();
});

it("records a failed request and tries the game again next time", async () => {
  const c = client();
  c.fetchEventOdds.mockRejectedValueOnce(
    new ProviderError("NETWORK", "GET failed: network error", null, true),
  );
  expect(await collectPropSnapshots({ db, client: c, config, now: NOW })).toMatchObject({
    failed: 1,
  });
  expect(await collectPropSnapshots({ db, client: c, config, now: NOW })).toMatchObject({
    stored: 1,
  });
});
