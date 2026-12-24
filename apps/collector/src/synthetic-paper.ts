// SYNTHETIC paper positions for demo/e2e databases (mode = "synthetic"), so /portfolio can be built
// and tested without real data. Built on the synthetic nfl_games from synthetic-ratings.ts: played
// games are graded, upcoming ones stay open. Not real odds and not real results.

import {
  bookmakers,
  nflGames,
  oddsObservations,
  paperPositions,
  paperTeasers,
  systemPicks,
  type Database,
} from "@marketscope/db";
import { asc, eq, max } from "drizzle-orm";

const STRATEGIES = ["wong-V0", "wong-V1", "F1", "F2", "F7", "F8", "F10"] as const;

export async function seedSyntheticPaper(db: Database): Promise<number> {
  await db
    .insert(bookmakers)
    .values({ key: "williamhill_us", displayName: "Caesars" })
    .onConflictDoNothing();
  await db.delete(paperPositions).where(eq(paperPositions.mode, "synthetic"));
  const games = await db.select().from(nflGames).orderBy(asc(nflGames.kickoffUtc));
  // Games linked to synthetic odds use a real synthetic snapshot, so other books' prices exist too.
  const snapshots = new Map(
    (
      await db
        .select({ eventId: oddsObservations.eventId, at: max(oddsObservations.observedAt) })
        .from(oddsObservations)
        .groupBy(oddsObservations.eventId)
    ).map((s) => [s.eventId, s.at]),
  );
  const rows: (typeof paperPositions.$inferInsert)[] = [];
  games.forEach((g, i) => {
    const played = g.homeScore !== null && g.awayScore !== null;
    const margin = played ? g.homeScore! - g.awayScore! : 0;
    const homeLine = g.nflverseCloseHomeSpread ?? -3;
    const kickoff = new Date(g.kickoffUtc);
    const quoteAt =
      (g.eventId && snapshots.get(g.eventId)) ||
      new Date(kickoff.getTime() - 5 * 3_600_000).toISOString();
    STRATEGIES.forEach((strategy, s) => {
      if ((i + s) % 3 === 2) return; // not every strategy fires on every game
      const total = strategy === "F7" || strategy === "F8";
      const home = (i + s) % 2 === 0;
      const line = total ? 44.5 : home ? homeLine : -homeLine;
      const teaser = strategy.startsWith("wong");
      const teased = teaser ? line + 6 : null;
      const teamMargin = home ? margin : -margin;
      const v = total ? line - (g.homeScore! + g.awayScore!) : teamMargin + (teased ?? line);
      rows.push({
        strategy,
        mode: "synthetic",
        gameId: g.gameId,
        season: g.season,
        week: g.week,
        kickoffUtc: g.kickoffUtc,
        market: teaser ? "teaser_leg" : total ? "total" : "spread",
        side: total ? "under" : home ? g.homeTeam : g.awayTeam,
        line,
        teasedLine: teased,
        price: teaser ? null : -110,
        bookmakerKey: "williamhill_us",
        quoteObservedAt: quoteAt,
        placedAt: quoteAt,
        result: played ? (v > 0 ? "win" : v === 0 ? "push" : "loss") : null,
        closeLine: played ? line - (((i + s) % 3) - 1) * 0.5 : null,
        closeSource: played ? "synthetic" : null,
        clv: played ? (((i + s) % 3) - 1) * 0.5 : null,
        gradedAt: played ? new Date(kickoff.getTime() + 4 * 3_600_000).toISOString() : null,
      });
    });
  });
  if (rows.length) await db.insert(paperPositions).values(rows);
  await seedTickets(db, rows);
  await seedPicks(db, rows);
  return rows.length;
}

type Row = typeof paperPositions.$inferInsert;

/** Two-leg tickets from each week's synthetic legs, in kickoff order (MS-102). */
async function seedTickets(db: Database, rows: readonly Row[]) {
  await db.delete(paperTeasers).where(eq(paperTeasers.mode, "synthetic"));
  const weeks = new Map<string, Row[]>();
  for (const r of rows) {
    if (r.market !== "teaser_leg") continue;
    const key = `${r.strategy}|${r.season}|${r.week}`;
    weeks.set(key, [...(weeks.get(key) ?? []), r]);
  }
  const tickets: (typeof paperTeasers.$inferInsert)[] = [];
  for (const legs of weeks.values())
    for (let i = 0; i + 1 < legs.length; i += 2) {
      const [a, b] = [legs[i]!, legs[i + 1]!];
      const placed = new Date(Date.parse(a.kickoffUtc) - 5 * 3_600_000).toISOString();
      tickets.push({
        strategy: a.strategy,
        mode: "synthetic",
        season: a.season,
        week: a.week,
        bookmakerKey: a.bookmakerKey,
        quoteObservedAt: placed,
        placedAt: placed,
        game1: a.gameId,
        kickoff1: a.kickoffUtc,
        side1: a.side,
        line1: a.line,
        teased1: a.teasedLine!,
        result1: a.result,
        game2: b.gameId,
        kickoff2: b.kickoffUtc,
        side2: b.side,
        line2: b.line,
        teased2: b.teasedLine!,
        result2: b.result,
      });
    }
  if (tickets.length) await db.insert(paperTeasers).values(tickets);
}

/** What the systems "pick" in the synthetic games still to come (MS-104). */
async function seedPicks(db: Database, rows: readonly Row[]) {
  await db.delete(systemPicks);
  const picks = rows
    .filter((r) => r.result === null && Date.parse(r.kickoffUtc) > Date.now())
    .map(({ strategy, gameId, market, side, line, teasedLine, bookmakerKey, quoteObservedAt }) => ({
      strategy,
      gameId,
      market,
      side,
      line,
      teasedLine,
      bookmakerKey,
      quoteObservedAt,
    }));
  // One made-up rain game, so the owner's "This week" has something to show (MS-144).
  if (picks[0])
    picks.push({
      ...picks[0],
      strategy: "rain-under",
      market: "total",
      side: "under",
      line: 44.5,
      teasedLine: null,
    });
  if (picks.length) await db.insert(systemPicks).values(picks);
}
