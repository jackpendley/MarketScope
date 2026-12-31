// Seed a demo/e2e database with deterministic SYNTHETIC odds history, run through the
// real collector (normalizer, transactions, constraints) with source = "synthetic", plus
// synthetic minute-level line moves, and synthetic MarketScope Ratings (model_version
// "synthetic-demo") for the ratings pages.
//
//   DATABASE_URL=postgres://localhost:5432/marketscope_demo pnpm --filter @marketscope/collector seed:synthetic --reset
//
// Deliberately does NOT read .env.local, and refuses database names without "e2e"/"demo".

import { createDb, eventIdsKickingOff } from "@marketscope/db";
import { runMigrations } from "@marketscope/db/migrate";
import { parseArgs } from "node:util";
import { collectNflOdds } from "../collect";
import { jsonLogger } from "../log";
import { recomputeSignals } from "../signals-job";
import { assertSyntheticTarget, generateSyntheticHistory } from "../synthetic";
import { seedSyntheticFactory } from "../synthetic-factory";
import { seedSyntheticLivePrices } from "../synthetic-live-prices";
import { seedSyntheticFinishedGame, seedSyntheticLineMoves } from "../synthetic-line-moves";
import { seedSyntheticPaper } from "../synthetic-paper";
import { seedSyntheticAdvancedStats, seedSyntheticPlayerValues } from "../synthetic-players";
import { seedSyntheticRatings } from "../synthetic-ratings";

const { values } = parseArgs({
  options: {
    reset: { type: "boolean", default: false },
    snapshots: { type: "string", default: "20" },
  },
});

const url = process.env.DATABASE_URL;
if (!url) {
  console.error("Set DATABASE_URL to a demo/e2e database.");
  process.exit(1);
}
assertSyntheticTarget(url);
await runMigrations(url);

const { db, sql, close } = createDb(url, { max: 2 });
try {
  if (values.reset) {
    await sql`TRUNCATE live_check_days, live_quotes, live_snapshots, odds_observations, ingestion_payloads, ingestion_runs, events RESTART IDENTITY CASCADE`;
  }
  const snapshots = generateSyntheticHistory({
    now: new Date(),
    snapshots: Number(values.snapshots),
  });
  let quotes = 0;
  for (const snap of snapshots) {
    const client = {
      fetchOdds: async () => ({
        data: snap.payload,
        usage: { requestsRemaining: null, requestsUsed: null, requestsLast: null },
        httpStatus: 200,
        durationMs: 0,
        receivedAt: snap.receivedAt,
        attempts: 1,
      }),
    };
    const outcome = await collectNflOdds(
      {
        db,
        client,
        config: { MONTHLY_CREDIT_BUDGET: 0, MAX_CREDITS_PER_RUN: 0, MIN_CREDITS_REMAINING: 0 },
        source: "synthetic",
      },
      { jobKey: `synthetic:${snap.receivedAt}` },
    );
    if (outcome.status === "completed") quotes += outcome.quotesInserted;
    else if (outcome.status === "failed") throw new Error(`seed failed: ${outcome.errorMessage}`);
  }
  jsonLogger.info("seed.completed", { snapshots: snapshots.length, quotes });
  const ids = await eventIdsKickingOff(db, "1970-01-01T00:00:00Z", "2100-01-01T00:00:00Z");
  await recomputeSignals(db, ids, jsonLogger);
  jsonLogger.info("seed.line_moves", { moves: await seedSyntheticLineMoves(db) });

  // Synthetic MarketScope Ratings (model_version "synthetic-demo"): replaced on every run.
  await sql`TRUNCATE model_predictions, model_runs, season_projections, rating_snapshots, nfl_player_game_snaps, nfl_coaching_staff, nfl_news_status, nfl_news_polls, nfl_games RESTART IDENTITY CASCADE`;
  const ratings = await seedSyntheticRatings(db, new Date());
  jsonLogger.info("seed.ratings", { snapshots: ratings });
  jsonLogger.info("seed.paper", { positions: await seedSyntheticPaper(db) });
  jsonLogger.info("seed.player_values", { rows: await seedSyntheticPlayerValues(db, new Date()) });
  jsonLogger.info("seed.advanced_stats", {
    rows: await seedSyntheticAdvancedStats(db, new Date()),
  });
  jsonLogger.info("seed.factory", { systems: await seedSyntheticFactory(db) });
  await seedSyntheticFinishedGame(db); // last, so nothing above is made from it
  jsonLogger.info("seed.live_prices", { prices: await seedSyntheticLivePrices(db, new Date()) });
} finally {
  await close();
}
