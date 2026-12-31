"use client";

import { useRouter } from "next/navigation";
import { createContext, use, useEffect, useRef, type ReactNode } from "react";
import { ZONE_COOKIE, zoneName } from "@/lib/time";

const Zone = createContext<string | null>(null);

/** The time zone this page was made in (ADR-180), the same on the server and in the browser. */
export function useZone(): string {
  const zone = use(Zone);
  if (!zone) throw new Error("useZone needs the ZoneProvider in the root layout.");
  return zone;
}

/**
 * Gives client components the reader's zone, and follows them: a phone keeps the app open for days, so when
 * the page comes back into view in another zone it saves the new one and renders again.
 */
export function ZoneProvider({ zone, children }: { zone: string; children: ReactNode }) {
  const router = useRouter();
  const tried = useRef<string | null>(null);
  useEffect(() => {
    const look = () => {
      if (document.visibilityState === "hidden") return;
      const own = Intl.DateTimeFormat().resolvedOptions().timeZone;
      // Once per zone: without cookies, or with a zone the server doesn't know, asking again changes nothing.
      if (!own || own === zone || own === tried.current) return;
      tried.current = own;
      const secure = location.protocol === "https:" ? ";secure" : "";
      document.cookie = `${ZONE_COOKIE}=${own};path=/;max-age=31536000;samesite=lax${secure}`;
      router.refresh();
    };
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    window.addEventListener("pageshow", look);
    return () => {
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
      window.removeEventListener("pageshow", look);
    };
  }, [router, zone]);
  return <Zone value={zone}>{children}</Zone>;
}

/** "times in MST", beside a chart's title: its axis has no room for the zone. */
export function ChartZone({ at }: { at: number }) {
  const zone = useZone();
  return <span className="text-xs font-normal text-subtle">(times in {zoneName(zone, at)})</span>;
}
