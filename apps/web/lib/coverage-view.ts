// View model for the Data Coverage page. Pure: no I/O, so it is unit-tested.

import type { GameCoverageRow, LeadTimeCoverageRow, RunSummary } from "@marketscope/db";
import {
  ARIZONA_STATUS,
  BOARD_BOOKS,
  calculateFreshness,
  COLLECTED_BOOKMAKER_KEYS,
  REFERENCE_BOOKMAKERS,
  SHOPPING_BOOKS,
  type ArizonaStatus,
  type Market,
} from "@marketscope/shared";

export interface CoverageColumn {
  key: string;
  label: string;
  reference: boolean;
  /** Part of the board's consensus (the five board books only). */
  consensus: boolean;
  /** False when our live feed can't include it, so only imported history exists. */
  live: boolean;
  arizona: ArizonaStatus | null;
}

const bookColumn = (b: (typeof BOARD_BOOKS)[number], consensus: boolean): CoverageColumn => ({
  key: b.id,
  label: b.displayName,
  reference: false,
  consensus,
  live: b.feeds.some((f) => COLLECTED_BOOKMAKER_KEYS.includes(f)),
  arizona: ARIZONA_STATUS[b.id] ?? null,
});

/** Board books in display order, then shopping and reference books (both outside consensus). */
export const COVERAGE_COLUMNS: readonly CoverageColumn[] = [
  ...BOARD_BOOKS.map((b) => bookColumn(b, true)),
  // Fanatics has no stored snapshots or imports, only current prices, so it has no history to cover.
  ...SHOPPING_BOOKS.filter((b) => b.id !== "fanatics").map((b) => bookColumn(b, false)),
  ...REFERENCE_BOOKMAKERS.map((b) => ({
    key: b.key,
    label: b.displayName.replace(/ \(reference\)$/, ""),
    reference: true,
    consensus: false,
    live: COLLECTED_BOOKMAKER_KEYS.includes(b.key),
    arizona: null,
  })),
];

/** Feed key → column key, e.g. both Hard Rock feeds → "hardrock". */
export const FEED_COLUMNS: Readonly<Record<string, string>> = Object.fromEntries(
  [...BOARD_BOOKS, ...SHOPPING_BOOKS].flatMap((b) => b.feeds.map((feed) => [feed, b.id])),
);

export const SOURCE_LABELS: Readonly<Record<string, string>> = {
  "the-odds-api": "Live (The Odds API)",
  oddspapi: "Imported (OddsPapi)",
  synthetic: "Synthetic",
};

export type CoverageLevel = "none" | "low" | "partial" | "full";

/**
 * Share of snapshots in which a column had a quote, bucketed for display. For one game, `snapshots`
 * counts from the book's first quote: before that it hadn't posted the game, which isn't a gap.
 */
export function coverageCell(
  snapshots: number,
  covered: number | undefined,
): { share: number; level: CoverageLevel } {
  const share = snapshots > 0 ? (covered ?? 0) / snapshots : 0;
  const level: CoverageLevel =
    share === 0 ? "none" : share < 0.5 ? "low" : share < 0.9 ? "partial" : "full";
  return { share, level };
}

export interface CoverageSummary {
  games: number;
  gamesBySource: [string, number][];
  snapshots: number;
  signals: number;
  /** Games where at least 3 board books (not reference books) posted a spread at some point. */
  consensusEligibleGames: number;
  /** Mean share of snapshots covered, per column, over games where the column appears at all. */
  columnAverages: Record<string, number | null>;
}

export function summarizeCoverage(rows: readonly GameCoverageRow[]): CoverageSummary {
  const bySource = new Map<string, number>();
  let snapshots = 0;
  let signals = 0;
  for (const r of rows) {
    for (const s of r.sources) bySource.set(s, (bySource.get(s) ?? 0) + 1);
    snapshots += r.snapshots;
    signals += r.signals;
  }
  const columnAverages: Record<string, number | null> = {};
  for (const c of COVERAGE_COLUMNS) {
    const shares = rows
      .filter((r) => (r.snapshotsByColumn[c.key] ?? 0) > 0)
      .map(
        (r) => coverageCell(r.snapshotsSincePosted[c.key] ?? 0, r.snapshotsByColumn[c.key]).share,
      );
    columnAverages[c.key] = shares.length
      ? shares.reduce((a, b) => a + b, 0) / shares.length
      : null;
  }
  const boardColumns = COVERAGE_COLUMNS.filter((c) => c.consensus);
  const consensusEligibleGames = rows.filter(
    (r) => boardColumns.filter((c) => (r.snapshotsByColumn[c.key] ?? 0) > 0).length >= 3,
  ).length;
  return {
    games: rows.length,
    consensusEligibleGames,
    gamesBySource: [...bySource].sort((a, b) => b[1] - a[1]),
    snapshots,
    signals,
    columnAverages,
  };
}

/** Labels for LEAD_BUCKET_HOURS, nearest to kickoff first. */
export const LEAD_BUCKET_LABELS = [
  "Final day",
  "1–3 days",
  "3–6 days",
  "6–8 days",
  "Over 8 days",
] as const;

export type LeadCell =
  /** Not collected at this lead time (yet). */
  | { kind: "no-data" }
  /** Every snapshot was before the book posted. */
  | { kind: "not-yet" }
  | { kind: "share"; share: number; level: CoverageLevel; notYetShare: number };

/** One book's cell per lead-time bucket: its share once posted, and how often it hadn't posted yet. */
export function leadTimeCells(
  rows: readonly LeadTimeCoverageRow[],
  column: string,
  market: Market,
): LeadCell[] {
  return LEAD_BUCKET_LABELS.map((_, bucket) => {
    const r = rows.find((x) => x.column === column && x.market === market && x.bucket === bucket);
    if (!r) return { kind: "no-data" };
    const judged = r.posted + r.missing;
    if (judged === 0) return { kind: "not-yet" };
    return {
      kind: "share",
      ...coverageCell(judged, r.posted),
      notYetShare: r.notYet / (judged + r.notYet),
    };
  });
}

/** Scheduled collection runs every 6 hours; twice that without a success means it's behind. */
export const COLLECTION_STALE_AFTER_MINUTES = 12 * 60;

export type CollectionStatus = "ok" | "behind" | "no-data";

export function collectionStatus(
  latest: RunSummary | null,
  now: Date,
): { status: CollectionStatus; ageMinutes: number | null } {
  if (!latest) return { status: "no-data", ageMinutes: null };
  const { ageMinutes } = calculateFreshness(latest.startedAt, now, COLLECTION_STALE_AFTER_MINUTES);
  return {
    status: ageMinutes > COLLECTION_STALE_AFTER_MINUTES ? "behind" : "ok",
    ageMinutes: Math.round(ageMinutes),
  };
}

/** The hosting plan's database limit (Supabase free plan, checked 2026-12-21). */
export const DATABASE_LIMIT_MB = 500;
const DATABASE_WARN_SHARE = 0.8;

export function databaseUsage(bytes: number): { mb: number; share: number; nearLimit: boolean } {
  const mb = bytes / 1024 ** 2; // as Postgres' pg_size_pretty counts
  const share = mb / DATABASE_LIMIT_MB;
  return { mb: Math.round(mb), share, nearLimit: share >= DATABASE_WARN_SHARE };
}
