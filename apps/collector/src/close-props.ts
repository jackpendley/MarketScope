// Pinnacle's last price for the props in the owner's bet log (MS-142, ADR-150). It runs with the odds
// collection the game-day watcher starts shortly before kickoff. One credit per game and stat, only for
// logged bets, and never credits that the scheduled odds runs still need.

import {
  ingestionPayloads,
  ingestionRuns,
  listPropsClosingBy,
  savePropClose,
} from "@marketscope/db";
import { pinnacleProp, propStat } from "@marketscope/shared";
import { eq, sql } from "drizzle-orm";
import { checkBudget, claimRun, creditFields, failRun, NFL_SPORT_KEY, PROVIDER } from "./collect";
import { oddsReserve, type PropDeps } from "./collect-props";
import { silentLogger } from "./log";
import type { ProviderResponse } from "./providers/the-odds-api/client";

/** How close to kickoff a price must be to stand for the closing one. */
export const CLOSE_MINUTES = 40;

export interface CloseOutcome {
  due: number;
  saved: number;
  missing: number;
  skipped: number;
  failed: number;
}

export async function closeProps(
  deps: Omit<PropDeps, "client"> & { client: Pick<PropDeps["client"], "fetchEventOdds"> },
): Promise<CloseOutcome> {
  const { db, client, config } = deps;
  const log = deps.log ?? silentLogger;
  const now = deps.now ?? new Date();
  const until = new Date(now.getTime() + CLOSE_MINUTES * 60_000);
  const bets = await listPropsClosingBy(db, now.toISOString(), until.toISOString());
  const out: CloseOutcome = { due: bets.length, saved: 0, missing: 0, skipped: 0, failed: 0 };
  const budget = {
    ...config,
    MONTHLY_CREDIT_BUDGET: config.MONTHLY_CREDIT_BUDGET - oddsReserve(now),
  };

  const groups = new Map<string, typeof bets>();
  for (const b of bets) {
    const key = `${b.providerEventId}:${propStat(b.stat)?.market}`;
    groups.set(key, [...(groups.get(key) ?? []), b]);
  }
  for (const [key, group] of groups) {
    const { providerEventId, stat } = group[0]!;
    const market = propStat(stat)?.market;
    if (!market) {
      out.missing += group.length;
      continue;
    }
    // The minute keeps a later run free to try again for a bet that was logged after this one.
    const claim = await claimRun(
      db,
      `props:close:${key}:${now.toISOString().slice(0, 16)}`,
      PROVIDER,
      "props",
    );
    if (claim.kind !== "claimed") continue;
    const { runId } = claim;
    const refusal = await checkBudget(db, 1, budget);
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
      log.warn("props.close_skipped", { runId, reason: refusal });
      out.skipped += group.length;
      continue;
    }
    let response: ProviderResponse<unknown> | undefined;
    try {
      response = await client.fetchEventOdds({
        sportKey: NFL_SPORT_KEY,
        eventId: providerEventId,
        bookmakers: ["pinnacle"],
        markets: [market],
      });
      const { data, receivedAt, usage, httpStatus, durationMs } = response;
      const found = group.map((b) => ({ id: b.id, close: pinnacleProp(data, b) }));
      await db.transaction(async (tx) => {
        await tx
          .insert(ingestionPayloads)
          .values({ ingestionRunId: runId, receivedAt, payload: data });
        for (const { id, close } of found)
          if (close) await savePropClose(tx, id, { ...close, seenAt: receivedAt });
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
      const saved = found.filter((f) => f.close).length;
      out.saved += saved;
      out.missing += found.length - saved;
    } catch (err) {
      await failRun(db, log, runId, err, response);
      out.failed += group.length;
    }
  }
  log.info("props.close_summary", { ...out });
  return out;
}
