"use client";

import { useRouter } from "next/navigation";
import { useState, type ChangeEvent } from "react";
import type { SeasonOption } from "@/lib/ratings-view";

/**
 * Season and week selects for a GET filter form (ratings, projections, matchups, team pages).
 *
 * The week list always belongs to the selected season: switching the season swaps in that season's
 * weeks and loads its default week (the final snapshot for ratings, Week 1 for a past season's
 * matchups). Changing either select navigates at once. Without JavaScript the form still works: the
 * hidden `from` field tells the server the season changed, so the stale week is dropped.
 */
export function SeasonWeekPicker({
  options,
  season,
  week,
  weekLabel,
}: {
  options: SeasonOption[];
  season: number;
  /** The week shown; null hides the week select (season only). */
  week: number | null;
  weekLabel?: string;
}) {
  const router = useRouter();
  const [selected, setSelected] = useState({ season, week });
  // The server may resolve a different week than the one asked for: follow the rendered props.
  const [rendered, setRendered] = useState({ season, week });
  if (rendered.season !== season || rendered.week !== week) {
    setRendered({ season, week });
    setSelected({ season, week });
  }
  const current = options.find((o) => o.season === selected.season);

  // Build the URL from the whole form, so other filters (conference, sort) are kept.
  const go = (form: HTMLFormElement | null, next: { season: number; week: number | null }) => {
    setSelected(next);
    if (!form) return;
    const params = new URLSearchParams();
    for (const [k, v] of new FormData(form))
      if (typeof v === "string" && v !== "" && k !== "from" && k !== "season" && k !== "week")
        params.set(k, v);
    params.set("season", String(next.season));
    if (next.week !== null) params.set("week", String(next.week));
    const page = form.getAttribute("action") ?? window.location.pathname;
    router.push(`${page}?${params.toString()}`, { scroll: false });
  };

  const onSeason = (e: ChangeEvent<HTMLSelectElement>) => {
    const s = Number(e.target.value);
    const opt = options.find((o) => o.season === s);
    go(e.target.form, { season: s, week: week === null ? null : (opt?.defaultWeek ?? null) });
  };
  const onWeek = (e: ChangeEvent<HTMLSelectElement>) =>
    go(e.target.form, { season: selected.season, week: Number(e.target.value) });

  return (
    <>
      <input type="hidden" name="from" value={season} />
      <label className="flex min-w-0 flex-col gap-1">
        <span className="text-xs text-muted">Season</span>
        <select
          name="season"
          value={String(selected.season)}
          onChange={onSeason}
          className="rounded border border-line bg-canvas px-2 py-1 max-sm:w-full"
        >
          {options.map((o) => (
            <option key={o.season} value={o.season}>
              {o.season}
            </option>
          ))}
        </select>
      </label>
      {week !== null && (
        <label className="flex min-w-0 flex-col gap-1">
          <span className="text-xs text-muted">{weekLabel ?? "Week"}</span>
          <select
            name="week"
            value={String(selected.week ?? "")}
            onChange={onWeek}
            className="rounded border border-line bg-canvas px-2 py-1 max-sm:w-full"
          >
            {(current?.weeks ?? []).map((w) => (
              <option key={w.week} value={w.week}>
                {w.label}
              </option>
            ))}
          </select>
        </label>
      )}
    </>
  );
}
