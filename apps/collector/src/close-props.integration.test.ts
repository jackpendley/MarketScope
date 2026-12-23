import {
  addUserBet,
  authUsers,
  createDb,
  events,
  ingestionRuns,
  listUserBets,
  nflGames,
  nflTeams,
  type NewUserBet,
} from "@marketscope/db";
import { resetDatabase, TEST_DATABASE_URL } from "@marketscope/db/testing";
import { afterAll, beforeEach, expect, it, vi } from "vitest";
import { closeProps } from "./close-props";

const { db, sql, close } = createDb(TEST_DATABASE_URL, { max: 3 });
afterAll(() => close());

const NOW = new Date("2026-12-27T17:40:00Z");
const config = { MONTHLY_CREDIT_BUDGET: 400, MAX_CREDITS_PER_RUN: 3, MIN_CREDITS_REMAINING: 25 };
const prop: NewUserBet = {
  gameId: "2026_16_KC_BUF",
  market: "prop",
  side: "over",
  line: 4.5,
  player: "Synthetic Player",
  stat: "receptions",
  price: 105,
  bookId: "betmgm",
  stake: 10,
  bonusBet: false,
  strategy: null,
};
const answer = (data: unknown) => ({
  data,
  usage: { requestsRemaining: 300, requestsUsed: 200, requestsLast: 1 },
  httpStatus: 200,
  durationMs: 5,
  receivedAt: NOW.toISOString(),
  attempts: 1,
});
const payload = {
  id: "synthetic-event",
  bookmakers: [
    {
      key: "pinnacle",
      markets: [
        {
          key: "player_receptions",
          outcomes: ["Over", "Under"].map((name) => ({
            name,
            description: "Synthetic Player",
            price: -110,
            point: 5.5,
          })),
        },
      ],
    },
  ],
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
  const kickoff = "2026-12-27T18:00:00.000Z";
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
  await db.insert(nflGames).values({
    gameId: prop.gameId,
    season: 2026,
    gameType: "REG",
    week: 16,
    kickoffUtc: kickoff,
    homeTeam: "BUF",
    awayTeam: "KC",
    neutralSite: false,
    divisionGame: false,
    eventId: event!.id,
  });
  await db
    .insert(authUsers)
    .values({ id: "a", name: "a", email: "a@example.test", emailVerified: true });
});

it("saves Pinnacle's last price for logged props, one credit per game and stat", async () => {
  const fetchEventOdds = vi.fn(async () => answer(payload));
  const run = (now = NOW) => closeProps({ db, client: { fetchEventOdds }, config, now });
  expect(await run()).toMatchObject({ due: 0 });
  await addUserBet(db, "a", prop);
  await addUserBet(db, "a", { ...prop, side: "under" });
  await addUserBet(db, "a", { ...prop, player: "Someone Else" });
  expect(await run(new Date("2026-12-27T12:00:00Z"))).toMatchObject({ due: 0 });
  expect(await run()).toEqual({ due: 3, saved: 2, missing: 1, skipped: 0, failed: 0 });
  expect(fetchEventOdds).toHaveBeenCalledOnce();
  expect(fetchEventOdds).toHaveBeenCalledWith(
    expect.objectContaining({ bookmakers: ["pinnacle"], markets: ["player_receptions"] }),
  );
  const saved = (await listUserBets(db, "a")).filter((b) => b.closeChance !== null);
  expect(saved.map((b) => [b.closeLine, b.closeChance])).toEqual([
    [5.5, 0.5],
    [5.5, 0.5],
  ]);
  const [spent] = await db.select().from(ingestionRuns);
  expect(spent).toMatchObject({ requestType: "props", status: "completed", creditsUsed: 1 });
});

it("spends nothing the odds runs need", async () => {
  await addUserBet(db, "a", prop);
  const fetchEventOdds = vi.fn(async () => answer(payload));
  const tight = { ...config, MONTHLY_CREDIT_BUDGET: 60 }; // Dec 27-31 needs all of it
  expect(
    await closeProps({ db, client: { fetchEventOdds }, config: tight, now: NOW }),
  ).toMatchObject({ due: 1, skipped: 1 });
  expect(fetchEventOdds).not.toHaveBeenCalled();
});
