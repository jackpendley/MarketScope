import type { ReactNode } from "react";

/** The bottom bar's icons, by tab label (lib/navigation.ts). Shown on phones only. */
export const TAB_ICONS: Record<string, ReactNode> = {
  // Prices side by side
  Odds: <path d="M4 6h16M4 12h16M4 18h16M9 3v18M15 3v18" />,
  // Two sides facing each other
  Matchups: <path d="M8 4 4 8l4 4M4 8h13M16 12l4 4-4 4M20 16H7" />,
  // A ranking
  Ratings: <path d="M5 20V11M12 20V4M19 20v-6" />,
  // A result over time
  Portfolio: <path d="M3 17l6-6 4 4 8-9M15 6h6v6" />,
  // A flask
  Research: <path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3M7.5 15h9" />,
};

export function PhoneIcon({
  children,
  className = "size-6",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`sm:hidden ${className}`}
    >
      {children}
    </svg>
  );
}
