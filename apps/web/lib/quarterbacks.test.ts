import type { AvailabilityRow, NewsRow, QbGame } from "@marketscope/db";
import { describe, expect, it } from "vitest";
import cases from "./generated/synthetic-qb-cases.json";
import { cardText, teamAvailability } from "./injuries-view";
import { marginDist, pHome } from "./margin-dist";
import {
  gameQuarterbacks,
  namedStarter,
  qbNote,
  resultText,
  shownEstimate,
  type GameQbInput,
} from "./quarterbacks";

// Synthetic quarterbacks in the situations of week 17, 2026 (HOM and AWY are made up). The team's last game was on
// December 27, the estimate was made on the 29th, and the game is on January 3.
const LAST = "2026-12-27T18:00:00.000Z";
const NOW = "2026-12-29T15:00:00.000Z";
const KICKOFF = "2027-01-03T18:00:00.000Z";
const VERSION = "ratings-v1.1";
const dist = marginDist(VERSION)!;

const qb = (over: Partial<AvailabilityRow>): AvailabilityRow => ({
  team: "HOM",
  playerId: "starter",
  playerName: "Sam Starter",
  position: "QB",
  unit: "qb",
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
  pMiss: 1,
  impact: 0,
  inModel: false,
  source: null,
  qbRole: "backup",
  qbRating: -0.1,
  significant: false,
  valueWhenPlaying: null,
  returnRate: null,
  returnRateN: null,
  predictedAt: "2026-12-29T09:00:00.000Z",
  ...over,
});
const starter = qb({ qbRole: "expected", qbRating: 0.08, pMiss: 0, impact: 1.8, inModel: true });
const backup = qb({ playerId: "backup", playerName: "Ben Backup", qbRating: -0.15 });
const third = qb({ playerId: "third", playerName: "Theo Third Jr.", qbRating: -0.106 });
const visitor = qb({ ...starter, team: "AWY", playerId: "visitor", playerName: "Vic Visitor" });

const espn = (over: Partial<NewsRow>): NewsRow => ({
  source: "espn",
  gsisId: "starter",
  playerName: "Sam Starter",
  team: "HOM",
  position: "QB",
  status: "Active",
  depthOrder: null,
  injury: null,
  returnDate: null,
  note: null,
  fantasyStatus: null,
  sourceUpdatedAt: "2026-12-28T17:00:00.000Z",
  firstSeenAt: "2026-12-28T21:00:00.000Z",
  polledAt: "2026-12-29T09:00:00.000Z",
  ...over,
});
const sleeper = (id: string, depthOrder: number, over: Partial<NewsRow> = {}) =>
  espn({
    source: "sleeper",
    gsisId: id,
    playerName: id,
    depthOrder,
    sourceUpdatedAt: null,
    ...over,
  });

const out = espn({ status: "Out", injury: "Lower Leg Fracture", returnDate: "2027-01-10" });
const questionable = espn({ status: "Questionable", injury: "Knee", returnDate: "2027-01-03" });

const played = (starterId: string | null, mostSnapsId = starterId, kickoffUtc = LAST): QbGame => ({
  team: "HOM",
  kickoffUtc,
  starterId,
  mostSnapsId,
});

const NEW_YORK = "America/New_York";
const game = (over: Partial<GameQbInput> = {}) =>
  gameQuarterbacks({
    homeTeam: "HOM",
    awayTeam: "AWY",
    kickoffUtc: KICKOFF,
    zone: NEW_YORK,
    final: false,
    estimate: { version: VERSION, expectedMargin: 1.2, pHome: pHome(dist, 1.2) },
    rows: [starter, backup, third, visitor],
    news: [],
    games: [played("starter")],
    at: NOW,
    ...over,
  })!;

