import {
  BOOST_RULE,
  findParlays,
  findParlaysForEach,
  formatAmericanOdds,
  legText,
  LINE_MARKETS,
  rankBoosts,
  slotOf,
  type Boost,
  type BoostBet,
  type BoostLeg,
  type BoostResult,
  type ParlayLeg,
  type ParlayResult,
} from "@marketscope/shared";
import { correctBoost, removeBoost } from "@/app/portfolio/bonuses/actions";
import { AppLink as Link } from "@/components/app-link";
import { GameAndTime } from "@/components/phone-short";
import { BoostScreenshots } from "@/components/boost-screenshots";
import { BoostTerms } from "@/components/boost-terms";
import { CheckPrices } from "@/components/check-prices";
import { Notice } from "@/components/data-states";
import { ParlayChoices, ParlayNotes } from "@/components/parlay-finder";
import { RefreshAt } from "@/components/refresh-at";
import { dollars, priceAge } from "@/lib/boosts-view";
import { EVIDENCE_LEVELS } from "@/lib/evidence";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";

const minutesOld = (b: BoostBet, now: Date) => (now.getTime() - Date.parse(b.pricedAt)) / 60_000;
const tooOld = (b: BoostBet, now: Date) => minutesOld(b, now) > BOOST_RULE.stakeMinutes;
const betKey = (b: BoostBet) => b.legs.map((l) => `${l.eventId}|${legText(l)}`).join("+");

/** The owner's profit boosts and the best bet for each (MS-163, ADR-171). Callers check the owner first. */
export function BoostFinder({
  boosts,
  legs,
  live,
  checkedAt,
  now,
  reads,
  prices,
}: {
  boosts: Boost[];
  legs: BoostLeg[];
  /** Live prices already stored, for parlays. */
  live: ParlayLeg[];
  checkedAt: string | null;
  now: Date;
  /** Whether each service is set up, and what is left of its month. */
  reads: { ready: boolean; left: number };
  prices: { ready: boolean; left: number };
}) {
  const results = rankBoosts(boosts, legs, now);
  const parlays = parlaysFor(boosts, results, live, now);
  const shown = results.flatMap((r) => [...(r.best ? [r.best] : []), ...r.next]);
  const fresh = shown.filter((b) => !tooOld(b, now));
  const nextStale = Math.min(...fresh.map((b) => Date.parse(b.pricedAt)));

  return (
    <section aria-labelledby="boosts" className="space-y-3">
      <div>
        <h2 id="boosts" className="font-medium">
          Your profit boosts
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          Add screenshots of the DraftKings and FanDuel promotions pages. Each boost gets the bet
          with the highest average profit, and no two boosts get the same bet. NFL only.
        </p>
      </div>

      {reads.ready ? (
        <>
          <BoostScreenshots />
          <p className="text-xs text-muted">
            {reads.left} screenshots left this month. Claude reads them, and they aren&apos;t stored
            here.
          </p>
        </>
      ) : (
        <Notice title="Reading screenshots isn't set up here yet.">
          Send them in chat with Claude instead. Everything else on this page works.
        </Notice>
      )}

      {boosts.length > 0 && (
        <>
          {prices.ready ? (
            <CheckPrices creditsLeft={prices.left} />
          ) : (
            <Notice title="Checking prices isn't set up here yet.">
              Ask for the best bets in chat with Claude instead.
            </Notice>
          )}
          {shown.length > fresh.length && (
            <Notice
              tone="warn"
              title={`${fresh.length ? "Some" : "These"} prices are over ${BOOST_RULE.stakeMinutes} minutes old.`}
            >
              Stakes and profits are hidden for them until you check prices again.
            </Notice>
          )}
          {fresh.length > 0 && (
            <RefreshAt at={new Date(nextStale + BOOST_RULE.stakeMinutes * 60_000).toISOString()} />
          )}
          <ul className="space-y-3">
            {results.map((r) => (
              <li key={r.boost.id} className="rounded-lg border border-line bg-surface p-3">
                <div className="flex items-start justify-between gap-3">
                  <BoostTerms boost={r.boost} save={correctBoost}>
                    <input type="hidden" name="id" value={r.boost.id} />
                  </BoostTerms>
                  <form action={removeBoost}>
                    <input type="hidden" name="id" value={r.boost.id} />
                    <button
                      type="submit"
                      aria-label={`Remove ${r.boost.title || "this boost"}`}
                      className="text-xs text-muted underline hover:text-fg max-sm:min-h-11 max-sm:px-2"
                    >
                      Remove
                    </button>
                  </form>
                </div>
                <Bets
                  result={r}
                  parlay={parlays.get(r.boost.id)}
                  now={now}
                  checked={checkedAt !== null}
                />
              </li>
            ))}
          </ul>
          <p className="max-w-4xl text-xs text-subtle">
            Evidence: {EVIDENCE_LEVELS[1].label.toLowerCase()}. The chance is an estimate:
            Pinnacle&apos;s price for the same line without its margin. On 2023–24 prices, touchdown
            bets chosen this way scored 4% less often than that, so touchdown chances are lowered by
            4%; other bets haven&apos;t been checked.{" "}
            <Link href="/research" className="underline">
              Research
            </Link>{" "}
            explains the levels. Most of these bets lose: the average only shows over many boosts.
            Make sure the app has the same line and a price no worse than &ldquo;Worst price&rdquo;.
          </p>
          {parlays.size > 0 && <ParlayNotes />}
        </>
      )}
    </section>
  );
}

