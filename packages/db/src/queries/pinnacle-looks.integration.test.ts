import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { bookmakers, events, ingestionRuns, liveSnapshots, oddsObservations } from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import { quotesSincePinnacle, rememberedChecks } from "./line-moves";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const kickoff = "2026-12-27T18:00:00.000Z";
let eventId: string;
let other: string;

beforeEach(async () => {
  await resetDatabase(sql);
  await db
    .insert(bookmakers)
    .values(["pinnacle", "fanduel", "kalshi"].map((key) => ({ key, displayName: key })))
    .onConflictDoNothing();
  const game = (providerEventId: string) => ({
    providerEventId,
    sportKey: "americanfootball_nfl",
    season: 2026,
    homeTeam: "Buffalo Bills",
    awayTeam: "Miami Dolphins",
    commenceTimeUtc: kickoff,
  });
  const made = await db
    .insert(events)
    .values([game("g1"), game("g2")])
    .returning({ id: events.id });
  [eventId, other] = made.map((e) => e.id) as [string, string];
  const [run] = await db
    .insert(ingestionRuns)
    .values({
      jobKey: "k",
      provider: "synthetic",
      requestType: "live",
      status: "completed",
    })
    .returning({ id: ingestionRuns.id });
  const row = (id: string, bookmakerKey: string, observedAt: string, isLive = false) => ({
    ingestionRunId: run!.id,
    eventId: id,
    bookmakerKey,
    marketType: "spreads" as const,
    selection: "HOME" as const,
    point: -3,
    americanPrice: -110,
    observedAt,
    isLive,
    source: "synthetic",
  });
  await db
    .insert(oddsObservations)
    .values([
      row(eventId, "fanduel", "2026-12-20T12:00:00Z"),
      row(eventId, "pinnacle", "2026-12-22T12:00:00Z"),
      row(eventId, "fanduel", "2026-12-22T12:00:00Z"),
      row(eventId, "kalshi", "2026-12-22T12:00:00Z"),
      row(eventId, "fanduel", "2026-12-23T12:00:00Z"),
      row(eventId, "pinnacle", "2026-12-27T19:00:00Z", true),
      row(eventId, "fanduel", "2026-12-27T18:00:00Z"),
      row(other, "fanduel", "2026-12-23T12:00:00Z"),
    ]);
});

describe("quotesSincePinnacle", () => {
  it("starts at Pinnacle's first price and stops before kickoff, at the books asked for", async () => {
    const rows = await quotesSincePinnacle(db, { eventId, kickoff, books: ["fanduel"] });
    expect(rows.map((r) => [r.bookmakerKey, r.observedAt]).sort()).toEqual([
      ["fanduel", "2026-12-22T12:00:00.000Z"],
      ["fanduel", "2026-12-23T12:00:00.000Z"],
      ["pinnacle", "2026-12-22T12:00:00.000Z"],
    ]);
  });

  it("is empty for a game Pinnacle was never seen on", async () => {
    expect(await quotesSincePinnacle(db, { eventId: other, kickoff, books: ["fanduel"] })).toEqual(
      [],
    );
  });
});

describe("rememberedChecks", () => {
  it("returns one game's part of each check before kickoff, oldest first", async () => {
    const seen = (p: number) => ({ spreads: { line: -3, p, own: { fanduel: 0.51 } } });
    await db.insert(liveSnapshots).values([
      { at: "2026-12-27T17:00:00Z", games: { [eventId]: seen(0.53), [other]: seen(0.4) } },
      { at: "2026-12-27T16:00:00Z", games: { [eventId]: seen(0.52) } },
      { at: "2026-12-27T16:30:00Z", games: { [other]: seen(0.4) } },
      { at: "2026-12-27T18:00:00Z", games: { [eventId]: seen(0.6) } },
    ]);
    const checks = await rememberedChecks(db, eventId, kickoff);
    expect(checks.map((c) => [c.at, c.game.spreads?.p])).toEqual([
      ["2026-12-27T16:00:00.000Z", 0.52],
      ["2026-12-27T17:00:00.000Z", 0.53],
    ]);
  });
});
