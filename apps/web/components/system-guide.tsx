import { F10_EFFECTS, F10_FIT, type SystemGuide } from "@/lib/systems-guide";

const TOP_EFFECTS = 5;

/** One system in plain words: what it picks, why it might work, what the tests found. */
export function SystemGuideBody({ guide }: { guide: SystemGuide }) {
  return (
    <div className="space-y-2 text-sm">
      <dl className="grid gap-x-4 gap-y-1.5 sm:grid-cols-[7rem_1fr]">
        {(
          [
            ["What it picks", guide.rule],
            ["The idea", guide.idea],
            ["What we found", guide.evidence],
          ] as const
        ).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd className="max-w-3xl">{v}</dd>
          </div>
        ))}
      </dl>
      {guide.more?.map((p) => (
        <p key={p} className="max-w-3xl">
          {p}
        </p>
      ))}
      {guide.id === "F10" && (
        <div className="space-y-1">
          <p>
            What it leans on most, fitted on {F10_FIT.games.toLocaleString("en-US")} games from{" "}
            {F10_FIT.seasons}:
          </p>
          <ul className="list-disc space-y-0.5 pl-5">
            {F10_EFFECTS.slice(0, TOP_EFFECTS).map((e) => (
              <li key={e.feature}>
                {e.label}: moves the home team&apos;s chance {e.points > 0 ? "up" : "down"}{" "}
                {Math.abs(e.points).toFixed(1)} points
              </li>
            ))}
          </ul>
          <p className="text-xs text-subtle">
            For a typical (one standard deviation) increase in that fact, other facts equal. Rest,
            byes and short weeks overlap, so read them together, not one at a time.
          </p>
        </div>
      )}
    </div>
  );
}
