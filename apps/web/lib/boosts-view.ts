// The owner's saved profit boosts (MS-163, ADR-171): what a screenshot reading becomes, how a new reading
// updates a saved boost, and the words for its terms. Pure: the browser and the server both use it.

import {
  BOOST_BOOKS,
  BOOST_MARKETS,
  BOOST_RULE,
  boostSchema,
  EASTERN,
  formatAge,
  formatAmericanOdds,
  isExpired,
  isTimeZone,
  PROP_STATS,
  stakeOf,
  type Boost,
  type BoostBook,
  type BoostMarket,
} from "@marketscope/shared";
import { z } from "zod";
import { formatTimestamp } from "./time";

/** A boost still being checked by the reader. Only the book can be missing: nothing else is required. */
export type BoostDraft = Omit<Boost, "book"> & { book: BoostBook | null };
type Terms = Omit<Boost, "id" | "book">;

export const SKIP_REASONS = {
  other_sport: "not for the NFL",
  not_percent_boost: "not a percentage boost",
  no_fair_price: "a kind of bet this page has no fair price for",
  unreadable: "cut off or unreadable",
} as const;
export type SkipReason = keyof typeof SKIP_REASONS;

const text = (what: string) => z.string().describe(what);
const maybe = <T extends z.ZodType>(type: T, what: string) => type.nullable().describe(what);

/**
 * What Claude may answer about one screenshot. Every field is required and may be null, so a term that
 * isn't on the picture comes back as null and not as a guess. Limits are checked afterwards, in `toDrafts`.
 */
export const readingSchema = z.object({
  boosts: z.array(
    z.object({
      book: maybe(z.enum(["draftkings", "fanduel"]), "The app in the screenshot"),
      title: text("The offer's name exactly as printed"),
      kind: z
        .enum(["single", "parlay", "sgp"])
        .describe(
          "single: a single bet may use it. parlay: needs legs from different games. sgp: same-game parlay only",
        ),
      percent: z.number().describe("The boost in percent: 25 for a 25% boost"),
      maxStake: maybe(z.number(), "Largest bet it applies to, in dollars"),
      maxExtra: maybe(z.number(), "Most the boost may add to a win, in dollars"),
      minOdds: maybe(z.number(), "Minimum American odds of the whole bet, such as -200 or 150"),
      minLegs: maybe(z.number(), "Fewest legs of a parlay"),
      minLegOdds: maybe(z.number(), "Minimum American odds of each leg"),
      markets: z
        .array(z.enum(BOOST_MARKETS as [BoostMarket, ...BoostMarket[]]))
        .describe("The kinds of bet it is limited to. Empty when any bet qualifies"),
      games: z.array(z.string()).describe("Nicknames of teams whose games it is limited to"),
      teams: z.array(z.string()).describe("Nicknames of teams the bet itself must be on"),
      players: z.array(z.string()).describe("Players the bet must be on"),
      gameDay: maybe(z.string(), "The one day its games are played, as 2027-01-31"),
      expires: maybe(
        z.string(),
        "When it must be used by, on the reader's clock: 2027-01-31T13:00",
      ),
    }),
  ),
  skipped: z.array(
    z.object({
      title: text("The offer's name exactly as printed"),
      reason: z.enum(Object.keys(SKIP_REASONS) as [SkipReason, ...SkipReason[]]),
    }),
  ),
});
export type Reading = z.infer<typeof readingSchema>;

export interface ReadBoost {
  /** The same boost on another screenshot has the same key. */
  key: string;
  /** Tells apart identical boosts on one screenshot: 1, 2… */
  copy: number;
  /** What the picture showed. */
  read: BoostDraft;
  /** What is used: the reading plus any correction, now or on the saved boost. */
  terms: BoostDraft;
  saved: boolean;
}

// --- times ---------------------------------------------------------------------------------------

/** A moment as a clock in `zone` shows it: "2027-01-03T13:00". */
export const clockIn = (at: string | number, zone: string) =>
  new Date(at).toLocaleString("sv-SE", { timeZone: zone }).slice(0, 16).replace(" ", "T");

/** The moment a clock in `zone` shows "2027-01-03T13:00", or null when that isn't a time. */
export function fromClock(clock: string, zone: string): string | null {
  const wanted = /^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(clock) ? Date.parse(`${clock}Z`) : NaN;
  if (Number.isNaN(wanted)) return null;
  let at = wanted;
  // The second pass settles times near a daylight-saving change.
  for (let i = 0; i < 2; i++) at += wanted - Date.parse(`${clockIn(at, zone)}Z`);
  return new Date(at).toISOString();
}

