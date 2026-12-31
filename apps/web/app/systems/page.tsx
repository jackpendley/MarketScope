import type { Metadata } from "next";
import { PhoneScroll } from "@/components/phone-scroll";
import { PhoneJump } from "@/components/phone-jump";
import { PhoneIntro } from "@/components/phone-intro";
import { EquityChart } from "@/components/equity-chart";
import { SystemGuideBody } from "@/components/system-guide";
import { strategyInfo } from "@/lib/portfolio-view";
import { SYSTEM_GUIDES } from "@/lib/systems-guide";
import {
  CATALOG,
  CATALOG_REPORT,
  PREREGISTRATION,
  PRICES,
  REPORT,
  VARIANT_KEYS,
  WONG,
  Y2026_SOURCES,
  equityRows,
  pct,
  signedPct,
  signedUnits,
  versusBreakEven,
  y2026,
} from "@/lib/systems-view";

export const metadata: Metadata = { title: "Systems" };

const COLORS = { V0: "#3987e5", V1: "#2fb3a6", V2: "#c98500" } as const;

export default function SystemsPage() {
  const { primary, primaryPrice, breakEven, variants } = WONG;
  const be = breakEven[String(primaryPrice) as keyof typeof breakEven];
  const where = versusBreakEven(primary.low, primary.high, be);
  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">Systems</h1>
        <p className="max-w-3xl text-sm text-muted">
          Backtests of published market systems on closing lines, with the rules{" "}
          <a href={PREREGISTRATION} className="text-accent underline">
            pre-registered
          </a>{" "}
          (Addendum E) before any result was computed. Every number on this page is{" "}
          <strong className="text-fg">hypothetical</strong>: what the rule would have returned at
          the closing line and a fixed price, not a record of real wagers. Analysis, not betting
          advice.
        </p>
      </div>

      <PhoneJump
        links={[
          ["guide", "Each system"],
          ["wong", "Wong teasers"],
          ["catalog", "Catalog"],
          ["y2026", "2026"],
        ]}
      />

      <section aria-labelledby="guide" className="space-y-3">
        <h2 id="guide" className="text-lg font-semibold tracking-tight">
          What each system does
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          Every strategy in the paper portfolio, in plain words. Most made no money in ten seasons
          of testing. They are still tracked, so that this season&apos;s record isn&apos;t limited
          to the ones that looked good in the past.
        </p>
        {SYSTEM_GUIDES.map((g) => (
          <article
            key={g.id}
            id={`guide-${g.id}`}
            className="scroll-mt-24 space-y-2 rounded-lg border border-line bg-surface px-4 py-3"
          >
            <h3 className="text-sm font-medium">{strategyInfo(g.id).label}</h3>
            <SystemGuideBody guide={g} />
          </article>
        ))}
      </section>

      <section aria-labelledby="wong" className="space-y-4">
        <div className="space-y-1">
          <h2 id="wong" className="text-lg font-semibold tracking-tight">
            Wong teasers (2016–25)
          </h2>
          <p className="max-w-3xl text-sm text-muted">
            A six-point, two-team teaser using teams that close at −7.5 to −8.5 (teased to −1.5 to
            −2.5) or +1.5 to +2.5 (teased to +7.5 to +8.5), so each leg crosses both 3 and 7, the
            most common NFL margins. A two-team teaser at {primaryPrice} needs each leg to win{" "}
            {pct(be)} of the time to break even.
          </p>
        </div>

        <div className="rounded-lg border border-line bg-surface px-4 py-3">
          <p className="text-xs text-muted">
            Primary: leg win rate, every Wong leg, 2016–25 (pushes count as losses)
          </p>
          <p className="text-lg tabular-nums">
            {pct(primary.rate)}{" "}
            <span className="text-sm text-muted">
              (95% CI {pct(primary.low)}–{pct(primary.high)}, {primary.legs} legs)
            </span>
          </p>
          <p className="text-sm">
            {where === "above"
              ? `Above the ${primaryPrice} break-even of ${pct(be)}.`
              : where === "below"
                ? `Below the ${primaryPrice} break-even of ${pct(be)}.`
                : `The interval includes the ${primaryPrice} break-even of ${pct(be)}, so the result is no claim: over ten seasons the legs won slightly more often than the price requires, but not by a margin distinguishable from luck.`}
          </p>
        </div>

        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[640px] text-sm phone-cards">
            <caption className="sr-only">Leg win rate and hypothetical return by variant</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Variant
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Legs
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Leg win rate (95% CI)
                </th>
                {PRICES.map((p) => (
                  <th key={p} scope="col" className="px-3 py-2 text-right font-medium">
                    Return at {p}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {VARIANT_KEYS.map((k) => {
                const v = variants[k];
                return (
                  <tr key={k} className="border-t border-line/60">
                    <th
                      scope="row"
                      className="px-4 py-2 text-left font-normal lg:whitespace-nowrap"
                    >
                      <span className="text-muted">{k}</span> {v.label}
                    </th>
                    <td data-label="Legs" className="px-3 py-2 text-right tabular-nums">
                      {v.legs}
                    </td>
                    <td
                      data-label="Leg win rate (95% CI)"
                      className="whitespace-nowrap px-3 py-2 tabular-nums phone-2"
                    >
                      {pct(v.value)}{" "}
                      <span className="text-xs text-muted">
                        ({pct(v.low)}–{pct(v.high)})
                      </span>
                    </td>
                    {PRICES.map((p) => (
                      <td
                        data-label={`Return at ${p}`}
                        key={p}
                        className="px-3 py-2 text-right tabular-nums"
                      >
                        {signedPct(v.roi[String(p) as keyof typeof v.roi])}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="max-w-3xl text-xs text-subtle">
          Return per unit staked, teasers paired in date order within each week, a push losing the
          teaser. Break-even leg win rates:{" "}
          {PRICES.map((p) => `${p} ${pct(breakEven[String(p) as keyof typeof breakEven])}`).join(
            " · ",
          )}
          . V1 and V2 are secondary; V2&apos;s rate fell from 2016–23 to 2024–25. The full report
          has intervals for every return, season tables and favorites versus underdogs.
        </p>

        <EquityChart
          series={(["V0", "V1"] as const).map((k) => ({
            key: k,
            label: `${k} ${variants[k].label}`,
            color: COLORS[k],
            rows: equityRows(k),
          }))}
          summary={(["V0", "V1"] as const)
            .map((k) => {
              const rows = equityRows(k);
              return `${k}: ${rows.length} teasers, ending at ${signedUnits(rows.at(-1)?.units ?? 0)} units at ${primaryPrice}`;
            })
            .join("; ")}
        />
      </section>

      <section aria-labelledby="catalog" className="space-y-3">
        <h2 id="catalog" className="text-lg font-semibold tracking-tight">
          System catalog (2016–25)
        </h2>
        <PhoneIntro lines={3} className="max-w-3xl text-sm text-muted">
          Ten more published approaches, pre-registered together (Addendum F) and graded against the
          closing line at −110, where a position must win {pct(CATALOG.breakEven)} of the time to
          break even. Testing ten at once makes a lucky winner likely, so each must pass a
          Holm–Bonferroni correction and still beat break-even in 2024–25. F10 is a machine-learning
          system: a logistic regression on rest, travel, body clock and line features, refitted each
          season on earlier seasons only.
        </PhoneIntro>
        <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[720px] text-sm phone-cards">
            <caption className="sr-only">System catalog results</caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  System
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Positions
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Win rate (95% CI)
                </th>
                <th scope="col" className="touch-nowrap px-3 py-2 text-right font-medium">
                  2024–25
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Return at −110
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Result
                </th>
              </tr>
            </thead>
            <tbody>
              {CATALOG.systems.map((s) => (
                <tr key={s.id} className="border-t border-line/60">
                  <th scope="row" className="px-4 py-2 text-left font-normal">
                    <span className="text-muted">{s.id}</span> {s.label}
                  </th>
                  <td data-label="Positions" className="px-3 py-2 text-right tabular-nums">
                    {s.decided}
                  </td>
                  <td
                    data-label="Win rate (95% CI)"
                    className="whitespace-nowrap px-3 py-2 tabular-nums phone-2"
                  >
                    {pct(s.rate)}{" "}
                    <span className="text-xs text-muted">
                      ({pct(s.low)}–{pct(s.high)})
                    </span>
                  </td>
                  <td data-label="2024–25" className="px-3 py-2 text-right tabular-nums">
                    {pct(s.lateRate)}
                  </td>
                  <td data-label="Return at −110" className="px-3 py-2 text-right tabular-nums">
                    {signedPct(s.roi)}
                  </td>
                  <td data-label="Result" className="whitespace-nowrap px-3 py-2">
                    {s.supported ? "supported" : "no claim"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="max-w-3xl text-xs text-subtle">
          {CATALOG.systems.filter((s) => s.supported).length} of {CATALOG.systems.length} supported.
          The machine-learning system did no better than the simple rules: refitting on noisy
          situational features each season found nothing that carried into the next one. Every
          system is still tracked forward in the paper portfolio, so future results are not chosen
          by these past ones.{" "}
          <a href={CATALOG_REPORT} className="text-accent underline">
            Catalog report
          </a>
          .
        </p>
      </section>

      <section aria-labelledby="y2026" className="space-y-3">
        <h2 id="y2026" className="text-lg font-semibold tracking-tight">
          2026 so far (hypothetical)
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          The same rules on this season&apos;s finished games at {primaryPrice}, once with the
          nflverse closing line and once with Caesars&apos; own last line before kickoff. About 30
          legs: far too few to say anything about the system, shown because the question is a fair
          one to ask.
        </p>
        <PhoneScroll
          label="2026 record"
          className="relative overflow-x-auto rounded-lg border border-line bg-surface"
        >
          <table className="w-full min-w-[560px] text-sm phone-sticky">
            <caption className="sr-only">
              2026 hypothetical record by line source and variant
            </caption>
            <thead>
              <tr className="text-left text-xs text-muted">
                <th scope="col" className="px-4 py-2 font-medium">
                  Line
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Variant
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Legs
                </th>
                <th scope="col" className="px-3 py-2 font-medium">
                  Won–lost–pushed
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Teasers
                </th>
                <th scope="col" className="px-3 py-2 text-right font-medium">
                  Units
                </th>
              </tr>
            </thead>
            <tbody>
              {Y2026_SOURCES.flatMap((src) =>
                VARIANT_KEYS.map((k) => {
                  const r = y2026(src, k);
                  return (
                    <tr key={`${src}-${k}`} className="border-t border-line/60">
                      <td className="px-4 py-2">{src}</td>
                      <td className="px-3 py-2">{k}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.legs}</td>
                      <td className="px-3 py-2 tabular-nums">{r.record}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.teasers}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{signedUnits(r.units)}</td>
                    </tr>
                  );
                }),
              )}
            </tbody>
          </table>
        </PhoneScroll>
      </section>

      <p className="max-w-3xl text-xs text-subtle">
        Not visible here: prices before the close, each book&apos;s own teaser rules, and limits.
        Generated {WONG.generated} from commit {WONG.commit}.{" "}
        <a href={REPORT} className="text-accent underline">
          Full report
        </a>
        .
      </p>
    </div>
  );
}
