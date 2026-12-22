import { MARKET_LABELS, MARKETS } from "@marketscope/shared";
import { AppLink as Link } from "@/components/app-link";
import {
  DAY_OPTIONS,
  oddsHref,
  VIEW_BOOKS,
  type BookSet,
  type OddsFilters as Filters,
} from "@/lib/odds-filters";

/**
 * The filters of every odds view. A plain GET form: filters live in the URL (shareable, back-button
 * friendly) and the page re-renders on the server. No client-side JavaScript required.
 */
export function OddsFilters({ filters, hasMine }: { filters: Filters; hasMine: boolean }) {
  const field = "rounded border border-line bg-canvas px-2 py-1 text-fg";
  // Presets keep the other filters. Submitting the form uses exactly the books checked.
  const presets: [BookSet, string][] = [
    ["all", filters.view === "board" ? "All board books" : "All Arizona books"],
    ...(hasMine ? ([["mine", "My books"]] as [BookSet, string][]) : []),
  ];
  return (
    <form
      method="get"
      action="/nfl"
      className="flex flex-wrap items-end gap-x-5 gap-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm"
    >
      {filters.view !== "board" && <input type="hidden" name="view" value={filters.view} />}
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Team</span>
        <input
          type="search"
          name="q"
          defaultValue={filters.q}
          placeholder="e.g. Bills"
          className={`w-40 placeholder:text-subtle ${field}`}
        />
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Market</span>
        <select name="market" defaultValue={filters.market ?? ""} className={field}>
          <option value="">All markets</option>
          {MARKETS.map((m) => (
            <option key={m} value={m}>
              {MARKET_LABELS[m]}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-xs text-muted">Kickoff within</span>
        <select name="days" defaultValue={String(filters.days)} className={field}>
          {DAY_OPTIONS.map((d) => (
            <option key={d} value={d}>
              {d === 1 ? "24 hours" : `${d} days`}
            </option>
          ))}
        </select>
      </label>
      <input type="hidden" name="set" value="custom" />
      <fieldset>
        <legend className="mb-1 text-xs text-muted">Books</legend>
        <div className="mb-1.5 flex flex-wrap gap-x-4">
          {presets.map(([set, label]) => (
            <Link
              key={set}
              href={oddsHref(filters, set)}
              aria-current={filters.set === set ? "true" : undefined}
              className={
                filters.set === set ? "font-medium text-fg" : "text-accent hover:underline"
              }
            >
              {label}
            </Link>
          ))}
          {hasMine && (
            <Link href="/account#my-books" className="text-accent hover:underline">
              Edit my books
            </Link>
          )}
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1">
          {VIEW_BOOKS[filters.view].map((b) => (
            // The key changes with the state, so following a preset link resets the box.
            <label key={`${b.id}|${filters.books.has(b.id)}`} className="flex items-center gap-1.5">
              <input
                type="checkbox"
                name="books"
                value={b.id}
                defaultChecked={filters.books.has(b.id)}
                className="accent-accent"
              />
              {b.displayName}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="flex gap-2">
        <button
          type="submit"
          className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90"
        >
          Apply
        </button>
        <a
          href={oddsHref({ view: filters.view })}
          className="rounded border border-line px-3 py-1 text-muted hover:text-fg"
        >
          Reset
        </a>
      </div>
    </form>
  );
}
