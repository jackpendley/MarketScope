"use client";

import { useActionState, type ReactNode } from "react";

/** What a save says back. The words come from the server, so the form needs none of its own. */
export type SaveResult = { error?: string };

/**
 * A form that saves something and says so beside its button. A redirect to a "saved" address would do it
 * too, but the router scrolls after every redirect (ADR-163).
 */
export function SaveForm({
  action,
  className,
  children,
}: {
  action: (form: FormData) => Promise<SaveResult>;
  className?: string;
  children: ReactNode;
}) {
  const [result, submit] = useActionState(
    (_: SaveResult | null, form: FormData) => action(form),
    null,
  );
  return (
    <form action={submit} className={className}>
      {children}
      {result?.error && (
        <span role="alert" className="ml-3 text-sm text-warn max-sm:ml-0">
          Not saved. {result.error}
        </span>
      )}
      {result && !result.error && (
        <span role="status" className="ml-3 text-sm text-best max-sm:ml-0">
          ✓ Saved
        </span>
      )}
    </form>
  );
}
