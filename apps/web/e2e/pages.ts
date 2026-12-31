import type { Page } from "@playwright/test";
import { SYNTHETIC_SEASON, syntheticGameId } from "./synthetic-season";

/** The seed's one finished game (apps/collector/src/synthetic-line-moves.ts), which no list shows. */
export const FINISHED_GAME = "/nfl/games/00000000-0000-4000-8000-000000000175";

/** Every page of the site, for tests that check a rule on all of them. */
export const PAGES = [
  "/nfl",
  "/nfl?view=price",
  "/nfl?view=value&days=14",
  FINISHED_GAME,
  "/replay",
  "/matchups",
  `/matchups/${syntheticGameId(4, "LV", "LAC")}/injuries`,
  `/matchups/${syntheticGameId(4, "PHI", "DAL")}/injuries`,
  "/ratings",
  `/ratings?season=${SYNTHETIC_SEASON - 1}`,
  "/projections",
  "/teams/KC",
  `/teams/PHI?season=${SYNTHETIC_SEASON - 1}`,
  "/players",
  "/players/stats",
  "/players/stats?role=passing",
  "/players/stats?role=rushing",
  "/projections?conf=NFC",
  "/players?kind=current",
  "/players/SYN-BUF-QB-1",
  "/account",
  "/portfolio",
  "/portfolio/systems/synthetic-prices-0",
  "/portfolio/benchmarks",
  "/portfolio/bets",
  "/portfolio/bonuses?amount=200",
  "/research",
  "/systems",
  "/signals",
  "/ml-lab",
  "/methods",
  "/model",
  "/data",
];

/** The first game page on the odds board; its id differs in every seeded database. */
export async function gameHref(page: Page): Promise<string> {
  await page.goto("/nfl");
  const link = page.locator("section[aria-labelledby^='evt-']").first().getByRole("link").first();
  return (await link.getAttribute("href"))!;
}
