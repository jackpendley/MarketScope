// The synthetic seed's season (apps/collector/src/synthetic-ratings.ts): the current year from March,
// else the previous one. Game ids embed it, so tests build them the same way.
const now = new Date();
export const SYNTHETIC_SEASON =
  now.getUTCMonth() >= 2 ? now.getUTCFullYear() : now.getUTCFullYear() - 1;
export const syntheticGameId = (week: number, away: string, home: string) =>
  `${SYNTHETIC_SEASON}_${String(week).padStart(2, "0")}_${away}_${home}`;
