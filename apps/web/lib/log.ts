// One JSON object per line, so the host's log search can filter by event.

export function log(level: "warn" | "error", event: string, fields: Record<string, unknown> = {}) {
  console[level](JSON.stringify({ level, event, ...fields }));
}

/**
 * What a log may say about an error. Drizzle's message is "Failed query: <sql>\nparams: <values>",
 * and the values of a session lookup are the session token, so everything from `params:` on is cut.
 */
export function describeError(err: unknown): { message: string; code?: string; cause?: string } {
  if (!(err instanceof Error)) return { message: "Unknown error" };
  const cause = err.cause instanceof Error ? err.cause : undefined;
  const code = (err as { code?: unknown }).code ?? (cause as { code?: unknown } | undefined)?.code;
  return {
    message: withoutParams(err.message),
    ...(typeof code === "string" && { code }),
    ...(cause && { cause: withoutParams(cause.message) }),
  };
}

const withoutParams = (message: string) =>
  message
    .replace(/\s*params:[\s\S]*$/, "")
    .replace(/\s+/g, " ")
    .slice(0, 300);
