import "server-only";
import { cookies, headers } from "next/headers";
import { after } from "next/server";
import { cache } from "react";
import { saveTimeZone } from "@marketscope/db";
import { EASTERN, isTimeZone } from "@marketscope/shared";
import { describeError, log } from "@/lib/log";
import { ZONE_COOKIE } from "@/lib/time";
import { getDb } from "./db";

/** The zone the reader's browser reported (components/time-zone.tsx), or null before it has. */
const browserZone = cache(async (): Promise<string | null> => {
  const saved = (await cookies()).get(ZONE_COOKIE)?.value;
  return isTimeZone(saved) ? saved : null;
});

/**
 * The time zone to show times in (ADR-180): the browser's own, else where Vercel places the visitor's
 * address, else Eastern. A guess lasts only until the browser's script has run, before anything is drawn.
 * Reading it makes a page render per request, so one visitor's zone never reaches another.
 */
export const viewerZone = cache(async (): Promise<string> => {
  const own = await browserZone();
  if (own) return own;
  const guess = (await headers()).get("x-vercel-ip-timezone");
  return isTimeZone(guess) ? guess : EASTERN;
});

/** Remember where the owner is, for phone alerts, once the page is sent. Never a guess. */
export async function rememberZone(owner: string): Promise<void> {
  const zone = await browserZone();
  if (zone)
    after(async () => {
      try {
        await saveTimeZone(getDb(), owner, zone);
      } catch (err) {
        log("error", "time_zone.save_failed", describeError(err)); // the page itself is fine
      }
    });
}