describe("the restated estimate", () => {
  // Written by apps/football/tests/test_qb_restatement.py: the model's own output with each quarterback entered.
  it.each(cases.cases)("equals the model's own estimate: $name", (c) => {
    const rows = Object.entries(c.used).flatMap(([team, entered]) => {
      const [starts, alternate, chance] = entered as [string, string | null, number];
      const ids = Object.keys(c.ratings).filter((id) => id[0] === team[0]);
      return ids.map((id) =>
        qb({
          team,
          playerId: id,
          playerName: id,
          qbRole: id === starts ? "expected" : id === alternate ? "alternate" : "backup",
          qbRating: c.ratings[id as keyof typeof c.ratings],
          pMiss: id === starts ? 1 - chance : id === alternate ? chance : 1,
        }),
      );
    });
    const starts = c.used[c.team as "HOM" | "AWY"][0] as string;
    const g = game({
      estimate: { version: cases.version, expectedMargin: c.stored.margin, pHome: c.stored.pHome },
      rows,
      news: [{ ...questionable, gsisId: starts, team: c.team }],
      games: [{ ...played(`${c.team[0]}2`, undefined, "2026-12-13T18:00:00.000Z"), team: c.team }],
    });
    const t = c.team === "HOM" ? g.home : g.away;
    const q = [t.used, ...t.next].find((x) => x.id === c.enters)!;
    expect(q.result!.margin).toBeCloseTo(c.model.margin, 9);
    expect(q.result!.pHome).toBeCloseTo(c.model.pHome, 9);
  });

  it("isn't made without both ratings, or from another version's distribution", () => {
    const bare = game({ rows: [starter, visitor], news: [questionable, sleeper("backup", 2)] });
    expect(bare.home.next[0]).toMatchObject({ id: "backup", result: null }); // a row stored before MS-165
    expect(bare.home.used.result!.margin).toBeCloseTo(1.2);
    for (const estimate of [
      { version: "ratings-v1.2", expectedMargin: 1.2, pHome: 0.54 }, // its QB also changes the coach pairing
      { version: VERSION, expectedMargin: 1.2, pHome: 0.9 },
    ])
      expect(game({ estimate, news: [questionable] }).home.used.result).toBeNull();
    // A stored chance below 1 whose alternate isn't known can't be undone.
    const half = game({ rows: [{ ...starter, pMiss: 0.363 }, backup, visitor] });
    expect(half.home.used.result).toBeNull();
  });
});

describe("the starter the estimate used is out (NE, NO)", () => {
  const rows = [
    { ...starter, rosterStatus: "INA", significant: true },
    { ...backup, qbRole: "previous starter" },
    third,
    visitor,
  ];
  const g = game({ rows, news: [out, espn({ gsisId: "backup" })], games: [played("backup")] });

  it("says so with the source and time, and leads with the backup who has been starting", () => {
    expect(g.home.state).toBe("out");
    expect(qbNote(g.home, NEW_YORK)).toBe(
      "is out (Lower Leg Fracture; ESPN, Dec 28, 12:00 PM EST). Likely starter: Ben Backup (started the last game).",
    );
    const margin = 1.2 + dist.qbPoints! * (-0.15 - 0.08);
    expect(g.lead).toEqual({
      label: "with Backup",
      result: { margin, pHome: pHome(dist, margin) },
    });
    expect(resultText(g.lead!.result!, g.home, { homeTeam: "HOM", awayTeam: "AWY" })).toBe(
      "AWY by 3.6, HOM 40% to win",
    );
  });

  it("keeps the total and shows the replacement's score beside the market", () => {
    const e = { expectedMargin: 1.2, pHome: 0.54, homeScore: 22.6, awayScore: 21.4 };
    const s = shownEstimate(e, g);
    expect(s.label).toBe("with Backup");
    expect(s.homeScore! + s.awayScore!).toBeCloseTo(44);
    expect(s.homeScore! - s.awayScore!).toBeCloseTo(s.margin!);
    expect(shownEstimate(e, null)).toEqual({
      label: null,
      margin: 1.2,
      pHome: 0.54,
      homeScore: 22.6,
      awayScore: 21.4,
    });
  });

  it("never lists him, or whoever starts, among the absences", () => {
    expect(cardText(teamAvailability(rows, "HOM"))).toBeNull();
  });

  it("shows no number beside the market when the replacement has no stored rating", () => {
    const old = game({ rows: [starter, visitor], news: [out, sleeper("backup", 2)] });
    expect(old.lead).toEqual({ label: "no result stored yet", result: null });
    const s = shownEstimate(
      { expectedMargin: 1.2, pHome: 0.54, homeScore: 23, awayScore: 21 },
      old,
    );
    expect([s.margin, s.pHome, s.homeScore]).toEqual([null, null, null]);
  });

  it("replaces both when both teams' starters are out, and each result assumes the other's", () => {
    const both = game({
      rows: [...rows, qb({ team: "AWY", playerId: "relief", playerName: "Rae Relief" })],
      news: [
        out,
        { ...out, team: "AWY", gsisId: "visitor" },
        sleeper("relief", 2, { team: "AWY" }),
      ],
      games: [played("backup")],
    });
    const home = dist.qbPoints! * (-0.15 - 0.08);
    const away = -dist.qbPoints! * (-0.1 - 0.08);
    expect(both.lead!.label).toBe("with Relief and Backup");
    expect(both.lead!.result!.margin).toBeCloseTo(1.2 + home + away);
    expect(both.home.next[0]!.result!.margin).toBeCloseTo(1.2 + home + away);
  });
});

