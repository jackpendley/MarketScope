import type { Metadata } from "next";
import { PhoneMore } from "@/components/phone-more";
import { PhoneJump } from "@/components/phone-jump";
import { PhoneIntro } from "@/components/phone-intro";
import { AppLink as Link } from "@/components/app-link";
import { ledgerSentence, REGISTRY_URL, TRIALS } from "@/lib/trials-ledger";
import {
  EVIDENCE_LEVELS,
  evidenceFor,
  levelCounts,
  powerSentence,
  type EvidenceLevel,
} from "@/lib/evidence";
import {
  MARKET_STUDIES,
  MODEL_STUDIES,
  PREREGISTRATION,
  STUDIES,
  type Study,
  type StudyStatus,
} from "@/lib/research-studies";

export const metadata: Metadata = { title: "Research" };

const STATUS_STYLE: Record<StudyStatus, string> = {
  claim: "border-best/40 bg-best/10 text-best",
  "discovery claim": "border-accent/40 bg-accent/10 text-accent",
  "no claim": "border-line bg-surface-raised text-fg",
  inconclusive: "border-warn/40 bg-warn/10 text-warn",
  "waiting for data": "border-line bg-surface text-subtle",
};

const LEVEL_STYLE: Record<EvidenceLevel, string> = {
  0: "border-line text-subtle",
  1: "border-line text-muted",
  2: "border-accent/40 text-accent",
  3: "border-accent/60 text-accent",
  4: "border-best/50 text-best",
};

function EvidenceRow({ s }: { s: Study }) {
  const e = evidenceFor(s);
  if (e.level === 0) return null;
  const power = powerSentence(e);
  return (
    <div className="space-y-1 text-xs" data-testid={`evidence-${s.id}`}>
      <span
        className={`inline-block rounded border px-2 py-0.5 font-medium ${LEVEL_STYLE[e.level]}`}
        title={EVIDENCE_LEVELS[e.level].meaning}
      >
        Evidence level {e.level} of 4: {EVIDENCE_LEVELS[e.level].label}
        {e.notConfirmed ? " · not confirmed on held-out weeks" : ""}
      </span>
      {power && <p className="text-muted">{power}</p>}
    </div>
  );
}

function StudyCard({ s }: { s: Study }) {
  return (
    <article
      aria-labelledby={`study-${s.id}`}
      className="space-y-3 rounded-lg border border-line bg-surface px-4 py-4 max-sm:p-3"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id={`study-${s.id}`} className="font-semibold">
          <span className="text-muted">{s.id}</span> {s.title}
        </h3>
        <span className={`rounded border px-2 py-0.5 text-xs ${STATUS_STYLE[s.status]}`}>
          {s.status}
        </span>
      </div>
      <p className="text-sm">{s.question}</p>
      <p className="text-xs text-subtle">{s.window}</p>
      {s.primary && (
        <div className="rounded border border-line/60 bg-canvas/40 px-3 py-2 text-sm">
          <span className="block text-xs text-muted">Primary: {s.primary.label}</span>
          <span className="tabular-nums">
            {s.primary.estimate} <span className="text-muted">(95% CI {s.primary.interval})</span>
          </span>
        </div>
      )}
      <EvidenceRow s={s} />
      {s.confirmations && s.confirmations.length > 0 && (
        <div className="space-y-2 rounded border border-accent/30 bg-accent/5 px-3 py-2 text-sm">
          <span className="block text-xs font-medium uppercase tracking-wide text-muted">
            Confirmation · weeks 7–14, held out
          </span>
          {s.confirmations.map((c) => (
            <div key={c.key}>
              <span className="block text-xs text-muted">{c.label}</span>
              <span className="tabular-nums">
                {c.estimate} <span className="text-muted">(95% CI {c.interval})</span>
              </span>
              <span className="block text-xs">
                {c.verdict}
                {c.report && c.report !== s.confirmationReport && (
                  <>
                    {" "}
                    <a href={c.report} className="text-accent underline">
                      (report)
                    </a>
                  </>
                )}
                {c.holm !== null && (
                  <span className="text-muted">
                    {c.holm ? " · survives Holm" : " · does not survive Holm"}
                  </span>
                )}
              </span>
            </div>
          ))}
          {s.confirmationReport && (
            <a
              href={s.confirmationReport}
              className="inline-block text-xs text-accent hover:underline"
            >
              Confirmation report
            </a>
          )}
        </div>
      )}
      {s.retest && (
        <div
          className={`space-y-1 rounded border px-3 py-2 text-sm ${s.retest.overturned ? "border-warn/40 bg-warn/10" : "border-line/60 bg-canvas/40"}`}
          data-testid={`retest-${s.id}`}
        >
          <span className="block text-xs font-medium uppercase tracking-wide text-muted">
            Retest · {s.retest.label}
          </span>
          <p>{s.retest.result}</p>
          <a href={s.retest.report} className="inline-block text-xs text-accent hover:underline">
            Retest report
          </a>
        </div>
      )}
      {s.caveat && (
        <p
          className="rounded border border-warn/40 bg-warn/10 px-3 py-2 text-sm"
          data-testid={`caveat-${s.id}`}
        >
          <span className="font-medium text-warn">Caution:</span> {s.caveat}
        </p>
      )}
      <p className="text-sm text-fg/90">{s.finding}</p>
      {s.exploratory.length > 0 && (
        <PhoneMore label="exploratory results">
          <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
            {s.exploratory.map((e) => (
              <li key={e}>
                <span className="text-xs uppercase tracking-wide text-subtle">Exploratory · </span>
                {e}
              </li>
            ))}
          </ul>
        </PhoneMore>
      )}
      {s.report && (
        <a href={s.report} className="inline-block text-sm text-accent hover:underline max-sm:py-3">
          Full report
        </a>
      )}
    </article>
  );
}

