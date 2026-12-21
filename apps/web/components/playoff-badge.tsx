import type { PlayoffResult } from "@marketscope/db";

/** Short labels for the ratings table; the champion carries a star so color is never the only cue. */
export const PLAYOFF_LABEL: Record<PlayoffResult, string> = {
  champion: "★ Champion",
  lost_sb: "Lost SB",
  lost_conf: "Lost Conf.",
  lost_div: "Lost Div.",
  lost_wc: "Lost WC",
};

/** Full wording for team pages and tooltips. */
export const PLAYOFF_TEXT: Record<PlayoffResult, string> = {
  champion: "Won the Super Bowl",
  lost_sb: "Lost the Super Bowl",
  lost_conf: "Lost the conference championship",
  lost_div: "Lost in the Divisional round",
  lost_wc: "Lost in the Wild Card round",
};

/**
 * How a team's season ended (a finished season only). Hindsight shown beside point-in-time
 * ratings, so every use sits next to a legend saying so.
 */
export function PlayoffBadge({ result }: { result: PlayoffResult | undefined }) {
  if (!result) return null;
  return (
    <span
      title={PLAYOFF_TEXT[result]}
      className={
        result === "champion"
          ? "whitespace-nowrap rounded bg-accent/25 px-1.5 py-0.5 text-xs font-medium text-fg"
          : "whitespace-nowrap rounded border border-line px-1.5 py-0.5 text-xs text-fg/85"
      }
    >
      {PLAYOFF_LABEL[result]}
    </span>
  );
}

/** The legend every page with playoff badges shows. */
export function PlayoffLegend({ season, asOf }: { season: number; asOf: string }) {
  return (
    <p className="max-w-3xl text-xs text-muted">
      <span className="text-fg">★ {season} Super Bowl champion.</span> The playoff badges show how
      each team&apos;s season ended. They are results, shown for hindsight comparison. The ratings
      themselves stay point-in-time: each table uses only games played by the week shown ({asOf}).
    </p>
  );
}
