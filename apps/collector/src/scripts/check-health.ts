// MS-136: fails when data that should have arrived hasn't, so GitHub emails about it. Reads only.
//
//   DATABASE_URL=... pnpm --filter @marketscope/collector check:health

import { collectionHealth, createDb, datasetFreshness, healthProblems } from "@marketscope/db";
import { ConfigError, loadConfig, requireDatabaseUrl } from "../config";

async function main() {
  const { db, close } = createDb(requireDatabaseUrl(loadConfig()));
  try {
    const now = new Date();
    const [health, datasets] = await Promise.all([
      collectionHealth(db, now),
      datasetFreshness(db, now),
    ]);
    console.log(JSON.stringify({ health, datasets }));
    const problems = healthProblems(health, datasets);
    for (const p of problems) console.log(`::error::${p}`);
    if (problems.length) process.exitCode = 1;
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  // A database error can quote the connection string, so only its type is printed.
  console.error(err instanceof ConfigError ? err.message : `check failed: ${(err as Error)?.name}`);
  process.exitCode = 1;
});
