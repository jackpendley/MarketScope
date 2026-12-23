// Pinnacle's last price for logged prop bets on games about to start (MS-142; 1 credit per game and stat),
// then MS-096: one receptions-props snapshot per game within 9 hours of kickoff (1 credit a game).
//
//   pnpm --filter @marketscope/collector collect:props

import { createDb } from "@marketscope/db";
import { closeProps } from "../close-props";
import { collectPropSnapshots } from "../collect-props";
import { ConfigError, loadConfig, requireDatabaseUrl, requireOddsApiKey } from "../config";
import { jsonLogger } from "../log";
import { createTheOddsApiClient } from "../providers/the-odds-api/client";

async function main() {
  const config = loadConfig();
  const client = createTheOddsApiClient({
    apiKey: requireOddsApiKey(config),
    baseUrl: config.ODDS_API_BASE_URL,
    timeoutMs: config.HTTP_TIMEOUT_MS,
  });
  const { db, close } = createDb(requireDatabaseUrl(config));
  try {
    const deps = { db, client, config, log: jsonLogger };
    const closes = await closeProps(deps);
    const { failed } = await collectPropSnapshots(deps);
    if (failed + closes.failed > 0) process.exitCode = 1;
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  if (err instanceof ConfigError) console.error(err.message);
  else
    jsonLogger.error("props.crashed", {
      message: err instanceof Error ? err.message : String(err),
    });
  process.exitCode = 1;
});
