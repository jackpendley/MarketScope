// View model for /portfolio (MS-045b, ADR-056). Pure: no I/O, so it is unit-tested.
//
// Positions are hypothetical: placed by the paper job from pre-registered systems at a real book's
// line, graded after the game. Straight positions pay their recorded price. Wong teaser legs are
// paired the same way as the backtest (research/backtest.py pair_chronological): within each
// season-week, by kickoff then team, 1-2, 3-4, …; a push loses the teaser; priced at TEASER_PRICE.

import type { PaperPositionRow } from "@marketscope/db";
import catalog from "./generated/systems-catalog.json";
import wong from "./generated/wong-teasers.json";

export const TEASER_PRICE = -125;

export type Group = "Wong teasers" | "System catalog" | "Model edge at the opener";
export interface StrategyInfo {
  id: string;
  label: string;
  group: Group;
  /** The backtest verdict this strategy carries into the forward test. */
  backtest: string;
  /** Its backtest's level on the /research evidence ladder (ADR-092). Sizing needs level 4 (ADR-096). */
  evidence: 1 | 2 | 3 | 4;
}

export const STRATEGIES: readonly StrategyInfo[] = [
  ...(["V0", "V1", "V2"] as const).map((v) => ({
    id: `wong-${v}`,
    label: `Wong ${v}: ${wong.variants[v].label}`,
    group: "Wong teasers" as const,
    backtest: v === "V0" ? "no claim (primary)" : "secondary",
    evidence: 1 as const,
  })),
  {
    id: "wong-model",
    label: "Wong 2.0: legs priced by the fair-value engine",
    group: "Wong teasers" as const,
    backtest: "no claim (2023–25 at break-even)",
    evidence: 1,
  },
  // MS-068's forward test (ADR-089): the ratings-only model vs our first quote of each game.
  {
    id: "model-edge-open-3",
    label: "Model edge ≥ 3 at our first quote",
    group: "Model edge at the opener" as const,
    backtest: "no claim (2019–21, 2026: +3.9%, CLV +1.4 pts)",
    evidence: 1,
  },
  {
    id: "model-edge-open-5",
    label: "Model edge ≥ 5 at our first quote",
    group: "Model edge at the opener" as const,
    backtest: "claim, small sample (59 bets: +26%, CLV +3.3 pts)",
    // E2-5 met its rule once and waits for the forward test: a discovery (trials ledger).
    evidence: 2,
  },
  {
    id: "model-edge-open-prop",
    label: "Model edge ≥ 1 at our first quote, staked |edge| / 3 (max 2)",
    group: "Model edge at the opener" as const,
    backtest: "descriptive (+3.4% per unit staked)",
    evidence: 1,
  },
  ...catalog.systems.map((s) => ({
    id: s.id,
    label: `${s.id} ${s.label}`,
    group: "System catalog" as const,
    backtest: s.supported ? "supported" : "no claim",
    evidence: (s.supported ? 2 : 1) as 1 | 2,
  })),
];
const INFO = new Map(STRATEGIES.map((s) => [s.id, s]));
export const strategyInfo = (id: string): StrategyInfo =>
  INFO.get(id) ?? { id, label: id, group: "System catalog", backtest: "–", evidence: 1 };

export function profit(price: number): number {
  return price < 0 ? 100 / -price : price / 100;
}

/** Units for one graded straight position, scaled by its stake (null while open). A repriced position
 *  (portfolio-prices.ts) carries its decimal odds after exchange fees. */
export function straightUnits(
  p: Pick<PaperPositionRow, "result" | "price"> & { stake?: number; netDecimal?: number },
): number | null {
  if (p.result === null || p.price === null) return null;
  const stake = p.stake ?? 1;
  const win = p.netDecimal === undefined ? profit(p.price) : p.netDecimal - 1;
  return stake * (p.result === "win" ? win : p.result === "push" ? 0 : -1);
}

export interface Teaser {
  season: number;
  week: number;
  /** Kickoff of the later leg: when the teaser is settled. */
  settledAt: string;
  legs: [PaperPositionRow, PaperPositionRow];
  units: number | null;
}

export function pairTeasers(legs: readonly PaperPositionRow[]): Teaser[] {
  const byWeek = new Map<string, PaperPositionRow[]>();
  for (const l of legs) {
    const k = `${l.season}-${l.week}`;
    byWeek.set(k, [...(byWeek.get(k) ?? []), l]);
  }
  const out: Teaser[] = [];
  for (const group of byWeek.values()) {
    const sorted = [...group].sort(
      (a, b) => a.kickoffUtc.localeCompare(b.kickoffUtc) || a.side.localeCompare(b.side),
    );
    for (let i = 0; i + 1 < sorted.length; i += 2) {
      const pair: [PaperPositionRow, PaperPositionRow] = [sorted[i]!, sorted[i + 1]!];
      const results = pair.map((l) => l.result);
      const units = results.includes(null)
        ? null
        : results.includes("loss") || results.includes("push")
          ? -1
          : profit(TEASER_PRICE);
      out.push({
        season: pair[0].season,
        week: pair[0].week,
        settledAt: pair[1].kickoffUtc,
        legs: pair,
        units,
      });
    }
  }
  return out.sort((a, b) => a.settledAt.localeCompare(b.settledAt));
}

