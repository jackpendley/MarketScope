"use client";

import { useActionState } from "react";
import { checkPrices } from "@/app/portfolio/bonuses/actions";
import type { CheckResult } from "@/lib/server/boosts";

export function CheckPrices({ creditsLeft }: { creditsLeft: number }) {
  const [result, submit, pending] = useActionState(
    (_: CheckResult | null, form: FormData) => checkPrices(form),
    null,
  );
  return (
    <form action={submit} className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      <button
        type="submit"
        disabled={pending}
        className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90 disabled:opacity-60 phone-button"
      >
        {pending ? "Checking…" : "Check prices"}
      </button>
      <label className="flex items-center gap-2 max-sm:min-h-11">
        <input type="checkbox" name="yardage" />
        Include yardage and receptions (about 4 more credits a game)
      </label>
      <span className="text-xs text-muted">{creditsLeft} credits left this month</span>
      {result && (
        <p
          role={result.failed ? "alert" : "status"}
          className={`w-full ${result.failed ? "text-warn" : "text-muted"}`}
        >
          {result.message}
        </p>
      )}
    </form>
  );
}
