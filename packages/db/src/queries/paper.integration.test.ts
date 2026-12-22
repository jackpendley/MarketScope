import { afterAll, beforeEach, describe, expect, it } from "vitest";
import {
  bookmakers,
  events,
  lineMoves,
  nflGames,
  nflTeams,
  paperPositions,
  paperTeasers,
  systemPicks,
} from "../schema";
import { openTestDb, resetDatabase } from "../testing";
import {
  listPaperPositionQuotes,
  listPaperPositions,
  listPaperTeasers,
  listSystemPicks,
  paperSeasons,
} from "./paper";

const { db, sql, close } = openTestDb();
afterAll(() => close());

const KICKOFF = "2026-10-25T17:00:00.000Z";
const position = (over: Partial<typeof paperPositions.$inferInsert> = {}) => ({
  strategy: "F1",
  mode: "live",
  gameId: "2026_08_KC_BUF",
  season: 2026,
  week: 8,
  kickoffUtc: KICKOFF,
  market: "spread",
  side: "BUF",
  line: 2.5,
  price: -110,
  bookmakerKey: "williamhill_us",
  quoteObservedAt: "2026-10-25T12:07:00.000Z",
  placedAt: "2026-10-25T12:20:00.000Z",
  ...over,
});

beforeEach(async () => {
  await resetDatabase(sql);
  await db
    .insert(bookmakers)
    .values({ key: "williamhill_us", displayName: "Caesars" })
    .onConflictDoNothing();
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
    gameId: "2026_08_KC_BUF",
    season: 2026,
    gameType: "REG",
    week: 8,
    kickoffUtc: KICKOFF,
    homeTeam: "BUF",
    awayTeam: "KC",
    neutralSite: false,
    divisionGame: false,
  });
});

