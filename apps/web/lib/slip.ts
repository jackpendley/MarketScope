// A same-game bet slip (MS-177, ADR-185): what a screenshot of one becomes, and the form that corrects it.
// Pure: the browser and the server both use it.

import {
  LIVE_BOOKS,
  playerKey,
  sameTeam,
  SLIP_BETS,
  type BoostGame,
  type ParlayLeg,
  type SlipBet,
} from "@marketscope/shared";
import type { LiveGameRow } from "@marketscope/db";
import { z } from "zod";

const BET_IDS = SLIP_BETS.map((b) => b.id) as [SlipBet, ...SlipBet[]];
/** Exchanges have no same-game slips. */
export const SLIP_BOOKS = LIVE_BOOKS.filter((b) => b.id !== "kalshi" && b.id !== "prophetx");
const BOOK_IDS = SLIP_BOOKS.map((b) => b.id) as [string, ...string[]];
export const MOST_LEGS = 12;

export const PLAYER_BETS: ReadonlySet<string> = new Set([
  "passing_yards",
  "receiving_yards",
  "rushing_yards",
  "anytime_td",
] satisfies SlipBet[]);
/** Bets on more or less than a number. */
export const OVER_BETS: ReadonlySet<string> = new Set([
  "total",
  "team_points",
  "passing_yards",
  "receiving_yards",
  "rushing_yards",
] satisfies SlipBet[]);

const maybe = <T extends z.ZodType>(type: T, what: string) => type.nullable().describe(what);

/** What Claude may answer about one slip. Every field is required, and null when the picture doesn't show it. */
export const slipReadingSchema = z.object({
  book: maybe(z.enum(BOOK_IDS), "The app in the screenshot"),
  sameGame: z.boolean().describe("Whether every bet is from one game"),
  teams: z.array(z.string()).describe("Nicknames of the game's two teams, as far as shown"),
  price: maybe(z.number(), "American odds of the whole slip, before any boost"),
  boostedPrice: maybe(z.number(), "American odds after a profit boost"),
  stake: maybe(z.number(), "Dollars bet"),
  legs: z.array(
    z.object({
      bet: z.enum([...BET_IDS, "other"]).describe("The kind of bet"),
      team: maybe(z.string(), "Nickname of the team the bet or its player is on"),
      player: maybe(z.string(), "The player's name as printed"),
      side: maybe(z.enum(["over", "under"]), "For totals and yards"),
      line: maybe(z.number(), "The spread or the number of points or yards"),
    }),
  ),
});
export type SlipReading = z.infer<typeof slipReadingSchema>;

const american = z
  .number()
  .int()
  .refine((x) => Math.abs(x) >= 100 && Math.abs(x) <= 1_000_000);

/** The corrected slip the owner sends to be judged. */
export const slipSchema = z.strictObject({
  book: z.enum(BOOK_IDS),
  /** The odds feed's id. */
  game: z.string().min(1).max(100),
  price: american,
  boostedPrice: american.nullable(),
  stake: z.number().positive().max(10_000),
  legs: z
    .array(
      z.strictObject({
        bet: z.enum([...BET_IDS, "other"]),
        team: z.enum(["home", "away"]).nullable(),
        player: z.string().min(2).max(60).nullable(),
        side: z.enum(["over", "under"]).nullable(),
        line: z.number().min(-1000).max(1000).multipleOf(0.5).nullable(),
      }),
    )
    .min(1)
    .max(MOST_LEGS),
});
export type Slip = z.infer<typeof slipSchema>;

/** The form's own state: numbers as typed. */
export interface SlipLegDraft {
  bet: SlipBet | "other";
  team: "home" | "away" | "";
  player: string;
  side: "over" | "under";
  line: string;
}
export interface SlipDraft {
  book: string;
  game: string;
  price: string;
  boostedPrice: string;
  stake: string;
  legs: SlipLegDraft[];
}
export const NEW_LEG: SlipLegDraft = {
  bet: "passing_yards",
  team: "",
  player: "",
  side: "over",
  line: "",
};
export const NEW_SLIP: SlipDraft = {
  book: "",
  game: "",
  price: "",
  boostedPrice: "",
  stake: "10",
  legs: [NEW_LEG, { ...NEW_LEG, bet: "receiving_yards" }],
};