/** The live parlays for every boost that can go on game lines. Parlay boosts don't share a result with others. */
function parlaysFor(
  boosts: readonly Boost[],
  results: readonly BoostResult[],
  live: readonly ParlayLeg[],
  now: Date,
): Map<string, ParlayResult> {
  const able = boosts.filter(
    (b) =>
      b.players.length === 0 &&
      (b.markets.length === 0 || b.markets.some((m) => m in LINE_MARKETS)),
  );
  const only = able.filter((b) => b.kind === "parlay");
  const taken = results.flatMap((r) =>
    r.boost.kind === "single" && r.status === "bet" ? r.best!.legs.map(slotOf) : [],
  );
  const found = findParlaysForEach(only, live, now, taken);
  return new Map([
    ...only.map((b, i) => [b.id, found[i]!] as const),
    ...able
      .filter((b) => b.kind === "single")
      .map((b) => [b.id, findParlays(b, live, now)] as const)
      .filter(([, r]) => r.best),
  ]);
}

/** A boost's best single bet or, for a parlay boost, its best parlay from live prices first. */
function Bets({
  result,
  parlay,
  now,
  checked,
}: {
  result: BoostResult;
  parlay: ParlayResult | undefined;
  now: Date;
  checked: boolean;
}) {
  const { boost } = result;
  const answer = <CheckedBets result={result} now={now} checked={checked} />;
  if (!parlay || result.status === "expired") return answer;
  const choices = (
    <ParlayChoices result={parlay} name={boost.title || "this boost"} book={boost.book} now={now} />
  );
  if (boost.kind === "single")
    return (
      <>
        {answer}
        <details className="mt-2">
          <summary className="cursor-pointer text-sm text-accent">
            If the offer allows parlays
          </summary>
          <div className="mt-2">{choices}</div>
        </details>
      </>
    );
  return (
    <div className="mt-2">
      {choices}
      {parlay.best && result.best ? (
        <details className="mt-2">
          <summary className="cursor-pointer text-sm text-accent">
            With touchdown scorers too, from your last price check
            {result.status === "bet" && `: averages ${dollars(result.best.average)}`}
          </summary>
          {answer}
        </details>
      ) : (
        !parlay.best && answer
      )}
    </div>
  );
}

