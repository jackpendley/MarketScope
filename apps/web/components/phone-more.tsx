"use client";

import { useState, type ReactNode } from "react";

/** Details a phone hides behind a button; wider screens always show them, as before. */
export function PhoneMore({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="min-h-11 pr-6 text-sm text-accent sm:hidden"
      >
        {open ? "Hide" : "Show"} {label}
      </button>
      <div className={open ? "" : "max-sm:hidden"}>{children}</div>
    </div>
  );
}