/** One settled unit result in time order, for summaries, the equity curve and the risk bootstrap. */
export interface Settlement {
  at: string;
  /** Season-week, the bootstrap's cluster. */
  week: string;
  units: number;
  /** Units risked. */
  staked: number;
}

export function settlements(strategy: string, rows: readonly PaperPositionRow[]): Settlement[] {
  if (strategy.startsWith("wong-"))
    return pairTeasers(rows)
      .filter((t) => t.units !== null)
      .map((t) => ({ at: t.settledAt, week: `${t.season}-${t.week}`, units: t.units!, staked: 1 }));
  return rows
    .map((r) => ({
      at: r.kickoffUtc,
      week: `${r.season}-${r.week}`,
      units: straightUnits(r),
      staked: r.stake ?? 1,
    }))
    .filter((s): s is Settlement => s.units !== null)
    .sort((a, b) => a.at.localeCompare(b.at));
}

export interface StrategySummary {
  info: StrategyInfo;
  positions: number;
  open: number;
  wins: number;
  losses: number;
  pushes: number;
  /** Stakes settled: teasers for Wong strategies, positions otherwise. */
  settled: number;
  units: number;
  /** Units per unit staked; null before anything settles. */
  roi: number | null;
  /** Mean CLV in points over graded positions with a close; null if none. */
  meanClv: number | null;
  clvCount: number;
}

export function summarize(rows: readonly PaperPositionRow[]): StrategySummary[] {
  const byStrategy = new Map<string, PaperPositionRow[]>();
  for (const r of rows) byStrategy.set(r.strategy, [...(byStrategy.get(r.strategy) ?? []), r]);
  const order = new Map(STRATEGIES.map((s, i) => [s.id, i]));
  return [...byStrategy.entries()]
    .sort(([a], [b]) => (order.get(a) ?? 99) - (order.get(b) ?? 99) || a.localeCompare(b))
    .map(([strategy, list]) => {
      const s = settlements(strategy, list);
      const units = s.reduce((n, x) => n + x.units, 0);
      const clvs = list.map((r) => r.clv).filter((v): v is number => v !== null);
      return {
        info: strategyInfo(strategy),
        positions: list.length,
        open: list.filter((r) => r.result === null).length,
        wins: list.filter((r) => r.result === "win").length,
        losses: list.filter((r) => r.result === "loss").length,
        pushes: list.filter((r) => r.result === "push").length,
        settled: s.length,
        units,
        roi: s.length ? units / s.reduce((n, x) => n + x.staked, 0) : null,
        meanClv: clvs.length ? clvs.reduce((a, b) => a + b, 0) / clvs.length : null,
        clvCount: clvs.length,
      };
    });
}

export interface EquityPoint {
  /** Day (ISO date, UTC) */
  day: string;
  [strategy: string]: number | string | null;
}

/** Cumulative units per strategy at the end of each day with a settlement. */
export function equityByDay(rows: readonly PaperPositionRow[]): {
  points: EquityPoint[];
  strategies: string[];
} {
  const byStrategy = new Map<string, PaperPositionRow[]>();
  for (const r of rows) byStrategy.set(r.strategy, [...(byStrategy.get(r.strategy) ?? []), r]);
  const daily = new Map<string, Map<string, number>>();
  for (const [strategy, list] of byStrategy)
    for (const s of settlements(strategy, list)) {
      const day = s.at.slice(0, 10);
      const m = daily.get(day) ?? new Map<string, number>();
      m.set(strategy, (m.get(strategy) ?? 0) + s.units);
      daily.set(day, m);
    }
  const strategies = summarize(rows)
    .filter((s) => s.settled > 0)
    .map((s) => s.info.id);
  const running = new Map<string, number>();
  const points = [...daily.keys()].sort().map((day) => {
    const point: EquityPoint = { day };
    for (const id of strategies) {
      const add = daily.get(day)?.get(id);
      if (add !== undefined) running.set(id, (running.get(id) ?? 0) + add);
      point[id] = running.has(id) ? Math.round(running.get(id)! * 100) / 100 : null;
    }
    return point;
  });
  return { points, strategies };
}

export const MODES = {
  all: { label: "All", modes: ["live", "reconstructed", "synthetic"] },
  live: { label: "Live", modes: ["live"] },
  reconstructed: { label: "Reconstructed", modes: ["reconstructed"] },
} as const;
export type ModeKey = keyof typeof MODES;
export const isModeKey = (v: unknown): v is ModeKey => typeof v === "string" && v in MODES;

export const signed = (x: number, digits = 2) =>
  `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(digits)}`;

/** ADR-089 amendment: a forward test counts only positions placed within this long of the quote they use. */
export const MAX_PLACEMENT_LAG_MS = 12 * 3_600_000;

/** Whether a live position counts in the forward evaluation: placed promptly after the quote it used. The
 *  first opener positions (2026-12-21) used quotes seen days earlier, before the strategy existed.
 *  Reconstructed positions are filled in after the game by design, and labeled so: the limit isn't for them. */
export function evaluable(
  r: Pick<PaperPositionRow, "mode" | "placedAt" | "quoteObservedAt">,
): boolean {
  return (
    r.mode !== "live" ||
    Date.parse(r.placedAt) - Date.parse(r.quoteObservedAt) <= MAX_PLACEMENT_LAG_MS
  );
}