function CheckedBets({
  result,
  now,
  checked,
}: {
  result: BoostResult;
  now: Date;
  checked: boolean;
}) {
  const { boost, status, reason, best, next } = result;
  if (!checked && status === "none")
    return <p className="mt-2 text-sm text-muted">Check prices to see its best bet.</p>;
  const bets = [...(best ? [best] : []), ...next];
  const isLine = (l: BoostLeg) => l.market in LINE_MARKETS;
  // The price feed doesn't say which team a player is on.
  const checkTeam = boost.teams.length > 0 && bets.some((b) => b.legs.some((l) => !isLine(l)));
  return (
    <div className="mt-2 space-y-2">
      {reason && <p className="text-sm text-muted">{reason}</p>}
      {checkTeam && (
        <p className="text-sm text-warn">
          Check that the player is on the {boost.teams.join(" or ")}: the price feed doesn&apos;t
          say.
        </p>
      )}
      {best && (
        <BetTable
          title={status === "bet" ? "Best bet" : "Closest bet"}
          caption={`${status === "bet" ? "Best" : "Closest"} bet for ${boost.title || "this boost"}`}
          bets={[best]}
          now={now}
        />
      )}
      {next.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-accent">
            The next {next.length === 1 ? "one" : next.length}
          </summary>
          <BetTable
            title="Bet"
            caption={`Next bets for ${boost.title || "this boost"}, highest average profit first`}
            bets={next}
            now={now}
          />
        </details>
      )}
    </div>
  );
}

/** The two columns with a pair of numbers, which need more than an equal share of a narrow table. */
const WIDE: ReadonlySet<string> = new Set(["Price → boosted", "Wins / loses"]);
const COLUMNS = ["Price → boosted", "Chance", "Bet", "Wins / loses", "Worst price", "Average"];

function BetTable({
  title,
  caption,
  bets,
  now,
}: {
  title: string;
  caption: string;
  bets: BoostBet[];
  now: Date;
}) {
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[760px] table-fixed text-sm phone-cards">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="w-[36%] py-1 pr-3 font-medium sm:max-xl:w-[28%]">
              {title}
            </th>
            {COLUMNS.map((h) => (
              <th
                key={h}
                scope="col"
                className={`px-3 py-1 text-right font-medium ${WIDE.has(h) ? "sm:w-[7.5rem] lg:w-[9.75rem] xl:w-44" : ""}`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {bets.map((b) => (
            <BetRow key={betKey(b)} bet={b} now={now} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function BetRow({ bet, now }: { bet: BoostBet; now: Date }) {
  const zone = await viewerZone();
  const old = tooOld(bet, now);
  const cell = "px-3 py-2 text-right tabular-nums";
  return (
    <tr className="border-t border-line/60 align-top">
      <th scope="row" className="py-2 pr-3 text-left font-normal">
        {bet.legs.map((l) => (
          <span key={legText(l)} className="block">
            <span className="font-medium">{legText(l)}</span>
            {bet.legs.length > 1 && ` ${formatAmericanOdds(l.price)}`}
            <span className="block text-xs text-muted">
              <GameAndTime
                away={l.awayTeam}
                home={l.homeTeam}
                time={formatKickoff(l.kickoff, zone)}
              />
            </span>
          </span>
        ))}
        <span className={`block text-xs ${old ? "text-warn" : "text-muted"}`}>
          {priceAge(minutesOld(bet, now))}
        </span>
      </th>
      <td data-label="Price → boosted" className={`${cell} sm:max-lg:text-xs`}>
        {formatAmericanOdds(bet.price)} → {formatAmericanOdds(bet.boostedPrice)}
      </td>
      <td data-label="Chance" className={cell}>
        {Math.round(100 * bet.chance)}%
      </td>
      <td data-label="Bet" className={cell}>
        {old ? "–" : dollars(bet.stake)}
      </td>
      <td data-label="Wins / loses" className={`phone-2 ${cell} sm:max-lg:text-xs`}>
        {old ? "–" : `${dollars(bet.win)} / ${dollars(-bet.stake)}`}
      </td>
      <td data-label="Worst price" className={cell}>
        {formatAmericanOdds(bet.worstPrice)}
      </td>
      <td
        data-label="Average"
        className={`phone-key ${cell} font-semibold ${old ? "" : bet.average >= 0 ? "text-best" : "text-warn"}`}
      >
        {old ? "–" : dollars(bet.average)}
      </td>
    </tr>
  );
}
