// Player props in the owner's bet log (MS-142): which provider market each stat is, and Pinnacle's no-vig
// chance for one player's prop in a per-event answer. Pure, no I/O.

import { z } from "zod";
import { americanToImpliedProbability } from "./odds";

/**
 * `yesShare` is how much of Pinnacle's margin sits on "yes" for touchdowns, fitted on 2023–24 (ADR-143,
 * Addendum AR). Overs and unders split the margin evenly.
 */
export const PROP_STATS = [
  { id: "receptions", label: "Receptions", market: "player_receptions" },
  { id: "receiving_yards", label: "Receiving yards", market: "player_reception_yds" },
  { id: "rushing_yards", label: "Rushing yards", market: "player_rush_yds" },
  { id: "carries", label: "Rushing attempts", market: "player_rush_attempts" },
  { id: "passing_yards", label: "Passing yards", market: "player_pass_yds" },
  { id: "attempts", label: "Pass attempts", market: "player_pass_attempts" },
  { id: "completions", label: "Completions", market: "player_pass_completions" },
  { id: "passing_tds", label: "Passing touchdowns", market: "player_pass_tds" },
  { id: "anytime_td", label: "Anytime touchdown", market: "player_anytime_td", yesShare: 0.6098 },
  { id: "first_td", label: "First touchdown", market: "player_1st_td", yesShare: 0.39 },
] as const satisfies readonly { id: string; label: string; market: string; yesShare?: number }[];
export type PropStat = (typeof PROP_STATS)[number]["id"];
export type PropSide = "over" | "under" | "yes";

export const propStat = (id: string | null) => PROP_STATS.find((s) => s.id === id) ?? null;
/** Touchdown scorers have no line and one side to bet; everything else is over or under a line. */
export const isScorerProp = (id: string | null) => {
  const stat = propStat(id);
  return stat !== null && "yesShare" in stat;
};

/** "Kenneth Walker III (SEA)", "kenneth walker" → "kenneth walker". */
export function playerKey(name: string): string {
  return name
    .replace(/\([^)]*\)/g, " ")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z\s-]/g, "")
    .replace(/[\s-]+/g, " ")
    .trim()
    .replace(/ (jr|sr|ii|iii|iv|v)$/, "");
}

const answer = z.object({
  bookmakers: z.array(
    z.object({
      key: z.string(),
      markets: z.array(
        z.object({
          key: z.string(),
          outcomes: z.array(
            z.object({
              name: z.string(),
              description: z.string().optional(),
              price: z.number(),
              point: z.number().optional(),
            }),
          ),
        }),
      ),
    }),
  ),
});

export interface PropClose {
  /** Pinnacle's line: the bet's own if it is posted, otherwise the evenest one. Null for scorers. */
  line: number | null;
  /** The chance that the bet's side wins at that line, without the margin. */
  chance: number;
}

/** Pinnacle's price for one bet, or null if it doesn't post both sides for that player. */
export function pinnacleProp(
  payload: unknown,
  bet: { player: string; stat: string; side: PropSide; line: number | null },
): PropClose | null {
  const stat = propStat(bet.stat);
  const parsed = answer.safeParse(payload);
  if (!stat || !parsed.success) return null;
  const who = playerKey(bet.player);
  const outcomes = parsed.data.bookmakers
    .filter((b) => b.key === "pinnacle")
    .flatMap((b) => b.markets.filter((m) => m.key === stat.market))
    .flatMap((m) => m.outcomes)
    .filter((o) => playerKey(o.description ?? "") === who);
  const [one, two] = isScorerProp(bet.stat) ? ["Yes", "No"] : ["Over", "Under"];
  const share = "yesShare" in stat ? stat.yesShare : 0.5;

  const lines: { line: number | null; chance: number }[] = [];
  for (const a of outcomes.filter((o) => o.name === one)) {
    const b = outcomes.find((o) => o.name === two && o.point === a.point);
    if (!b) continue;
    const raw = americanToImpliedProbability(a.price);
    const margin = raw + americanToImpliedProbability(b.price) - 1;
    if (margin <= 0) continue;
    lines.push({ line: a.point ?? null, chance: raw - share * margin });
  }
  const best =
    lines.find((l) => l.line === bet.line) ??
    lines.sort((a, b) => Math.abs(a.chance - 0.5) - Math.abs(b.chance - 0.5))[0];
  if (!best) return null;
  return { line: best.line, chance: bet.side === "under" ? 1 - best.chance : best.chance };
}
