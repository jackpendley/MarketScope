import "server-only";
import {
  boostUsage,
  claimBoostCheck,
  finishBoostCheck,
  latestBoostPrices,
  listUserBoosts,
  type Database,
} from "@marketscope/db";
import { boostSchema, type Boost, type BoostLeg } from "@marketscope/shared";
import { fetchBoostPrices } from "@marketscope/shared/boost-prices";
import {
  createTheOddsApiClient,
  ProviderError,
  type TheOddsApiClient,
} from "@marketscope/shared/odds-api";
import { isOver, matchKey, mergeReading, toDrafts, type ReadBoost } from "@/lib/boosts-view";
import { log } from "@/lib/log";
import { readScreenshot, type ReadFailure, type ReadResult } from "./boost-reader";

/**
 * What the boost page may spend, apart from the collector's budget (ADR-171). A full Sunday costs about 19
 * credits, or 83 with yardage. Reading a screenshot costs about 5 cents.
 */
export const BOOST_LIMITS = {
  creditsPerCheck: 90,
  creditsPerMonth: 400,
  /** Left alone on the key. */
  creditsKept: 25,
  readsPerMonth: 60,
} as const;
export const MONTHLY = {
  monthlyCredits: BOOST_LIMITS.creditsPerMonth,
  monthlyReads: BOOST_LIMITS.readsPerMonth,
};

export const pricesConfigured = () => Boolean(process.env.ODDS_API_KEY_BOOSTS);

export interface SavedBoost {
  id: number;
  matchKey: string;
  asRead: Boost;
  terms: Boost;
}

/** The account's boosts. A row that no longer fits the schema is reported and left out. */
export async function savedBoosts(db: Database, owner: string): Promise<SavedBoost[]> {
  return (await listUserBoosts(db, owner)).flatMap((row) => {
    const asRead = boostSchema.safeParse(row.asRead);
    const terms = boostSchema.safeParse(row.terms);
    if (asRead.success && terms.success)
      return [
        { ...row, asRead: asRead.data, terms: { ...terms.data, id: String(row.id) } } as SavedBoost,
      ];
    log("warn", "boosts.invalid_row", { id: row.id });
    return [];
  });
}

export async function boostPage(db: Database, owner: string, now: Date) {
  const [saved, latest, usage] = await Promise.all([
    savedBoosts(db, owner),
    latestBoostPrices(db, owner),
    boostUsage(db),
  ]);
  return {
    boosts: saved.map((b) => b.terms).filter((b) => !isOver(b, now)),
    legs: (latest?.prices ?? []) as BoostLeg[],
    checkedAt: latest?.checkedAt ?? null,
    usage,
  };
}

const READ_FAILURES: Record<ReadFailure, string> = {
  refused: "Claude declined to read this one.",
  cut_off: "There was too much on it to read. Crop it and try again.",
  off_schema: "The answer didn't come back in the right form. Try it again.",
  key: "The key for reading screenshots isn't accepted.",
  busy: "The reader is busy. Try again in a minute.",
  rejected: "The reader couldn't use this picture.",
  network: "The reader didn't answer. Try again.",
};

/** Counts one picture against the month's limit, then reads it. */
export async function countedRead<T>(
  db: Database,
  owner: string,
  read: () => Promise<ReadResult<T>>,
): Promise<{ ok: true; reading: T } | { ok: false; error: string }> {
  const claim = await claimBoostCheck(db, owner, { kind: "screenshot", credits: 0, ...MONTHLY });
  if (claim === null)
    return {
      ok: false,
      error: `This month's ${BOOST_LIMITS.readsPerMonth} screenshots are used up. Send it in chat instead.`,
    };
  const result = await read();
  await finishBoostCheck(db, owner, claim, { outcome: result.ok ? "ok" : result.failure });
  if (result.ok) return result;
  log("warn", "boosts.read_failed", { failure: result.failure });
  return { ok: false, error: READ_FAILURES[result.failure] };
}

export type ScreenshotResult =
  | { ok: true; boosts: ReadBoost[]; skipped: { title: string; reason: string }[] }
  | { ok: false; error: string };

