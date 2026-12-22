"use client";

import type { ComponentProps } from "react";

/**
 * A select in a filter form that phones apply as soon as it changes, because its "Show" button is hidden
 * there to save a line. Wider screens still submit with the button.
 */
export function PhoneAutoSelect(props: ComponentProps<"select">) {
  return (
    <select
      {...props}
      onChange={(e) => {
        if (window.matchMedia("(width < 40rem)").matches) e.target.form?.requestSubmit();
      }}
    />
  );
}
