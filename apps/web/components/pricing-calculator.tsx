"use client";

import { useId, useState, type ReactNode } from "react";
import {
  CONFIDENCE,
  METHOD_LABELS,
  proof,
  quote,
  structure,
  value,
  type Confidence,
  type Result,
} from "@/lib/methods-calc";

// Educational calculator: every number comes from what the reader types (examples from the two
// notes ADR-090 cites are filled in to start). Nothing here reads the board or a signal.

const pct = (x: number, digits = 1) => `${(100 * x).toFixed(digits)}%`;
const signedPct = (x: number, digits = 1) =>
  `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(100 * x).toFixed(digits)}%`;

function Field({
  label,
  value: v,
  onChange,
  hint,
  width = "w-24",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  hint?: string;
  width?: string;
}) {
  const id = useId();
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-xs text-muted">
        {label}
      </label>
      <input
        id={id}
        value={v}
        onChange={(e) => onChange(e.target.value)}
        // Prices need a minus sign, which the iPhone's number pad does not have.
        inputMode={/price|side/i.test(label) ? "text" : "decimal"}
        autoComplete="off"
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={`${width} max-sm:w-full rounded border border-line bg-bg px-2 py-1 text-sm tabular-nums text-fg`}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-subtle">
          {hint}
        </p>
      )}
    </div>
  );
}

function Card({ title, step, children }: { title: string; step: string; children: ReactNode }) {
  const id = useId();
  return (
    <section
      aria-labelledby={id}
      className="space-y-3 rounded-lg border border-line bg-surface px-4 py-3"
    >
      <h3 id={id} className="text-sm font-semibold">
        <span className="text-muted">{step} · </span>
        {title}
      </h3>
      {children}
    </section>
  );
}

function Output<T>({ result, children }: { result: Result<T>; children: (v: T) => ReactNode }) {
  return (
    <div aria-live="polite" className="text-sm">
      {result.ok ? children(result.value) : <p className="text-muted">{result.error}</p>}
    </div>
  );
}

