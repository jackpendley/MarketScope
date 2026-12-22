import "server-only";
import { unstable_cache } from "next/cache";
import { gameCoverage, latestImportId, leadTimeCoverage } from "@marketscope/db";
import { FEED_COLUMNS } from "@/lib/coverage-view";
import { getDb } from "./db";

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
/** The most games the page lists. */
export const MAX_GAMES = 400;

/**
 * The two heaviest reads on the site: counts over five months of quotes, 1 to 10 seconds in all. They
 * change only when odds are imported, so they are cached under the newest import and the current
 * hour: a new import is a new key, never a stale answer. Counts only, no prices and nothing personal.
 */
export async function loadCoverage(now: Date) {
  const hour = Math.floor(now.getTime() / HOUR) * HOUR;
  const at = { importId: await latestImportId(getDb()), hour };
  const [rows, leads] = await Promise.all([cachedGames(at), cachedLeadTimes(at)]);
  return { rows, leads };
}

type Key = { importId: string | null; hour: number };
const range = (hour: number) => ({
  from: new Date(hour - 150 * DAY).toISOString(),
  to: new Date(hour + 14 * DAY).toISOString(),
  feedColumns: FEED_COLUMNS,
});
// The arguments are part of the cache key; `revalidate` only clears out entries no key asks for.
const options = { revalidate: (2 * HOUR) / 1000 };

const cachedGames = unstable_cache(
  ({ hour }: Key) => gameCoverage(getDb(), { ...range(hour), limit: MAX_GAMES }),
  ["game-coverage"],
  options,
);
const cachedLeadTimes = unstable_cache(
  ({ hour }: Key) =>
    leadTimeCoverage(getDb(), { ...range(hour), now: new Date(hour).toISOString() }),
  ["lead-time-coverage"],
  options,
);
