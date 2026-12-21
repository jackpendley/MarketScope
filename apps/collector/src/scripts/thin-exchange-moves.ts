// Thin stored exchange line moves to one row per 15 minutes (MS-090, ADR-106).
//
//   DATABASE_URL=... pnpm --filter @marketscope/collector thin:exchange-moves [--apply]
//
// Without --apply it only reports what would go. Deleting is irreversible: run scripts/db-backup.sh and
// scripts/db-restore-check.sh first. Space returns to the database after VACUUM FULL line_moves.

import { createDb } from "@marketscope/db";
import { parseArgs } from "node:util";
import { loadConfig, requireDatabaseUrl } from "../config";
import { thinStoredExchangeMoves } from "../line-moves-import";
import { jsonLogger } from "../log";

async function main() {
  const { values } = parseArgs({ options: { apply: { type: "boolean", default: false } } });
  const { db, close } = createDb(requireDatabaseUrl(loadConfig()));
  try {
    for (const r of await thinStoredExchangeMoves(db, { apply: values.apply }))
      jsonLogger.info(values.apply ? "line_moves.thinned" : "line_moves.thin_dry_run", { ...r });
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  jsonLogger.error("line_moves.thin_crashed", {
    error: err instanceof Error ? err.message.slice(0, 300) : "unknown",
  });
  process.exit(1);
});