describe("paper positions", () => {
  it("lists a season's positions with the game's teams", async () => {
    await db
      .insert(paperPositions)
      .values([position(), position({ strategy: "F2", mode: "reconstructed" })]);
    const rows = await listPaperPositions(db, { season: 2026, modes: ["live"] });
    expect(rows.map((r) => [r.strategy, r.homeTeam, r.awayTeam, r.line])).toEqual([
      ["F1", "BUF", "KC", 2.5],
    ]);
    expect(await paperSeasons(db)).toEqual([2026]);
    const one = (gameId: string) =>
      listPaperPositions(db, { season: 2026, modes: ["live"], gameId });
    expect(await one("2026_08_KC_BUF")).toHaveLength(1);
    expect(await one("2026_08_NYJ_NE")).toEqual([]);
  });

  it("allows grading but never a change to the placement", async () => {
    const [p] = await db
      .insert(paperPositions)
      .values(position())
      .returning({ id: paperPositions.id });
    await sql`UPDATE paper_positions SET result = 'win', clv = 0.5, graded_at = now() WHERE id = ${p!.id}`;
    await expect(sql`UPDATE paper_positions SET line = 3.5 WHERE id = ${p!.id}`).rejects.toThrow(
      /immutable/,
    );
    await expect(sql`UPDATE paper_positions SET price = -105 WHERE id = ${p!.id}`).rejects.toThrow(
      /immutable/,
    );
  });

  it("never deletes a live position; reconstructed ones can be replaced", async () => {
    await db
      .insert(paperPositions)
      .values([position(), position({ strategy: "F2", mode: "reconstructed" })]);
    await expect(sql`DELETE FROM paper_positions WHERE mode = 'live'`).rejects.toThrow(
      /cannot be deleted/,
    );
    await sql`DELETE FROM paper_positions WHERE mode = 'reconstructed'`;
    expect(await db.$count(paperPositions)).toBe(1);
  });

  it("rejects live positions placed after kickoff and quotes from after kickoff", async () => {
    await expect(
      db.insert(paperPositions).values(position({ placedAt: "2026-10-25T17:01:00Z" })),
    ).rejects.toThrow();
    await expect(
      db
        .insert(paperPositions)
        .values(position({ mode: "reconstructed", quoteObservedAt: "2026-10-25T17:00:00Z" })),
    ).rejects.toThrow();
    // A reconstructed position may be created after kickoff, from a quote observed before it.
    await db
      .insert(paperPositions)
      .values(position({ mode: "reconstructed", placedAt: "2026-10-26T11:00:00Z" }));
  });

  it("requires teaser legs to carry a teased line and other positions a price", async () => {
    await expect(
      db.insert(paperPositions).values(position({ market: "teaser_leg", price: null })),
    ).rejects.toThrow();
    await expect(db.insert(paperPositions).values(position({ price: null }))).rejects.toThrow();
    await db
      .insert(paperPositions)
      .values(position({ market: "teaser_leg", price: null, teasedLine: 8.5 }));
  });

  it("finds what every book offered at the moment of the quote, from the position's side", async () => {
    const AT = "2026-10-25T12:07:00.000Z";
    await db
      .insert(bookmakers)
      .values({ key: "fanduel", displayName: "FanDuel" })
      .onConflictDoNothing();
    const [event] = await db
      .insert(events)
      .values({
        providerEventId: "e1",
        season: 2026,
        sportKey: "americanfootball_nfl",
        homeTeam: "Buffalo Bills",
        awayTeam: "Kansas City Chiefs",
        commenceTimeUtc: KICKOFF,
      })
      .returning({ id: events.id });
    await sql`UPDATE nfl_games SET event_id = ${event!.id}`;
    const [run] = await sql<{ id: string }[]>`
      INSERT INTO ingestion_runs (job_key, provider, request_type, status)
      VALUES ('t', 'test', 'live', 'completed') RETURNING id`;
    const observe = (at: string, selection: string, market: string, point: number, price: number) =>
      sql`INSERT INTO odds_observations (ingestion_run_id, event_id, bookmaker_key, market_type, selection, point,
            american_price, observed_at, is_live)
          VALUES (${run!.id}, ${event!.id}, 'fanduel', ${market}, ${selection}, ${point}, ${price}, ${at}, false)`;
    await observe(AT, "HOME", "spreads", 2.5, -105);
    await observe(AT, "AWAY", "spreads", -2.5, -115);
    await observe(AT, "UNDER", "totals", 44.5, -108);
    await observe("2026-10-25T16:07:00.000Z", "HOME", "spreads", 9.5, -110); // later: never used
    const move = (changedAt: string, point: number | null, price1: number | null) => ({
      eventId: event!.id,
      bookmakerKey: "williamhill_us",
      marketType: "spreads" as const,
      changedAt,
      point,
      price1,
      price2: price1 && -112,
      source: "test",
    });
    await db.insert(lineMoves).values([
      move("2026-10-25T10:00:00Z", 3, -108),
      move("2026-10-25T13:00:00Z", 7, -110), // after the quote: never used
    ]);
    await db.insert(paperPositions).values([
      position({ bookmakerKey: "fanduel" }),
      position({ bookmakerKey: "fanduel", strategy: "F2", side: "KC", line: -2.5 }),
      position({
        bookmakerKey: "fanduel",
        strategy: "F7",
        market: "total",
        side: "under",
        line: 44.5,
      }),
      position({ strategy: "wong-V0", market: "teaser_leg", price: null, teasedLine: 8.5 }),
    ]);
    const args = { season: 2026, modes: ["live"] };
    const read = async () =>
      (await listPaperPositionQuotes(db, args)).map((q) => [
        q.positionId,
        q.bookmakerKey,
        q.line,
        q.price,
      ]);
    expect(await read()).toEqual([
      [1, "fanduel", 2.5, -105],
      [1, "williamhill_us", 3, -108],
      [2, "fanduel", -2.5, -115],
      [2, "williamhill_us", -3, -112],
      [3, "fanduel", 44.5, -108],
    ]);
    // Off the board at that moment: no price, rather than the last one.
    await db.insert(lineMoves).values(move("2026-10-25T11:00:00Z", null, null));
    expect((await read()).filter((q) => q[1] === "williamhill_us")).toEqual([]);
  });

  const ticket = (over: Partial<typeof paperTeasers.$inferInsert> = {}) => ({
    strategy: "wong-V0",
    mode: "live",
    season: 2026,
    week: 8,
    bookmakerKey: "williamhill_us",
    quoteObservedAt: "2026-10-25T12:07:00Z",
    placedAt: "2026-10-25T12:20:00Z",
    game1: "2026_08_KC_BUF",
    kickoff1: KICKOFF,
    side1: "BUF",
    line1: 2.5,
    teased1: 8.5,
    game2: "2026_08_NYJ_NE",
    kickoff2: "2026-10-25T20:25:00Z",
    side2: "NYJ",
    line2: -8,
    teased2: -2,
    ...over,
  });
  const secondGame = () => sql`
    INSERT INTO nfl_games (game_id, season, game_type, week, kickoff_utc, home_team, away_team, neutral_site, division_game)
    VALUES ('2026_08_NYJ_NE', 2026, 'REG', 8, '2026-10-25T20:25:00Z', 'KC', 'BUF', false, false)`;

  it("lists a teaser as one ticket with both legs, and lets it be graded but not changed", async () => {
    await secondGame();
    await db.insert(paperTeasers).values(ticket());
    const [t, ...rest] = await listPaperTeasers(db, { season: 2026, modes: ["live"] });
    expect(rest).toEqual([]);
    expect(
      t!.legs.map((l) => [l.gameId, l.homeTeam, l.side, l.line, l.teasedLine, l.result]),
    ).toEqual([
      ["2026_08_KC_BUF", "BUF", "BUF", 2.5, 8.5, null],
      ["2026_08_NYJ_NE", "KC", "NYJ", -8, -2, null],
    ]);
    expect(await listPaperTeasers(db, { season: 2026, modes: ["reconstructed"] })).toEqual([]);
    await sql`UPDATE paper_teasers SET result1 = 'win', result2 = 'loss', graded_at = now()`;
    await expect(sql`UPDATE paper_teasers SET line1 = 1.5`).rejects.toThrow(/immutable/);
    await expect(sql`DELETE FROM paper_teasers`).rejects.toThrow(/cannot be deleted/);
    // A leg is never used twice by one strategy.
    await expect(db.insert(paperTeasers).values(ticket())).rejects.toThrow();
  });

  it("lists the systems' picks for games still to come", async () => {
    await db.insert(systemPicks).values({
      strategy: "F10",
      gameId: "2026_08_KC_BUF",
      market: "spread",
      side: "BUF",
      line: 2.5,
      bookmakerKey: "williamhill_us",
      quoteObservedAt: "2026-10-25T12:07:00Z",
      estimate: 0.57,
    });
    const picks = await listSystemPicks(db, "2026-10-25T13:00:00Z");
    expect(picks.map((p) => [p.strategy, p.homeTeam, p.awayTeam, p.eventId, p.estimate])).toEqual([
      ["F10", "BUF", "KC", null, 0.57],
    ]);
    expect(await listSystemPicks(db, KICKOFF)).toEqual([]);
  });
});
