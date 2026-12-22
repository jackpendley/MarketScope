"use client";

/** A failed page. Shows a safe message; details stay in the server logs, found by the reference. */
export function ErrorNotice({ error, retry }: { error: unknown; retry: () => void }) {
  const digest = (error as { digest?: unknown } | null)?.digest;
  return (
    <div
      role="alert"
      className="space-y-3 rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-sm"
    >
      <p className="font-semibold text-danger">This page didn’t load.</p>
      <p className="text-fg/80">
        This is usually brief, and trying again often works.
        {typeof digest === "string" && ` Error reference: ${digest}.`}
      </p>
      <button
        type="button"
        onClick={() => retry()}
        className="rounded border border-line px-3 py-1 text-fg hover:text-accent"
      >
        Try again
      </button>
    </div>
  );
}
