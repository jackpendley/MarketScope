// SYNTHETIC system-factory results for demo/e2e databases, so /portfolio can be built and tested without real ones.
// Every number is made up; `info.synthetic` makes the page say so.
import { factoryRuns, factorySystems, type Database } from "@marketscope/db";

const CONDITIONS = {
  price: ["half a point better than Pinnacle", "plus money"],
  movement: ["Pinnacle moved our way in a day", "unchanged for a day"],
  model: ["model 2+ points our way", "our team's rating rose"],
  situation: ["night game", "division game"],
} as const;
type Family = keyof typeof CONDITIONS;
const BOOKS = ["best", "draftkings", "fanduel", "hardrockbet"];

export async function seedSyntheticFactory(db: Database): Promise<number> {
  await db.delete(factoryRuns);
  let stored = 0;
  for (const slate of ["prices", "closing"] as const) {
    const families: Family[] =
      slate === "prices" ? ["price", "movement", "model", "situation"] : ["situation"];
    const per = slate === "prices" ? 30 : 12;
    const [run] = await db
      .insert(factoryRuns)
      .values({
        slate,
        gitCommit: "synthet",
        through: new Date(Date.now() - 86_400_000).toISOString(),
        info: {
          synthetic: true,
          games: 200,
          games_early: 120,
          generated: 50_000,
          systems: 2_000,
          threshold: slate === "prices" ? 3 : null,
          passed: slate === "prices" ? 3 : 0,
          luck_passed: slate === "prices" ? 0.3 : null,
          above_2: 40,
          luck_above_2: 45,
          luck_above_2_high: 80,
          best_t: 3.4,
          luck_best_t_high: 3.9,
          kept: slate === "prices" ? 2 : 0,
          validated: slate === "prices" ? 1 : 0,
          average: -0.043,
          top_early: 0.01,
          top_later: -0.02,
          families: Object.fromEntries(
            families.map((f) => [
              f,
              { systems: 500, passed: 0, kept: 0, validated: 0, best_estimate: 0.004 },
            ]),
          ),
        },
      })
      .returning({ id: factoryRuns.id });
    const rows = Array.from({ length: families.length * per }, (_, i) => {
      const family = families[i % families.length]!;
      const spreads = i % 2 === 0;
      const estimate = 0.012 - i * 0.0006;
      return {
        id: `synthetic-${slate}-${i}`,
        runId: Number(run!.id),
        family,
        market: spreads ? "spreads" : "totals",
        source: slate === "prices" ? BOOKS[i % BOOKS.length]! : "standard",
        hours: slate === "prices" ? [24, 48, 6][i % 3]! : null,
        conditions: [spreads ? "home" : "under", CONDITIONS[family][i % 2]!],
        gamesEarly: 60,
        early: estimate + 0.01,
        gamesLater: 40,
        later: estimate - 0.01,
        bets: 100,
        mean: estimate + 0.002,
        se: 0.012,
        estimate,
        stage: slate === "prices" && i < 2 ? (i === 0 ? "validated" : "passed") : "scored",
      };
    });
    await db.insert(factorySystems).values(rows);
    stored += rows.length;
  }
  return stored;
}
