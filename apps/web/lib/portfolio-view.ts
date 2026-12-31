// View model for /portfolio (MS-045b, ADR-056). Pure: no I/O, so it is unit-tested.
//
// Positions are hypothetical: placed by the paper job from pre-registered systems at a real book's
// line, graded after the game. Straight positions pay their recorded price. Wong teasers settle as the
// two-leg tickets the paper job placed (paper_teasers, MS-102), at the price the reader picks; their
// single legs stay in paper_positions for the leg win rate and closing-line value.

import { isoDay } from "./time";
import type { PaperPositionRow, PaperTeaserRow } from "@marketscope/db";
import catalog from "./generated/systems-catalog.json";
import wong from "./generated/wong-teasers.json";
import { DEFAULT_TEASER_PRICE, ticketRecord, ticketResult, ticketUnits } from "./teasers";

export type Group = "Wong teasers" | "System catalog" | "Model edge at the opener" | "Weather";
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
  // MS-144 (Addendum AW, ADR-151): passed on 26 seasons, and its forward test has just begun.
  {
    id: "rain-under",
    label: "Under when rain is forecast",
    group: "Weather" as const,
    backtest: "supported on history, not yet confirmed (503 games, 2000–2026: +11.2%)",
    evidence: 2,
  },
  ...catalog.systems.map((s) => ({
    id: s.id,
    label: `${s.id} ${s.label}`,
    group: "System catalog" as const,
    backtest: s.supported ? "supported" : "no claim",
    evidence: (s.supported ? 2 : 1) as 1 | 2,
  })),
];
/** Systems that passed on history and are now on a paper trial: the owner's "This week" lists only these. */
const ON_TRIAL = new Set(["rain-under"]);
export const onTrial = <T extends { strategy: string }>(picks: readonly T[]): T[] =>
  picks.filter((p) => ON_TRIAL.has(p.strategy));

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

/** One settled unit result in time order, for summaries, the equity curve and the risk bootstrap. */
export interface Settlement {
  at: string;
  /** Season-week, the bootstrap's cluster. */
  week: string;
  units: number;
  /** Units risked. */
  staked: number;
}

/** Everything a page settles: straight positions, teaser tickets, and the price tickets pay. */
export interface PaperBook {
  rows: readonly PaperPositionRow[];
  teasers: readonly PaperTeaserRow[];
  teaserPrice: number;
}
export const straightBook = (rows: readonly PaperPositionRow[]): PaperBook => ({
  rows,
  teasers: [],
  teaserPrice: DEFAULT_TEASER_PRICE,
});

/** Settled straight positions in time order. Teaser legs have no price of their own and never settle here. */
export function settleStraight(rows: readonly PaperPositionRow[]): Settlement[] {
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

/** Settled tickets in time order. A lost ticket counts from its first losing game, others from the second. */
export function settleTeasers(tickets: readonly PaperTeaserRow[], price: number): Settlement[] {
  return tickets
    .map((t) => ({ t, result: ticketResult(t.legs) }))
    .filter((x) => x.result !== null)
    .map(({ t, result }) => ({
      at: (t.legs.find((l) => l.result === "loss") ?? t.legs[1]).kickoffUtc,
      week: `${t.season}-${t.week}`,
      units: ticketUnits(result!, price),
      staked: 1,
    }))
    .sort((a, b) => a.at.localeCompare(b.at));
}

function groupBy<T extends { strategy: string }>(items: readonly T[]): Map<string, T[]> {
  const out = new Map<string, T[]>();
  for (const x of items) out.set(x.strategy, [...(out.get(x.strategy) ?? []), x]);
  return out;
}

/** Settlements per strategy, in the page's strategy order. */
export function settlementsByStrategy(book: PaperBook): [string, Settlement[]][] {
  const rows = groupBy(book.rows);
  const teasers = groupBy(book.teasers);
  const order = new Map(STRATEGIES.map((s, i) => [s.id, i]));
  return [...new Set([...rows.keys(), ...teasers.keys()])]
    .sort((a, b) => (order.get(a) ?? 99) - (order.get(b) ?? 99) || a.localeCompare(b))
    .map((id) => [
      id,
      isTeaser(id)
        ? settleTeasers(teasers.get(id) ?? [], book.teaserPrice)
        : settleStraight(rows.get(id) ?? []),
    ]);
}

export const isTeaser = (strategy: string): boolean => strategy.startsWith("wong-");

export interface StrategySummary {
  info: StrategyInfo;
  positions: number;
  open: number;
  wins: number;
  losses: number;
  pushes: number;
  /** Bets settled: two-leg tickets for Wong strategies, positions otherwise. */
  settled: number;
  units: number;
  /** Units per unit staked; null before anything settles. */
  roi: number | null;
  /** Mean CLV in points over graded positions with a close; null if none. */
  meanClv: number | null;
  clvCount: number;
  /** Wong strategies only: the legs behind the tickets, and qualifying legs that found no partner. */
  legs: { won: number; decided: number; unpaired: number } | null;
}

export function summarize(book: PaperBook): StrategySummary[] {
  const rows = groupBy(book.rows);
  const teasers = groupBy(book.teasers);
  return settlementsByStrategy(book).map(([strategy, s]) => {
    const list = rows.get(strategy) ?? [];
    const tickets = teasers.get(strategy) ?? [];
    const units = s.reduce((n, x) => n + x.units, 0);
    const clvs = list.map((r) => r.clv).filter((v): v is number => v !== null);
    const count = (result: string) => list.filter((r) => r.result === result).length;
    const record = ticketRecord(tickets, book.teaserPrice);
    const onTicket = new Set(tickets.flatMap((t) => t.legs.map((l) => l.gameId)));
    const teaser = isTeaser(strategy);
    return {
      info: strategyInfo(strategy),
      positions: teaser ? tickets.length : list.length,
      open: teaser ? record.open : list.filter((r) => r.result === null).length,
      wins: teaser ? record.won : count("win"),
      losses: teaser ? record.lost : count("loss"),
      pushes: teaser ? record.refunded : count("push"),
      settled: s.length,
      units,
      roi: s.length ? units / s.reduce((n, x) => n + x.staked, 0) : null,
      meanClv: clvs.length ? clvs.reduce((a, b) => a + b, 0) / clvs.length : null,
      clvCount: clvs.length,
      legs: teaser
        ? {
            won: count("win"),
            decided: count("win") + count("loss") + count("push"),
            unpaired: list.filter((r) => !onTicket.has(r.gameId)).length,
          }
        : null,
    };
  });
}

export interface EquityPoint {
  /** The reader's own day (ISO date) */
  day: string;
  [strategy: string]: number | string | null;
}

/** Cumulative units per strategy at the end of each day with a settlement. */
export function equityByDay(
  book: PaperBook,
  zone: string,
): { points: EquityPoint[]; strategies: string[] } {
  const settled = settlementsByStrategy(book).filter(([, s]) => s.length > 0);
  const daily = new Map<string, Map<string, number>>();
  for (const [strategy, list] of settled)
    for (const s of list) {
      const day = isoDay(s.at, zone);
      const m = daily.get(day) ?? new Map<string, number>();
      m.set(strategy, (m.get(strategy) ?? 0) + s.units);
      daily.set(day, m);
    }
  const strategies = settled.map(([id]) => id);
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