// An offer's game day is an NFL date, which is Eastern wherever it is read.
const easternDay = (now: Date) => clockIn(now.getTime(), EASTERN).slice(0, 10);

/** Over for good: hidden from the list. A boost that ran out in the last day is still shown, as expired. */
export const isOver = (b: Boost, now: Date) =>
  isExpired(b, new Date(now.getTime() - 24 * 3_600_000)) ||
  (b.gameDay !== null && b.gameDay < easternDay(now));

// --- from a reading to boosts --------------------------------------------------------------------

const plain = (s: string) =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9%]+/g, " ")
    .trim();
const list = (items: readonly string[]) => items.map(plain).sort().join(",");

/** Leaves out the expiry, the day and the limits: another screenshot may show more or less of them. */
export function matchKey(b: BoostDraft, copy: number): string {
  const parts = [b.book, b.kind, b.percent, plain(b.title), list(b.markets), list(b.games)];
  return [...parts, list(b.teams), list(b.players), copy].join("|");
}

/** The reading as boosts. A value that breaks a rule is dropped, never repaired. */
export function toDrafts(reading: Reading, zone: string) {
  const drafts: { read: BoostDraft; copy: number }[] = [];
  const skipped = [...reading.skipped];
  const seen = new Map<string, number>();
  for (const { book, expires, title, ...rest } of reading.boosts) {
    const raw: Record<string, unknown> = {
      ...rest,
      title: title.slice(0, 200),
      expiresAt: expires && fromClock(expires, zone),
    };
    const valid = Object.fromEntries(
      Object.entries(raw).filter(
        ([k, v]) => boostSchema.shape[k as keyof Terms].safeParse(v).success,
      ),
    );
    const parsed = boostSchema.safeParse({ ...valid, id: "read", book: book ?? "draftkings" });
    if (!parsed.success) {
      skipped.push({ title, reason: "unreadable" });
      continue;
    }
    const read = { ...parsed.data, book };
    const same = matchKey(read, 1);
    const copy = (seen.get(same) ?? 0) + 1;
    seen.set(same, copy);
    drafts.push({ read, copy });
  }
  return { drafts, skipped };
}

const empty = (v: unknown) => v === null || v === "" || (Array.isArray(v) && v.length === 0);
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const FIELDS = Object.keys(boostSchema.shape).filter(
  (k) => k !== "id" && k !== "book",
) as (keyof Terms)[];

/**
 * A new reading of a saved boost. A term read the same way as last time keeps its current value, so a
 * correction survives; a different one is taken as news. A term this picture doesn't show stays, except a
 * date that has passed: the offer has been renewed.
 */
export function mergeReading(saved: { asRead: Boost; terms: Boost }, read: BoostDraft, now: Date) {
  const lapsed = isExpired(saved.terms, now) || isOver(saved.terms, now);
  const asRead: Record<string, unknown> = { ...saved.asRead };
  const terms: Record<string, unknown> = { ...saved.terms };
  for (const f of FIELDS) {
    if (empty(read[f])) {
      if (lapsed && (f === "expiresAt" || f === "gameDay")) asRead[f] = terms[f] = null;
      continue;
    }
    if (!same(read[f], saved.asRead[f])) terms[f] = read[f];
    asRead[f] = read[f];
  }
  return { asRead: asRead as Boost, terms: terms as Boost };
}

/** One boost seen on two screenshots: the second fills in what the first didn't show. */
export function fillGaps(first: ReadBoost, second: ReadBoost): ReadBoost {
  const fill = (a: BoostDraft, b: BoostDraft): BoostDraft => ({
    ...a,
    ...Object.fromEntries(FIELDS.filter((f) => empty(a[f])).map((f) => [f, b[f]])),
  });
  return {
    ...first,
    read: fill(first.read, second.read),
    terms: fill(first.terms, second.terms),
  };
}

// --- correcting one by hand ----------------------------------------------------------------------

export const MARKET_LABELS: Record<BoostMarket, string> = {
  moneyline: "Moneyline",
  spread: "Spread",
  total: "Total points",
  ...(Object.fromEntries(PROP_STATS.map((s) => [s.id, s.label])) as Record<
    (typeof PROP_STATS)[number]["id"],
    string
  >),
};
export const KIND_LABELS: Record<Boost["kind"], string> = {
  single: "Single bet",
  parlay: "Parlay",
  sgp: "Same-game parlay",
};
export const FIELD_LABELS = {
  book: "Book",
  percent: "Boost (%)",
  kind: "Kind of bet",
  maxStake: "Largest bet ($)",
  maxExtra: "Most it can add ($)",
  minOdds: "Minimum odds",
  minLegs: "Fewest legs",
  minLegOdds: "Minimum odds of each leg",
  markets: "Limited to these bets",
  games: "Limited to games of",
  teams: "Must be on these teams",
  players: "Must be on these players",
  gameDay: "Day of the games",
  expiresAt: "Use by",
} as const;

