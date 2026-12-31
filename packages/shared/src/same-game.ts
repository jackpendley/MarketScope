// Is a same-game parlay's price fair? (MS-177, ADR-185, research/PREREGISTRATION.md Addendum BP-2). Pure.
//
// Bets in one game move together, so their chances can't be multiplied. How much two kinds of bet move together
// was measured on 2018-21 and checked on 2022-24 (research/reports/same-game.md). Kinds that failed the check
// aren't judged, and neither is a slip with more legs than were checked. The Python version is
// research/src/marketscope_research/same_game.py; both must reproduce fixtures/same-game-cases.json.

import { boostedWin } from "./boosts";
import rule from "./generated/same-game-rule.json";
import { decimalToAmerican } from "./odds";

export const SLIP_BETS = [
  { id: "moneyline", label: "Moneyline" },
  { id: "spread", label: "Spread" },
  { id: "total", label: "Total points" },
  { id: "team_points", label: "Team points" },
  { id: "passing_yards", label: "Passing yards" },
  { id: "receiving_yards", label: "Receiving yards" },
  { id: "rushing_yards", label: "Rushing yards" },
  { id: "anytime_td", label: "Anytime touchdown" },
] as const;
export type SlipBet = (typeof SLIP_BETS)[number]["id"];

export interface SlipLeg {
  bet: SlipBet;
  /** The team a moneyline or spread is on, a team total's team, or the player's team. Null for the game's total. */
  team: "home" | "away" | null;
  /** Null for a moneyline, a spread and a touchdown. */
  side: "over" | "under" | null;
  line: number | null;
  /** The player's id or name. Null for team and game bets. */
  player: string | null;
  position: "QB" | "RB" | "WR" | "TE" | null;
  /** The leg's own chance to win, without the bookmaker's margin. */
  chance: number;
  /** The player's usual receiving-yards line, when `line` may be another one. */
  mainLine?: number | null;
}

export interface SlipOffer {
  stake: number;
  /** 0.25 for a 25% boost, 0 for none. */
  boost: number;
  /** The most the boost may add, in dollars. */
  cap: number | null;
}

export type SlipJudgment =
  | { judged: false; reason: string }
  | {
      judged: true;
      chance: number;
      /** `chance` lowered by the most the check left open. Only this one can make a slip good value. */
      cautiousChance: number;
      /** What multiplying the legs would say. */
      multiplied: number;
      /** American odds, no margin. */
      fairPrice: number;
      cautiousPrice: number;
    };

type Kind =
  | "margin"
  | "total"
  | "points"
  | "pass"
  | "rec1"
  | "rec2"
  | "rush"
  | "td_run"
  | "td_catch"
  | "td_qb";
/** The order in which a pair is named in the rule. */
const KINDS: readonly Kind[] = [
  "margin",
  "total",
  "points",
  "pass",
  "rec1",
  "rec2",
  "rush",
  "td_run",
  "td_catch",
  "td_qb",
];
/** A usual line of 45.5 is about a projection of 50 yards, which the study called a main receiver. */
const MAIN_RECEIVER_LINE = rule.mainReceiver * 0.9;

const links: Partial<Record<string, number>> = rule.links;
const families: Partial<Record<string, { name: string; passes: boolean; low: number }>> =
  rule.families;
const sizes: Partial<Record<string, { passes: boolean }>> = rule.sizes;

/** The kinds a leg might be: two when nobody knows whether a receiver is a main one. Empty: never measured. */
function kindsOf(l: SlipLeg): Kind[] {
  switch (l.bet) {
    case "moneyline":
    case "spread":
      return ["margin"];
    case "total":
      return ["total"];
    case "team_points":
      return ["points"];
    case "passing_yards":
      return l.position === "QB" ? ["pass"] : [];
    case "rushing_yards":
      return l.position === "RB" ? ["rush"] : [];
    case "receiving_yards":
      if (l.position === null || l.position === "QB") return [];
      if (l.mainLine == null) return ["rec1", "rec2"];
      return [l.mainLine >= MAIN_RECEIVER_LINE ? "rec1" : "rec2"];
    case "anytime_td":
      if (l.position === null) return [];
      return [l.position === "QB" ? "td_qb" : l.position === "RB" ? "td_run" : "td_catch"];
  }
}

const isGame = (k: Kind) => k === "margin" || k === "total" || k === "points";
const isScorer = (k: Kind) => k.startsWith("td");

/** `a` comes before `b` in KINDS. The numbers are the study's families. */
function familyOf(a: Kind, b: Kind, who: string): number {
  if (isGame(a) && isGame(b)) return 1;
  if (isGame(a)) return isScorer(b) ? 3 : b === "rush" ? 4 : 5;
  if (isScorer(a) && isScorer(b)) return 7;
  if (isScorer(a) || isScorer(b)) return who === "opponent" ? 8 : 6;
  return a === "pass" && b.startsWith("rec") && who === "team" ? 2 : 8;
}

