// Sizing and risk for /portfolio (MS-072, ADR-096). Pure: no I/O, so it is unit-tested.
//
// Two questions about each paper strategy, both hypothetical and analysis only:
//
// 1. How large would a Kelly stake be? At the record as observed (shrunk toward the middle), and at
//    the hit rate the record can defend (its Wilson lower bound). MarketScope sizes only results at
//    level 4 of the evidence ladder (ADR-092); no paper strategy is there, so every stake is 0.
// 2. How wide is the luck? A week-block bootstrap of the strategy's own settled results: the spread
//    of final units and drawdowns if the same weeks had come in another order and mix.

import { betaMean, kelly, wilsonLower } from "@marketscope/shared";
import { settlements, type Settlement, type StrategyInfo, strategyInfo } from "./portfolio-view";
import type { PaperPositionRow } from "@marketscope/db";

/** Professional practice in both notes: a quarter of Kelly, capped per position. */
export const KELLY_FRACTION = 0.25;
export const KELLY_CAP = 0.02;
/** The evidence a strategy needs before MarketScope would size it (ADR-092's top level). */
export const SIZING_LEVEL = 4;

export const RESAMPLES = 2_000; // as the evaluation protocol's season-block bootstrap
export const SEED = 2026;
/** Too few weeks or results to resample meaningfully. */
export const MIN_WEEKS = 4;
export const MIN_SETTLED = 20;

export interface Sizing {
  decided: number;
  wins: number;
  /** Mean decimal odds of the winning results (1 + profit per unit staked). */
  decimal: number | null;
  breakEven: number | null;
  /** Beta(2, 2)-shrunk hit rate. */
  shrunk: number | null;
  /** Wilson 95% lower bound of the hit rate. */
  defensible: number | null;
  /** Quarter-Kelly, capped, at the shrunk rate: what believing the record would stake. */
  atRecord: number | null;
  /** Quarter-Kelly, capped, at the defensible rate. */
  atDefensible: number | null;
  /** What MarketScope would stake: 0 below the sizing level. */
  sized: number;
}

export function sizing(settled: readonly Settlement[], evidence: number): Sizing {
  const wins = settled.filter((s) => s.units > 0);
  const losses = settled.filter((s) => s.units < 0);
  const decided = wins.length + losses.length;
  const empty = {
    decided,
    wins: wins.length,
    decimal: null,
    breakEven: null,
    shrunk: null,
    defensible: null,
    atRecord: null,
    atDefensible: null,
    sized: 0,
  };
  if (decided === 0 || wins.length === 0) return empty;
  const decimal = 1 + wins.reduce((n, s) => n + s.units / s.staked, 0) / wins.length;
  const shrunk = betaMean(wins.length, losses.length);
  const defensible = wilsonLower(wins.length, decided);
  const opts = { fraction: KELLY_FRACTION, cap: KELLY_CAP };
  const atDefensible = kelly(defensible, decimal, opts);
  return {
    decided,
    wins: wins.length,
    decimal,
    breakEven: 1 / decimal,
    shrunk,
    defensible,
    atRecord: kelly(shrunk, decimal, opts),
    atDefensible,
    sized: evidence >= SIZING_LEVEL ? atDefensible : 0,
  };
}

/** mulberry32: a small seeded generator, so the page shows the same bands on every load. */
export function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Linear-interpolated quantile of sorted values. */
export function quantile(sorted: readonly number[], q: number): number {
  if (sorted.length === 0) throw new RangeError("no values");
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo]! + (sorted[hi]! - sorted[lo]!) * (pos - lo);
}

/** Largest peak-to-trough fall of cumulative units, starting from 0 (a positive number of units). */
export function maxDrawdown(units: readonly number[]): number {
  let equity = 0;
  let peak = 0;
  let worst = 0;
  for (const u of units) {
    equity += u;
    peak = Math.max(peak, equity);
    worst = Math.max(worst, peak - equity);
  }
  return worst;
}

export interface FanPoint {
  /** Weeks into the resampled season. */
  week: number;
  p05: number;
  p25: number;
  median: number;
  p75: number;
  p95: number;
}