/**
 * The correction form, whose expiry is on the clock of its `zone` field. The title and anything the form doesn't have
 * stay as they were.
 */
export function parseBoostForm(
  form: FormData,
  current: BoostDraft,
): { boost: Boost } | { error: string } {
  const get = (name: string) => String(form.get(name) ?? "").trim();
  const number = (name: string) =>
    get(name) === "" ? null : Number(get(name).replace(/[$%,]/g, "").replace(/^[−–]/, "-"));
  const names = (name: string) =>
    get(name)
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  const expires = get("expiresAt");
  const zone = get("zone");
  const parsed = boostSchema.safeParse({
    ...current,
    book: get("book"),
    kind: get("kind"),
    percent: number("percent"),
    maxStake: number("maxStake"),
    maxExtra: number("maxExtra"),
    minOdds: number("minOdds"),
    minLegs: number("minLegs"),
    minLegOdds: number("minLegOdds"),
    markets: form.getAll("markets"),
    games: names("games"),
    teams: names("teams"),
    players: names("players"),
    gameDay: get("gameDay") || null,
    expiresAt:
      expires === ""
        ? null
        : (isTimeZone(zone) && fromClock(expires.slice(0, 16), zone)) || expires,
  });
  if (parsed.success) return { boost: parsed.data };
  const field = parsed.error.issues[0]!.path[0] as keyof typeof FIELD_LABELS;
  return { error: `Check “${FIELD_LABELS[field] ?? "the values"}”.` };
}

// --- words ---------------------------------------------------------------------------------------

const DAY = new Intl.DateTimeFormat("en-US", {
  timeZone: "UTC",
  weekday: "short",
  month: "short",
  day: "numeric",
});
export const dollars = (x: number) =>
  `${x < 0 ? "−" : ""}$${Math.abs(x).toFixed(Number.isInteger(x) ? 0 : 2)}`;

/** "Price 4m old", for one or several prices. */
export const priceAge = (minutes: number, noun = "Price") =>
  minutes < 1 ? `${noun} under 1m old` : `${noun} ${formatAge(minutes)} old`;

/** The offer's terms in reading order. `missing` marks what the picture didn't show. */
export function termsText(b: BoostDraft, zone: string): { text: string; missing?: true }[] {
  const parlay = b.kind !== "single";
  const words: { text: string; missing?: true }[] = [];
  const add = (value: string) => words.push({ text: value });
  const missing = (value: string) => words.push({ text: value, missing: true });

  if (!b.book) missing("Which book?");
  else if (b.maxStake === null) missing(`Bets up to ${dollars(stakeOf(b as Boost))} (assumed)`);
  else add(`Bets up to ${dollars(b.maxStake)}`);
  if (b.maxExtra !== null) add(`Adds at most ${dollars(b.maxExtra)}`);
  if (parlay) {
    if (b.minLegs === null) missing(`${BOOST_RULE.assumedLegs}+ legs (assumed)`);
    else add(`${b.minLegs}+ legs`);
    if (b.minLegOdds !== null) add(`Each leg ${formatAmericanOdds(b.minLegOdds)} or longer`);
  }
  if (b.minOdds === null) missing("Minimum odds not shown");
  else add(`Odds ${formatAmericanOdds(b.minOdds)} or longer`);
  add(b.markets.length ? b.markets.map((m) => MARKET_LABELS[m]).join(", ") : "Any kind of bet");
  if (b.games.length) add(`Games of ${b.games.join(", ")}`);
  if (b.teams.length) add(`On ${b.teams.join(", ")}`);
  if (b.players.length) add(`On ${b.players.join(", ")}`);
  if (b.gameDay) add(`Games on ${DAY.format(new Date(b.gameDay))}`);
  if (b.expiresAt) add(`Use by ${formatTimestamp(b.expiresAt, zone)}`);
  else missing("Expiry not shown");
  return words;
}

export const boostName = (b: BoostDraft) =>
  [
    b.book && BOOST_BOOKS[b.book].name,
    `${b.percent}%`,
    b.kind !== "single" && KIND_LABELS[b.kind].toLowerCase(),
    "boost",
  ]
    .filter(Boolean)
    .join(" ");
