// How far Pinnacle has moved on a game since our first stored price, whether the move held, and which other books moved
// the same way (MS-175, ADR-183). Context for a price, not a reason to bet: following such moves was tested in
// research/PREREGISTRATION.md, Addendum BN. The Python version is research/src/marketscope_research/pinnacle_leans.py.
// Pure, no I/O. "First" is our first stored price, never the opening line.

import { SELECTIONS_BY_MARKET, type Market, type Selection } from "./domain";
import { convertLine } from "./good-prices";
import { americanToDecimal } from "./odds";

/**
 * One book's market at one look, from a stored snapshot, a line move or the live checker's memory. Side 1 is home or
 * over; `line` is in its frame, null for moneylines, and `chance` is its no-vig chance there, pushes aside.
 */
export interface BookLook {
  bookmakerKey: string;
  observedAt: string;
  line: number | null;
  chance: number;
}

/** A change happened after one look and by the next; the exact moment isn't known. */
export interface MoveInterval {
  after: string;
  by: string;
}

export interface BookMove {
  bookmakerKey: string;
  /** Change in the leaning side's chance since this book's first price in the window, at Pinnacle's line now. */
  moved: number;
  way: "same" | "opposite" | "none";
}

export interface PinnacleMove {
  /** The side whose chance rose, or null if Pinnacle is back at its first price. */
  leaning: Selection | null;
  /** Change in that side's chance (0.02 is 2 percentage points), at Pinnacle's line now. */
  moved: number;
  firstAt: string;
  lastAt: string;
  /** Pinnacle's first and latest line, as the home or over side sees it. */
  firstLine: number | null;
  lastLine: number | null;
  looks: number;
  /** The leaning side was never the other one. A partial pullback still counts as steady. */
  steady: boolean;
  /** When Pinnacle last went from not leaning this way to leaning this way. */
  leaningSince: MoveInterval | null;
  /** The two looks with the largest step toward the leaning side between them. */
  largestStep: (MoveInterval & { moved: number }) | null;
  /** Every other book with a price at `lastAt`, in the order given. */
  others: BookMove[];
}

const PINNACLE = "pinnacle";
/** Two equal prices can differ by rounding once converted. */
const SAME = 1e-9;

/** Side 1's no-vig chance by Shin's method (closed form for two outcomes), or null without a margin to remove. */
export function noVigChance(price1: number, price2: number): number | null {
  const q1 = 1 / americanToDecimal(price1);
  const q2 = 1 / americanToDecimal(price2);
  return q1 + q2 > 1 ? 0.5 + (q1 - q2) / 2 : null;
}

/** The same chance at another line, pushes aside. */
function chanceAt(market: Market, look: BookLook, line: number | null): number {
  const { win, push } = convertLine(market, look.line, look.chance, line);
  return win / Math.max(1 - push, 1e-9);
}

/**
 * One market of one game. `looks` are pregame looks from any books, in any order. `compare` names the books to report
 * beside Pinnacle. Each is measured over Pinnacle's own window, so a book stored for longer isn't credited with an
 * older move. Null until Pinnacle has two looks.
 */
export function pinnacleMove(
  market: Market,
  looks: readonly BookLook[],
  compare: readonly string[],
): PinnacleMove | null {
  const usable = looks
    .filter((l) => (market === "h2h") === (l.line === null))
    .sort((a, b) => Date.parse(a.observedAt) - Date.parse(b.observedAt));
  const pin = usable.filter((l) => l.bookmakerKey === PINNACLE);
  const first = pin[0];
  const last = pin.at(-1);
  if (!first || !last || first === last) return null;

  const start = chanceAt(market, first, last.line);
  const path = pin.map((l) => {
    const gap = chanceAt(market, l, last.line) - start;
    return { at: l.observedAt, gap: Math.abs(gap) <= SAME ? 0 : gap };
  });
  const now = path.at(-1)!.gap;
  const sign = Math.sign(now);
  const [one, two] = SELECTIONS_BY_MARKET[market] as [Selection, Selection];

  let leaningSince: MoveInterval | null = null;
  let largestStep: PinnacleMove["largestStep"] = null;
  if (sign !== 0)
    for (const [i, here] of path.entries()) {
      const before = path[i - 1];
      if (!before) continue;
      const interval = { after: before.at, by: here.at };
      if (sign * here.gap > 0 && sign * before.gap <= 0) leaningSince = interval;
      const moved = sign * (here.gap - before.gap);
      if (moved > (largestStep?.moved ?? SAME)) largestStep = { ...interval, moved };
    }

  const others = compare.flatMap((bookmakerKey): BookMove[] => {
    const own = usable.filter(
      (l) =>
        l.bookmakerKey === bookmakerKey &&
        Date.parse(l.observedAt) >= Date.parse(first.observedAt) &&
        Date.parse(l.observedAt) <= Date.parse(last.observedAt),
    );
    const latest = own.at(-1);
    if (!latest || Date.parse(latest.observedAt) !== Date.parse(last.observedAt)) return [];
    const change = chanceAt(market, latest, last.line) - chanceAt(market, own[0]!, last.line);
    const moved = Math.abs(change) <= SAME ? 0 : (sign || 1) * change;
    const way = moved === 0 || sign === 0 ? "none" : moved > 0 ? "same" : "opposite";
    return [{ bookmakerKey, moved, way }];
  });

  return {
    leaning: sign === 0 ? null : sign > 0 ? one : two,
    moved: Math.abs(now),
    firstAt: first.observedAt,
    lastAt: last.observedAt,
    firstLine: first.line,
    lastLine: last.line,
    looks: pin.length,
    steady: sign !== 0 && path.every((l) => sign * l.gap >= 0),
    leaningSince,
    largestStep,
    others,
  };
}
