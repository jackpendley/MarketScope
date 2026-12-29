"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/**
 * Renders the page again when `at` passes, so a stake doesn't stay on screen after its price got too old.
 * A phone pauses timers in the background, so it also looks when the page comes back into view.
 */
export function RefreshAt({ at }: { at: string }) {
  const router = useRouter();
  useEffect(() => {
    let done = false;
    const look = () => {
      if (done || Date.now() < Date.parse(at)) return;
      done = true;
      router.refresh();
    };
    const timer = setTimeout(look, Math.max(0, Date.parse(at) - Date.now()) + 500);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [at, router]);
  return null;
}
