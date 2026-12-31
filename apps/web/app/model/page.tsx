import type { Metadata } from "next";
import { PhoneScroll } from "@/components/phone-scroll";
import { PhoneIntro } from "@/components/phone-intro";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import {
  DEFAULT_MODEL_VERSION,
  estimateModelVersions,
  forwardTest,
  modelRunRecords,
  ratingVersion,
  type ModelRunRecord,
} from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import {
  favoriteText,
  MIN_CALIBRATION_GAMES,
  MIN_CI_GAMES,
  percent,
  scorecard,
  spreadText,
  testRecordRows,
  type Estimate,
  type PairedMetric,
} from "@/lib/model-view";
import { isSyntheticVersion, signed, weekLabel } from "@/lib/ratings-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { viewerZone } from "@/lib/server/zone";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Model scorecard" };

const ci = (lo: number | null, hi: number | null, digits: number, sign = false) =>
  lo === null || hi === null
    ? null
    : `${sign ? signed(lo, digits) : lo.toFixed(digits)} to ${sign ? signed(hi, digits) : hi.toFixed(digits)}`;

function EstimateCell({
  e,
  digits = 2,
  sign = false,
}: {
  e: Estimate | null;
  digits?: number;
  sign?: boolean;
}) {
  if (!e) return <td className="px-3 py-1.5 text-right text-subtle">–</td>;
  const range = ci(e.lo, e.hi, digits, sign);
  return (
    <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums">
      {sign ? signed(e.value, digits) : e.value.toFixed(digits)}
      {range && <span className="block text-xs text-subtle">{range}</span>}
    </td>
  );
}

function MetricRow({
  label,
  m,
  digits,
  note,
}: {
  label: string;
  m: PairedMetric | null;
  digits: number;
  note: string;
}) {
  return (
    <tr className="border-t border-line/60">
      <th scope="row" className="px-4 py-2 text-left font-normal">
        {label}
        <span className="block text-xs text-subtle">{note}</span>
      </th>
      {m ? (
        <>
          <td data-label="Model" className="px-3 py-2 text-right tabular-nums">
            {m.model.toFixed(digits)}
          </td>
          <td data-label="Close" className="px-3 py-2 text-right tabular-nums">
            {m.close.toFixed(digits)}
          </td>
          <td
            data-label="Model − close (95% CI)"
            className="whitespace-nowrap px-3 py-2 text-right tabular-nums phone-wide max-sm:order-1"
          >
            {signed(m.diff, digits)}
            <span className="block text-xs text-subtle">
              {m.ci ? ci(m.ci[0], m.ci[1], digits, true) : `CI after ${MIN_CI_GAMES} games`}
            </span>
          </td>
          <td data-label="Games" className="px-3 py-2 text-right tabular-nums text-muted">
            {m.games}
          </td>
        </>
      ) : (
        <td colSpan={4} className="px-3 py-2 text-right text-subtle phone-wide">
          not available yet
        </td>
      )}
    </tr>
  );
}

/** The model a version's records are paired against: the other model in them (ratings-v1.1's records
 *  compare it with ratings-v1; ratings-v1.2's with ratings-v1.1). */
function reference(r: ModelRunRecord, version: string): string {
  return Object.keys(r.metrics).find((k) => k !== version) ?? "ratings-v1";
}