function EvidenceLadder() {
  const levels = levelCounts([...STUDIES, ...MARKET_STUDIES, ...MODEL_STUDIES]);
  return (
    <section
      aria-labelledby="evidence-ladder"
      className="max-w-3xl space-y-2 rounded-lg border border-line bg-surface px-4 py-3"
    >
      <h2 id="evidence-ladder" className="text-sm font-semibold">
        How strong is each result?
      </h2>
      <p className="text-sm text-muted">
        Every card shows its level on a four-step ladder. A result moves up one step at a time, and
        only the top step counts as evidence of something real. Each card also says how large an
        effect its sample could detect, and for open questions, how much more data would settle
        them. Both are read from the card&apos;s own 95% interval (an approximation for bootstrap
        intervals), so no registered number changes.
      </p>
      <ol className="space-y-1 text-sm">
        {([1, 2, 3, 4] as const).map((l) => (
          <li key={l}>
            <span className="font-medium">
              {l}. {EVIDENCE_LEVELS[l].label}
            </span>{" "}
            <span className="text-muted">
              ({levels[l]} {levels[l] === 1 ? "study" : "studies"}): {EVIDENCE_LEVELS[l].meaning}
            </span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function TrialsLedger() {
  const all = TRIALS.best_of_all_run;
  return (
    <section
      aria-labelledby="trials-ledger"
      className="max-w-3xl space-y-2 rounded-lg border border-line bg-surface px-4 py-3"
    >
      <h2 id="trials-ledger" className="text-sm font-semibold">
        How many tests stand behind these results?
      </h2>
      <p className="text-sm">{ledgerSentence()}</p>
      <p className="text-sm text-muted">
        Confirmed: {TRIALS.confirmed.join(", ")}. Not confirmed: {TRIALS.not_confirmed.join(", ")}.
        Withdrawn after a retest: {TRIALS.withdrawn.join(", ")}. Waiting:{" "}
        {TRIALS.awaiting_confirmation.join(", ")}. The best of {TRIALS.run} tests with no real
        effect would typically reach t ≈ {all.median.toFixed(1)}, and t ≈ {all.p95.toFixed(1)} one
        time in twenty: that is why a single result needs t ≥ 3 before it counts as a strong
        discovery.
      </p>
      <ul className="list-disc space-y-1 pl-5 text-sm text-muted">
        {TRIALS.best_of.map((b) => (
          <li key={b.family}>
            {b.family}: the best of {b.n} systems ({b.best}) reached t ≈ {b.best_z.toFixed(2)}; the
            best of {b.n} zero-edge systems reaches {b.null.median.toFixed(2)} typically and{" "}
            {b.null.p95.toFixed(2)} one time in twenty. No better than luck.
          </li>
        ))}
        <li>
          Model factors (a separate rule: kept only if they don&apos;t hurt out of sample):{" "}
          {TRIALS.model_gates.candidates} candidates in {TRIALS.model_gates.studies} studies,{" "}
          {TRIALS.model_gates.kept} kept.
        </li>
      </ul>
      <a href={REGISTRY_URL} className="inline-block text-xs text-accent hover:underline">
        Every registered test, with its verdict
      </a>
    </section>
  );
}

export default function ResearchPage() {
  const counts = [...STUDIES, ...MARKET_STUDIES, ...MODEL_STUDIES].reduce<Record<string, number>>(
    (acc, s) => ({ ...acc, [s.status]: (acc[s.status] ?? 0) + 1 }),
    {},
  );
  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">Research</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          {STUDIES.length + MARKET_STUDIES.length + MODEL_STUDIES.length} pre-registered studies,
          each with one primary question: {MARKET_STUDIES.length} on the betting market itself and{" "}
          {STUDIES.length + MODEL_STUDIES.length} on football and the model. The questions, data
          windows, decision rules and minimum sample sizes were{" "}
          <a href={PREREGISTRATION} className="text-accent hover:underline">
            pre-registered
          </a>{" "}
          and committed before any study code was written. A claim needs its 95% interval to exclude
          zero in the stated direction; everything else is published as no claim. Rating studies
          stop at 2024, because 2025 is the model&apos;s one-time test season. Research results, not
          betting advice.
        </PhoneIntro>
        <p className="text-sm text-muted">
          {STUDIES.length + MARKET_STUDIES.length + MODEL_STUDIES.length} studies:{" "}
          {counts["claim"] ?? 0} claim
          {(counts["claim"] ?? 0) === 1 ? "" : "s"} met, {counts["discovery claim"] ?? 0} discovery
          claims awaiting confirmation, {counts["no claim"] ?? 0} no claim,{" "}
          {counts["inconclusive"] ?? 0} inconclusive, {counts["waiting for data"] ?? 0} waiting for
          data.
        </p>
      </div>
      <PhoneJump
        links={[
          ["sharp-market", "Sharp market"],
          ["model-studies", "Model and players"],
          ["football", "Football"],
        ]}
      />
      <TrialsLedger />
      <EvidenceLadder />
      <section className="space-y-3" aria-labelledby="sharp-market">
        <h2 id="sharp-market" className="text-lg font-semibold tracking-tight">
          Sharp-market studies
        </h2>
        <PhoneIntro lines={3} className="max-w-3xl text-sm text-muted">
          Which books change their numbers first, and is a number that is slow to move worth
          anything? Measured on minute-level line moves, including the market makers Pinnacle, Circa
          and Bookmaker.eu, and scored by closing-line value against Pinnacle. Rules were{" "}
          <a href={PREREGISTRATION} className="text-accent underline">
            pre-registered
          </a>{" "}
          (Addenda C, D, G–L, N–S). Each card shows the{" "}
          <strong className="text-fg">discovery</strong> result from weeks 1–6 and, below it, the{" "}
          <strong className="text-fg">confirmation</strong> on the held-out weeks 7–14 with the same
          code; a result counts only if it holds there too. Holm&apos;s adjustment across the 18
          registered confirmation primaries is shown as a sensitivity. Timing describes which book
          changed first, not who placed wagers. Analysis, not betting advice.
        </PhoneIntro>
        <div className="grid gap-4 lg:grid-cols-2">
          {MARKET_STUDIES.map((s) => (
            <StudyCard key={s.id} s={s} />
          ))}
        </div>
        <p className="max-w-3xl text-sm text-muted">
          What the market studies say together, now checked on the held-out weeks: retail numbers
          left behind beat Pinnacle&apos;s close in points (S2), but the retail books charge for
          them. Whether Pinnacle moves first isn&apos;t known: a retest on other prices reversed
          that result (S1). Counted at the price, those numbers are worth no more than the close
          (S2c), for spreads and totals (T1) alike. Neither a model of Pinnacle&apos;s next move
          (M1) nor a model of which retail numbers to take (M2) found value; exchanges, where
          traders set the price, behave the same way after fees (X1); and the apparent value in
          cross-market and alternate prices disappears when scored against the sharp books&apos; own
          numbers (C2, A1). Injury news is priced days before the official report (I1). The one lead
          pointing the other way, the market moving toward MarketScope&apos;s own ratings early in
          the week (M3), was the same size on the held-out weeks but its interval reached zero, so
          it is not confirmed.
        </p>
      </section>
      <section className="space-y-3" aria-labelledby="model-studies">
        <h2 id="model-studies" className="text-lg font-semibold tracking-tight">
          Model and player studies
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          Each pre-registered before it was computed and judged out of sample: does a change make
          the model estimates more accurate, and what does the model know that the line doesn&apos;t
          yet? Hypothetical results are analysis, not advice.
        </p>
        <div className="grid gap-4 lg:grid-cols-2">
          {MODEL_STUDIES.map((s) => (
            <StudyCard key={s.id} s={s} />
          ))}
        </div>
      </section>
      <section className="space-y-3" aria-labelledby="football">
        <h2 id="football" className="text-lg font-semibold tracking-tight">
          Football studies
        </h2>
        <div className="grid gap-4 lg:grid-cols-2">
          {STUDIES.map((s) => (
            <StudyCard key={s.id} s={s} />
          ))}
        </div>
      </section>
      <p className="max-w-3xl text-sm text-muted">
        What the football studies say together: the closing line already prices what MarketScope
        Ratings measure, including injuries by kickoff (R2h), though the consensus is still moving
        on injury news during the week (R2w). Disagreements between the ratings and the close do not
        predict results (R4), and blending the model into the market makes the forecast worse (R6).
        That is why the{" "}
        <Link href="/model" className="text-accent hover:underline">
          model scorecard
        </Link>{" "}
        compares the model with the close instead of treating differences as opportunities.
      </p>
    </div>
  );
}
