// Every time on the site is shown in the reader's own zone (MS-172, ADR-180). The zone is always an argument:
// on the server it comes from `await viewerZone()` (lib/server/zone.ts), in a client component from
// `useZone()` (components/time-zone.tsx). Dates the NFL sets, such as a game day, stay Eastern.

/** The cookie the browser keeps its zone in. */
export const ZONE_COOKIE = "tz";

const FORMATS = {
  /** "Sun, 11:00 AM MST" */
  kickoff: { weekday: "short", hour: "numeric", minute: "2-digit", timeZoneName: "short" },
  /** "Sunday, January 3" */
  dateHeading: { weekday: "long", month: "long", day: "numeric" },
  /** "Jan 3, 11:00 AM MST" */
  timestamp: {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  },
  /** "Sun, Jan 3, 11:00 AM MST" */
  moment: {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  },
  /** "Sun, Jan 3, 11:00:07 AM MST" */
  exact: {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
  },
  /** "Jan 3" */
  day: { month: "short", day: "numeric" },
  date: { year: "numeric", month: "2-digit", day: "2-digit" },
  // Chart axes. They carry no zone, so the chart names it once (`zoneName`).
  axisHours: { month: "short", day: "numeric", hour: "numeric" },
  axisDay: { weekday: "short", hour: "numeric" },
  axisMinutes: { weekday: "short", hour: "numeric", minute: "2-digit" },
  zone: { timeZoneName: "short" },
} as const satisfies Record<string, Intl.DateTimeFormatOptions>;
export type TimeFormat = keyof typeof FORMATS;

// Building a formatter is slow and a page needs hundreds of times. The names come from visitors, so the
// store is kept small.
const formatters = new Map<string, Intl.DateTimeFormat>();
function formatter(format: TimeFormat, zone: string): Intl.DateTimeFormat {
  const key = `${format}|${zone}`;
  let f = formatters.get(key);
  if (!f) {
    if (formatters.size > 200) formatters.clear();
    f = new Intl.DateTimeFormat("en-US", { timeZone: zone, ...FORMATS[format] });
    formatters.set(key, f);
  }
  return f;
}

/** Chrome writes winter time in London as "GMT+0" and Node as "GMT". React needs them to agree. */
const sameName = (text: string) => text.replace("GMT+0", "GMT");

export const formatTime = (format: TimeFormat, at: string | number, zone: string) =>
  sameName(formatter(format, zone).format(new Date(at)));

export const formatKickoff = (iso: string, zone: string) => formatTime("kickoff", iso, zone);
export const formatDateHeading = (iso: string, zone: string) =>
  formatTime("dateHeading", iso, zone);
export const formatTimestamp = (iso: string, zone: string) => formatTime("timestamp", iso, zone);
export const formatDay = (iso: string, zone: string) => formatTime("day", iso, zone);

/** "2027-01-03" on a clock in `zone`. */
export function isoDay(at: string | number, zone: string): string {
  const parts = Object.fromEntries(
    formatter("date", zone)
      .formatToParts(new Date(at))
      .map((p) => [p.type, p.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}`;
}

/** "MST": the zone's short name at that moment, for a heading over times that don't carry it. */
export const zoneName = (zone: string, at: string | number) =>
  sameName(
    formatter("zone", zone)
      .formatToParts(new Date(at))
      .find((p) => p.type === "timeZoneName")!.value,
  );
