import { describe, expect, it } from "vitest";
import type { AvailabilityRow } from "@marketscope/db";
import {
  cardText,
  effectText,
  qbChangeText,
  returnText,
  statusText,
  teamAvailability,
} from "./injuries-view";

const row = (over: Partial<AvailabilityRow>): AvailabilityRow => ({
  team: "MIA",
  playerId: "x",
  playerName: "Player",
  position: "T",
  unit: "ol",
  reportStatus: null,
  practiceStatus: null,
  injury: null,
  rosterStatus: "ACT",
  rosterCode: "A01",
  reserveLabel: null,
  reserveSinceWeek: null,
  gamesMissed: null,
  gamesUntilEligible: null,
  pastRegularSeason: null,
  recentShare: null,
  starterShare: null,
  pMiss: 0,
  impact: 0,
  inModel: false,
  source: null,
  qbRole: null,
  qbRating: null,
  significant: false,
  predictedAt: "2026-12-20T13:42:00.000Z",
  ...over,
});

describe("injuries view", () => {
  it("states the designation, reserve list or departure, in that order", () => {
    expect(statusText(row({ reportStatus: "Out", reserveLabel: "Injured reserve" }))).toBe("Out");
    expect(statusText(row({ reserveLabel: "Injured reserve", rosterStatus: "RES" }))).toBe(
      "Injured reserve",
    );
    expect(statusText(row({ rosterStatus: "ABSENT" }))).toBe("No longer on the roster");
    expect(statusText(row({ practiceStatus: "Limited Participation in Practice" }))).toBe(
      "Practice report only",
    );
  });

  it("gives the IR minimum as a rule, not a forecast", () => {
    expect(
      returnText(row({ gamesMissed: 1, gamesUntilEligible: 3, pastRegularSeason: true })),
    ).toBe("Missed 1 game; eligible after 3 more games, not before the playoffs");
    expect(returnText(row({ gamesMissed: 5, gamesUntilEligible: 0, rosterCode: "R48" }))).toBe(
      "Missed 5 games; eligible to return (practising)",
    );
    expect(returnText(row({ gamesMissed: 2 }))).toBe("Out 2 games");
    expect(returnText(row({}))).toBeNull();
  });

  it("shows the model's term, or says a long absence is already in the ratings", () => {
    expect(effectText(row({ inModel: true, impact: -0.684 }))).toBe("−0.7 pts");
    expect(effectText(row({ pMiss: 1, starterShare: 0.9 }))).toBe("In the team ratings");
    expect(effectText(row({ unit: "rb", pMiss: 1, starterShare: 0.6 }))).toBe("Not in the model");
    expect(effectText(row({ pMiss: 0.323 }))).toBe("–");
  });

  it("summarises a team: QB change, starters out, and the estimate's terms", () => {
    const rows = [
      row({
        playerName: "Malik Willis",
        unit: "qb",
        qbRole: "expected",
        reportStatus: "Questionable",
        pMiss: 0.363,
        impact: -1.4,
        significant: true,
      }),
      row({ playerName: "Kyle McCord", unit: "qb", qbRole: "previous starter", pMiss: 1 }),
      row({
        playerName: "Left Tackle",
        position: "T",
        significant: true,
        inModel: true,
        impact: -0.7,
        pMiss: 1,
      }),
      row({ playerName: "Guard", position: "G", significant: true, pMiss: 1 }),
      row({ playerName: "Receiver", position: "WR", inModel: true, impact: -0.2, pMiss: 0.323 }),
      row({ team: "GB", playerName: "Corner", significant: true, pMiss: 1 }),
    ];
    const t = teamAvailability(rows, "MIA");
    expect(t.startersOut.map((r) => r.playerName)).toEqual(["Left Tackle", "Guard"]);
    expect(t.qbPoints).toBe(-1.4);
    expect(t.absencePoints).toBeCloseTo(-0.9);
    expect(qbChangeText(t)).toBe("QB Malik Willis (Questionable, 64% to start) for Kyle McCord");
    expect(cardText(t, 1)).toBe(
      "QB Malik Willis (Questionable, 64% to start) for Kyle McCord · T Left Tackle · 1 more",
    );
    expect(cardText(teamAvailability(rows, "NE"))).toBeNull();
  });

  it("doesn't call an unchanged, certain starter a QB change", () => {
    const t = teamAvailability(
      [row({ playerName: "Starter", unit: "qb", qbRole: "expected", impact: 0.3 })],
      "MIA",
    );
    expect(t.qbExpected).toBeNull();
    expect(t.qbPoints).toBe(0.3);
    expect(qbChangeText(t)).toBeNull();
  });
});
