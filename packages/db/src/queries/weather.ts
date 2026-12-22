import { asc, eq } from "drizzle-orm";
import type { Database } from "../client";
import { nflGames, nflWeatherForecasts } from "../schema";

export interface GameWeather {
  /** nflverse's roof: "outdoors", "dome", "closed", "open", or null when not known yet. */
  roof: string | null;
  /** The newest stored forecast for the game window; null when none is stored. */
  forecast: {
    /** Made at least this many days before each forecast hour. */
    leadDays: number;
    temperatureF: number;
    windMph: number;
    gustMph: number;
    precipIn: number;
  } | null;
}

/** The forecast for one game (never observed weather, which is only known afterwards). */
export async function gameWeather(db: Database, gameId: string): Promise<GameWeather | null> {
  const w = nflWeatherForecasts;
  const [row] = await db
    .select({
      roof: nflGames.roof,
      leadDays: w.leadDays,
      temperatureF: w.temperatureF,
      windMph: w.windMph,
      gustMph: w.gustMph,
      precipIn: w.precipIn,
    })
    .from(nflGames)
    .leftJoin(w, eq(w.gameId, nflGames.gameId))
    .where(eq(nflGames.gameId, gameId))
    .orderBy(asc(w.leadDays))
    .limit(1);
  if (!row) return null;
  const { roof, leadDays, temperatureF, windMph, gustMph, precipIn } = row;
  return {
    roof,
    forecast:
      leadDays === null || temperatureF === null || windMph === null || gustMph === null
        ? null
        : { leadDays, temperatureF, windMph, gustMph, precipIn: precipIn ?? 0 },
  };
}
