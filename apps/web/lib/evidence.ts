// Evidence levels and power for the /research cards (MS-070, ADR-092).
//
// Everything here is derived from what a card already shows: its status, its primary estimate and
// 95% interval, its confirmations, and its sample. No study is re-run, so no registered number can
// change. The standard error is read from the interval's width, which is approximate for the
// percentile bootstrap intervals the studies use; the page says so.

import {
  minimumDetectableEffect,
  sampleMultiplier,
  standardErrorFromInterval,
  Z_95,
} from "@marketscope/shared";
import { GENERATED_RESULTS, type Study } from "./research-studies";

export type EvidenceLevel = 0 | 1 | 2 | 3 | 4;

/** The ladder, weakest to strongest. A result moves up one level at a time. */
export const EVIDENCE_LEVELS: Record<EvidenceLevel, { label: string; meaning: string }> = {
  0: { label: "Not measured", meaning: "The study is waiting for data." },
  1: {
    label: "No claim",
    meaning:
      "The card makes no claim: its interval reaches the threshold, points the other way, or later checks withdrew it.",
  },
  2: {
    label: "Discovery",
    meaning:
      "The registered claim was met once: the 95% interval excludes the threshold (t ≥ 1.96).",
  },
  3: {
    label: "Strong discovery",
    meaning: "Met once with t ≥ 3, the bar for a result picked from many tests.",
  },
  4: {
    label: "Confirmed out of sample",
    meaning: "The registered claim held again on held-out weeks and survives Holm's adjustment.",
  },
};

/** Above this, the sample would need to be more than 100 times larger: "out of reach". */
export const MULTIPLIER_CAP = 100;

export interface Evidence {
  level: EvidenceLevel;
  /** A claim that was tested on held-out weeks and did not hold there. */
  notConfirmed: boolean;
  /** |estimate − threshold| / SE; null without a primary. */
  t: number | null;
  /** Smallest effect this sample detects 80% of the time (two-sided 5%), in the primary's units. */
  mde: number | null;
  /** The interval excludes the threshold, in either direction: more data would not be needed. */
  decided: boolean;
  /** The study's own sample, when known. */
  sample: { n: number; unit: string } | null;
  /** For undecided results: the sample needed to detect an effect the size of the estimate. */
  needed: { multiplier: number; n: number | null } | null;
  /** Decimal places the card shows for its estimate, reused for the MDE. */
  digits: number;
}

/** "−0.26" → -0.26 (cards use the Unicode minus). */
export function parseSigned(s: string): number {
  const x = Number(s.trim().replace("−", "-").replace("+", ""));
  if (!Number.isFinite(x)) throw new Error(`not a number: ${s}`);
  return x;
}

/** "−0.26 to +0.28" → [-0.26, 0.28]. */
export function parseInterval(s: string): [number, number] {
  const parts = s.split(" to ");
  if (parts.length !== 2) throw new Error(`not an interval: ${s}`);
  return [parseSigned(parts[0]!), parseSigned(parts[1]!)];
}

const decimals = (s: string) => (s.split(".")[1] ?? "").replace(/\D/g, "").length;

/** The study's sample: given on the card, else the runner's recorded games (or positions). */
export function sampleOf(s: Study): { n: number; unit: string } | null {
  if (s.sample) return s.sample;
  const r = GENERATED_RESULTS[s.id];
  if (r?.games) return { n: r.games, unit: "games" };
  if (r?.positions) return { n: r.positions, unit: "positions" };
  return null;
}

export function evidenceFor(s: Study): Evidence {
  const sample = sampleOf(s);
  if (!s.primary) {
    return {
      level: 0,
      notConfirmed: false,
      t: null,
      mde: null,
      decided: false,
      sample,
      needed: null,
      digits: 0,
    };
  }
  const threshold = s.primary.threshold ?? 0;
  const estimate = parseSigned(s.primary.estimate);
  const [low, high] = parseInterval(s.primary.interval);
  const digits = decimals(s.primary.estimate);
  const se = standardErrorFromInterval(low, high, Z_95);
  const t = Math.abs(estimate - threshold) / se;
  const decided = low > threshold || high < threshold;

  const claimed = s.status === "claim" || s.status === "discovery claim";
  const confirmations = s.confirmations ?? [];
  const confirmedOutOfSample = !s.retest?.overturned && confirmations.some((c) => c.holm === true);
  const notConfirmed = claimed && confirmations.length > 0 && !confirmedOutOfSample;

  let level: EvidenceLevel = 1;
  if (confirmedOutOfSample) level = 4;
  else if (claimed) level = t >= 3 ? 3 : 2;

  let needed: Evidence["needed"] = null;
  const effect = Math.abs(estimate - threshold);
  if (!decided) {
    const multiplier = effect > 0 ? sampleMultiplier(se, effect) : Infinity;
    needed = {
      multiplier,
      n: sample && Number.isFinite(multiplier) ? Math.ceil(sample.n * multiplier) : null,
    };
  }
  return {
    level,
    notConfirmed,
    t,
    mde: minimumDetectableEffect(se),
    decided,
    sample,
    needed,
    digits,
  };
}

const fmtCount = (n: number) => n.toLocaleString("en-US");

/** One sentence on power for the card, in the primary's units. */
export function powerSentence(e: Evidence): string | null {
  if (e.mde === null) return null;
  const mde = `±${e.mde.toFixed(e.digits)}`;
  const base = `This sample detects a true effect of ${mde} or larger 80% of the time.`;
  if (e.decided || !e.needed) return base;
  const { multiplier, n } = e.needed;
  if (!Number.isFinite(multiplier) || multiplier > MULTIPLIER_CAP) {
    return `${base} An effect as small as the estimate would need more than ${MULTIPLIER_CAP} times this sample: out of reach.`;
  }
  if (n !== null && e.sample) {
    const more = Math.max(0, n - e.sample.n);
    return `${base} To detect an effect as large as the estimate, about ${fmtCount(n)} ${e.sample.unit} (${fmtCount(more)} more), if new data behaves like this sample.`;
  }
  return `${base} To detect an effect as large as the estimate, about ${multiplier.toFixed(1)} times this sample.`;
}

/** Count of cards per level, for the page header. */
export function levelCounts(studies: readonly Study[]): Record<EvidenceLevel, number> {
  const counts: Record<EvidenceLevel, number> = { 0: 0, 1: 0, 2: 0, 3: 0, 4: 0 };
  for (const s of studies) counts[evidenceFor(s).level] += 1;
  return counts;
}
