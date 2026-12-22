import "server-only";
import { attachDatabasePool } from "@vercel/functions";
import { createPooledDb, type Database } from "@marketscope/db";
import { log } from "@/lib/log";

// One connection pool per server process. In development, Next re-evaluates modules on
// every edit, so the pool is cached on globalThis to avoid leaking connections.
const globalForDb = globalThis as unknown as { marketscopeDb?: ReturnType<typeof createPooledDb> };

export class DatabaseNotConfiguredError extends Error {
  override name = "DatabaseNotConfiguredError";
}

export function getDb(): Database {
  if (!globalForDb.marketscopeDb) {
    const url = process.env.DATABASE_URL;
    if (!url) {
      throw new DatabaseNotConfiguredError(
        "DATABASE_URL is not set. Copy apps/web/.env.example to apps/web/.env.local.",
      );
    }
    // One Vercel instance serves several requests at once, so each gets a small pool; Supabase's
    // pooler shares the real server connections. The client must not pipeline (ADR-110).
    const client = createPooledDb(url, {
      max: 4,
      onSlowQuery: ({ statement, ms }) => log("warn", "db.slow_query", { statement, ms }),
      onPoolError: (err) => log("error", "db.pool_error", { message: err.message }),
    });
    // Close idle connections before Vercel suspends the instance, or they'd be dead when it wakes.
    if (process.env.VERCEL) attachDatabasePool(client.pool);
    globalForDb.marketscopeDb = client;
  }
  return globalForDb.marketscopeDb.db;
}

export function quoteFreshnessMinutes(): number {
  const value = Number(process.env.QUOTE_FRESHNESS_MINUTES ?? 15);
  return Number.isFinite(value) && value > 0 ? value : 15;
}
