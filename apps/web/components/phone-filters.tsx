"use client";

import { useId, useState, type ReactNode } from "react";
import { PhoneIcon } from "@/components/nav-icons";

/**
 * A filter form. Phones show one line with the filters in use, which opens the form; wider screens show
 * the form itself, as before.
 */
export function PhoneFilters({ summary, children }: { summary: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <div>
      <button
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
      <div id={id} className={open ? "max-sm:mt-2" : "max-sm:hidden"}>
        {children}
      </div>
    </div>
  );
}
