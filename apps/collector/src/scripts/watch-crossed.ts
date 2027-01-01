// MS-174: look for prices crossed against Pinnacle, 30 times a game from 48 hours before kickoff (ADR-182).
//
//   pnpm --filter @marketscope/collector watch:crossed [--minutes 320] [--once]
//
// A look costs up to 16 credits a game. --once checks one game and stops, for a trial. It stops at
// CROSSED_CREDIT_CAP a month and below LIVE_MIN_REMAINING. In Actions it writes handover=yes when time runs out
// with looks still to come.

import { appendFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { createDb } from "@marketscope/db";
import { minutesToNextLook } from "@marketscope/shared";
import { ConfigError, loadConfig, requireDatabaseUrl, requireOddsApiKey } from "../config";
import { checkCrossed } from "../crossed-check";
import { jsonLogger as log } from "../log";
import { createTheOddsApiClient } from "../providers/the-odds-api/client";

const MAX_FAILURES = 10;
/** Reads the free list of games again at least this often, for a kickoff that moved. */
const MOST_WAIT = 10;

async function main() {
  const { values: args } = parseArgs({
    options: {
      minutes: { type: "string", default: "320" },
      once: { type: "boolean", default: false },
    },
  });
  const minutes = Number(args.minutes);
  if (!(minutes > 0)) throw new ConfigError("--minutes must be above 0");
  const config = loadConfig();
  const { db, close } = createDb(requireDatabaseUrl(config));
  try {
    const client = createTheOddsApiClient({
      apiKey: requireOddsApiKey(config),
      baseUrl: config.ODDS_API_BASE_URL,
      timeoutMs: config.HTTP_TIMEOUT_MS,
      maxAttempts: 1, // a retry could be charged too
    });
    const deadline = Date.now() + minutes * 60_000;
    let failures = 0;
    for (;;) {
      let wait: number | null = 1;
      try {
        const result = await checkCrossed({ db, client, config, log }, args.once ? 1 : undefined);
        failures = result.checked > 0 ? 0 : failures + result.failed;
        if (result.refusal) {
          log.warn("crossed.stopped", { reason: result.refusal });
          return;
        }
        if (args.once) {
          log.info("crossed.once", { checked: result.checked, failed: result.failed });
          return;
        }
        wait = minutesToNextLook(result.kickoffs, Date.now());
      } catch (err) {
        if (args.once || !(err instanceof Error) || err.name !== "ProviderError") throw err;
        failures++; // the free list of games
        log.warn("crossed.list_failed", { failures, message: err.message.slice(0, 200) });
      }
      if (failures >= MAX_FAILURES) throw new Error(`${failures} looks failed in a row`);
      const left = (deadline - Date.now()) / 60_000;
      if (wait === null || wait > Math.max(left, MOST_WAIT * 6)) {
        log.info("crossed.stopped", { reason: "no look is due soon" });
        return;
      }
      if (left <= 0) break;
      const pause = Math.min(wait, MOST_WAIT, left);
      await new Promise((r) => setTimeout(r, Math.max(1_000, pause * 60_000)));
    }
    log.info("crossed.handover");
    if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, "handover=yes\n");
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  if (err instanceof ConfigError) console.error(err.message);
  else
    log.error("crossed.crashed", {
      message: (err instanceof Error ? err.message : String(err)).split("\n")[0]!.slice(0, 200),
    });
  process.exitCode = 1;
});
