// Helpers for integration tests that run against a real PostgreSQL database.
import type { Sql } from "postgres";
import { createDb } from "./client";
import { createPooledDb } from "./client-pooled";
import { runMigrations } from "./migrate";

export const TEST_DATABASE_URL =
  process.env.TEST_DATABASE_URL ?? "postgres://localhost:5432/marketscope_test";

if (!/test/.test(new URL(TEST_DATABASE_URL).pathname)) {
  // Guard against truncating a real database by accident.
  throw new Error(
    `Refusing to run tests against non-test database: ${new URL(TEST_DATABASE_URL).pathname}`,
  );
}

/** Vitest globalSetup hook: migrate the test database once per run. */
export async function setupTestDatabase(): Promise<void> {
  await runMigrations(TEST_DATABASE_URL);
}

/** Empty every data table (bookmakers are re-seeded by the collector or tests as needed). */
export async function resetDatabase(sql: Sql): Promise<void> {
  await sql`TRUNCATE crossed_prices, crossed_checks, boost_price_checks, user_boosts, price_alerts, live_check_days, live_quotes, live_snapshots, push_subscriptions, user_bets, user_books, auth_sessions, auth_accounts, auth_verifications, auth_rate_limits, auth_users, model_predictions, model_runs, season_projections, nfl_player_values, nfl_advanced_stats, rating_snapshots, nfl_game_context, nfl_weather_forecasts, nfl_coaching_staff, nfl_injury_reports, nfl_player_game_snaps, nfl_team_game_stats, nfl_news_status, nfl_news_polls, nfl_games, nfl_teams, nfl_ingest_runs, paper_positions, paper_teasers, system_picks, factory_systems, factory_runs, line_move_fixes, line_moves, market_signals, odds_observations, ingestion_payloads, ingestion_runs, events RESTART IDENTITY CASCADE`;
}

/**
 * The test database through the driver under test. The query suites run twice (`pnpm test`): with
 * postgres.js, which the jobs use, and with TEST_DB_DRIVER=pooled for the web app's node-postgres
 * pool. `sql` is always postgres.js, for setup and cleanup.
 */
export function openTestDb(driver = process.env.TEST_DB_DRIVER) {
  const base = createDb(TEST_DATABASE_URL, { max: 2 });
  if (driver !== "pooled") return base;
  const pooled = createPooledDb(TEST_DATABASE_URL, { max: 2 });
  return {
    db: pooled.db,
    sql: base.sql,
    close: async () => {
      await pooled.close();
      await base.close();
    },
  };
}