describe("the last starter left hurt (ratings-v1.5, NYJ)", () => {
  // The estimate expects the replacement, and weighs in the hurt starter's measured chance.
  const rows = [
    { ...starter, pMiss: 0.262 },
    { ...backup, qbRole: "previous starter", pMiss: 0.738 },
    third,
    visitor,
  ];
  const estimate = { version: "ratings-v1.5", expectedMargin: 1.2, pHome: pHome(dist, 1.2) };

  it("shows both results, and says why the replacement is expected", () => {
    const g = game({ rows, estimate, games: [played("backup")] });
    expect(g.lead).toBeNull();
    expect(shownEstimate({ ...estimate, homeScore: 22, awayScore: 21 }, g)).toMatchObject({
      label: "weighing both quarterbacks",
      margin: 1.2,
    });
    expect(qbNote(g.home, NEW_YORK)).toBe(
      "is the likely starter: Ben Backup left the last game hurt, and 26% of such starters play the next one.",
    );
    // Undoing the weighing: 0.262 of the gap between the two ratings, and the two results average to the estimate.
    const [used, next] = [g.home.used.result!, g.home.next[0]!.result!];
    expect(used.margin).toBeCloseTo(1.2 + dist.qbPoints! * 0.262 * 0.23);
    expect(0.738 * used.margin + 0.262 * next.margin).toBeCloseTo(1.2);
  });

  it("adds what ESPN says about him, and leaves him out once he is ruled out", () => {
    const g = game({
      rows,
      estimate,
      games: [played("backup")],
      news: [{ ...questionable, gsisId: "backup" }],
    });
    expect(qbNote(g.home, NEW_YORK)).toMatch(
      /Ben Backup left the last game hurt and is questionable \(Knee; ESPN, .*\), and 26%/,
    );
    const ruledOut = game({ rows, estimate, news: [{ ...out, gsisId: "backup" }] });
    expect(ruledOut.home.next.map((q) => q.id)).not.toContain("backup");
  });

  it("restates with ratings-v1.1's own numbers, since the parameters are the same", () => {
    expect(marginDist("ratings-v1.5")).toEqual(marginDist("ratings-v1.1"));
  });
});

describe("the starter is Doubtful (NYG)", () => {
  it("counts as out, and leads with the backup ESPN says is stepping in", () => {
    const g = game({
      news: [
        espn({ status: "Doubtful", injury: "Right Thumb Fracture", returnDate: "2027-01-10" }),
        espn({
          gsisId: "third",
          playerName: "Theo Third Jr.",
          note: "Third will step in as the Giants' starting quarterback Week 17 versus the Cowboys.",
        }),
      ],
    });
    expect(g.home.state).toBe("out");
    expect(g.lead!.label).toBe("with Third");
    expect(g.lead!.result!.margin).toBeCloseTo(1.2 + dist.qbPoints! * (-0.106 - 0.08));
    expect(qbNote(g.home, NEW_YORK)).toContain("is doubtful (Right Thumb Fracture; ESPN,");
    expect(qbNote(g.home, NEW_YORK)).toContain("Likely starter: Theo Third Jr. (named by ESPN,");
  });

  it("counts on the official report too, but not in an entry from before the last game", () => {
    const report = game({ rows: [{ ...starter, reportStatus: "Doubtful" }, backup, visitor] });
    expect(report.home.status).toMatchObject({ kind: "out", text: "is doubtful" });
    const old = espn({ status: "Doubtful", sourceUpdatedAt: "2026-12-24T17:00:00.000Z" });
    expect(game({ news: [old], games: [played("backup")] }).home.state).toBe("doubt");
  });
});