/** How two legs move together, or null when that pair was never measured or failed the check. */
function linkOf(
  x: { leg: SlipLeg; kind: Kind },
  y: { leg: SlipLeg; kind: Kind },
  homeFavored: boolean,
): { r: number; family: number } | null {
  const [a, b] = KINDS.indexOf(x.kind) <= KINDS.indexOf(y.kind) ? [x, y] : [y, x];
  const who =
    a.kind === "margin"
      ? b.kind === "total"
        ? "favorite"
        : "own"
      : a.kind === "total"
        ? "game"
        : a.leg.player !== null && a.leg.player === b.leg.player
          ? "self"
          : a.leg.team === b.leg.team
            ? "team"
            : "opponent";
  const r = links[`${a.kind}|${b.kind}|${who}`];
  const family = familyOf(a.kind, b.kind, who);
  if (r === undefined || !families[family]?.passes) return null;
  // The margin is measured from the other leg's team, or from the favorite with the game's total.
  const from = who === "favorite" ? (homeFavored ? "home" : "away") : b.leg.team;
  const first = a.kind === "margin" ? (a.leg.team === from ? 1 : -1) : signOf(a.leg);
  return { r: r * first * signOf(b.leg), family };
}
const signOf = (l: SlipLeg) => (l.side === "under" ? -1 : 1);

const label = (l: SlipLeg) => SLIP_BETS.find((b) => b.id === l.bet)!.label.toLowerCase();

/** The chance that every leg of a slip from one game wins, or why we can't say. */
export function judgeSlip(slip: readonly SlipLeg[], homeFavored: boolean): SlipJudgment {
  // The method's last digits depend on the order, so a slip is always read likeliest leg first.
  const legs = [...slip].sort((a, b) => b.chance - a.chance);
  const no = (reason: string): SlipJudgment => ({ judged: false, reason });
  if (legs.length < 2) return no("A same-game slip needs at least 2 bets.");
  if (legs.length > 2 && !sizes[legs.length]?.passes)
    return no(`We can't judge ${legs.length} bets in one game: our estimate wasn't good enough.`);
  for (const l of legs) {
    if (!(l.chance > 0 && l.chance < 1)) return no(`We have no fair price for the ${label(l)}.`);
    if (kindsOf(l).length === 0)
      return no(
        l.player !== null && l.position === null
          ? `We don't know ${l.player}'s position.`
          : `We haven't measured how this kind of ${label(l)} moves with other bets.`,
      );
    if (l.team === null && l.bet !== "total") return no(`We need the team for the ${label(l)}.`);
    if (l.line !== null && Number.isInteger(l.line) && l.line !== 0)
      return no(`The ${label(l)} can push at ${l.line}, and we only measured lines that can't.`);
  }
  let lowest: { chance: number; low: number } | null = null;
  for (const kinds of every(legs.map(kindsOf))) {
    const corr: number[][] = legs.map((_, i) => legs.map((__, j) => (i === j ? 1 : 0)));
    let low = 1;
    for (let i = 0; i < legs.length; i++)
      for (let j = i + 1; j < legs.length; j++) {
        const link = linkOf(
          { leg: legs[i]!, kind: kinds[i]! },
          { leg: legs[j]!, kind: kinds[j]! },
          homeFavored,
        );
        if (!link)
          return no(
            `We can't judge ${label(legs[i]!)} together with ${label(legs[j]!)}: our estimate wasn't good enough or was never made.`,
          );
        corr[i]![j] = corr[j]![i] = link.r;
        low = Math.min(low, families[link.family]!.low);
      }
    const chance = jointChance(
      legs.map((l) => l.chance),
      corr,
    );
    if (!lowest || chance * low < lowest.chance * lowest.low) lowest = { chance, low };
  }
  const { chance, low } = lowest!;
  return {
    judged: true,
    chance,
    cautiousChance: chance * low,
    multiplied: legs.reduce((p, l) => p * l.chance, 1),
    fairPrice: decimalToAmerican(1 / chance),
    cautiousPrice: decimalToAmerican(1 / (chance * low)),
  };
}

/** Average profit in dollars at a slip's price before any boost. */
export function slipAverage(chance: number, decimal: number, offer: SlipOffer): number {
  const win = boostedWin(offer.stake, decimal, offer.boost, offer.cap);
  return chance * win - (1 - chance) * offer.stake;
}

function every<T>(options: readonly (readonly T[])[]): T[][] {
  return options.reduce<T[][]>((sets, o) => sets.flatMap((s) => o.map((x) => [...s, x])), [[]]);
}

