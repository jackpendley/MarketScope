import { createDb, events, postedPicks, pushSubscriptions, authUsers } from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pickMessage, sendPickAlerts } from "./pick-alerts";

// Synthetic teams, players and prices.
const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const KICKOFF = "2027-01-03T18:00:00.000Z";
const NOW = "2027-01-03T17:20:00.000Z";
let eventId = "";

const pick = (over: Partial<typeof postedPicks.$inferInsert> = {}) => ({
  account: 1,
  postId: "2139000000000000000",
  postedAt: NOW,
  eventId,
  player: "Al Synthetic",
  playerKey: "al synthetic",
  market: "first",
  price: 10,
  units: 1,
  fair: 0.09,
  fairNow: 0.11,
  checkedAt: NOW,
  bestPrice: 10.5,
  bestBook: "fanduel",
  lowestPrice: 9.546,
  worthAlert: true,
  ...over,
});

beforeEach(async () => {
  await resetDatabase(sql);
  const [e] = await db
    .insert(events)
    .values({
      providerEventId: "synthetic-1",
      sportKey: "americanfootball_nfl",
      season: 2026,
      homeTeam: "Synthetic Hawks",
      awayTeam: "Synthetic Owls",
      commenceTimeUtc: KICKOFF,
    })
    .returning({ id: events.id });
  eventId = e!.id;
  await db.insert(authUsers).values({
    id: "owner",
    name: "Synthetic Owner",
    email: "owner@example.test",
    role: "owner",
    timeZone: "America/Phoenix",
  });
  await db
    .insert(pushSubscriptions)
    .values({ endpoint: "https://push.example.test/1", userId: "owner", p256dh: "p", auth: "a" });
});

describe("sendPickAlerts", () => {
  it("sends a good pick once, and one line when both accounts post it", async () => {
    await db
      .insert(postedPicks)
      .values([
        pick(),
        pick({ account: 2, postId: "2139000000000000009" }),
        pick({ playerKey: "bo madeup", player: "Bo Made-Up", worthAlert: false }),
      ]);
    const send = vi.fn(async () => {});
    expect(await sendPickAlerts(db, NOW, send)).toBe(1);
    expect(send).toHaveBeenCalledTimes(1);
    const body = JSON.parse((send.mock.calls[0] as unknown as [unknown, string])[1]).body as string;
    expect(body).toContain(
      "Al Synthetic first touchdown, +950 at FanDuel: fair +809, pass below +855",
    );
    expect(body).toContain("Kickoff 11:00 AM");
    expect(body).toContain("not proven yet");
    expect(body).not.toContain("Bo Made-Up");
    expect(await sendPickAlerts(db, NOW, send)).toBe(0);
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("waits in quiet hours, tries again after a failure, and never sends after kickoff", async () => {
    await db.insert(postedPicks).values(pick());
    const send = vi.fn(async () => {});
    expect(await sendPickAlerts(db, "2027-01-03T09:00:00.000Z", send)).toBe(0); // 2 am in Arizona
    const down = vi.fn(async () => Promise.reject(new Error("down")));
    expect(await sendPickAlerts(db, NOW, down)).toBe(0);
    expect(await sendPickAlerts(db, KICKOFF, send)).toBe(0);
    expect(send).not.toHaveBeenCalled();
    expect(await sendPickAlerts(db, NOW, send)).toBe(1);
  });
});

it("says what the account posted when no feed has the market", () => {
  const { body } = pickMessage(
    [
      {
        ...pick({ market: "team_first", price: 13, fair: 0.12, lowestPrice: 8.75 }),
        book: "BetMGM",
        bestPrice: null,
        bestBook: null,
        kickoff: KICKOFF,
      } as Parameters<typeof pickMessage>[0][number],
    ],
    "America/Phoenix",
  );
  expect(body).toContain(
    "Al Synthetic first touchdown for their team, posted at +1200 (BetMGM): fair +733, pass below +775",
  );
});