describe("the starter is in doubt", () => {
  it("shows both results, the reliever who finished the last game second (NYJ)", () => {
    const g = game({
      news: [questionable, sleeper("third", 2), sleeper("backup", 3)],
      games: [played("starter", "backup")],
    });
    expect(g.home.state).toBe("doubt");
    expect(g.lead).toBeNull(); // the stored estimate still leads, labeled with whom it assumes
    expect(qbNote(g.home, NEW_YORK)).toBe(
      "is questionable (Knee; ESPN, Dec 28, 12:00 PM EST). " +
        "Likely starter if he sits: Ben Backup (took most of the snaps in the last game).",
    );
    expect(g.home.used.result!.margin).toBeCloseTo(1.2);
    expect(g.home.next.map((q) => q.name)).toEqual(["Ben Backup"]);
    expect(g.home.next[0]!.result!.margin).toBeCloseTo(1.2 - dist.qbPoints! * 0.23);
    const e = { expectedMargin: 1.2, pHome: 0.54, homeScore: null, awayScore: null };
    expect(shownEstimate(e, g)).toMatchObject({ label: "with Starter", margin: 1.2 });
  });

  it("uses an earlier start before the depth chart (NYG)", () => {
    const g = game({
      news: [questionable, sleeper("backup", 2)],
      games: [played("starter"), played("third", "third", "2026-10-18T17:00:00.000Z")],
    });
    expect(g.home.next[0]).toMatchObject({ name: "Theo Third Jr.", why: "last started on Oct 18" });
  });

  it("falls back to the depth charts, and says so when they disagree", () => {
    const rows = [starter, { ...backup, qbRole: "alternate" }, third, visitor];
    const one = game({ rows, news: [questionable, sleeper("backup", 2)] });
    expect(one.home.next).toHaveLength(1);
    expect(qbNote(one.home, NEW_YORK)).toContain("Ben Backup (next on the depth chart).");
    const two = game({ rows, news: [questionable, sleeper("third", 2)] });
    expect(two.home.next.map((q) => q.name)).toEqual(["Ben Backup", "Theo Third Jr."]);
    expect(qbNote(two.home, NEW_YORK)).toContain(
      "Who starts if he sits is unclear: Ben Backup (next on the depth chart) or " +
        "Theo Third Jr. (next on Sleeper's depth chart).",
    );
  });

  it("names both when one backup started the last game and another finished it", () => {
    const g = game({ news: [out], games: [played("backup", "third")] });
    expect(g.home.next.map((q) => q.name)).toEqual(["Ben Backup", "Theo Third Jr."]);
    expect(g.lead).toEqual({ label: "starter unclear", result: null });
  });

  it("takes a chance the estimate itself gave him", () => {
    const rows = [
      { ...starter, pMiss: 0.363, reportStatus: "Questionable", injury: "Ankle" },
      { ...backup, qbRole: "alternate", pMiss: 0.637 },
      visitor,
    ];
    const g = game({ rows, news: [espn({})] });
    expect(g.home.chance).toBeCloseTo(0.637);
    expect(qbNote(g.home, NEW_YORK)).toContain(
      "is questionable, and ESPN lists him active (Ankle; injury report).",
    );
    expect(g.home.used.result!.margin).toBeCloseTo(1.2 + dist.qbPoints! * 0.363 * 0.23);
  });

  it("doubts a starter who was inactive last week until something says he is back", () => {
    const rows = [{ ...starter, rosterStatus: "INA" }, backup, visitor];
    const silent = game({ rows, games: [played("backup")] });
    expect(qbNote(silent.home, NEW_YORK)).toContain(
      "was inactive last week, and no report says he is back.",
    );
    expect(game({ rows, news: [espn({})], games: [played("backup")] }).home.state).toBe("set");
  });
});

describe("the estimate already expects the right quarterback (MIA, PIT)", () => {
  const rows = [
    starter,
    { ...backup, qbRole: "previous starter" },
    { ...third, rosterStatus: "INA" },
    visitor,
  ];
  const named = espn({ note: "Starter is expected to be the team's starting quarterback Sunday." });

  it("names him as the starter and the hurt quarterback as why, whatever Sleeper's order says", () => {
    const g = game({
      rows,
      news: [
        named,
        { ...out, gsisId: "backup", injury: "Groin Surgery" },
        sleeper("backup", 1, { status: "Questionable", injury: "Groin" }),
        sleeper("third", 2, { status: "Out", injury: "Coach's Decision" }),
        sleeper("starter", 3),
      ],
      games: [played("backup")],
    });
    expect(g.home).toMatchObject({ state: "set", next: [], sleeperQb1: null });
    expect(g.lead).toBeNull();
    expect(qbNote(g.home, NEW_YORK)).toBe(
      "starts for Ben Backup, who is out (Groin Surgery; ESPN, Dec 28, 12:00 PM EST). " +
        "ESPN reports he starts (Dec 28, 12:00 PM EST).",
    );
  });

  it("points out Sleeper's healthy QB1 only when no report settles it", () => {
    const chart = [sleeper("backup", 1)];
    expect(game({ rows, news: chart }).home.sleeperQb1).toBe("Ben Backup");
    expect(game({ rows, news: [named, ...chart] }).home.sleeperQb1).toBeNull();
  });

  it("shows both when ESPN names someone else", () => {
    const g = game({
      news: [
        espn({ gsisId: "backup", note: "The coach said Monday that Backup will start Week 17." }),
      ],
    });
    expect(qbNote(g.home, NEW_YORK)).toBe(
      "may not start: Ben Backup is reported to start (ESPN, Dec 28, 12:00 PM EST). " +
        "Likely starter if he sits: Ben Backup (named by ESPN, Dec 28, 12:00 PM EST).",
    );
  });
});

