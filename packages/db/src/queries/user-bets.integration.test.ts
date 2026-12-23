import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { eq } from "drizzle-orm";
import {
  authUsers,
  bookmakers,
  events,
  ingestionRuns,
  nflGames,
  nflTeams,
  oddsObservations,
} from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  addUserBet,
  deleteUserBet,
  listGamesBetween,
  listLastPinnacle,
  listPropsClosingBy,
  listUserBets,
  savePropClose,
  setPropResult,
  type NewUserBet,
} from "./user-bets";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const bet: NewUserBet = {
  gameId: "2026_16_KC_BUF",
  market: "spread",
  side: "away",
  line: 3.5,
  price: -105,
  bookId: "fanduel",
  stake: 25.5,
  bonusBet: false,
  strategy: null,
};

const prop: NewUserBet = {
  ...bet,
  market: "prop",
  side: "over",
  line: 4.5,
  player: "Synthetic Player",
  stat: "receptions",
};

async function linkEvent(kickoff: string) {
  const [event] = await db
    .insert(events)
    .values({
      providerEventId: "synthetic-event",
      sportKey: "americanfootball_nfl",
      season: 2026,
      homeTeam: "Synthetic Home",
      awayTeam: "Synthetic Away",
      commenceTimeUtc: kickoff,
    })
    .returning({ id: events.id });
  await db
    .update(nflGames)
    .set({ eventId: event!.id, kickoffUtc: kickoff })
    .where(eq(nflGames.gameId, bet.gameId));
  return event!.id;
}

beforeEach(async () => {
  await resetDatabase(sql);
  await db.insert(nflTeams).values(
    ["KC", "BUF"].map((abbr) => ({
      abbr,
      franchise: abbr,
      fullName: abbr,
      nickname: abbr,
      conference: "AFC",
      division: "AFC East",
    })),
  );
  await db.insert(nflGames).values({
    gameId: bet.gameId,
    season: 2026,
    gameType: "REG",
    week: 16,
    kickoffUtc: "2026-12-27T18:00:00.000Z",
    homeTeam: "BUF",
    awayTeam: "KC",
    neutralSite: false,
    divisionGame: false,
  });
  await db
    .insert(authUsers)
    .values(
      ["a", "b"].map((id) => ({ id, name: id, email: `${id}@example.test`, emailVerified: true })),
    );
});

describe("user bets", () => {
  it("keeps each account's bets to itself, for reading and removing", async () => {
    await addUserBet(db, "a", bet);
    const [mine] = await listUserBets(db, "a");
    expect(mine).toMatchObject({ ...bet, homeTeam: "BUF", awayTeam: "KC", homeScore: null });
    expect(await listUserBets(db, "b")).toEqual([]);
    await deleteUserBet(db, "b", mine!.id);
    expect(await listUserBets(db, "a")).toHaveLength(1);
    await deleteUserBet(db, "a", mine!.id);
    expect(await listUserBets(db, "a")).toEqual([]);
  });

  it("rejects bets that can't exist", async () => {
    const bad: Partial<NewUserBet>[] = [
      { side: "over" },
      { line: null },
      { market: "moneyline" }, // still has a line
      { price: 50 },
      { stake: 0 },
      { gameId: "nope" },
      { player: "Synthetic Player" }, // not a prop
      { market: "prop", side: "over" }, // no player or stat
      { ...prop, side: "yes" }, // a scorer has no line
      { ...prop, line: null },
    ];
    for (const over of bad)
      await expect(
        addUserBet(db, "a", { ...bet, ...over }),
        JSON.stringify(over),
      ).rejects.toThrow();
    await addUserBet(db, "a", { ...bet, market: "moneyline", line: null });
  });

  it("lists games in a window", async () => {
    expect(await listGamesBetween(db, "2026-12-27T00:00:00Z", "2026-12-28T00:00:00Z")).toHaveLength(
      1,
    );
    expect(await listGamesBetween(db, "2026-12-28T00:00:00Z", "2026-12-29T00:00:00Z")).toEqual([]);
  });

  it("reads Pinnacle's last quote before kickoff, for finished games with a game bet only", async () => {
    const eventId = await linkEvent("2026-10-04T17:00:00.000Z");
    await db
      .insert(bookmakers)
      .values({ key: "pinnacle", displayName: "Pinnacle" })
      .onConflictDoNothing();
    const [run] = await db
      .insert(ingestionRuns)
      .values({ jobKey: "synthetic", provider: "synthetic", requestType: "live" })
      .returning({ id: ingestionRuns.id });
    const quote = (observedAt: string, homePrice: number) =>
      (["HOME", "AWAY"] as const).map((selection) => ({
        ingestionRunId: run!.id,
        eventId,
        bookmakerKey: "pinnacle",
        marketType: "h2h" as const,
        selection,
        americanPrice: selection === "HOME" ? homePrice : -homePrice - 10,
        observedAt,
        isLive: false,
      }));
    await db
      .insert(oddsObservations)
      .values([
        ...quote("2026-10-04T12:00:00.000Z", 120),
        ...quote("2026-10-04T16:40:00.000Z", 130),
        ...quote("2026-10-04T17:10:00.000Z", 300),
      ]);
    await addUserBet(db, "a", prop);
    expect(await listLastPinnacle(db, "a")).toEqual([]);
    await addUserBet(db, "a", bet);
    const got = await listLastPinnacle(db, "a");
    expect(got.map((r) => [r.selection, r.price]).sort()).toEqual([
      ["AWAY", -140],
      ["HOME", 130],
    ]);
    expect(got[0]).toMatchObject({ market: "h2h", observedAt: "2026-10-04T16:40:00.000Z" });
    expect(await listLastPinnacle(db, "b")).toEqual([]);
    // A quote from the night before doesn't stand for the closing price.
    await db.delete(oddsObservations);
    await db.insert(oddsObservations).values(quote("2026-10-04T06:00:00.000Z", 120));
    expect(await listLastPinnacle(db, "a")).toEqual([]);
  });

  it("finds props about to close, keeps their last price and takes only the owner's result", async () => {
    await linkEvent("2026-12-27T18:00:00.000Z");
    await addUserBet(db, "a", prop);
    await addUserBet(db, "a", bet);
    const due = () => listPropsClosingBy(db, "2026-12-27T17:35:00Z", "2026-12-27T18:10:00Z");
    const [open] = await due();
    expect(await due()).toHaveLength(1);
    expect(open).toMatchObject({ providerEventId: "synthetic-event", stat: "receptions" });
    expect(await listPropsClosingBy(db, "2026-12-27T12:00:00Z", "2026-12-27T12:35:00Z")).toEqual(
      [],
    );
    await savePropClose(db, open!.id, {
      line: 5.5,
      chance: 0.48,
      seenAt: "2026-12-27T17:36:00.000Z",
    });
    expect(await due()).toEqual([]);

    await setPropResult(db, "b", open!.id, "win");
    const mine = async () => (await listUserBets(db, "a")).find((b) => b.id === open!.id);
    expect(await mine()).toMatchObject({ typedResult: null, closeLine: 5.5, closeChance: 0.48 });
    await setPropResult(db, "a", open!.id, "void");
    expect(await mine()).toMatchObject({ typedResult: "void" });
    const game = (await listUserBets(db, "a")).find((b) => b.market === "spread")!;
    await setPropResult(db, "a", game.id, "win"); // game bets are graded from the score
    expect((await listUserBets(db, "a")).find((b) => b.id === game.id)).toMatchObject({
      typedResult: null,
    });
  });
});
