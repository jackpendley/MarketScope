"use client";

import { useId, useRef, useState, type ReactNode } from "react";
import { PhoneIcon } from "@/components/nav-icons";

/**
 * A filter form. Phones show one line with the filters in use, which opens the form; wider screens show
 * the form itself, as before. Applying or resetting closes it, so the results are what shows.
 */
export function PhoneFilters({ summary, children }: { summary: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const line = useRef<HTMLButtonElement>(null);
  const close = () => {
    if (!open) return;
    setOpen(false);
    // The form was tall: without it the page would show some spot far down the results.
    line.current?.scrollIntoView({ block: "nearest" });
  };
  return (
    <div>
      <button
        ref={line}
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
        className="flex min-h-11 w-full items-center gap-2 rounded-lg border border-line bg-surface px-3 text-left text-sm sm:hidden"
      >
        <PhoneIcon className="size-5 flex-none text-accent">
          <path d="M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4" />
        </PhoneIcon>
        <span className="sr-only">Filters: </span>
        <span className="min-w-0 flex-1 truncate">{summary}</span>
        <span aria-hidden className="flex-none text-accent">
          {open ? "Close" : "Change"}
        </span>
      </button>
      <div
        id={id}
        onSubmit={close}
        onReset={close}
        className={open ? "max-sm:mt-2" : "max-sm:hidden"}
      >
        {children}
      </div>
    </div>
  );
}