/** A version's own evaluation records when it has no one-time test (ratings-v1.1: ADR-077). */
function ValidationRecords({ runs, version }: { runs: ModelRunRecord[]; version: string }) {
  const rows = runs.filter((r) => r.runKind === "validation");
  if (rows.length === 0) return null;
  const metric = (r: ModelRunRecord, model: string, key: string) => {
    const m = r.metrics[model] as Record<string, number | null> | undefined;
    return m?.[key] ?? null;
  };
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-surface">
      <table
        className="w-full min-w-[40rem] text-sm phone-cards"
        aria-label={`${version} evaluation records`}
      >
        <thead className="text-xs text-muted">
          <tr>
            <th scope="col" className="px-4 py-2 text-left font-medium">
              Seasons
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Games
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Margin MAE
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              vs {reference(rows[0]!, version)} (95% CI)
            </th>
            <th scope="col" className="px-3 py-2 text-left font-medium">
              What it is
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const mae = metric(r, version, "margin_mae");
            const d = metric(r, version, "d_margin_mae");
            const interval = ci(
              metric(r, version, "d_margin_mae_lo"),
              metric(r, version, "d_margin_mae_hi"),
              2,
              true,
            );
            return (
              <tr key={`${r.seasons}-${r.ranAt}`} className="border-t border-line/60">
                <th scope="row" className="whitespace-nowrap px-4 py-1.5 text-left font-normal">
                  {r.seasons}
                </th>
                <td data-label="Games" className="px-3 py-1.5 text-right tabular-nums">
                  {r.games}
                </td>
                <td data-label="Margin MAE" className="px-3 py-1.5 text-right tabular-nums">
                  {mae === null ? "–" : mae.toFixed(2)}
                </td>
                <td
                  data-label={`vs ${reference(rows[0]!, version)} (95% CI)`}
                  className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums phone-wide"
                >
                  {d === null ? "–" : signed(d, 2)}{" "}
                  {interval && <span className="text-xs text-subtle">({interval})</span>}
                </td>
                <td data-label="What it is" className="px-3 py-1.5 text-muted phone-wide">
                  {r.notes}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default async function ModelPage(props: PageProps<"/model">) {
  const zone = await viewerZone();
  await connection();
  const requested = (await props.searchParams).version;
  let data;
  try {
    const db = getDb();
    const [shown, versions] = await Promise.all([ratingVersion(db), estimateModelVersions(db)]);
    const version =
      typeof requested === "string" && versions.includes(requested) ? requested : shown;
    data = version
      ? {
          version,
          versions,
          ft: await forwardTest(db, version),
          runs: await modelRunRecords(db, version),
        }
      : null;
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }

  if (!data) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold tracking-tight">Model scorecard</h1>
        <Notice title="No model output yet.">
          The football jobs have not written ratings or estimates to this database.
        </Notice>
      </div>
    );
  }

  const { version, versions, ft, runs } = data;
  const s = scorecard(ft.scored);
  const test = runs.find((r) => r.runKind === "test");
  const recent = [...ft.scored].reverse().slice(0, 20);

  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">Model scorecard</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          How the <strong className="text-fg">model estimates</strong> ({version}) have done. The
          live forward test scores each game&apos;s last estimate made before kickoff (stored
          immutably) against the result and the nflverse closing line. The parameters were frozen
          before the 2025 test and before any live estimate. Lower is better for every metric. Not
          betting advice.
        </PhoneIntro>
      </div>

      {versions.length > 1 && (
        <nav aria-label="Model version" className="flex flex-wrap gap-2 text-sm phone-strip">
          {[...versions].reverse().map((v) => (
            <Link
              key={v}
              href={`/model?version=${encodeURIComponent(v)}`}
              aria-current={v === version ? "page" : undefined}
              className={`rounded border px-2 py-1 ${
                v === version ? "border-accent text-fg" : "border-line text-muted hover:text-accent"
              }`}
            >
              {v}
              {v === "ratings-v1" && " (pre-registered forward test)"}
              {(v === "ratings-v1.2" || v === "ratings-v3") && " (candidate)"}
            </Link>
          ))}
        </nav>
      )}

      {version === "ratings-v1.5" && (
        <p className="max-w-3xl text-sm text-muted">
          ratings-v1.5 is ratings-v1.1 with a better rule for who starts at quarterback; the ratings
          and every weight are the same. A quarterback who was inactive and hurt last week needs
          evidence that he is back, ESPN&apos;s Out and injured reserve count, a starter who left
          hurt gets a measured chance instead of 100%, and the replacement is the healthy backup who
          started last. From 2016 to 2026 it named more starters 6, 4 and 2 days before kickoff and
          as many one day before. Its margin error was about the same. Its live estimates start in
          week 17 of 2026.
        </p>
      )}

      {version === "ratings-v1.1" && (
        <p className="max-w-3xl text-sm text-muted">
          ratings-v1.1 is ratings-v1 with corrected inputs for who plays: starting quarterbacks from
          play-by-play, injured-reserve and released players treated as unavailable, and the
          timestamped depth chart. Its live estimates start on 2026-12-18; ratings-v1&apos;s forward
          test continues unchanged beside it.
        </p>
      )}

      {version === "ratings-v1.2" && (
        <p className="max-w-3xl text-sm text-muted">
          ratings-v1.2 is a candidate, not the shown model. It adds game-day inactive lists, depth
          charts and ESPN and Sleeper injury news up to each estimate, counts long absences against
          what the ratings have already learned (crediting returns), values receivers by target
          share, and adds a new quarterback–head coach pairing. It replaces ratings-v1.1 on the site
          only if it is no worse over its first 40 live games (ADR-085). Its live estimates start on
          2026-12-21.
        </p>
      )}

      {version === "ratings-v3" && (
        <p className="max-w-3xl text-sm text-muted">
          ratings-v3 is ratings-v1.2&apos;s design re-fitted on nflfastR 7.0 play-by-play, whose
          expected points model was rebuilt in December 2026 (ADR-122, ADR-126). It is a candidate,
          not the shown model: on 2026 so far it trailed ratings-v1.1 by slightly more than its
          pre-registered bound. It replaces the shown model only if it is no worse over its first 40
          live games. Earlier versions&apos; 2026 estimates after December 17 mix the two
          play-by-play builds.
        </p>
      )}

      {isSyntheticVersion(version) && (
        <Notice tone="warn" title="Synthetic scorecard: demo data, not real model output.">
          This database holds generated games, estimates and evaluation records for development and
          testing.
        </Notice>
      )}

      <section aria-labelledby="live" className="space-y-3">
        <h2 id="live" className="text-sm font-medium uppercase tracking-wide text-muted">
          Live forward test
        </h2>
        <p className="text-sm text-muted">
          {s.games} game{s.games === 1 ? "" : "s"} final, {ft.pending} awaiting a result
          {ft.firstPredictedAt && (
            <> · first estimate {formatTimestamp(ft.firstPredictedAt, zone)}</>
          )}
          .
          {s.favoriteWon.decided > 0 && (
            <>
              {" "}
              The model&apos;s favorite won {s.favoriteWon.won} of {s.favoriteWon.decided}.
            </>
          )}
        </p>
        {s.games === 0 ? (
          <Notice title="No scored games yet.">
            Estimates are stored before kickoff; they are scored here once the game is final.
          </Notice>
        ) : (
          <>
            <div className="overflow-x-auto rounded-lg border border-line bg-surface">
              <table
                className="w-full min-w-[36rem] text-sm phone-cards"
                aria-label="Live forward test vs the close"
              >
                <thead className="text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2 text-left font-medium">
                      Metric
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Model
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Close
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Model − close (95% CI)
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Games
                    </th>
                  </tr>
                </thead>
                <tbody>
                  <MetricRow label="Margin MAE" m={s.margin} digits={2} note="points per game" />
                  <MetricRow
                    label="Win-probability Brier"
                    m={s.brier}
                    digits={3}
                    note="close: no-vig moneylines"
                  />
                  <MetricRow label="Total MAE" m={s.total} digits={2} note="points per game" />
                </tbody>
              </table>
            </div>
            <p className="text-xs text-subtle">
              Differences are paired on the same games; the interval resamples games (2,000 draws,
              fixed seed). An interval that includes zero means the forward test can&apos;t yet tell
              the two apart.
            </p>

            <div className="overflow-x-auto rounded-lg border border-line bg-surface">
              <table
                className="w-full min-w-[32rem] text-sm phone-sticky"
                aria-label="Margin error by week"
              >
                <thead className="text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2 text-left font-medium">
                      Week
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Games
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Model MAE
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Close MAE
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Cumulative model / close
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {s.weeks.map((w) => (
                    <tr key={`${w.season}-${w.week}`} className="border-t border-line/60">
                      <td className="px-4 py-1.5">
                        <Link
                          href={`/matchups?season=${w.season}&week=${w.week}`}
                          className="hover:text-accent"
                        >
                          {w.season} {weekLabel(w.season, w.week)}
                        </Link>
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums">{w.games}</td>
                      <td className="px-3 py-1.5 text-right tabular-nums">
                        {w.modelMae.toFixed(2)}
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums">
                        {w.closeMae === null ? "–" : w.closeMae.toFixed(2)}
                      </td>
                      <td className="px-3 py-1.5 text-right tabular-nums text-muted">
                        {w.cumulativeModelMae.toFixed(2)} /{" "}
                        {w.cumulativeCloseMae === null ? "–" : w.cumulativeCloseMae.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {s.calibration ? (
              <PhoneScroll
                label="Calibration"
                className="overflow-x-auto rounded-lg border border-line bg-surface"
              >
                <table
                  className="w-full min-w-[28rem] text-sm phone-sticky"
                  aria-label="Calibration"
                >
                  <caption className="px-4 pt-2 text-left text-xs text-muted">
                    Calibration: when the model gave the home team X%, how often did it win?
                  </caption>
                  <thead className="text-xs text-muted">
                    <tr>
                      <th scope="col" className="px-4 py-2 text-left font-medium">
                        Home win probability
                      </th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">
                        Games
                      </th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">
                        Average estimate
                      </th>
                      <th scope="col" className="px-3 py-2 text-right font-medium">
                        Home won
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.calibration.map((b) => (
                      <tr key={b.label} className="border-t border-line/60">
                        <td className="px-4 py-1.5">{b.label}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{b.games}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">{percent(b.meanP)}</td>
                        <td className="px-3 py-1.5 text-right tabular-nums">
                          {percent(b.homeWinRate)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </PhoneScroll>
            ) : (
              <p className="text-xs text-subtle">
                A calibration table appears after {MIN_CALIBRATION_GAMES} scored games.
              </p>
            )}

            <PhoneScroll
              label="Recent scored games"
              className="overflow-x-auto rounded-lg border border-line bg-surface"
            >
              <table
                className="w-full min-w-[40rem] text-sm phone-sticky"
                aria-label="Recent scored games"
              >
                <caption className="px-4 pt-2 text-left text-xs text-muted">
                  Most recent scored games
                </caption>
                <thead className="text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2 text-left font-medium">
                      Game
                    </th>
                    <th scope="col" className="px-3 py-2 text-left font-medium">
                      Model estimate
                    </th>
                    <th scope="col" className="px-3 py-2 text-left font-medium">
                      Close
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Final
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Model / close error
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {recent.map((r) => {
                    const margin = r.homeFinal - r.awayFinal;
                    return (
                      <tr key={r.gameId} className="border-t border-line/60">
                        <td className="whitespace-nowrap px-4 py-1.5">
                          {r.awayTeam} @ {r.homeTeam}{" "}
                          <span className="text-xs text-subtle">{weekLabel(r.season, r.week)}</span>
                        </td>
                        <td className="whitespace-nowrap px-3 py-1.5">
                          {favoriteText(r.homeTeam, r.awayTeam, r.expectedMargin)}
                        </td>
                        <td className="whitespace-nowrap px-3 py-1.5">
                          {r.closeHomeSpread === null
                            ? "–"
                            : spreadText(r.homeTeam, r.awayTeam, r.closeHomeSpread)}
                        </td>
                        <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums">
                          {r.awayFinal}–{r.homeFinal}
                        </td>
                        <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums">
                          {Math.abs(r.expectedMargin - margin).toFixed(1)} /{" "}
                          {r.closeHomeSpread === null
                            ? "–"
                            : Math.abs(-r.closeHomeSpread - margin).toFixed(1)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </PhoneScroll>
          </>
        )}
      </section>

      <section aria-labelledby="test" className="space-y-3">
        <h2 id="test" className="text-sm font-medium uppercase tracking-wide text-muted">
          One-time test{test ? `: ${test.seasons} season` : ""}
        </h2>
        {!test && runs.some((r) => r.runKind === "validation") ? (
          <>
            <p className="max-w-3xl text-sm text-muted">
              {version} has no one-time test of its own: 2025 was ratings-v1&apos;s test season, so
              for {version} it is a labeled re-run. Its evaluation records, paired by game against
              the version it builds on (negative favors {version}):
            </p>
            <ValidationRecords runs={runs} version={version} />
          </>
        ) : !test ? (
          <Notice title="No test record loaded.">
            The one-time test record has not been loaded into this database.
          </Notice>
        ) : (
          <>
            <p className="max-w-3xl text-sm text-muted">
              The frozen model was run once on the untouched {test.seasons} season ({test.games}{" "}
              games), walk-forward, next to simple benchmarks and the closing line.
              {version === DEFAULT_MODEL_VERSION &&
                " It beat the naive baseline clearly, finished level with Elo and SRS (intervals include zero), and was less accurate than the close."}
            </p>
            <PhoneScroll
              label="One-time test"
              className="overflow-x-auto rounded-lg border border-line bg-surface"
            >
              <table
                className="w-full min-w-[48rem] text-sm phone-sticky"
                aria-label={`${test.seasons} test record`}
              >
                <thead className="text-xs text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2 text-left font-medium">
                      Model
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Margin MAE
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      vs close
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      {version} vs this
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Brier
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Log loss
                    </th>
                    <th scope="col" className="px-3 py-2 text-right font-medium">
                      Total MAE
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {testRecordRows(test.metrics, version).map((r) => (
                    <tr
                      key={r.model}
                      className={`border-t border-line/60 ${r.model === version ? "bg-accent/10" : ""}`}
                    >
                      <th
                        scope="row"
                        className="whitespace-nowrap px-4 py-1.5 text-left font-normal"
                      >
                        {r.model}
                      </th>
                      <EstimateCell e={r.marginMae} />
                      <EstimateCell e={r.vsClose} sign />
                      <EstimateCell e={r.versionVs} sign />
                      <EstimateCell e={r.brier} digits={3} />
                      <EstimateCell e={r.logLoss} digits={3} />
                      <EstimateCell e={r.totalMae} />
                    </tr>
                  ))}
                </tbody>
              </table>
            </PhoneScroll>
            <p className="text-xs text-subtle">
              95% intervals from a paired game bootstrap. &ldquo;vs close&rdquo; is that model minus
              the close; &ldquo;{version} vs this&rdquo; is {version} minus that model (negative
              favors {version}). Ran {formatTimestamp(test.ranAt, zone)} · params sha256{" "}
              <code>{test.paramsSha256.slice(0, 12)}</code> · code{" "}
              <code>{test.codeSha.slice(0, 7)}</code>
              {test.notes && <> · {test.notes}</>}. Full report:{" "}
              <code>apps/football/reports/test-2025.md</code>.
            </p>
          </>
        )}
      </section>
    </div>
  );
}
