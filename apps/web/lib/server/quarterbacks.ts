import "server-only";
import {
  earlierQbGames,
  gameNews,
  significantAbsences,
  type AvailabilityRow,
  type Database,
  type Matchup,
} from "@marketscope/db";
import { gameQuarterbacks, type GameQbs } from "@/lib/quarterbacks";

export type GamePeople = {
  /** Significant absences and every listed quarterback; undefined without a stored breakdown. */
  absences: AvailabilityRow[] | undefined;
  qbs: GameQbs | null;
};

/** The time a game's news counts up to: now, or kickoff once it has passed. */
export const newsTime = (m: Pick<Matchup, "kickoffUtc">, now: Date): string => {
  const at = now.toISOString();
  return at < m.kickoffUtc ? at : m.kickoffUtc;
};

/** Who is missing and who starts at quarterback, for each game with an estimate (keyed by game id). */
export async function loadGamePeople(
  db: Database,
  matchups: Matchup[],
  now: Date,
  zone: string,
): Promise<Map<string, GamePeople>> {
  const games = matchups.filter((m) => m.estimate !== null);
  const ids = games.map((m) => m.gameId);
  const [absences, news, earlier] = await Promise.all([
    // Each game's breakdown comes from the version its estimate is from (ADR-077 stand-ins).
    significantAbsences(
      db,
      games.map((m) => ({ gameId: m.gameId, version: m.estimate!.version })),
    ),
    gameNews(
      db,
      games.map((m) => ({
        gameId: m.gameId,
        teams: [m.awayTeam, m.homeTeam],
        at: newsTime(m, now),
      })),
      { position: "QB" },
    ),
    earlierQbGames(db, ids),
  ]);
  return new Map(
    games.map((m) => {
      const rows = absences.get(m.gameId);
      const qbs = gameQuarterbacks({
        ...m,
        final: m.homeFinal !== null,
        estimate: m.estimate!,
        rows: rows ?? [],
        news: news.get(m.gameId)!,
        games: earlier.get(m.gameId)!,
        at: newsTime(m, now),
        zone,
      });
      return [m.gameId, { absences: rows, qbs }];
    }),
  );
}
