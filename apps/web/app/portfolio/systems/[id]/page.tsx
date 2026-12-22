import type { Metadata } from "next";
import { connection } from "next/server";
import { notFound } from "next/navigation";
import { getFactorySystem, latestFactoryRuns } from "@marketscope/db";
import { AppLink as Link } from "@/components/app-link";
import { DataUnavailable, Notice } from "@/components/data-states";
import {
  betsNeeded,
  FAMILIES,
  factoryHref,
  ruleText,
  signedPct,
  SLATES,
  STAGES,
} from "@/lib/factory-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";

export const metadata: Metadata = { title: "System" };

const H2 = "text-sm font-medium uppercase tracking-wide text-muted";

export default async function SystemPage(props: PageProps<"/portfolio/systems/[id]">) {
  await connection();
  const { id } = await props.params;
  let loaded;
  try {
    const db = getDb();
    loaded = await Promise.all([getFactorySystem(db, id), latestFactoryRuns(db)]);
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const [s, runs] = loaded;
  if (!s) notFound();
  const slate = SLATES[s.slate];
  const family = FAMILIES[s.family]!;
  const stage = STAGES[s.stage]!;
  const needed = betsNeeded(s);
  return (
    <div className="max-w-3xl space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <p className="text-sm">
          <Link
            href={factoryHref({ slate: s.slate })}
            className="text-accent underline max-sm:-mt-2 max-sm:inline-flex max-sm:min-h-11 max-sm:items-center"
          >
            All systems
          </Link>
        </p>
        <h1 className="text-xl font-semibold tracking-tight">{s.conditions.join(" + ")}</h1>
        <p className="text-sm text-muted">
          {slate.label} · {family.label} · {stage.label}. Hypothetical; analysis, not betting
          advice.
        </p>
      </div>
      {runs.some((r) => r.info.synthetic) && (
        <Notice tone="warn" title="Synthetic results: not real." />
      )}
      <section aria-labelledby="rule" className="space-y-2">
        <h2 id="rule" className={H2}>
          The rule
        </h2>
        <p>{ruleText(s)}</p>
        <p className="text-sm text-muted">{slate.about}</p>
      </section>
      <section aria-labelledby="why" className="space-y-2">
        <h2 id="why" className={H2}>
          Why it might work
        </h2>
        <p>{family.why}</p>
        <p className="text-sm text-muted">
          A computer combined these conditions; nobody chose them for a reason. That is why the
          evidence below has to beat luck first.
        </p>
      </section>
      <section aria-labelledby="evidence" className="space-y-2">
        <h2 id="evidence" className={H2}>
          Evidence
        </h2>
        <p>
          <strong>{stage.label}.</strong> {stage.about}
        </p>
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full text-sm">
            <caption className="sr-only">Record by period</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Period
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Games
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Average per unit
                </th>
              </tr>
            </thead>
            <tbody>
              {[
                [slate.early, s.gamesEarly, s.early] as const,
                [slate.later, s.gamesLater, s.later] as const,
                ["Both", s.gamesEarly + s.gamesLater, s.mean] as const,
              ].map(([label, games, value]) => (
                <tr key={label} className="border-t border-line/60">
                  <th scope="row" className="px-4 py-2 text-left font-normal">
                    {label}
                  </th>
                  <td className="px-3 py-2 text-right tabular-nums">{games}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{signedPct(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          What we would expect next: <strong>{signedPct(s.estimate)}</strong> per unit.{" "}
          {needed === null
            ? "That is a loss, so there is no edge to confirm."
            : `Telling an edge that small from zero would take about ${needed.toLocaleString("en-US")} positions; it has ${s.bets.toLocaleString("en-US")}.`}
        </p>
      </section>
      <section aria-labelledby="next" className="space-y-2">
        <h2 id="next" className={H2}>
          What happens next
        </h2>
        <p>
          It is scored again every night. If it passes luck and then holds up in the later period,
          it can go on a paper trial with its rule and target written down first. Only new games can
          confirm it.
        </p>
      </section>
    </div>
  );
}