export function PricingCalculator() {
  const [prices, setPrices] = useState(["-125", "+105", ""]);
  const [val, setVal] = useState({ price: "-110", probability: "55", error: "3", cap: "2" });
  const [prf, setPrf] = useState<{ edge: string; price: string; confidence: Confidence }>({
    edge: "3",
    price: "-110",
    confidence: "99",
  });
  const [str, setStr] = useState({
    legs: "3",
    legPrice: "-120",
    legFair: "50",
    middleA: "-105",
    middleB: "-105",
  });
  const q = quote(prices);
  const v = value(val);
  const p = proof(prf);
  const s = structure(str);

  return (
    <div className="grid gap-4 max-sm:grid-cols-1 lg:grid-cols-2">
      <Card step="1–2" title="Price to probability">
        <div className="flex flex-wrap gap-3 max-sm:grid max-sm:grid-cols-2 max-sm:items-end">
          {prices.map((x, i) => (
            <Field
              key={i}
              label={i === 2 ? "Side 3 (optional)" : `Side ${i + 1}`}
              value={x}
              onChange={(t) => setPrices(prices.map((y, j) => (j === i ? t : y)))}
            />
          ))}
        </div>
        <Output result={q}>
          {(r) => (
            <div className="space-y-2">
              <p>
                The prices add to {pct(1 + r.overround)}: a margin of {pct(r.overround, 2)}.
                Removing it three ways gives the market&apos;s fair probabilities.
              </p>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <caption className="sr-only">Break-even and fair probabilities by side</caption>
                  <thead>
                    <tr className="text-left text-xs text-muted">
                      <th scope="col" className="py-1 pr-3 font-medium">
                        Side
                      </th>
                      <th scope="col" className="py-1 pr-3 text-right font-medium">
                        Break-even
                      </th>
                      {r.fair.map((f) => (
                        <th key={f.method} scope="col" className="py-1 pr-3 text-right font-medium">
                          {METHOD_LABELS[f.method]}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="tabular-nums">
                    {r.breakEvens.map((b, i) => (
                      <tr key={i} className="border-t border-line/60">
                        <th scope="row" className="py-1 pr-3 text-left font-normal">
                          {i + 1}
                        </th>
                        <td className="py-1 pr-3 text-right">{pct(b)}</td>
                        {r.fair.map((f) => (
                          <td key={f.method} className="py-1 pr-3 text-right">
                            {pct(f.probabilities[i]!)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-subtle">
                Proportional spreads the margin evenly; power and Shin put more of it on the
                longshot, where books keep more. MarketScope&apos;s fair-value engine uses Shin,
                chosen against the other two on our own data.
              </p>
            </div>
          )}
        </Output>
      </Card>

      <Card step="3, 5" title="Value and size">
        <div className="flex flex-wrap gap-3 max-sm:grid max-sm:grid-cols-2 max-sm:items-end">
          <Field label="Price" value={val.price} onChange={(t) => setVal({ ...val, price: t })} />
          <Field
            label="Your probability (%)"
            value={val.probability}
            onChange={(t) => setVal({ ...val, probability: t })}
          />
          <Field
            label="Your model's error (pts)"
            value={val.error}
            onChange={(t) => setVal({ ...val, error: t })}
          />
          <Field
            label="Cap (% of bankroll)"
            value={val.cap}
            onChange={(t) => setVal({ ...val, cap: t })}
          />
        </div>
        <Output result={v}>
          {(r) => (
            <div className="space-y-2">
              <p>
                Break-even is {pct(r.breakEven)}. At your probability the expected return is{" "}
                {signedPct(r.ev)} per unit; if your probability is {val.error || "0"} points too
                high, it is {signedPct(r.evCautious)}.
              </p>
              <table className="w-full text-sm">
                <caption className="sr-only">Kelly fractions of bankroll</caption>
                <thead>
                  <tr className="text-left text-xs text-muted">
                    <th scope="col" className="py-1 pr-3 font-medium">
                      Fraction of bankroll
                    </th>
                    <th scope="col" className="py-1 pr-3 text-right font-medium">
                      At your probability
                    </th>
                    <th scope="col" className="py-1 pr-3 text-right font-medium">
                      Less your error
                    </th>
                  </tr>
                </thead>
                <tbody className="tabular-nums">
                  {r.kelly.map((k) => (
                    <tr key={k.label} className="border-t border-line/60">
                      <th scope="row" className="py-1 pr-3 text-left font-normal">
                        {k.label}
                      </th>
                      <td className="py-1 pr-3 text-right">{pct(k.atP, 2)}</td>
                      <td className="py-1 pr-3 text-right">{pct(k.atCautious, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-xs text-subtle">
                Kelly maximizes long-run growth only if the probability is right; an overstated edge
                makes it overstake, which is why practice uses a fraction of it, a per-position cap
                ({pct(r.cap, 1)} here), and sizes at the probability less its likely error. Never
                negative: with no edge, the answer is nothing.
              </p>
            </div>
          )}
        </Output>
      </Card>

      <Card step="4" title="How many positions to prove it">
        <div className="flex flex-wrap items-end gap-3 max-sm:grid max-sm:grid-cols-2">
          <Field
            label="Edge per unit (%)"
            value={prf.edge}
            onChange={(t) => setPrf({ ...prf, edge: t })}
          />
          <Field label="Price" value={prf.price} onChange={(t) => setPrf({ ...prf, price: t })} />
          <fieldset className="space-y-1 max-sm:col-span-2">
            <legend className="text-xs text-muted">Confidence (one-sided)</legend>
            <div className="flex gap-3 text-sm">
              {(Object.keys(CONFIDENCE) as Confidence[]).map((c) => (
                <label key={c} className="flex items-center gap-1 max-sm:min-h-11">
                  <input
                    type="radio"
                    name="confidence"
                    checked={prf.confidence === c}
                    onChange={() => setPrf({ ...prf, confidence: c })}
                  />
                  {c}%
                </label>
              ))}
            </div>
          </fieldset>
        </div>
        <Output result={p}>
          {(r) => (
            <div className="space-y-2">
              <p>
                About <strong>{Math.ceil(r.trades).toLocaleString("en-US")}</strong> independent
                positions before an average edge of {prf.edge}% stands out from luck at{" "}
                {prf.confidence}% confidence (one unit at this price has a spread of{" "}
                {r.sd.toFixed(2)} units).
              </p>
              <p className="text-xs text-subtle">
                (z × spread ÷ edge)². A full NFL season has 272 regular-season games; positions on
                the same game or week are not independent, so the real count is higher. This is why
                MarketScope leans on closing-line value, which settles faster than results.
              </p>
            </div>
          )}
        </Output>
      </Card>

      <Card step="Also" title="Structure: combinations and middles">
        <div className="flex flex-wrap gap-3 max-sm:grid max-sm:grid-cols-2 max-sm:items-end">
          <Field label="Legs" value={str.legs} onChange={(t) => setStr({ ...str, legs: t })} />
          <Field
            label="Price per leg"
            value={str.legPrice}
            onChange={(t) => setStr({ ...str, legPrice: t })}
          />
          <Field
            label="Fair chance per leg (%)"
            value={str.legFair}
            onChange={(t) => setStr({ ...str, legFair: t })}
          />
          <Field
            label="Middle: side A"
            value={str.middleA}
            onChange={(t) => setStr({ ...str, middleA: t })}
          />
          <Field
            label="Middle: side B"
            value={str.middleB}
            onChange={(t) => setStr({ ...str, middleB: t })}
          />
        </div>
        <Output result={s}>
          {(r) => (
            <div className="space-y-2">
              {r.combo && (
                <p>
                  A {r.combo.legs}-leg combination keeps {pct(r.combo.kept)} of the stake on
                  average: each leg&apos;s margin multiplies.
                </p>
              )}
              {r.middle !== null && (
                <p>
                  Holding both sides of a middle at these prices breaks even if the result lands in
                  the gap {pct(r.middle)} of the time.
                </p>
              )}
              <p className="text-xs text-subtle">
                Whether a gap lands that often depends on the key numbers between the two lines;
                MarketScope&apos;s planned middles study (MS-074) will measure it on our own data.
              </p>
            </div>
          )}
        </Output>
      </Card>
    </div>
  );
}