/** Reads one screenshot and matches it with the saved boosts. Saves nothing but the count. */
export async function readBoosts(
  db: Database,
  owner: string,
  jpeg: Uint8Array,
  options: { zone: string; now: Date; read?: typeof readScreenshot },
): Promise<ScreenshotResult> {
  const { zone, now, read = readScreenshot } = options;
  const result = await countedRead(db, owner, () =>
    read(Buffer.from(jpeg).toString("base64"), { zone, now }),
  );
  if (!result.ok) return result;
  const { drafts, skipped } = toDrafts(result.reading, zone);
  const saved = new Map((await savedBoosts(db, owner)).map((b) => [b.matchKey, b]));
  return {
    ok: true,
    skipped,
    boosts: drafts.map(({ read, copy }) => {
      const key = matchKey(read, copy);
      const known = saved.get(key);
      const merged = known ? mergeReading(known, read, now) : { asRead: read, terms: read };
      return { key, copy, read: merged.asRead, terms: merged.terms, saved: known !== undefined };
    }),
  };
}

export type CheckResult = { message: string; failed: boolean };

/** Fetches current prices for the saved boosts and stores them. */
export async function checkBoostPrices(
  db: Database,
  owner: string,
  options: { yardage: boolean; now: Date; client?: TheOddsApiClient },
): Promise<CheckResult> {
  const { yardage, now } = options;
  const failed = (message: string): CheckResult => ({ message, failed: true });
  const apiKey = process.env.ODDS_API_KEY_BOOSTS;
  if (!options.client && !apiKey) return failed("Checking prices isn't set up yet.");
  const boosts = (await savedBoosts(db, owner)).map((b) => b.terms).filter((b) => !isOver(b, now));
  if (boosts.length === 0) return failed("Save a boost first.");

  const { credits } = await boostUsage(db);
  const cap = Math.min(BOOST_LIMITS.creditsPerCheck, BOOST_LIMITS.creditsPerMonth - credits);
  const claim =
    cap > 0 && (await claimBoostCheck(db, owner, { kind: "prices", credits: cap, ...MONTHLY }));
  if (!claim)
    return failed(`This month's ${BOOST_LIMITS.creditsPerMonth} credits for boosts are used up.`);
  try {
    const client =
      options.client ??
      createTheOddsApiClient({
        apiKey: apiKey!,
        baseUrl: process.env.ODDS_API_BASE_URL,
        maxAttempts: 1, // a retry could be charged twice
      });
    const found = await fetchBoostPrices(client, boosts, {
      now,
      cap,
      floor: BOOST_LIMITS.creditsKept,
      yardage,
    });
    const nothing = found.failed > 0 && found.legs.length === 0;
    await finishBoostCheck(db, owner, claim, {
      outcome: found.failed > 0 ? "partial" : "ok",
      creditsUsed: found.creditsUsed,
      creditsRemaining: found.creditsRemaining,
      // A check that found nothing because it failed doesn't replace the last good one.
      ...(!nothing && { prices: found.legs }),
    });
    if (nothing) return failed("The odds service didn't answer. Try again.");
    const games = (n: number) => `${n} ${n === 1 ? "game" : "games"}`;
    return {
      failed: false,
      message: [
        `Checked ${games(found.games)} for ${found.creditsUsed} credits.`,
        found.leftOut > 0 &&
          `Player prices for ${games(found.leftOut)} were left out to save credits.`,
        found.failed > 0 && "Some prices didn't arrive: check again.",
      ]
        .filter(Boolean)
        .join(" "),
    };
  } catch (err) {
    // The client throws only when the free list of games fails. Anything else may have been charged, so
    // the booked amount stands.
    const free = err instanceof ProviderError;
    // Never the message: a parsing error can quote prices.
    log("error", "boosts.check_failed", {
      error: free ? err.code : err instanceof Error ? err.name : "unknown",
    });
    await finishBoostCheck(db, owner, claim, {
      outcome: "failed",
      ...(free && { creditsUsed: 0 }),
    });
    return failed("The odds service didn't answer. Try again.");
  }
}
