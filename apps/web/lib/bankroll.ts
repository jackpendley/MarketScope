/** The bankroll as typed: "$10,000" and "10000" are the same, and empty forgets it. Cents are dropped. */
export function parseBankroll(
  typed: unknown,
): { ok: true; dollars: number | null } | { ok: false; error: string } {
  const text = typeof typed === "string" ? typed.replace(/[$,\s]/g, "") : "";
  if (text === "") return { ok: true, dollars: null };
  const dollars = /^\d+(\.\d*)?$/.test(text) ? Math.floor(Number(text)) : NaN;
  return dollars >= 1 && dollars <= 10_000_000
    ? { ok: true, dollars }
    : { ok: false, error: "Enter dollars, such as 10,000." };
}
