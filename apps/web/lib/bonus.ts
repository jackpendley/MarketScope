// Turning a sign-up offer into a fixed profit (MS-095): bet the offer on one side and hedge the other side
// at a second book, so the result is the same whoever wins. Pure arithmetic and ranking, no I/O.
//
// With net result W if the offer's side wins and L if it loses, a hedge h at decimal odds d gives
// W − h or L + h(d − 1). They are equal at h = (W − L) / d.

import {
  americanToDecimal,
  americanToImpliedProbability,
  devig,
  type Market,
  type NormalizedQuote,
} from "@marketscope/shared";
import { parseAmerican, parsePercent, type Result } from "./methods-calc";
import { SHOP_BOOKS, shopLines, type Offer, type ShopSide } from "./shop";
import { pinnacleFair, SHARP_STALE_MINUTES } from "./value-finder";

export const OFFER_TYPES = {
  bonus: "Bonus bet (stake not returned)",
  refund: "First bet refunded as a bonus bet if it loses",
  boost: "Profit boost",
  special: "One named bet at a boosted price",
} as const;
export type OfferType = keyof typeof OFFER_TYPES;

export interface BonusOffer {
  type: OfferType;
  /** The bonus bet, or the qualifying or boosted stake, in dollars. */
  amount: number;
  /** What a refunded bonus bet is worth in cash per dollar. Used by `refund` only. */
  conversion: number;
  /** Extra profit as a fraction: 0.5 for a 50% boost. Used by `boost` only. */
  boost: number;
}

export interface Hedge {
  /** Cash to bet on the other side. */
  hedgeStake: number;
  /** The same profit either way. Negative when the prices cost more than the offer gives. */
  profit: number;
}

/** What the offer itself makes if its side wins or loses. `decimal`: its price before any percentage boost. */
export function outcomes(offer: BonusOffer, decimal: number): { win: number; lose: number } {
  const { type, amount, conversion, boost } = offer;
  return {
    win: amount * (decimal - 1) * (type === "boost" ? 1 + boost : 1),
    lose: type === "bonus" ? 0 : type === "refund" ? -amount * (1 - conversion) : -amount,
  };
}

/** Average profit with no hedge, when the offer's side wins with chance `chance`. */
export function expectedAlone(offer: BonusOffer, decimal: number, chance: number): number {
  const { win, lose } = outcomes(offer, decimal);
  return chance * win + (1 - chance) * lose;
}

/** `decimal`: the offer's side, before any boost. `hedgeDecimal`: the other side, after fees. */
export function hedge(offer: BonusOffer, decimal: number, hedgeDecimal: number): Hedge {
  const { win, lose } = outcomes(offer, decimal);
  const hedgeStake = (win - lose) / hedgeDecimal;
  return { hedgeStake, profit: win - hedgeStake };
}

export interface BonusPlan extends Hedge {
  market: Market;
  side: ShopSide;
  other: ShopSide;
  /** The offer's book on `side`, and the best other book on `other`, at the same exact line. */
  use: Offer;
  against: Offer;
}

/** Every way to use an offer at `bookId` on one game, hedged at another chosen book, best first. */
export function bonusPlans(
  quotes: readonly NormalizedQuote[],
  offer: BonusOffer,
  bookId: string,
  hedgeBooks: ReadonlySet<string>,
): BonusPlan[] {
  const plans: BonusPlan[] = [];
  for (const line of shopLines(quotes, new Set([...hedgeBooks, bookId]))) {
    for (const [side, other] of [line.sides, [line.sides[1], line.sides[0]] as const]) {
      const use = side.offers.find((o) => o.bookId === bookId);
      const against = other.offers.find((o) => o.bookId !== bookId && hedgeBooks.has(o.bookId));
      if (!use || !against) continue;
      plans.push({
        market: line.market,
        side,
        other,
        use,
        against,
        ...hedge(offer, use.netDecimal, against.netDecimal),
      });
    }
  }
  return plans.sort((a, b) => b.profit - a.profit);
}

export interface AlonePlan {
  market: Market;
  side: ShopSide;
  use: Offer;
  /** Pinnacle's no-vig chance of this side. */
  chance: number;
  /** Average profit in dollars at that chance. Any one bet wins `win` or loses `lose`. */
  expected: number;
  win: number;
  lose: number;
}

