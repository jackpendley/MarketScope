import type { Metadata } from "next";
import { PhoneIntro } from "@/components/phone-intro";
import { AppLink as Link } from "@/components/app-link";
import { Notice } from "@/components/data-states";
import { PricingCalculator } from "@/components/pricing-calculator";
import { EVIDENCE_LEVELS } from "@/lib/evidence";
import { ledgerSentence } from "@/lib/trials-ledger";

export const metadata: Metadata = { title: "Methods" };

const STEPS: { name: string; question: string; where: { href: string; label: string } }[] = [
  {
    name: "Price",
    question: "What does each book offer, at exactly the same line?",
    where: { href: "/nfl", label: "Odds Board" },
  },
  {
    name: "Probability",
    question: "What chance does the price imply once the margin is removed?",
    where: { href: "/research", label: "fair-value engine (Research)" },
  },
  {
    name: "Edge",
    question:
      "How far is an independent estimate from that probability, and is the gap larger than the estimate's own error?",
    where: { href: "/model", label: "Model" },
  },
  {
    name: "Evidence",
    question: "Has the gap held up out of sample, counted against every test that was tried?",
    where: { href: "/research", label: "Research" },
  },
  {
    name: "Size",
    question: "How much would the edge you can defend justify, and how bad could the luck get?",
    where: { href: "/portfolio/benchmarks", label: "Benchmarks" },
  },
];

export default function MethodsPage() {
  return (
    <div className="space-y-6 max-sm:space-y-5">
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">Methods</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          How MarketScope reads a price: five questions, each answered somewhere on the site, and a
          calculator for the arithmetic behind them. The checklist follows two public notes on
          pricing statistics (Jasper Bell on prediction markets; Goaty on sports pricing); the
          formulas are the shared quant core the research code uses, tested against the notes&apos;
          worked examples.
        </PhoneIntro>
      </div>

      <Notice title="Educational calculator, not advice.">
        It works only on numbers you type. It does not read the board, the signals or any model, and
        nothing on this page recommends a bet.
      </Notice>

      <section aria-labelledby="five-steps" className="space-y-2">
        <h2 id="five-steps" className="text-sm font-medium uppercase tracking-wide text-muted">
          Five questions before any number means anything
        </h2>
        <ol className="max-w-3xl space-y-2 text-sm">
          {STEPS.map((s, i) => (
            <li key={s.name} className="flex gap-3">
              <span className="w-5 shrink-0 text-right tabular-nums text-muted">{i + 1}.</span>
              <span>
                <span className="font-medium">{s.name}.</span> {s.question}{" "}
                <Link href={s.where.href} className="text-accent underline">
                  {s.where.label}
                </Link>
              </span>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="ladder" className="max-w-3xl space-y-2">
        <h2 id="ladder" className="text-sm font-medium uppercase tracking-wide text-muted">
          The evidence ladder
        </h2>
        <ol className="space-y-1 text-sm">
          {([1, 2, 3, 4] as const).map((l) => (
            <li key={l}>
              <span className="font-medium">
                {l}. {EVIDENCE_LEVELS[l].label}:
              </span>{" "}
              <span className="text-muted">{EVIDENCE_LEVELS[l].meaning}</span>
            </li>
          ))}
        </ol>
        <p className="text-sm text-muted">
          {ledgerSentence()} Only level 4 would be sized, and nothing is there yet.
        </p>
      </section>

      <section aria-labelledby="calculator" className="space-y-2">
        <h2 id="calculator" className="text-sm font-medium uppercase tracking-wide text-muted">
          Calculator
        </h2>
        <PricingCalculator />
      </section>
    </div>
  );
}
