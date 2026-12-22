// Receptions props, one stored response per game shortly before kickoff (MS-096, Addendum AF). They exist
// to check another feed's history, so they stay raw in ingestion_payloads and never become odds
// observations. The run type "props" keeps them out of every reader of live collections.

import { ingestionPayloads, ingestionRuns, type Database } from "@marketscope/db";
import { COLLECTED_BOOKMAKER_KEYS } from "@marketscope/shared";
import { eq, sql } from "drizzle-orm";
import {
  checkBudget,
  claimRun,
  creditFields,
  failRun,
  NFL_SPORT_KEY,
  PROVIDER,
  type CollectDeps,
} from "./collect";
import { silentLogger, type Logger } from "./log";
import {
  estimateOddsCost,
  type ProviderResponse,
  type TheOddsApiClient,
} from "./providers/the-odds-api/client";

export const PROP_MARKETS = ["player_receptions"] as const;
export const HOURS_BEFORE = 9;
/** Credits a day the scheduled odds runs use: four runs of three. */
const DAILY_ODDS_CREDITS = 12;
const DAY = 86_400_000;

/** Credits the odds runs still need this UTC month, today included. */
export function oddsReserve(now: Date): number {
  const nextMonth = Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + 1, 1);
  const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  return (DAILY_ODDS_CREDITS * (nextMonth - today)) / DAY;
}

export interface PropDeps {
  db: Database;
  client: Pick<TheOddsApiClient, "fetchEvents" | "fetchEventOdds">;
  config: CollectDeps["config"];
  log?: Logger;
  now?: Date;
}

export interface PropOutcome {
  stored: number;
  already: number;
  skipped: number;
  failed: number;
}

export async function collectPropSnapshots(deps: PropDeps): Promise<PropOutcome> {
  const { db, client, config } = deps;
  const log = deps.log ?? silentLogger;
  const now = deps.now ?? new Date();
  const out: PropOutcome = { stored: 0, already: 0, skipped: 0, failed: 0 };
  const cost = estimateOddsCost(PROP_MARKETS, COLLECTED_BOOKMAKER_KEYS);
  // The odds runs come first: props may only use what those won't need.
  const budget = {
    ...config,
    MONTHLY_CREDIT_BUDGET: config.MONTHLY_CREDIT_BUDGET - oddsReserve(now),
  };

  const { data: events } = await client.fetchEvents(NFL_SPORT_KEY); // free
  const soon = events.filter((e) => {
    const wait = Date.parse(e.commence_time) - now.getTime();
    return wait > 0 && wait <= HOURS_BEFORE * 3_600_000;
  });
  for (const event of soon) {
    const claim = await claimRun(db, `props:receptions:${event.id}`, PROVIDER, "props");
    if (claim.kind !== "claimed") {
      out.already++;
      continue;
    }
    const { runId } = claim;
    const refusal = await checkBudget(db, cost, budget);
    if (refusal) {
      await db
        .update(ingestionRuns)
        .set({
          status: "skipped",
          finishedAt: sql`now()`,
          errorCode: "BUDGET",
          errorMessage: refusal,
        })
        .where(eq(ingestionRuns.id, runId));
      log.warn("props.skipped", { runId, reason: refusal });
      out.skipped++;
      continue;
    }
    let response: ProviderResponse<unknown> | undefined;
    try {
      response = await client.fetchEventOdds({
        sportKey: NFL_SPORT_KEY,
        eventId: event.id,
        bookmakers: COLLECTED_BOOKMAKER_KEYS,
        markets: PROP_MARKETS,
      });
      const { data, receivedAt, usage, httpStatus, durationMs } = response;
      await db.transaction(async (tx) => {
        await tx
          .insert(ingestionPayloads)
          .values({ ingestionRunId: runId, receivedAt, payload: data });
        await tx
          .update(ingestionRuns)
          .set({
            status: "completed",
            finishedAt: sql`now()`,
            httpStatus,
            durationMs,
            ...creditFields(usage),
            eventsSeen: 1,
          })
          .where(eq(ingestionRuns.id, runId));
      });
      out.stored++;
      log.info("props.stored", { runId, creditsUsed: usage.requestsLast });
    } catch (err) {
      await failRun(db, log, runId, err, response);
      out.failed++;
    }
  }
  log.info("props.summary", { ...out });
  return out;
}
