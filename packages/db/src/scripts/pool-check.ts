// Does the web app's database client survive Supabase's transaction pooler? (MS-097, ADR-110)
//
//   DATABASE_URL=<production URL> pnpm --filter @marketscope/db pool-check
//
// Local Postgres and CI have no pooler, so only this check can catch the hang that took the site
// down. It imitates page loads: several at once, each starting queries with and without parameters
// together, plus a transaction and a failing query. Read-only: it selects constants. Always uses
// port 6543, whatever the URL says. Run it after changing the client, its driver or its options.

import { sql } from "drizzle-orm";
import { createPooledDb } from "../client-pooled";

const ROUNDS = 12;
const PAGES = 6;

async function main() {
  const raw = process.env.DATABASE_URL;
  if (!raw) throw new Error("Set DATABASE_URL.");
  const url = new URL(raw);
  url.port = "6543";
  const { db, pool, close } = createPooledDb(url.toString(), { queryTimeoutMs: 8_000 });

  const page = (i: number) =>
    Promise.all([
      db.execute(sql`SELECT 1`),
      db.execute(sql`SELECT ${i}::int`),
      db.execute(sql`SELECT 2`),
      db.execute(sql`SELECT ${i}::int, ${"x"}::text`),
      db.transaction(
        async (tx) => {
          await tx.execute(sql`SELECT 1`);
          await tx.execute(sql`SELECT ${i}::int`);
        },
        { accessMode: "read only" },
      ),
      db.execute(sql`SELECT 1/0`).then(
        () => Promise.reject(new Error("division by zero did not fail")),
        () => undefined,
      ),
    ]);

  const times: number[] = [];
  try {
    for (let r = 0; r < ROUNDS; r++)
      await Promise.all(
        Array.from({ length: PAGES }, async (_, i) => {
          const started = performance.now();
          await page(i);
          times.push(performance.now() - started);
        }),
      );
    times.sort((a, b) => a - b);
    console.log(
      `ok: ${times.length} simulated pages, ${PAGES} at once, median ${Math.round(times[times.length >> 1]!)} ms, ${pool.totalCount} connections`,
    );
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  const cause = (err as { cause?: unknown }).cause ?? err;
  console.error(`FAILED: ${cause instanceof Error ? cause.message : String(cause)}`);
  process.exitCode = 1;
});
