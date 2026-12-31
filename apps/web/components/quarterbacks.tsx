// Each team's quarterback beside a stored estimate (MS-165, ADR-173): who it used, what has been reported
// since, and the model's result with each quarterback who might start. Server components.
import type { Matchup } from "@marketscope/db";
import { qbNote, resultText, type GameQbs, type TeamQb } from "@/lib/quarterbacks";
import { percent } from "@/lib/model-view";
import { viewerZone } from "@/lib/server/zone";

type Game = Pick<Matchup, "homeTeam" | "awayTeam" | "homeFinal" | "estimate">;

/** One team's line: the quarterback, his status and evidence, and the result with each possible starter. */
export async function QbLine({ t, other, m }: { t: TeamQb; other: TeamQb; m: Game }) {
  if (m.homeFinal !== null)
    return (
      <p>
        <span className="text-muted">{t.team}</span> {t.used.name}
        {t.state === "out" && (
          <span className="text-muted"> (reported out before kickoff, after the estimate)</span>
        )}
      </p>
    );
  const note = qbNote(t, await viewerZone());
  const options = t.state === "out" ? t.next : t.state === "doubt" ? [t.used, ...t.next] : [];
  const assumes =
    other.state === "out" && other.next.length === 1
      ? ` (with ${other.next[0]!.name} for ${other.team})`
      : "";
  return (
    <div className="space-y-0.5" data-testid={`qb-${t.team}`}>
      <p>
        <span className="text-muted">{t.team}</span>{" "}
        <span className="font-medium">{t.used.name}</span>
        {note && <span className={t.state === "set" ? "text-muted" : "text-warn"}> {note}</span>}
      </p>
      {options.length > 0 && (
        <ul className="space-y-0.5">
          {options.map((q) => (
            <li key={q.id} className="tabular-nums">
              <span className="text-muted">Model estimate if {q.name}:</span>{" "}
              {q.result ? (
                <span className={t.state === "out" ? "font-medium" : ""}>
                  {resultText(q.result, t, m)}
                  {assumes}
                </span>
              ) : (
                <span className="text-subtle">no result stored yet</span>
              )}
            </li>
          ))}
        </ul>
      )}
      {t.chance < 1 && (
        <p className="text-xs text-subtle">
          The stored estimate gives {t.used.name} {percent(t.chance)} to start.
        </p>
      )}
    </div>
  );
}

/** Both teams' quarterbacks, the away team first. */
export function Quarterbacks({ qbs, m }: { qbs: GameQbs; m: Game }) {
  return (
    <div className="space-y-1.5 text-sm">
      <p className="text-xs uppercase tracking-wide text-muted">Quarterbacks</p>
      <QbLine t={qbs.away} other={qbs.home} m={m} />
      <QbLine t={qbs.home} other={qbs.away} m={m} />
    </div>
  );
}

/** With a quarterback out, what the stored estimate was: it is never changed, only labeled. */
export function StoredEstimate({ qbs, m }: { qbs: GameQbs | null; m: Game }) {
  const e = m.estimate;
  if (!qbs?.lead || !e) return null;
  const [out, ...more] = [qbs.away, qbs.home].filter((t) => t.state === "out");
  return (
    <p className="text-sm text-muted" data-testid="stored-estimate">
      Stored estimate, made with {[out!, ...more].map((t) => t.used.name).join(" and ")}:{" "}
      {resultText({ margin: e.expectedMargin, pHome: e.pHome }, out!, m)}. Its parts:
    </p>
  );
}
