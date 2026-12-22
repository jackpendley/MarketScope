"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition } from "react";
import { away, installedPhone, rubber, THRESHOLD } from "@/lib/phone-app";

/** Where the page rests while it refreshes, and how long the spinner may and must show. */
const HOLD = 56;
const MIN_SPIN_MS = 600;
const MAX_SPIN_MS = 8_000;
const SIZE = 28;
const SPOKES = 8;

/** Drags that start here belong to something else. */
const ignored = (target: EventTarget | null) =>
  target instanceof Element && target.closest("input, textarea, select, [data-no-pull]") !== null;

/**
 * What a browser's own bar would do, for the app on a phone's Home Screen: pull down to refresh, and
 * fresh prices after it has been in the background (MS-123, ported from Fantasy Copilot). In a browser
 * tab and on a computer it does nothing.
 *
 * The page follows the finger by writing to <main> directly, so a touch move never re-renders anything.
 */
export function PhoneApp() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [refreshing, setRefreshing] = useState(false);
  const spinner = useRef<HTMLDivElement>(null);
  const busy = useRef(false);
  const startedAt = useRef(0);

  useEffect(() => {
    if (!installedPhone(window)) return;
    const main = document.getElementById("main");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let start: { x: number; y: number } | null = null;
    let pulling = false;
    let pulled = 0;

    const onStart = (e: TouchEvent) => {
      start = null;
      if (busy.current || window.scrollY > 0 || e.touches.length !== 1 || ignored(e.target)) return;
      start = { x: e.touches[0]!.clientX, y: e.touches[0]!.clientY };
      pulling = false;
      pulled = 0;
      if (main && spinner.current)
        spinner.current.style.top = `${Math.max(0, main.getBoundingClientRect().top)}px`;
    };
    const onMove = (e: TouchEvent) => {
      if (!start) return;
      const dx = e.touches[0]!.clientX - start.x;
      const dy = e.touches[0]!.clientY - start.y;
      if (!pulling) {
        // Decide once: down from the top of the page is a pull, anything else scrolls.
        if (Math.abs(dx) < 6 && Math.abs(dy) < 6) return;
        if (dy <= 0 || Math.abs(dx) > Math.abs(dy) || window.scrollY > 0) {
          start = null;
          return;
        }
        pulling = true;
      }
      e.preventDefault();
      pulled = rubber(Math.max(0, dy));
      place(main, spinner.current, pulled, false, reduce);
    };
    const onEnd = () => {
      if (!pulling) return;
      pulling = false;
      start = null;
      if (pulled < THRESHOLD) return place(main, spinner.current, 0, true, reduce);
      place(main, spinner.current, HOLD, true, reduce);
      busy.current = true;
      startedAt.current = Date.now();
      setRefreshing(true);
      startTransition(() => router.refresh());
    };

    let hiddenAt: number | null = null;
    const onVisibility = () => {
      if (document.visibilityState === "hidden") hiddenAt = Date.now();
      else {
        if (away(hiddenAt, Date.now()) && navigator.onLine) router.refresh();
        hiddenAt = null;
      }
    };

    window.addEventListener("touchstart", onStart, { passive: true });
    window.addEventListener("touchmove", onMove, { passive: false });
    window.addEventListener("touchend", onEnd, { passive: true });
    window.addEventListener("touchcancel", onEnd, { passive: true });
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("touchstart", onStart);
      window.removeEventListener("touchmove", onMove);
      window.removeEventListener("touchend", onEnd);
      window.removeEventListener("touchcancel", onEnd);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [router]);

  // Finish when the new page is in, but never flash the spinner and never spin forever.
  useEffect(() => {
    if (!refreshing) return;
    const spent = Date.now() - startedAt.current;
    const finish = () => {
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      place(document.getElementById("main"), spinner.current, 0, true, reduce);
      busy.current = false;
      setRefreshing(false);
    };
    const wait = setTimeout(finish, Math.max(0, (pending ? MAX_SPIN_MS : MIN_SPIN_MS) - spent));
    return () => clearTimeout(wait);
  }, [refreshing, pending]);

  return (
    <div
      ref={spinner}
      className="pointer-events-none fixed inset-x-0 z-10 flex justify-center text-muted sm:hidden"
      style={{ opacity: 0 }}
    >
      <svg
        aria-hidden
        viewBox="0 0 28 28"
        width={SIZE}
        height={SIZE}
        className={refreshing ? "animate-spin motion-reduce:animate-none" : undefined}
      >
        {Array.from({ length: SPOKES }, (_, i) => (
          <line
            key={i}
            x1="14"
            y1="4"
            x2="14"
            y2="9"
            stroke="currentColor"
            strokeWidth="2.5"
            strokeLinecap="round"
            transform={`rotate(${i * (360 / SPOKES)} 14 14)`}
            // Spokes appear one by one as you pull (--p goes from 0 to 1), then trail off as it spins.
            style={{
              opacity: refreshing
                ? 1 - i / SPOKES
                : `clamp(0, calc(var(--p, 0) * ${SPOKES} - ${i}), 1)`,
            }}
          />
        ))}
      </svg>
      <span role="status" className="sr-only">
        {refreshing ? "Refreshing" : ""}
      </span>
    </div>
  );
}

/** Put the page `y` pixels down, with the spinner centered in the gap above it. */
function place(
  main: HTMLElement | null,
  spinner: HTMLElement | null,
  y: number,
  animate: boolean,
  reduce: boolean,
) {
  const ease = "350ms cubic-bezier(0.2, 0.9, 0.3, 1)";
  if (main) {
    main.style.transition = animate && !reduce ? `transform ${ease}` : "none";
    // No transform at rest, so nothing inside the page is positioned differently.
    main.style.transform = y > 0 && !reduce ? `translate3d(0, ${y}px, 0)` : "";
  }
  if (spinner) {
    const progress = Math.min(1, y / HOLD);
    spinner.style.transition = animate ? `transform ${ease}, opacity 200ms ease` : "none";
    spinner.style.transform = `translateY(${Math.max(0, y / 2 - SIZE / 2)}px)`;
    spinner.style.opacity = String(progress);
    spinner.style.setProperty("--p", String(progress));
  }
}
