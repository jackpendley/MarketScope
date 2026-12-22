// View model for the system factory (MS-109, MS-110). Pure: no I/O, so it is unit-tested.
import type { FactoryFilter, FactoryRunRow, FactorySlate, FactorySystemRow } from "@marketscope/db";
import { getBookmakerInfo } from "@marketscope/shared";

export const PAGE_SIZE = 50;

export const SLATES: Record<
  FactorySlate,
  { label: string; about: string; early: string; later: string }
> = {
  prices: {
    label: "2026 prices",
    about:
      "Real 2026 prices at four sportsbooks, 1 to 168 hours before kickoff, judged by Pinnacle's close.",
    early: "Weeks 1–9",
    later: "Week 10 on",
  },
  openers: {
    label: "Opening lines",
    about: "Opening spreads and totals since 2017 at −110, judged by the close.",
    early: "2017–20",
    later: "2021–24",
  },
  closing: {
    label: "Control group",
    about:
      "Closing spreads and totals since 2003 at −110, judged by results. These should all fail.",
    early: "2003–13",
    later: "2014–24",
  },
};

export const FAMILIES: Record<string, { label: string; why: string }> = {
  price: {
    label: "Price",
    why: "A sportsbook is offering a better number or price than the sharpest books. If the sharp books are right, the gap is value.",
  },
  movement: {
    label: "Line movement",
    why: "Lines move in steps, and some books react later than others. A price that hasn't caught up may still be good.",
  },
  model: {
    label: "Our ratings",
    why: "Our ratings use no market prices. If they know something the line doesn't, the line should move toward them.",
  },
  situation: {
    label: "Situation",
    why: "Rest, last week's result, kickoff time and similar patterns. The market has known about these for decades.",
  },
};

export const STAGES: Record<string, { label: string; about: string }> = {
  scored: { label: "Scored", about: "Not better than luck would produce among this many systems." },
  passed: {
    label: "Passed luck",
    about: "Stronger in the early period than luck explains, but not shown to last.",
  },
  validated: {
    label: "Validated",
    about: "Also held up in the later period. A candidate for a paper trial, not a proven edge.",
  },
};

const pick = (value: string | undefined, allowed: object) =>
  value !== undefined && Object.hasOwn(allowed, value) ? value : undefined;

export interface FactoryParams extends FactoryFilter {
  page: number;
}

export function parseFactoryParams(get: (key: string) => string | undefined): FactoryParams {
  const page = Number(get("page"));
  return {
    slate: pick(get("slate"), SLATES),
    family: pick(get("family"), FAMILIES),
    market: pick(get("market"), { spreads: 1, totals: 1 }),
    stage: pick(get("stage"), STAGES),
    q: get("q")?.trim().slice(0, 80) || undefined,
    page: Number.isInteger(page) && page > 0 && page <= 1000 ? page : 1,
  };
}

export function factoryHref(p: Partial<FactoryParams>): string {
  const out = new URLSearchParams();
  for (const key of ["slate", "family", "market", "stage", "q"] as const)
    if (p[key]) out.set(key, p[key]);
  if (p.page && p.page > 1) out.set("page", String(p.page));
  const qs = out.toString();
  return qs ? `/portfolio?${qs}` : "/portfolio";
}

export function sourceLabel(source: string): string {
  if (source === "best") return "best of four books";
  if (source === "standard") return "−110";
  // line_moves keys Caesars by its sister brand.
  return getBookmakerInfo(source)?.displayName ?? source;
}

export function whenLabel(hours: number | null): string {
  if (hours === null) return "";
  if (hours >= 48) return `${hours / 24} days before`;
  return hours === 1 ? "1 hour before" : `${hours} hours before`;
}

type Rule = Pick<FactorySystemRow, "market" | "source" | "hours" | "slate" | "conditions">;

/** The rule as one sentence. */
export function ruleText(s: Rule): string {
  const at =
    s.slate === "prices"
      ? `${whenLabel(s.hours)} kickoff, at ${s.source === "best" ? "the best of four books" : sourceLabel(s.source)}`
      : `at the ${s.slate === "openers" ? "opening" : "closing"} line`;
  const kind = s.market === "spreads" ? "point spread" : "total";
  return `Take the ${kind} ${at}, on any side where all of these are true: ${s.conditions.join("; ")}.`;
}

/** Bets needed to tell an edge of this size from zero (80% power, two-sided 5%), or null without an edge. */
export function betsNeeded(s: Pick<FactorySystemRow, "estimate" | "se" | "bets">): number | null {
  if (s.estimate <= 0) return null;
  const perBet = s.se * Math.sqrt(s.bets);
  return Math.ceil(((1.96 + 0.84) * perBet) / s.estimate) ** 2;
}

export function signedPct(x: number, digits = 1): string {
  const text = Math.abs(100 * x).toFixed(digits);
  return Number(text) === 0 ? `${text}%` : `${x > 0 ? "+" : "−"}${text}%`;
}

export interface FunnelTotals {
  generated: number;
  systems: number;
  passed: number;
  validated: number;
}

/** Totals over the slates that could produce a candidate: the control group is left out of the last two. */
export function funnelTotals(runs: readonly FactoryRunRow[]): FunnelTotals {
  const sum = (f: (r: FactoryRunRow) => number) => runs.reduce((n, r) => n + f(r), 0);
  const real = (r: FactoryRunRow) => r.slate !== "closing";
  return {
    generated: sum((r) => r.info.generated),
    systems: sum((r) => r.info.systems),
    passed: sum((r) => (real(r) ? r.info.passed : 0)),
    validated: sum((r) => (real(r) ? r.info.validated : 0)),
  };
}

/** The one-line answer at the top of the page. */
export function verdict(t: FunnelTotals): string {
  if (t.passed === 0) return "None of them beats luck so far.";
  if (t.validated === 0)
    return `${t.passed.toLocaleString("en-US")} did better than luck explains early on, but none held up afterward.`;
  return `${t.validated.toLocaleString("en-US")} held up in a later period. ${t.validated === 1 ? "It is a candidate" : "They are candidates"} for a paper trial, not a proven edge.`;
}
