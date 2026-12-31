/**
 * Where a time zone has to come from somewhere (MS-172, ADR-180). NFL dates are Eastern whatever the reader's
 * clock says; what a person reads is in their own zone.
 */
export const EASTERN = "America/New_York";

/** A real IANA zone, such as "America/Phoenix". The value may come from a cookie, a header or a form. */
export function isTimeZone(zone: unknown): zone is string {
  // The pattern also refuses fixed offsets such as "-07:00", which Intl accepts and which ignore daylight saving.
  if (typeof zone !== "string" || !/^[A-Za-z][A-Za-z0-9_+/-]{1,63}$/.test(zone)) return false;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: zone });
    return true;
  } catch {
    return false;
  }
}
