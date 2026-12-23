// The rules behind the Home Screen app's pull to refresh and refresh on return (MS-123).

/** How far the page must be pulled, after resistance, to refresh when let go. */
export const THRESHOLD = 70;
/** The page never travels further than this. */
export const MAX_PULL = 140;
/** Away longer than this, the prices on screen are out of date. */
export const AWAY_MS = 5 * 60_000;

/** A rubber band like iOS's: close to the finger at first, stiffer the further it goes. */
export const rubber = (dy: number) => MAX_PULL * (1 - 1 / (dy / MAX_PULL + 1));

/** Was the app in the background long enough to need fresh data? */
export const away = (hiddenAt: number | null, now: number) =>
  hiddenAt !== null && now - hiddenAt >= AWAY_MS;

/** Opened from a phone's Home Screen: no browser bar, and a finger instead of a mouse. */
export function installedPhone(w: Pick<Window, "matchMedia" | "navigator">): boolean {
  const standalone =
    w.matchMedia("(display-mode: standalone)").matches ||
    (w.navigator as { standalone?: boolean }).standalone === true;
  return standalone && w.matchMedia("(pointer: coarse)").matches;
}
