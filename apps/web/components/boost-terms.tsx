"use client";

import { BOOST_BOOKS, BOOST_MARKETS, type Boost } from "@marketscope/shared";
import { useState, type ReactNode } from "react";
import { SaveForm, type SaveResult } from "@/components/save-form";
import { useZone } from "@/components/time-zone";
import {
  boostName,
  clockIn,
  FIELD_LABELS,
  KIND_LABELS,
  MARKET_LABELS,
  termsText,
  type BoostDraft,
} from "@/lib/boosts-view";
import { zoneName } from "@/lib/time";

const FIELD = "mt-1 block w-full rounded border border-line bg-canvas px-2 py-1 text-sm text-fg";
const LABEL = "text-xs text-muted";

/** A boost's terms. Tapping any of them opens the form that corrects them. */
export function BoostTerms({
  boost,
  save,
  children,
}: {
  boost: BoostDraft;
  save: (form: FormData) => Promise<SaveResult>;
  /** Hidden fields for the form. */
  children?: ReactNode;
}) {
  const zone = useZone();
  const [opened] = useState(Date.now);
  return (
    // A new key closes the form and starts it over once a correction is in.
    <details key={JSON.stringify(boost)} className="min-w-0 grow">
      <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
        <span className="font-medium">{boostName(boost)}</span>
        {boost.title && <span className="block text-sm text-muted">{boost.title}</span>}
        <span className="mt-1 flex flex-wrap gap-1.5 text-xs">
          {termsText(boost, zone).map((t) => (
            <span
              key={t.text}
              className={`rounded border px-1.5 py-0.5 ${t.missing ? "border-warn/40 bg-warn/10 text-warn" : "border-line text-fg"}`}
            >
              {t.text}
            </span>
          ))}
          <span className="px-1 py-0.5 text-accent underline">Correct</span>
        </span>
      </summary>
      <SaveForm action={save} className="mt-3 space-y-3 border-t border-line/60 pt-3">
        <input type="hidden" name="zone" value={zone} />
        {children}
        <div className="grid grid-cols-2 items-end gap-3 sm:grid-cols-4">
          <label className={LABEL}>
            {FIELD_LABELS.book}
            <select name="book" required defaultValue={boost.book ?? ""} className={FIELD}>
              {!boost.book && <option value="">Choose</option>}
              {Object.entries(BOOST_BOOKS).map(([id, b]) => (
                <option key={id} value={id}>
                  {b.name}
                </option>
              ))}
            </select>
          </label>
          <label className={LABEL}>
            {FIELD_LABELS.kind}
            <select name="kind" defaultValue={boost.kind} className={FIELD}>
              {Object.entries(KIND_LABELS).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <Text name="percent" value={boost.percent} />
          <Text name="maxStake" value={boost.maxStake} />
          <Text name="maxExtra" value={boost.maxExtra} />
          <Text name="minOdds" value={boost.minOdds} />
          <Text name="minLegs" value={boost.minLegs} />
          <Text name="minLegOdds" value={boost.minLegOdds} />
          <Text name="games" value={boost.games.join(", ")} />
          <Text name="teams" value={boost.teams.join(", ")} />
          <Text name="players" value={boost.players.join(", ")} />
          <label className={LABEL}>
            {FIELD_LABELS.gameDay}
            <input
              type="date"
              name="gameDay"
              defaultValue={boost.gameDay ?? ""}
              className={FIELD}
            />
          </label>
          <label className={`${LABEL} max-sm:col-span-2`}>
            {FIELD_LABELS.expiresAt} ({zoneName(zone, boost.expiresAt ?? opened)})
            <input
              type="datetime-local"
              name="expiresAt"
              defaultValue={boost.expiresAt ? clockIn(boost.expiresAt, zone) : ""}
              className={FIELD}
            />
          </label>
        </div>
        <fieldset>
          <legend className={LABEL}>{FIELD_LABELS.markets} (none: any bet)</legend>
          <div className="mt-1 grid grid-cols-2 gap-x-3 text-sm sm:grid-cols-4">
            {BOOST_MARKETS.map((m) => (
              <label key={m} className="flex items-center gap-2 py-0.5 max-sm:min-h-11">
                <input
                  type="checkbox"
                  name="markets"
                  value={m}
                  defaultChecked={boost.markets.includes(m)}
                />
                {MARKET_LABELS[m]}
              </label>
            ))}
          </div>
        </fieldset>
        <button
          type="submit"
          className="rounded border border-line px-3 py-1 text-sm hover:border-accent phone-button"
        >
          Use these values
        </button>
      </SaveForm>
    </details>
  );
}

const LISTS = ["games", "teams", "players"];

function Text({ name, value }: { name: keyof Boost & string; value: string | number | null }) {
  return (
    <label className={LABEL}>
      {FIELD_LABELS[name as keyof typeof FIELD_LABELS]}
      <input
        name={name}
        defaultValue={value ?? ""}
        autoComplete="off"
        placeholder={LISTS.includes(name) ? "Any" : "Not shown"}
        // Odds need a minus sign, which the iPhone's number pad does not have.
        inputMode={/odds/i.test(name) || LISTS.includes(name) ? undefined : "decimal"}
        className={`${FIELD} tabular-nums`}
      />
    </label>
  );
}