describe("what counts as news", () => {
  it("ignores anything dated after the page's time or kickoff", () => {
    const late = { ...out, sourceUpdatedAt: "2026-12-29T16:00:00.000Z" };
    expect(game({ news: [late] }).home.state).toBe("set");
    expect(game({ news: [late], at: "2026-12-29T17:00:00.000Z" }).home.state).toBe("out");
  });

  it("ignores an old status once he has started since, and doubts one he hasn't answered", () => {
    const old = { ...out, sourceUpdatedAt: "2026-12-20T15:00:00.000Z", returnDate: "2026-12-27" };
    expect(game({ news: [old] }).home.state).toBe("set");
    const missed = game({ news: [old], games: [played("backup")] });
    expect(missed.home.status).toMatchObject({ kind: "doubt", text: "was last listed out" });
    // A return date after this game settles it, however old the entry is.
    const long = game({
      news: [{ ...old, returnDate: "2027-01-10" }],
      games: [played("backup")],
    });
    expect(long.home.state).toBe("out");
  });

  it("reads the game-day inactive list, but not last week's", () => {
    const at = "2027-01-03T17:00:00.000Z";
    const inactive = espn({
      fantasyStatus: "INACTIVE",
      sourceUpdatedAt: "2027-01-03T16:32:00.000Z",
    });
    expect(qbNote(game({ news: [inactive], at }).home, NEW_YORK)).toContain(
      "is inactive (ESPN, Jan 3",
    );
    const scratch = { ...inactive, status: "Active", sourceUpdatedAt: "2026-12-28T17:00:00.000Z" };
    expect(game({ news: [scratch], at }).home.state).toBe("set");
  });

  it("skips backups who can't play", () => {
    const g = game({
      news: [
        out,
        espn({ gsisId: "backup", status: "Injured Reserve", injury: "Shoulder" }),
        sleeper("third", 3),
      ],
      games: [played("backup")],
    });
    expect(g.home.next.map((q) => q.name)).toEqual(["Theo Third Jr."]);
    const none = game({
      rows: [starter, { ...backup, rosterStatus: "RES" }, visitor],
      news: [out],
    });
    expect(qbNote(none.home, NEW_YORK)).toContain("We have no healthy backup on file.");
    expect(none.lead).toEqual({ label: "starter unclear", result: null });
  });

  it("keeps a finished game's stored estimate, and gives nothing without a breakdown", () => {
    const final = game({ news: [out], final: true });
    expect(final.home.state).toBe("out");
    expect([final.lead, final.home.used.result]).toEqual([null, null]);
    expect(game({ rows: [] })).toBeNull();
  });
});

describe("reading who a note names", () => {
  it.each([
    ["Starter is expected to be the Dolphins' starting quarterback for two games.", "starts"],
    ["The coach said that Starter will start Week 17 versus the Titans.", "starts"],
    ["Coach confirmed that Starter will be the Cardinals&#39; starting quarterback.", "starts"],
    ["Starter (chest/ribs) is expected to start Sunday's game.", "starts"],
    ["Starter will step in as the Giants' starting quarterback Week 17.", "starts"],
    ["Starter will make his fourth start of the season Sunday.", "starts"],
    ["Starter (knee) will remain the starting quarterback if he's available.", "if"],
    ["Starter would start if Smith can't play.", "if"],
    ["Starter is not expected to start again this season.", null],
    ["Starter won't start Sunday's game.", null],
    ["Starter will likely be the backup quarterback behind Kyle McCord.", null],
    ["Johnson is active as the backup quarterback behind starter Carson Beck.", null],
    ["Starter will start throwing this week.", null],
    ["Starter will move into a backup role, as they plan to start Daniel Jones.", null],
    ["Starter completed nine of 13 passes in Sunday's loss.", null],
    [null, null],
  ])("%s → %s", (note, want) => {
    expect(namedStarter(note, "Sam Starter")).toBe(want);
  });

  it("matches the last name, without a suffix", () => {
    expect(namedStarter("Third will start Sunday.", "Theo Third Jr.")).toBe("starts");
    expect(namedStarter("Thirdman will start Sunday.", "Theo Third Jr.")).toBeNull();
  });
});