/** A reading as the form's starting point. A team or game that isn't on the list is left for the reader. */
export function toSlipDraft(r: SlipReading, games: readonly BoostGame[]): SlipDraft {
  const named = [...r.teams, ...r.legs.flatMap((l) => l.team ?? [])];
  const has = (g: BoostGame, name: string) =>
    sameTeam(name, g.homeTeam) || sameTeam(name, g.awayTeam);
  const game = named.length > 0 ? games.find((g) => named.every((n) => has(g, n))) : undefined;
  const number = (x: number | null, signed = false) =>
    x === null ? "" : signed && x > 0 ? `+${x}` : String(x);
  return {
    book: r.book ?? "",
    game: game?.eventId ?? "",
    price: number(r.price, true),
    boostedPrice: number(r.boostedPrice, true),
    stake: number(r.stake) || NEW_SLIP.stake,
    legs: r.legs.slice(0, MOST_LEGS).map((l) => ({
      bet: l.bet,
      team: !l.team || !game ? "" : sameTeam(l.team, game.homeTeam) ? "home" : "away",
      player: (l.player ?? "").slice(0, 60),
      side: l.side ?? "over",
      line: number(l.line, l.bet === "spread"),
    })),
  };
}

/** The form as a slip, or the first thing to fix. */
export function parseSlip(d: SlipDraft): { slip: Slip } | { error: string } {
  const number = (s: string) => {
    const plain = s.trim().replace(/[$,]/g, "").replace(/^[−–]/, "-");
    return plain === "" ? null : Number(plain);
  };
  if (!d.book) return { error: "Choose the book." };
  if (!d.game) return { error: "Choose the game." };
  for (const [i, l] of d.legs.entries()) {
    const missing =
      PLAYER_BETS.has(l.bet) && l.player.trim().length < 2
        ? "player"
        : (l.bet === "moneyline" || l.bet === "spread" || l.bet === "team_points") && !l.team
          ? "team"
          : (OVER_BETS.has(l.bet) || l.bet === "spread") && number(l.line) === null
            ? "line"
            : null;
    if (missing) return { error: `Bet ${i + 1} needs its ${missing}.` };
  }
  const parsed = slipSchema.safeParse({
    book: d.book,
    game: d.game,
    price: number(d.price),
    boostedPrice: number(d.boostedPrice),
    stake: number(d.stake),
    // Only what the kind of bet uses: a leftover team or line must not change the answer.
    legs: d.legs.map((l) => ({
      bet: l.bet,
      team: PLAYER_BETS.has(l.bet) || l.bet === "total" ? null : l.team || null,
      player: PLAYER_BETS.has(l.bet) ? l.player.trim() : null,
      side: OVER_BETS.has(l.bet) ? l.side : null,
      line: OVER_BETS.has(l.bet) || l.bet === "spread" ? number(l.line) : null,
    })),
  });
  if (parsed.success) return { slip: parsed.data };
  const [field, leg] = parsed.error.issues[0]!.path;
  if (field === "legs")
    return { error: `Check bet ${Number(leg) + 1}: lines are whole or half numbers.` };
  const names: Record<string, string> = {
    price: "the slip's price: American odds, such as +350",
    boostedPrice: "the boosted price: American odds, such as +440",
    stake: "the bet: dollars, up to 10,000",
  };
  return { error: `Check ${names[String(field)] ?? "the values"}.` };
}

// --- live prices ---------------------------------------------------------------------------------

const older = (a: string, b: string) => (Date.parse(a) < Date.parse(b) ? a : b);
const BY_FEED = new Map(LIVE_BOOKS.map((b) => [b.feed, b.id]));

/** Every live price that has been valued, as a leg for the parlay finder. */
export function liveLegs(games: readonly LiveGameRow[]): ParlayLeg[] {
  return games.flatMap(({ quotes, ...g }) => {
    const game = {
      eventId: g.providerEventId,
      homeTeam: g.homeTeam,
      awayTeam: g.awayTeam,
      kickoff: g.kickoff,
    };
    return quotes.flatMap((q): ParlayLeg[] => {
      const bookId = BY_FEED.get(q.bookmakerKey);
      const { value, win, push, bookmakerUpdatedAt } = q;
      const sharp = quotes.find((x) => x.bookmakerKey === "pinnacle" && x.market === q.market);
      if (!bookId || value === undefined || win === undefined || push === undefined) return [];
      if (!bookmakerUpdatedAt || !sharp?.bookmakerUpdatedAt) return [];
      return [
        {
          ...game,
          bookId,
          market: q.market,
          selection: q.selection,
          point: q.point,
          americanPrice: q.americanPrice,
          value,
          win,
          push,
          pricedAt: older(bookmakerUpdatedAt, sharp.bookmakerUpdatedAt),
        },
      ];
    });
  });
}

/** The players with this name. More than one can't be told apart. */
export const namedPlayers = <T extends { name: string }>(players: readonly T[], name: string) =>
  players.filter((p) => playerKey(p.name) === playerKey(name));
