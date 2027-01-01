import { describe, expect, it } from "vitest";
import { eventPrices, isScorerProp, pinnacleProp, playerKey } from "./props";

type Outcome = { name: string; description: string; price: number; point?: number };
const payload = (key: string, outcomes: Outcome[], book = "pinnacle") => ({
  id: "synthetic",
  bookmakers: [{ key: book, markets: [{ key, outcomes }] }],
});
const pair = (point: number, over: number, under: number, description = "Synthetic Player") => [
  { name: "Over", description, price: over, point },
  { name: "Under", description, price: under, point },
];
const bet = { player: "synthetic player", stat: "receptions", side: "over" as const, line: 4.5 };

describe("Pinnacle's price for a logged prop", () => {
  it("reads names the same way whatever the spelling", () => {
    for (const name of ["Kenneth Walker III (SEA)", "kenneth walker", "Kenneth  Walker III."])
      expect(playerKey(name)).toBe("kenneth walker");
    expect(playerKey("D'Andre Swift")).toBe(playerKey("DAndre Swift"));
    expect(playerKey("Amon-Ra St. Brown")).toBe("amon ra st brown");
  });

  it("takes the margin out evenly and prefers the bet's own line", () => {
    const p = payload("player_receptions", [...pair(5.5, -110, -110), ...pair(4.5, -160, 120)]);
    const over = pinnacleProp(p, bet)!;
    expect(over.line).toBe(4.5);
    expect(over.chance).toBeCloseTo(0.5 + (160 / 260 - 100 / 220) / 2, 6);
    expect(pinnacleProp(p, { ...bet, side: "under" })!.chance).toBeCloseTo(1 - over.chance, 6);
    expect(pinnacleProp(p, { ...bet, line: 6.5 })).toEqual({ line: 5.5, chance: 0.5 });
  });

  it("puts a scorer's margin mostly on yes", () => {
    const p = payload("player_anytime_td", [
      { name: "Yes", description: "Synthetic Player", price: 150 },
      { name: "No", description: "Synthetic Player", price: -200 },
    ]);
    const got = pinnacleProp(p, { ...bet, stat: "anytime_td", side: "yes", line: null })!;
    expect(got.line).toBeNull();
    expect(got.chance).toBeCloseTo(0.4 - 0.6098 * (0.4 + 2 / 3 - 1), 6);
    expect(isScorerProp("first_td")).toBe(true);
    expect(isScorerProp("receptions")).toBe(false);
  });

  it("says nothing without both sides, that player, that stat or Pinnacle", () => {
    const both = pair(4.5, -110, -110);
    expect(pinnacleProp(payload("player_receptions", [both[0]!]), bet)).toBeNull();
    expect(pinnacleProp(payload("player_receptions", both), { ...bet, player: "x" })).toBeNull();
    expect(pinnacleProp(payload("player_rush_yds", both), bet)).toBeNull();
    expect(pinnacleProp(payload("player_receptions", both, "fanduel"), bet)).toBeNull();
    expect(pinnacleProp({ message: "no such event" }, bet)).toBeNull();
  });

  it("leaves out only the prices it can't use", () => {
    const answer = {
      bookmakers: [
        {
          key: "fanduel",
          markets: [
            {
              key: "player_receptions",
              // Decimal 1.00 has no American price, and arrives as 0, nothing or a word.
              outcomes: [
                { name: "Over", description: "Synthetic Player", price: 0, point: 1.5 },
                { name: "Over", description: "Synthetic Player", price: null, point: 2.5 },
                { name: "Over", description: "Synthetic Player", price: "-Infinity", point: 3.5 },
                { name: "Over", description: "Synthetic Player", price: 99, point: 3.5 },
                { name: "Over", description: "Synthetic Player", point: 3.5 },
                null,
                { name: "Under", description: "Synthetic Player", price: -110, point: 4.5 },
              ],
            },
          ],
        },
        payload("player_receptions", pair(4.5, -110, -110)).bookmakers[0],
      ],
    };
    expect(eventPrices(answer).map((p) => [p.book, p.outcome, p.line, p.americanPrice])).toEqual([
      ["fanduel", "Under", 4.5, -110],
      ["pinnacle", "Over", 4.5, -110],
      ["pinnacle", "Under", 4.5, -110],
    ]);
    expect(pinnacleProp(answer, bet)).toEqual({ line: 4.5, chance: 0.5 });
    expect(eventPrices({ message: "no such event" })).toEqual([]);
  });
});