// --- normal chances -------------------------------------------------------------------------------

const POINTS = 512;
const STEPS = [2, 3, 5, 7].map((x) => Math.sqrt(x) % 1);

/** The chance that every leg wins when their normal scores have these correlations. Genz's method on fixed points. */
export function jointChance(p: readonly number[], corr: readonly (readonly number[])[]): number {
  const n = p.length;
  const bound = p.map(normalScore);
  const low = factor(corr);
  let sum = 0;
  for (let i = 1; i <= POINTS; i++) {
    const y: number[] = [];
    let e = normalCdf(bound[0]! / low[0]![0]!);
    let total = e;
    for (let j = 1; j < n; j++) {
      const u = Math.abs(2 * ((i * STEPS[j - 1]!) % 1) - 1);
      y.push(normalScore(Math.min(Math.max(u * e, 1e-12), 1 - 1e-12)));
      const shift = y.reduce((s, v, k) => s + v * low[j]![k]!, 0);
      e = normalCdf((bound[j]! - shift) / low[j]![j]!);
      total *= e;
    }
    sum += total;
  }
  return Math.min(Math.max(sum / POINTS, 1e-6), 1);
}

/** Cholesky factor. A table that contradicts itself is pulled toward independence until it doesn't. */
function factor(corr: readonly (readonly number[])[]): number[][] {
  for (let step = 0; ; step++) {
    const scaled = corr.map((row, i) => row.map((x, j) => (i === j ? 1 : x * (1 - 0.02 * step))));
    // The smallest eigenvalue is above 0.0001 exactly when this factor exists.
    if (cholesky(scaled.map((row, i) => row.map((x, j) => (i === j ? x - 1e-4 : x)))))
      return cholesky(scaled)!;
  }
}

function cholesky(a: readonly (readonly number[])[]): number[][] | null {
  const out = a.map((row) => row.map(() => 0));
  for (let i = 0; i < a.length; i++)
    for (let j = 0; j <= i; j++) {
      let x = a[i]![j]!;
      for (let k = 0; k < j; k++) x -= out[i]![k]! * out[j]![k]!;
      if (i === j) {
        if (x <= 0) return null;
        out[i]![i] = Math.sqrt(x);
      } else out[i]![j] = x / out[j]![j]!;
    }
  return out;
}

/** The normal distribution's cumulative chance, to about 1e-15 (Hart's method, as West published it in 2005). */
export function normalCdf(x: number): number {
  const z = Math.abs(x);
  if (z > 37) return x > 0 ? 1 : 0;
  const e = Math.exp((-z * z) / 2);
  let tail: number;
  if (z < 7.07106781186547) {
    const top = [
      3.52624965998911e-2, 0.700383064443688, 6.37396220353165, 33.912866078383, 112.079291497871,
      221.213596169931, 220.206867912376,
    ].reduce((s, c) => s * z + c, 0);
    const bottom = [
      8.83883476483184e-2, 1.75566716318264, 16.064177579207, 86.7807322029461, 296.564248779674,
      637.333633378831, 793.826512519948, 440.413735824752,
    ].reduce((s, c) => s * z + c, 0);
    tail = (e * top) / bottom;
  } else {
    const b = z + 1 / (z + 2 / (z + 3 / (z + 4 / (z + 0.65))));
    tail = e / b / 2.506628274631;
  }
  return x > 0 ? 1 - tail : tail;
}

/** The normal score below which a share `p` falls (Acklam's approximation, then Halley steps). */
export function normalScore(p: number): number {
  if (!(p > 0 && p < 1)) throw new RangeError(`chance must be between 0 and 1, got ${p}`);
  if (p > 0.5) return -normalScore(1 - p);
  let x: number;
  if (p < 0.02425) {
    const q = Math.sqrt(-2 * Math.log(p));
    x =
      [
        -7.784894002430293e-3, -0.3223964580411365, -2.400758277161838, -2.549732539343734,
        4.374664141464968, 2.938163982698783,
      ].reduce((s, c) => s * q + c, 0) /
      [7.784695709041462e-3, 0.3224671290700398, 2.445134137142996, 3.754408661907416, 1].reduce(
        (s, c) => s * q + c,
        0,
      );
  } else {
    const q = p - 0.5;
    const r = q * q;
    x =
      (q *
        [
          -39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269,
          -30.66479806614716, 2.506628277459239,
        ].reduce((s, c) => s * r + c, 0)) /
      [
        -54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972,
        -13.28068155288572, 1,
      ].reduce((s, c) => s * r + c, 0);
  }
  for (let i = 0; i < 2; i++) {
    const u = (normalCdf(x) - p) * Math.sqrt(2 * Math.PI) * Math.exp((x * x) / 2);
    x -= u / (1 + (x * u) / 2);
  }
  return x;
}
