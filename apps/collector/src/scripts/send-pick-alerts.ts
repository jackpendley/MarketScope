// MS-182: send the phone alerts pick_watch.py left due. It costs nothing and prints only a count.
//
//   pnpm --filter @marketscope/collector send:pick-alerts

import { createDb } from "@marketscope/db";
import { loadConfig, requireDatabaseUrl } from "../config";
import { pushSender } from "../live-alerts";
import { jsonLogger as log } from "../log";
import { sendPickAlerts } from "../pick-alerts";

async function main() {
  const config = loadConfig();
  const send = pushSender(config);
  if (!send) return; // alerts aren't set up
  const { db, close } = createDb(requireDatabaseUrl(config));
  try {
    const sent = await sendPickAlerts(db, new Date().toISOString(), send, log);
    if (sent > 0) log.info("picks.sent", { sent });
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  log.error("picks.failed", { name: err instanceof Error ? err.name : "unknown" });
  process.exitCode = 1;
});