/** Every way to use an offer at `bookId` on one game with no hedge, valued at Pinnacle's price for the same line, best first. */
export function alonePlans(
  quotes: readonly NormalizedQuote[],
  offer: BonusOffer,
  bookId: string,
): AlonePlan[] {
  const fairOf = pinnacleFair(quotes);
  return shopLines(quotes, new Set([bookId]))
    .flatMap((line) => {
      const pinnacle = fairOf(line);
      if (!pinnacle || pinnacle.ageMinutes > SHARP_STALE_MINUTES) return [];
      return line.sides.flatMap((side, i): AlonePlan[] => {
        const use = side.offers[0];
        if (!use) return [];
        const chance = pinnacle.fair[i]!;
        const expected = expectedAlone(offer, use.netDecimal, chance);
        return [
          {
            market: line.market,
            side,
            use,
            chance,
            expected,
            ...outcomes(offer, use.netDecimal),
          },
        ];
      });
    })
    .sort((a, b) => b.expected - a.expected);
}

/** Whether a price meets an offer's minimum odds: +100 meets −200, −250 doesn't. */
export const meetsMinimum = (americanPrice: number, minimum: number | null): boolean =>
  minimum === null || americanToDecimal(americanPrice) >= americanToDecimal(minimum) - 1e-9;

export interface BonusForm {
  type: OfferType;
  amount: string;
  conversion: string;
  boost: string;
  book: string;
  /** Prices typed in for a book we have no live prices for. */
  price: string;
  hedgePrice: string;
  /** The offer book's normal price, before it was boosted. Used by `special` only. */
  regular: string;
  /** The longest favorite the offer allows, such as −200. */
  minOdds: string;
}

type SearchParams = Record<string, string | string[] | undefined>;

export function bonusForm(sp: SearchParams): BonusForm {
  const get = (key: string, fallback: string) => {
    const v = sp[key];
    return ((Array.isArray(v) ? v[0] : v) ?? fallback).trim().slice(0, 20);
  };
  const type = get("type", "bonus");
  const book = get("book", "draftkings");
  return {
    type: type in OFFER_TYPES ? (type as OfferType) : "bonus",
    amount: get("amount", "100"),
    conversion: get("conversion", "65"),
    boost: get("boost", "50"),
    book: SHOP_BOOKS.some((b) => b.id === book) ? book : "draftkings",
    price: get("price", ""),
    hedgePrice: get("hedgePrice", ""),
    regular: get("regular", ""),
    minOdds: get("minOdds", ""),
  };
}

export function parseOffer(form: BonusForm): Result<BonusOffer> {
  const amount = Number(form.amount.replace(/^\$/, ""));
  if (!(amount > 0 && amount <= 10_000))
    return { ok: false, error: "Amount: dollars, above 0 and at most 10,000." };
  const conversion = parsePercent(form.conversion);
  if (form.type === "refund" && conversion === null)
    return { ok: false, error: "Bonus bet value: a percentage between 0 and 100." };
  const boost = parsePercent(form.boost, 0, 300.000001);
  if (form.type === "boost" && boost === null)
    return { ok: false, error: "Boost: a percentage above 0 and at most 300." };
  return {
    ok: true,
    value: { type: form.type, amount, conversion: conversion ?? 0, boost: boost ?? 0 },
  };
}

/** The offer's minimum odds, or null when left empty. */
export function parseMinimum(form: BonusForm): Result<number | null> {
  if (!form.minOdds) return { ok: true, value: null };
  const value = parseAmerican(form.minOdds);
  return value === null
    ? { ok: false, error: "Minimum odds: American odds, such as −200 or +100." }
    : { ok: true, value };
}

export interface TypedPlan extends Hedge {
  /** Average profit with no hedge, at the fair chance the two normal prices imply. Null when it can't be told. */
  expected: number | null;
  chance: number | null;
}

/** The typed-in prices, or null when neither is filled in. */
export function typedPlan(form: BonusForm, offer: BonusOffer): Result<TypedPlan> | null {
  if (!form.price && !form.hedgePrice) return null;
  const a = parseAmerican(form.price);
  const b = parseAmerican(form.hedgePrice);
  if (a === null || b === null)
    return { ok: false, error: "Enter both prices as American odds, such as +240 and −280." };
  // A boosted price says nothing about the chance: that takes the normal price.
  const normal = offer.type === "special" ? parseAmerican(form.regular) : a;
  if (offer.type === "special" && form.regular && normal === null)
    return { ok: false, error: "Price before the boost: American odds, such as +150." };
  const implied = normal === null ? null : [normal, b].map(americanToImpliedProbability);
  const chance = implied && implied[0]! + implied[1]! > 1 ? devig(implied, "shin")[0]! : null;
  const decimal = americanToDecimal(a);
  return {
    ok: true,
    value: {
      ...hedge(offer, decimal, americanToDecimal(b)),
      chance,
      expected: chance === null ? null : expectedAlone(offer, decimal, chance),
    },
  };
}
