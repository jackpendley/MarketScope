// MS-181: the best bet or parlay for each profit boost, from the live prices already stored. It costs no credits
// and only reads the database, so a screenshot sent in chat can be answered without the site or an API charge.
//
//   DATABASE_URL=... pnpm --filter @marketscope/collector parlays --file /path/boosts.json
//
// The file is an array of boosts (`boostSchema` in packages/shared/src/boosts.ts). Game lines only, 1 to 4 bets in
// different games. No two boosts get the same result. It prints prices for the owner's own screen: never commit or
// publish its output.

import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import { createDb, liveGames } from "@marketscope/db";
import {
  BOOST_BOOKS,
  BOOST_RULE,
  boostSchema,
  findParlaysForEach,
  formatAmericanOdds,
  formatPoint,
  liveLegs,
  type ParlayChoice,
  type ParlayLeg,
} from "@marketscope/shared";
import { z } from "zod";
import { ConfigError, loadConfig, requireDatabaseUrl } from "../config";

const dollars = (x: number) => `${x < 0 ? "-" : ""}$${Math.abs(x).toFixed(2)}`;

function legLine(l: ParlayLeg): string {
  const kickoff = new Date(l.kickoff).toLocaleString("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short", // this computer's own zone
  });
  const team = l.selection === "HOME" ? l.homeTeam : l.awayTeam;
  const bet =
    l.market === "totals"
      ? `${l.selection === "OVER" ? "Over" : "Under"} ${l.point}`
      : l.market === "h2h"
        ? `${team} to win`
        : `${team} ${formatPoint(l.point!, "spreads")}`;
  return `${bet} ${formatAmericanOdds(l.americanPrice)} (${l.awayTeam} @ ${l.homeTeam}, ${kickoff}; worth ${(100 * l.value).toFixed(1)}% without the boost)`;
}

function choiceLines(c: ParlayChoice, best: boolean, now: Date): string[] {
  const age = Math.max(0, Math.round((now.getTime() - Date.parse(c.pricedAt)) / 60_000));
  return [
    `  ${best ? "BEST" : "    "} ${c.legs.length} bet${c.legs.length > 1 ? "s" : ""}${c.allowed ? "" : " (fewer than the offer needs)"}: ` +
      `${formatAmericanOdds(c.price)} becomes ${formatAmericanOdds(c.boostedPrice)}; wins ${(100 * c.chance).toFixed(0)}% (estimate); ` +
      `average ${dollars(c.average)} on ${dollars(c.stake)}; wins ${dollars(c.win)} or loses ${dollars(c.stake)}; oldest price ${age} min`,
    ...c.legs.map((l) => `         ${legLine(l)}`),
  ];
}

async function main() {
  const { values: args } = parseArgs({
    args: process.argv.slice(2).filter((a) => a !== "--"), // pnpm passes a "--" through
    options: { file: { type: "string" } },
  });
  if (!args.file) throw new ConfigError("--file is required");
  const parsed = z
    .array(boostSchema)
    .min(1)
    .safeParse(JSON.parse(readFileSync(args.file, "utf8")));
  if (!parsed.success) throw new ConfigError(`${args.file}:\n${z.prettifyError(parsed.error)}`);

  const { db, close } = createDb(requireDatabaseUrl(loadConfig()));
  try {
    const now = new Date();
    const legs = liveLegs(await liveGames(db, now.toISOString()));
    console.log(`${legs.length} live prices with an estimate.`);
    const results = findParlaysForEach(parsed.data, legs, now);
    parsed.data.forEach((b, i) => {
      const r = results[i]!;
      console.log(
        `\n${BOOST_BOOKS[b.book].name} ${b.percent}% ${b.kind === "sgp" ? "same-game parlay" : b.kind}${b.title ? ` "${b.title}"` : ""}`,
      );
      if (r.reason) console.log(`  ${r.reason}`);
      for (const c of r.choices) console.log(choiceLines(c, c === r.best, now).join("\n"));
    });
    console.log(
      `\nChances are estimates. Check every price in the app first; after ${BOOST_RULE.stakeMinutes} minutes, run this again.`,
    );
  } finally {
    await close();
  }
}

main().catch((err: unknown) => {
  if (err instanceof ConfigError) console.error(err.message);
  else console.error(err instanceof Error ? err.message.split("\n")[0] : "failed");
  process.exitCode = 1;
});