export interface Risk {
  weeks: number;
  settled: number;
  /** Units actually recorded. */
  observed: number;
  observedDrawdown: number;
  final: { p05: number; median: number; p95: number };
  /** Worst drawdown, in units: the typical path and the 1-in-20 path. */
  drawdown: { median: number; p95: number };
  /** Share of resamples that end below the start. */
  belowStart: number;
  fan: FanPoint[];
}

/**
 * Week-block bootstrap: draw as many weeks as were played, with replacement, and replay each drawn
 * week's results in order. Weeks are the clusters because positions in one week share news, weather
 * and market moves. It assumes the future looks like these weeks: it says nothing about a change
 * of regime.
 */
export function bootstrapRisk(
  settled: readonly Settlement[],
  resamples = RESAMPLES,
  seed = SEED,
): Risk | null {
  const byWeek = new Map<string, number[]>();
  for (const s of settled) byWeek.set(s.week, [...(byWeek.get(s.week) ?? []), s.units]);
  const weeks = [...byWeek.values()];
  if (weeks.length < MIN_WEEKS || settled.length < MIN_SETTLED) return null;

  const rand = seeded(seed);
  const W = weeks.length;
  const finals: number[] = [];
  const drawdowns: number[] = [];
  const paths: number[][] = Array.from({ length: W }, () => []);
  for (let r = 0; r < resamples; r++) {
    const flat: number[] = [];
    let total = 0;
    for (let k = 0; k < W; k++) {
      const week = weeks[Math.floor(rand() * W)]!;
      for (const u of week) {
        flat.push(u);
        total += u;
      }
      paths[k]!.push(total);
    }
    finals.push(total);
    drawdowns.push(maxDrawdown(flat));
  }
  const sortedFinals = [...finals].sort((a, b) => a - b);
  const sortedDrawdowns = [...drawdowns].sort((a, b) => a - b);
  const all = settled.map((s) => s.units);
  return {
    weeks: W,
    settled: settled.length,
    observed: all.reduce((a, b) => a + b, 0),
    observedDrawdown: maxDrawdown(all),
    final: {
      p05: quantile(sortedFinals, 0.05),
      median: quantile(sortedFinals, 0.5),
      p95: quantile(sortedFinals, 0.95),
    },
    drawdown: { median: quantile(sortedDrawdowns, 0.5), p95: quantile(sortedDrawdowns, 0.95) },
    belowStart: finals.filter((f) => f < 0).length / resamples,
    fan: paths.map((values, k) => {
      const v = [...values].sort((a, b) => a - b);
      return {
        week: k + 1,
        p05: quantile(v, 0.05),
        p25: quantile(v, 0.25),
        median: quantile(v, 0.5),
        p75: quantile(v, 0.75),
        p95: quantile(v, 0.95),
      };
    }),
  };
}

/** Cumulative units at the end of each played week, in order: the path the strategy actually took. */
export function observedPath(settled: readonly Settlement[]): number[] {
  const order: string[] = [];
  const byWeek = new Map<string, number>();
  for (const s of settled) {
    if (!byWeek.has(s.week)) order.push(s.week);
    byWeek.set(s.week, (byWeek.get(s.week) ?? 0) + s.units);
  }
  let total = 0;
  return order.map((w) => (total += byWeek.get(w)!));
}

export interface StrategyRisk {
  info: StrategyInfo;
  sizing: Sizing;
  /** Null when there are too few weeks or results to resample. */
  risk: Risk | null;
  observed: number[];
}

/** Sizing and risk for every strategy with settled results, in the page's strategy order. */
export function strategyRisks(
  rows: readonly PaperPositionRow[],
  order: readonly string[],
  resamples = RESAMPLES,
): StrategyRisk[] {
  const byStrategy = new Map<string, PaperPositionRow[]>();
  for (const r of rows) byStrategy.set(r.strategy, [...(byStrategy.get(r.strategy) ?? []), r]);
  const rank = new Map(order.map((id, i) => [id, i]));
  return [...byStrategy.entries()]
    .sort(([a], [b]) => (rank.get(a) ?? 99) - (rank.get(b) ?? 99) || a.localeCompare(b))
    .map(([id, list]) => {
      const info = strategyInfo(id);
      const settled = settlements(id, list);
      return {
        info,
        sizing: sizing(settled, info.evidence),
        risk: bootstrapRisk(settled, resamples),
        observed: observedPath(settled),
      };
    })
    .filter((r) => r.sizing.decided > 0);
}
