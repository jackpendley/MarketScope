// MS-117, MS-168: check the books' prices, every minute in a game's last 6 hours and every 5 before that, and
// alert the owner's devices.
//
//   pnpm --filter @marketscope/collector watch:prices [--minutes 320] [--once]
//   pnpm --filter @marketscope/collector watch:prices --test-push    (no credits)
//
// Each check costs 6 credits, so it starts only on a plan with thousands left (LIVE_MIN_REMAINING) and
// stops at LIVE_CREDIT_CAP a month. In Actions it writes handover=yes when time runs out with work left.

import { appendFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { createDb, listPushOwners } from "@marketscope/db";
import { nextCheckSeconds } from "@marketscope/shared";
import { NFL_SPORT_KEY } from "../collect";
import { ConfigError, loadConfig, requireDatabaseUrl, requireOddsApiKey } from "../config";
import { ALERT_PATH, push, pushSender, sendDueAlerts } from "../live-alerts";
import { checkPrices, LiveCostError, liveRefusal, loadMemory } from "../live-check";
import { jsonLogger as log } from "../log";
import { createTheOddsApiClient } from "../providers/the-odds-api/client";

const MAX_FAILURES = 10;

async function main() {
  const { values: args } = parseArgs({
    options: {
      minutes: { type: "string", default: "320" },
      once: { type: "boolean", default: false },
      "test-push": { type: "boolean", default: false },
    },
  });
  const minutes = Number(args.minutes);
  if (!(minutes > 0)) throw new ConfigError("--minutes must be above 0");
  const config = loadConfig();
  const { db, close } = createDb(requireDatabaseUrl(config));
  const send = pushSender(config);
  try {
    if (args["test-push"]) {
      if (!send) throw new ConfigError("VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT needed");
      const message = { title: "MarketScope test", body: "Alerts work.", url: ALERT_PATH };
      let sent = 0;
      for (const o of await listPushOwners(db))
        sent += await push(db, o.devices, message, send, log);
      log.info("live.test_push", { sent });
      if (sent === 0) process.exitCode = 1;
      return;
    }
    const client = createTheOddsApiClient({
      apiKey: requireOddsApiKey(config),
      baseUrl: config.ODDS_API_BASE_URL,
      timeoutMs: config.HTTP_TIMEOUT_MS,
      maxAttempts: 1, // the next check is minutes away, and a retry could be charged too
    });
    if (!send) log.warn("live.alerts_off", { reason: "push keys are not set" });

    // Free: says how many credits remain before any are spent.
    const { data: games, usage } = await client.fetchEvents(NFL_SPORT_KEY);
    const kickoffs = games.map((g) => g.commence_time);
    const memory = await loadMemory(db, new Date().toISOString());
    let remaining = usage.requestsRemaining;
    let failures = 0;
    const deadline = Date.now() + minutes * 60_000;
    while (Date.now() < deadline) {
      const pause = nextCheckSeconds(kickoffs, Date.now());
      if (pause === null) {
        log.info("live.stopped", { reason: "no game within 3 days" });
        return;
      }
      const refusal = await liveRefusal(db, config, remaining);
      if (refusal) {
        log.warn("live.stopped", { reason: refusal });
        return;
      }
      const started = Date.now();
      try {
        const result = await checkPrices({ db, client, config, memory, log });
        remaining = result.remaining ?? remaining;
        failures = 0;
        if (send) {
          const alerted = await sendDueAlerts(db, result.now, send, log);
          if (alerted > 0) log.info("live.alerted", { alerted });
        }
      } catch (err) {
        if (err instanceof LiveCostError) throw err;
        failures++;
        log.warn("live.check_failed", { failures, message: message(err) });
        if (failures >= MAX_FAILURES) throw new Error(`${failures} checks failed in a row`);
      }
      if (args.once) return;
      await new Promise((r) => setTimeout(r, Math.max(0, pause * 1000 - (Date.now() - started))));
    }
    log.info("live.handover");
    if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, "handover=yes\n");
  } finally {
    await close();
  }
}

/** Database errors can quote their parameters; keep the first line only. */
const message = (err: unknown) =>
  (err instanceof Error ? err.message : String(err)).split("\n")[0]!.slice(0, 200);

main().catch((err: unknown) => {
  if (err instanceof ConfigError) console.error(err.message);
  else log.error("live.crashed", { message: message(err) });
  process.exitCode = 1;
});
