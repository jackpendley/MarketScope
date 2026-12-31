// MS-163: the best bet for each saved boost, from a JSON file of boosts and current prices.
//
//   ODDS_API_KEY=... pnpm --filter @marketscope/collector boosts --file /path/boosts.json --cap 40
//     [--yardage] [--hours 72]
//
// The file is an array; only id, book ("draftkings" or "fanduel") and percent are required. The fields are
// `boostSchema` in packages/shared/src/boosts.ts. Costs 3 credits for all game lines plus 1 per game and
// player market, and never more than --cap. It prints prices for the owner's own screen: never commit or
// publish its output. It writes nothing.

import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import {
  BOOST_BOOKS,
  BOOST_RULE,
  boostSchema,
  formatAmericanOdds,
  legText,
  rankBoosts,
  type Boost,
  type BoostBet,
} from "@marketscope/shared";
import { BOOST_HOURS, fetchBoostPrices } from "@marketscope/shared/boost-prices";
import { z } from "zod";
import { ConfigError, loadConfig, requireOddsApiKey } from "../config";
import { createTheOddsApiClient, ProviderError } from "../providers/the-odds-api/client";

const dollars = (x: number) => `${x < 0 ? "-" : ""}$${Math.abs(x).toFixed(2)}`;
const kickoff = (iso: string) =>
  new Date(iso).toLocaleString("en-US", {
    weekday: "short",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short", // this computer's own zone
  });

function describe(b: BoostBet, now: Date): string[] {
  const age = Math.max(0, Math.round((now.getTime() - Date.parse(b.pricedAt)) / 60_000));
  const legs = b.legs.map(
    (l) =>
      `${legText(l)} ${formatAmericanOdds(l.price)} (${l.awayTeam} @ ${l.homeTeam}, ${kickoff(l.kickoff)})`,
  );
  return [
    legs.join("\n     + "),
    `     ${formatAmericanOdds(b.price)} becomes ${formatAmericanOdds(b.boostedPrice)}; wins ${(100 * b.chance).toFixed(0)}% (estimate); ` +
      `average ${dollars(b.average)}; wins ${dollars(b.win)} or loses ${dollars(b.stake)}`,
    `     not worth it below ${formatAmericanOdds(b.worstPrice)}; price ${age} min old`,
  ];
}

const about = (b: Boost) =>
  `${BOOST_BOOKS[b.book].name} ${b.percent}% ${b.kind === "sgp" ? "same-game parlay" : b.kind}` +
  `${b.title ? ` "${b.title}"` : ""}, up to $${b.maxStake ?? `${BOOST_BOOKS[b.book].assumedMaxStake} (assumed)`}`;

async function main() {
  const { values: args } = parseArgs({
    // pnpm passes a "--" through.
    args: process.argv.slice(2).filter((a) => a !== "--"),
    options: {
      file: { type: "string" },
      cap: { type: "string" },
      hours: { type: "string", default: String(BOOST_HOURS) },
      yardage: { type: "boolean", default: false },
    },
  });
  const cap = Number(args.cap);
  const hours = Number(args.hours);
  if (!args.file || !(cap > 0) || !(hours > 0))
    throw new ConfigError("--file and --cap (credits) are required; --hours must be above 0");
  const parsed = z
    .array(boostSchema)
    .min(1)
    .safeParse(JSON.parse(readFileSync(args.file, "utf8")));
  if (!parsed.success) throw new ConfigError(`${args.file}:\n${z.prettifyError(parsed.error)}`);

  const config = loadConfig();
  const client = createTheOddsApiClient({
    apiKey: requireOddsApiKey(config),
    baseUrl: config.ODDS_API_BASE_URL,
    timeoutMs: config.HTTP_TIMEOUT_MS,
    maxAttempts: 1, // a retry could be charged twice
  });
  const prices = await fetchBoostPrices(client, parsed.data, {
    now: new Date(),
    cap,
    floor: config.MIN_CREDITS_REMAINING,
    yardage: args.yardage,
    hours,
  });
  const now = new Date();
  console.log(
    `${prices.legs.length} prices with a fair price, from ${prices.games} games. ` +
      `${prices.creditsUsed} credits used, ${prices.creditsRemaining ?? "unknown"} left.` +
      (prices.leftOut ? ` ${prices.leftOut} games left out by the cap.` : "") +
      (prices.failed ? ` ${prices.failed} requests failed: run it again.` : ""),
  );
  const print = (label: string, b: BoostBet) =>
    console.log(`  ${label} ${describe(b, now).join("\n")}`);
  for (const r of rankBoosts(parsed.data, prices.legs, now)) {
    console.log(`\n${about(r.boost)}`);
    if (r.reason) console.log(`  ${r.reason}`);
    if (r.best) print(r.status === "bet" ? "1." : "Closest:", r.best);
    r.next.forEach((b, i) => print(`${i + 2}.`, b));
  }
  console.log(
    `\nChances are Pinnacle's price without its margin, an estimate. Check the price in the app first, and check prices again after ${BOOST_RULE.stakeMinutes} minutes.`,
  );
}

main().catch((err: unknown) => {
  if (err instanceof ConfigError || err instanceof ProviderError) console.error(err.message);
  else console.error(err instanceof Error ? err.message.split("\n")[0] : "failed");
  process.exitCode = 1;
});
