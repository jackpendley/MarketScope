// A model version's margin distribution (ratings/margin_dist.py, MS-032): P(margin = k | expected m) is a normal
// kernel on the integers re-weighted at key numbers. The site uses it only to restate an estimate with one term
// changed ("if he plays / if he's out", ADR-132), with the version's own fitted scale and weights.
import doc from "./generated/margin-distributions.json";
import { isSyntheticVersion } from "@/lib/ratings-view";

/** `qbPoints`: points of margin per unit of QB rating (MS-165), for versions a new starter changes only there. */
export type MarginDist = { scale: number; weights: number[]; qbPoints?: number };

const KEY_MAX: number = doc.keyMax;
const SUPPORT: number = doc.support;
const VERSIONS: Record<string, MarginDist> = doc.versions;

/** The synthetic seed's win chances, near enough: demo estimates have no fitted distribution. */
const SYNTHETIC: MarginDist = { scale: 10.6, weights: Array(KEY_MAX + 1).fill(1), qbPoints: 20 };

/** The version's distribution, or null if it has none on file. */
export function marginDist(version: string): MarginDist | null {
  return VERSIONS[version] ?? (isSyntheticVersion(version) ? SYNTHETIC : null);
}

function pmf(d: MarginDist, m: number): Float64Array {
  const p = new Float64Array(2 * SUPPORT + 1);
  let total = 0;
  for (let i = 0; i < p.length; i++) {
    const k = i - SUPPORT;
    const z = (k - m) / d.scale;
    const w = Math.abs(k) <= KEY_MAX ? d.weights[Math.abs(k)]! : 1;
    p[i] = Math.exp(-0.5 * z * z) * w;
    total += p[i]!;
  }
  for (let i = 0; i < p.length; i++) p[i]! /= total;
  return p;
}

/** P(home wins) for an expected home margin m (a tie counts half). */
export function pHome(d: MarginDist, m: number): number {
  const p = pmf(d, m);
  let win = 0.5 * p[SUPPORT]!;
  for (let i = SUPPORT + 1; i < p.length; i++) win += p[i]!;
  return win;
}

/**
 * The home side against a home spread as posted (negative = home favored): P(cover), P(push) for an expected
 * home margin m. The home team covers when margin + spread > 0; a push needs an integer spread.
 */
export function pHomeCover(
  d: MarginDist,
  m: number,
  homeSpread: number,
): { cover: number; push: number } {
  const p = pmf(d, m);
  const line = -homeSpread;
  let cover = 0;
  let push = 0;
  for (let i = 0; i < p.length; i++) {
    const k = i - SUPPORT;
    if (k > line) cover += p[i]!;
    else if (k === line) push += p[i]!;
  }
  return { cover, push };
}
