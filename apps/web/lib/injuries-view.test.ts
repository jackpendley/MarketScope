import { describe, expect, it } from "vitest";
import type { AvailabilityRow, NewsRow } from "@marketscope/db";
import {
  cardText,
  effectText,
  espnFor,
  espnText,
  newsSince,
  playsOrOut,
  qbChangeText,
  returnText,
  scenarioText,
  sleeperQb1,
  statusText,
  teamAvailability,
  valueBesideText,
  valueText,
} from "./injuries-view";
import { marginDist, pHome } from "./margin-dist";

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
  valueWhenPlaying: null,
  returnRate: null,
  returnRateN: null,
  predictedAt: "2026-12-20T13:42:00.000Z",
  ...over,
});

const news = (over: Partial<NewsRow>): NewsRow => ({
  source: "espn",
  gsisId: "x",
  playerName: "Player",
  team: "MIA",
  position: "T",
  status: "Injured Reserve",
  depthOrder: null,
  injury: "Knee",
  returnDate: null,
  note: null,
  sourceUpdatedAt: "2026-12-12T23:12:00.000Z",
  firstSeenAt: "2026-12-12T23:30:00.000Z",
  polledAt: "2026-12-20T21:00:00.000Z",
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
      "Missed 5 games; eligible, designated to return (practicing)",
    );
    expect(
      returnText(
        row({
          gamesMissed: 4,
          gamesUntilEligible: 0,
          rosterCode: "R01",
          starterShare: 0.9,
          returnRate: 0.137,
          returnRateN: 608,
        }),
      ),
    ).toBe(
      "Missed 4 games; eligible, not designated to return · 14% of starters in that spot played the next game",
    );
    // Too few cases behind a rate: no percentage.
    expect(
      returnText(row({ gamesMissed: 4, gamesUntilEligible: 0, returnRate: 0.2, returnRateN: 5 })),
    ).toBe("Missed 4 games; eligible, not designated to return");
    expect(returnText(row({ gamesMissed: 2 }))).toBe("Out 2 games");
    expect(returnText(row({}))).toBeNull();
  });

  it("shows the model's term, or says a long absence is already in the ratings", () => {
    expect(effectText(row({ inModel: true, impact: -0.684 }))).toBe("−0.7 pts");
    expect(effectText(row({ pMiss: 1, starterShare: 0.9 }))).toBe("In the team ratings");
    expect(effectText(row({ unit: "rb", pMiss: 1, starterShare: 0.6 }))).toBe("Not in the model");
    expect(effectText(row({ pMiss: 0.323 }))).toBe("–");
  });

  it("summarizes a team: QB change, starters out, and the estimate's terms", () => {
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

  it("sorts significant absences by value when playing and says what each is worth", () => {
    const rows = [
      row({ playerName: "Guard", significant: true, pMiss: 1, valueWhenPlaying: 0.4 }),
      row({
        playerName: "Receiver",
        unit: "skill",
        significant: true,
        pMiss: 1,
        valueWhenPlaying: 0.8,
      }),
      row({ playerName: "Back", unit: "rb", significant: true, pMiss: 1, impact: 0 }),
    ];
    const t = teamAvailability(rows, "MIA");
    expect(t.startersOut.map((r) => r.playerName)).toEqual(["Receiver", "Guard", "Back"]);
    expect(valueText(t.startersOut[0]!)).toBe("worth 0.8 pts when he plays");
    expect(valueText(rows[2]!)).toBeNull();
  });

  it("attributes ESPN's status and estimated return, and flags news after the estimate", () => {
    const feed = [
      news({ returnDate: "2027-01-10" }),
      news({
        gsisId: "qb2",
        playerName: "Backup",
        status: "Active",
        sourceUpdatedAt: "2026-12-20T16:46:00.000Z",
        firstSeenAt: "2026-12-20T17:00:00.000Z",
      }),
      news({ source: "sleeper", gsisId: "qb3", playerName: "Third", depthOrder: 3 }),
      news({ source: "sleeper", gsisId: "qb2", playerName: "Backup", depthOrder: 1 }),
    ];
    expect(espnText(espnFor(feed, row({}))!)).toBe(
      "ESPN: Injured Reserve, estimated return Jan 10 (Dec 12)",
    );
    expect(espnFor(feed, row({ playerId: "nobody" }))).toBeNull();
    expect(newsSince(feed, "2026-12-20T13:42:00.000Z", "MIA").map((n) => n.playerName)).toEqual([
      "Backup",
    ]);
    expect(sleeperQb1(feed, "MIA")?.playerName).toBe("Backup");
    expect(sleeperQb1(feed, "GB")).toBeNull();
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

describe("if he plays / if he's out (ADR-132)", () => {
  const dist = marginDist("ratings-v1.1")!;
  // LA at home, favored by 3; Puka questionable (half a chance to miss) costs LA 0.6 pts in the estimate
  const puka = row({
    team: "LA",
    playerName: "Puka Nacua",
    unit: "skill",
    pMiss: 0.5,
    impact: -0.6,
    inModel: true,
  });
  const base = { homeTeam: "LA", expectedMargin: 3, pHome: pHome(dist, 3), dist, homeSpread: -3.5 };

  it("restates the estimate with his term at zero and at full", () => {
    const s = playsOrOut(puka, base)!;
    expect(s.plays.margin).toBeCloseTo(3.6, 6); // his −0.6 removed
    expect(s.out.margin).toBeCloseTo(2.4, 6); // his full term is −0.6 / 0.5 = −1.2
    expect(s.plays.win).toBeGreaterThan(s.out.win);
    expect(s.teamSpread).toBe(-3.5);
    expect(s.plays.cover! + s.plays.push!).toBeLessThanOrEqual(1);
  });

  it("works from the away side", () => {
    const away = row({ ...puka, team: "SF" });
    const s = playsOrOut(away, base)!;
    // SF's term is in SF's margin: with him SF's margin is −3 + 0.6 = −2.4; without −3.6
    expect(s.plays.margin).toBeCloseTo(-2.4, 6);
    expect(s.out.margin).toBeCloseTo(-3.6, 6);
    expect(s.teamSpread).toBe(3.5);
    expect(s.plays.win).toBeCloseTo(1 - pHome(dist, 2.4), 6);
  });

  it("only restates what the estimate's own math supports", () => {
    expect(playsOrOut(row({ ...puka, inModel: false }), base)).toBeNull();
    expect(playsOrOut(row({ ...puka, pMiss: 0 }), base)).toBeNull();
    expect(playsOrOut(row({ ...puka, qbRole: "expected" }), base)).toBeNull();
    expect(playsOrOut(puka, { ...base, dist: null })).toBeNull();
    expect(playsOrOut(puka, { ...base, pHome: 0.9 })).toBeNull(); // not the estimate's distribution
  });

  it("writes the scenario and the value beside it", () => {
    const s = playsOrOut(puka, base)!;
    expect(scenarioText(s.plays, s.teamSpread)).toMatch(/^\d+% to win, \d+% to cover -3\.5$/);
    expect(scenarioText(playsOrOut(puka, { ...base, homeSpread: null })!.plays, null)).toMatch(
      /^\d+% to win$/,
    );
    expect(valueBesideText(4.3)).toContain("about 1.4 pts after the opener");
    expect(valueBesideText(null)).toBeNull();
  });
});
