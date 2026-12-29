// The live checker's timing, and which of its prices earn a phone alert (MS-164, ADR-172). The checker and
// the value finder share this, so the page never calls a price one thing and the alert another. Pure.

/** Minutes between checks. At 3 credits each that is about 860 a day. */
export const LIVE_EVERY_MINUTES = 5;
/** After a longer silence nobody knows whether a price stood. One failed check or a hand-over fits inside. */
export const LIVE_GAP_MINUTES = 12;

/** Exploratory and unproven: Addendum BH tests all lasting 3% prices once, on 2025. */
export const STRONG_PRICE = {
  minValue: 0.03,
  minMinutes: 15,
  maxLeadMinutes: 3 * 24 * 60,
} as const;

export interface LivePrice {
  value: number;
  /** The book's line and Pinnacle's, both from this side. Null for moneylines. */
  point: number | null;
  pinnaclePoint: number | null;
  kickoff: string;
  firstSeenAt: string;
  lastSeenAt: string;
}

/** To the nearest minute: checks are 5 minutes apart give or take a second, and three of them make 15. */
export function minutesStood(p: Pick<LivePrice, "firstSeenAt" | "lastSeenAt">): number {
  return Math.round((Date.parse(p.lastSeenAt) - Date.parse(p.firstSeenAt)) / 60_000);
}

/** Why a price isn't the kind that did best, or an empty list if it is. Its value is judged apart. */
export function weaknesses(p: LivePrice): ("different line" | "early" | "new")[] {
  const lead = (Date.parse(p.kickoff) - Date.parse(p.lastSeenAt)) / 60_000;
  return [
    ...(p.point === p.pinnaclePoint ? [] : ["different line" as const]),
    ...(lead <= STRONG_PRICE.maxLeadMinutes ? [] : ["early" as const]),
    ...(minutesStood(p) >= STRONG_PRICE.minMinutes ? [] : ["new" as const]),
  ];
}

export function isStrong(p: LivePrice): boolean {
  return p.value >= STRONG_PRICE.minValue && weaknesses(p).length === 0;
}
