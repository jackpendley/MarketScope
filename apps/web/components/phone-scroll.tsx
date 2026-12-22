"use client";

import { useSyncExternalStore, type ReactNode } from "react";

const QUERY = "(width < 40rem)";
const subscribe = (changed: () => void) => {
  const query = window.matchMedia(QUERY);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
};

/**
 * The box around a table that scrolls sideways on phones. There it can be focused, so a keyboard can
 * scroll it. Wider screens show the whole table and get no extra tab stop.
 */
export function PhoneScroll({
  label,
  className,
  children,
}: {
  label: string;
  className: string;
  children: ReactNode;
}) {
  const phone = useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => false,
  );
  return (
    <div
      className={className}
      {...(phone ? { tabIndex: 0, role: "region", "aria-label": label } : {})}
    >
      {children}
    </div>
  );
}
