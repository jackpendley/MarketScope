import { afterAll, beforeEach, describe, expect, it } from "vitest";
import { createDb } from "../client";
import { authUsers, nflGames, nflTeams } from "../schema";
import { resetDatabase, TEST_DATABASE_URL } from "../testing";
import {
  addUserBet,
  deleteUserBet,
  listGamesBetween,
  listUserBets,
  type NewUserBet,
} from "./user-bets";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 2 });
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
});
