"use client";

import { useState, type CSSProperties, type ReactNode } from "react";

/**
 * A page's introduction. Phones show its first lines and a "More" button; wider screens show all of it,
 * as before. Screen readers always get the whole text. Pass enough `lines` that a "model estimate" or
 * "hypothetical" label is never the part that is cut.
 */
export function PhoneIntro({
  lines = 2,
  className,
  children,
}: {
  lines?: number;
  className?: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div className="phone-intro" data-open={open} style={{ "--lines": lines } as CSSProperties}>
      <p className={className}>{children}</p>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="-my-1.5 min-h-11 pr-6 text-sm text-accent sm:hidden"
      >
        {open ? "Less" : "More"}
      </button>
    </div>
  );
}
