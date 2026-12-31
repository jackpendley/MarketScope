"use client";

import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { FanPoint } from "@/lib/portfolio-risk";

// One strategy at a time: the bootstrap bands (one hue, two steps of the same blue) and the path the
// strategy actually took (the palette's third slot, a distinct entity). Shared dark-surface palette.
const BAND = "#3987e5";
const OBSERVED = "#c98500";
const AXIS = { stroke: "#5d6b7d", tick: { fill: "#8b98a9", fontSize: 11 } };

export interface FanSeries {
  id: string;
  label: string;
  fan: FanPoint[];
  /** Cumulative units actually recorded at the end of each played week, in order. */
  observed: number[];
  summary: string;
}

const f = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(1)}`;

export function RiskFan({ series, initial }: { series: FanSeries[]; initial: string }) {
  const [id, setId] = useState(initial);
  const s = series.find((x) => x.id === id) ?? series[0]!;
  const start = { week: 0, outer: [0, 0], inner: [0, 0], median: 0, observed: 0, p05: 0, p95: 0 };
  const rows = s.fan.map((p, i) => ({
    week: p.week,
    outer: [p.p05, p.p95],
    inner: [p.p25, p.p75],
    median: p.median,
    observed: s.observed[i] ?? null,
    p05: p.p05,
    p95: p.p95,
  }));
  const data: typeof rows = [start as (typeof rows)[number], ...rows];

  return (
    <figure className="rounded-lg border border-line bg-surface px-3 pb-2 pt-3">
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
        <span className="text-sm font-medium">
          Range of outcomes if the same weeks came in another mix (hypothetical, units as staked)
        </span>
        <label className="flex min-w-0 items-center gap-2 text-xs text-muted">
          Strategy
          <select
            value={s.id}
            onChange={(e) => setId(e.target.value)}
            className="min-w-0 rounded border border-line bg-bg px-2 py-1 text-fg"
          >
            {series.map((x) => (
              <option key={x.id} value={x.id}>
                {x.label}
              </option>
            ))}
          </select>
        </label>
      </figcaption>
      <p className="sr-only" aria-live="polite">
        {s.summary}
      </p>
      <ul aria-hidden className="mb-2 flex flex-wrap gap-4 px-1 text-xs text-muted">
        <li className="flex items-center gap-1.5">
          <span
            className="inline-block h-3 w-4 rounded-sm"
            style={{ background: BAND, opacity: 0.25 }}
          />
          5th–95th percentile
        </li>
        <li className="flex items-center gap-1.5">
          <span
            className="inline-block h-3 w-4 rounded-sm"
            style={{ background: BAND, opacity: 0.5 }}
          />
          25th–75th
        </li>
        <li className="flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4" style={{ background: BAND }} />
          Median
        </li>
        <li className="flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4" style={{ background: OBSERVED }} />
          Recorded
        </li>
      </ul>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 16, left: 4 }}>
            <CartesianGrid stroke="#263041" vertical={false} />
            <XAxis
              dataKey="week"
              {...AXIS}
              label={{
                value: "Weeks",
                position: "insideBottom",
                offset: -8,
                fill: "#8b98a9",
                fontSize: 11,
              }}
            />
            <YAxis {...AXIS} width={40} domain={["auto", "auto"]} allowDecimals={false} />
            <ReferenceLine y={0} stroke="#8b98a9" strokeDasharray="4 3" />
            <Area
              dataKey="outer"
              stroke="none"
              fill={BAND}
              fillOpacity={0.25}
              isAnimationActive={false}
              activeDot={false}
            />
            <Area
              dataKey="inner"
              stroke="none"
              fill={BAND}
              fillOpacity={0.35}
              isAnimationActive={false}
              activeDot={false}
            />
            <Line
              dataKey="median"
              stroke={BAND}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
            />
            <Line
              dataKey="observed"
              stroke={OBSERVED}
              strokeWidth={2}
              dot={false}
              connectNulls={false}
              isAnimationActive={false}
            />
            <Tooltip
              contentStyle={{ background: "#0d1117", border: "1px solid #263041", fontSize: 12 }}
              content={({ active, payload, label }) => {
                if (!active || !payload?.length) return null;
                const d = payload[0]!.payload as (typeof data)[number];
                return (
                  <div className="rounded border border-line bg-bg px-2 py-1.5 text-xs">
                    <div className="mb-1 font-medium">
                      After {String(label)} week{label === 1 ? "" : "s"}
                    </div>
                    <div>Median {f(d.median)} units</div>
                    <div className="text-muted">
                      90% of resamples {f(d.p05)} to {f(d.p95)}
                    </div>
                    {d.observed !== null && <div>Recorded {f(d.observed)}</div>}
                  </div>
                );
              }}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
