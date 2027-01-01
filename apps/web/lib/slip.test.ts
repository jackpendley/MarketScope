import type { LiveGameRow } from "@marketscope/db";
import { liveLegs } from "@marketscope/shared";
import { describe, expect, it } from "vitest";
import {
  MOST_LEGS,
  namedPlayers,
  NEW_LEG,
  parseSlip,
  toSlipDraft,
  type SlipDraft,
  type SlipReading,
} from "./slip";

const GAMES = [
  { eventId: "g1", homeTeam: "Detroit Lions", awayTeam: "Green Bay Packers", kickoff: "x" },
  { eventId: "g2", homeTeam: "Buffalo Bills", awayTeam: "Miami Dolphins", kickoff: "x" },
];
const none = { team: null, player: null, side: null, line: null };
const reading = (over: Partial<SlipReading> = {}): SlipReading => ({
  book: "draftkings",
  sameGame: true,
  teams: ["Lions", "Packers"],
  price: 350,
  boostedPrice: 438,
  stake: 25,
  legs: [
    { ...none, bet: "spread", team: "Packers", line: 3.5 },
    { ...none, bet: "receiving_yards", player: "Synthetic Receiver", side: "over", line: 59.5 },
  ],
  ...over,
});
const draft = (over: Partial<SlipDraft> = {}) => ({ ...toSlipDraft(reading(), GAMES), ...over });

describe("a slip read from a picture", () => {
  it("fills the form, with the game found from its teams", () => {
    expect(draft()).toMatchObject({
      book: "draftkings",
      game: "g1",
      price: "+350",
      boostedPrice: "+438",
      stake: "25",
      legs: [
        { bet: "spread", team: "away", line: "+3.5" },
        { bet: "receiving_yards", player: "Synthetic Receiver", side: "over", line: "59.5" },
      ],
    });
  });

  it("leaves what it can't place for the reader", () => {
    const lost = toSlipDraft(
      reading({ teams: ["Lions", "Bills"], book: null, stake: null }),
      GAMES,
    );
    expect(lost).toMatchObject({ book: "", game: "", stake: "10" });
    expect(lost.legs[0]!.team).toBe("");
    // No team at all must not fall on the first game.
    expect(toSlipDraft(reading({ teams: [], legs: [] }), GAMES).game).toBe("");
    const many = reading({ legs: Array(20).fill(reading().legs[1]) });
    expect(toSlipDraft(many, GAMES).legs).toHaveLength(MOST_LEGS);
  });
});

describe("the corrected slip", () => {
  it("becomes numbers, without what a kind of bet doesn't use", () => {
    const got = parseSlip(
      draft({
        price: " +1,200 ",
        boostedPrice: "",
        legs: [
          { ...NEW_LEG, bet: "moneyline", team: "home", player: "Left Over", line: "9.5" },
          { ...NEW_LEG, bet: "spread", team: "away", line: "−2.5" },
          { ...NEW_LEG, bet: "anytime_td", player: " Synthetic Back ", team: "away", line: "1" },
        ],
      }),
    );
    expect(got).toEqual({
      slip: {
        ...{ book: "draftkings", game: "g1", price: 1200, boostedPrice: null, stake: 25 },
        legs: [
          { ...none, bet: "moneyline", team: "home" },
          { ...none, bet: "spread", team: "away", line: -2.5 },
          { ...none, bet: "anytime_td", player: "Synthetic Back" },
        ],
      },
    });
  });

  it("names the first thing to fix", () => {
    const error = (over: Partial<SlipDraft>) => {
      const got = parseSlip(draft(over));
      return "error" in got ? got.error : null;
    };
    expect(error({ book: "" })).toBe("Choose the book.");
    expect(error({ game: "" })).toBe("Choose the game.");
    expect(error({ price: "" })).toMatch(/slip's price/);
    expect(error({ price: "3.5" })).toMatch(/slip's price/);
    expect(error({ boostedPrice: "50" })).toMatch(/boosted price/);
    expect(error({ stake: "0" })).toMatch(/the bet/);
    const legs = (l: Partial<typeof NEW_LEG>) => ({ legs: [{ ...NEW_LEG, ...l }] });
    expect(error(legs({}))).toBe("Bet 1 needs its player.");
    expect(error(legs({ player: "Someone" }))).toBe("Bet 1 needs its line.");
    expect(error(legs({ bet: "spread", line: "3.5" }))).toBe("Bet 1 needs its team.");
    expect(error(legs({ bet: "total", line: "45.25" }))).toMatch(/whole or half/);
    expect(error(legs({ bet: "total", line: "abc" }))).toMatch(/whole or half/);
  });
});

it("turns valued live prices into legs, dated by the older of the two books", () => {
  const quote = (bookmakerKey: string, minute: number, over = {}) => ({
    bookmakerKey,
    market: "h2h" as const,
    selection: "HOME" as const,
    point: null,
    americanPrice: -110,
    bookmakerUpdatedAt: `2027-01-03T17:${minute}:00.000Z`,
    ...over,
  });
  const worth = { value: 0, win: 0.5238, push: 0 };
  const game = (quotes: LiveGameRow["quotes"]): LiveGameRow => ({
    providerEventId: "g1",
    homeTeam: "Detroit Lions",
    awayTeam: "Green Bay Packers",
    kickoff: "2027-01-05T17:00:00.000Z",
    observedAt: "2027-01-03T17:30:00.000Z",
    quotes,
  });
  const legs = liveLegs([
    game([
      quote("pinnacle", 10),
      quote("draftkings", 20, worth),
      quote("williamhill_us", 11, worth),
      quote("fanduel", 20), // not valued
      quote("ballybet", 20, { ...worth, bookmakerUpdatedAt: null }),
      quote("bovada", 20, worth), // not one of our books
    ]),
  ]);
  expect(legs.map((l) => [l.bookId, l.eventId, l.pricedAt])).toEqual([
    ["draftkings", "g1", "2027-01-03T17:10:00.000Z"],
    ["caesars", "g1", "2027-01-03T17:10:00.000Z"],
  ]);
  expect(liveLegs([game([quote("draftkings", 20, worth)])])).toEqual([]);
});

it("finds players however the app writes the name", () => {
  const players = [{ name: "Synthetic Runner Jr." }, { name: "Other One" }];
  expect(namedPlayers(players, "synthetic runner")).toHaveLength(1);
  expect(namedPlayers([...players, { name: "Synthetic Runner" }], "Synthetic Runner")).toHaveLength(
    2,
  );
});
