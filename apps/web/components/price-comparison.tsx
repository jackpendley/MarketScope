import { AppLink as Link } from "@/components/app-link";
import { priceLabel, type PriceChoice, type PriceComparison } from "@/lib/portfolio-prices";
import { signed } from "@/lib/portfolio-view";

/** What the same spread and total positions would have returned at each book's price. */
export function PriceComparisonTable({
  rows,
  hrefFor,
}: {
  rows: readonly PriceComparison[];
  hrefFor: (choice: PriceChoice) => string;
}) {
  return (
    <section aria-labelledby="shopping" className="space-y-2">
      <h2 id="shopping" className="text-sm font-medium uppercase tracking-wide text-muted">
        What shopping would have been worth
      </h2>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[640px] text-sm phone-sticky">
          <caption className="sr-only">Units by book price, against the recorded price</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                Price
              </th>
              {["Positions priced", "Settled", "Units", "As recorded", "Difference"].map((h) => (
                <th key={h} scope="col" className="px-3 py-2 text-right font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.choice} className="border-t border-line/60">
                <th scope="row" className="px-4 py-2 text-left font-normal">
                  <Link href={hrefFor(r.choice)} className="hover:text-accent">
                    {priceLabel(r.choice)}
                  </Link>
                </th>
                <td className="px-3 py-2 text-right tabular-nums">{r.priced}</td>
                <td className="px-3 py-2 text-right tabular-nums">{r.settled}</td>
                {[r.units, r.recorded, r.units - r.recorded].map((v, i) => (
                  <td key={i} className="px-3 py-2 text-right tabular-nums">
                    {r.settled === 0 ? "–" : signed(Math.round(v * 1e6) / 1e6, 1)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="max-w-3xl text-xs text-subtle">
        Spreads and totals only, at prices that stood when each position&apos;s quote was observed,
        after exchange fees. Best price compares books at the recorded line; a single book uses its
        own line, regraded against the final score. Each row compares the same positions, so rows
        with different counts can&apos;t be ranked against each other. The rules picked these
        positions from the recorded book&apos;s line, and many share a game, so small differences
        are mostly luck. Wong teasers stay at their assumed price.
      </p>
    </section>
  );
}
