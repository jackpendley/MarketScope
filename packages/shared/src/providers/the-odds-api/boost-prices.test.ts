import { describe, expect, it, vi } from "vitest";
import { boostSchema, type Boost } from "../../boosts";
import { fetchBoostPrices, planBoostPrices } from "./boost-prices";

// Synthetic games and prices.
const NOW = new Date("2027-01-03T16:00:00Z");
const boost = (over: Partial<Boost> = {}): Boost =>
  boostSchema.parse({ id: "b", book: "fanduel", percent: 25, ...over });
const game = (n: number, kickoff = `2027-01-03T${17 + n}:00:00Z`) => ({
  eventId: `g${n}`,
  homeTeam: `Home Team${n}`,
  awayTeam: `Away Side${n}`,
  kickoff,
});
const options = { now: NOW, cap: 40, yardage: false };

describe("what a price check asks for", () => {
  const games = [game(2), game(1), game(3, "2027-01-10T18:00:00Z")];

  it("costs 3 for all game lines and 1 per game for touchdowns", () => {
    const plan = planBoostPrices([boost()], games, options);
    expect(plan.lines).toEqual(["h2h", "spreads", "totals"]);
    expect(plan.props.map((p) => p.game.eventId)).toEqual(["g1", "g2"]); // soonest first, 72 hours
    expect(plan.credits).toBe(5);
    expect(planBoostPrices([boost()], games, { ...options, yardage: true }).credits).toBe(13);
  });

  it("asks only for what some boost can use", () => {
    const only = planBoostPrices(
      [boost({ markets: ["anytime_td"], games: ["Team2"] })],
      games,
      options,
    );
    expect(only).toMatchObject({ lines: [], credits: 1 });
    for (const b of [
      boost({ kind: "sgp" }),
      boost({ markets: ["first_td"] }),
      boost({ expiresAt: "2027-01-03T15:00:00Z" }),
    ])
      expect(planBoostPrices([b], games, options).credits).toBe(0);
  });

  it("never passes the cap, and says what it left out", () => {
    const plan = planBoostPrices([boost()], games, { ...options, cap: 4 });
    expect(plan.credits).toBe(4);
    expect(plan.leftOut.map((g) => g.eventId)).toEqual(["g2"]);
    expect(planBoostPrices([boost()], games, { ...options, cap: 2 }).lines).toEqual([]);
  });
});

describe("fetching", () => {
  const usage = (last: number | null, left: number | null) => ({
    requestsLast: last,
    requestsRemaining: left,
    requestsUsed: null,
  });
  const answer = (data: unknown, last: number | null, left: number | null) => ({
    data,
    usage: usage(last, left),
    httpStatus: 200,
    durationMs: 1,
    receivedAt: NOW.toISOString(),
    attempts: 1,
  });
  const event = (n: number) => ({
    id: `g${n}`,
    sport_key: "americanfootball_nfl",
    commence_time: game(n).kickoff,
    home_team: game(n).homeTeam,
    away_team: game(n).awayTeam,
  });
  const market = (key: string, outcomes: unknown[]) => ({
    key,
    last_update: "2027-01-03T15:59:00Z",
    outcomes,
  });
  const td = (book: string, outcomes: [string, number][]) => ({
    key: book,
    title: book,
    markets: [
      market(
        "player_anytime_td",
        outcomes.map(([name, price]) => ({ name, price, description: "Sam Synthetic" })),
      ),
    ],
  });
  const ml = (book: string, home: number, away: number) => ({
    key: book,
    title: book,
    markets: [
      market("h2h", [
        { name: game(1).homeTeam, price: home },
        { name: game(1).awayTeam, price: away },
      ]),
    ],
  });
  const client = (left = 500) => ({
    fetchEvents: vi.fn(async () => answer([event(1), event(2)], 0, left)),
    fetchOdds: vi.fn(async () =>
      answer(
        [{ ...event(1), bookmakers: [ml("pinnacle", -110, -110), ml("fanduel", 105, -125)] }],
        3,
        left - 3,
      ),
    ),
    fetchEventOdds: vi.fn(async ({ eventId }: { eventId: string }) => {
      if (eventId === "g2") throw new Error("timed out");
      const books = [
        td("pinnacle", [
          ["Yes", 200],
          ["No", -260],
        ]),
        td("fanduel", [["Yes", 220]]),
      ];
      return answer({ ...event(1), bookmakers: books }, 1, left - 4);
    }),
  });

  it("turns answers into valued prices and counts every credit, failures at full price", async () => {
    const got = await fetchBoostPrices(client() as never, [boost()], { ...options, floor: 25 });
    expect(got).toMatchObject({ creditsUsed: 5, creditsRemaining: 496, failed: 1, leftOut: 0 });
    expect(got.legs.map((l) => `${l.market} ${l.side}`).sort()).toEqual([
      "anytime_td yes",
      "moneyline away",
      "moneyline home",
    ]);
  });

  it("leaves the floor on the key", async () => {
    const low = client(28);
    const got = await fetchBoostPrices(low as never, [boost()], { ...options, floor: 25 });
    expect(got.creditsUsed).toBe(3);
    expect(low.fetchEventOdds).not.toHaveBeenCalled();
    const empty = client(20);
    await fetchBoostPrices(empty as never, [boost()], { ...options, floor: 25 });
    expect(empty.fetchOdds).not.toHaveBeenCalled();
  });
});
