// The live checker's timing (MS-117, MS-168, ADR-176). The checker and the value finder share it. Pure.

import { REAL_VALUE } from "./real-value";

/** Minutes between checks. At 6 credits each that is about 1,730 a day. */
export const LIVE_EVERY_MINUTES = 5;
/** Every minute while a game is this close: on 2023–25 that is when value was highest and went fastest. */
export const LIVE_FAST_HOURS = 6;
/** After a longer silence nobody knows whether a price stood. One failed check or a hand-over fits inside. */
export const LIVE_GAP_MINUTES = 12;
/** Minutes before kickoff in which an alert's closing value is recorded, as the study did. */
export const CLOSE_MINUTES = { from: 40, to: 15 } as const;

/** Seconds to the next check, or null when no game is near enough to need one. */
export function nextCheckSeconds(kickoffs: readonly string[], now: number): number | null {
  const waits = kickoffs
    .map((k) => (Date.parse(k) - now) / 60_000)
    .filter((w) => w > 0 && w <= REAL_VALUE.maxLeadMinutes);
  if (waits.length === 0) return null;
  const fast = waits.some((w) => w >= REAL_VALUE.minLeadMinutes && w <= LIVE_FAST_HOURS * 60);
  return fast ? 60 : 60 * LIVE_EVERY_MINUTES;
}

/** To the nearest minute. */
export function minutesStood(p: { firstSeenAt: string; lastSeenAt: string }): number {
  return Math.round((Date.parse(p.lastSeenAt) - Date.parse(p.firstSeenAt)) / 60_000);
}
