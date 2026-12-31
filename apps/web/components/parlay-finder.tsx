import {
  BOOST_RULE,
  formatAmericanOdds,
  formatPoint,
  TESTED_BOOKS,
  type ParlayChoice,
  type ParlayLeg,
  type ParlayResult,
} from "@marketscope/shared";
import { GameAndTime } from "@/components/phone-short";
import { RefreshAt } from "@/components/refresh-at";
import { dollars, priceAge } from "@/lib/boosts-view";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";

const signed = (share: number) => `${share < 0 ? "−" : "+"}${Math.abs(100 * share).toFixed(1)}%`;
const bets = (n: number) => `${n} ${n === 1 ? "bet" : "bets"}`;
const COLUMNS = ["Price → boosted", "Chance", "Bet", "Wins / loses", "Swing", "Average"];
const WIDE: ReadonlySet<string> = new Set(["Price → boosted", "Wins / loses"]);

function legText(l: ParlayLeg): string {
  if (l.market === "totals") return `${l.selection === "OVER" ? "Over" : "Under"} ${l.point}`;
  const team = (l.selection === "HOME" ? l.homeTeam : l.awayTeam).split(" ").at(-1);
  return l.market === "h2h" ? `${team} to win` : `${team} ${formatPoint(l.point!, "spreads")}`;
}

/** Whether another number of bets would do better, in a sentence. */
export function fewerText({ best, choices, shorterIsBetter }: ParlayResult): string | null {
  if (!best) return null;
  if (shorterIsBetter)
    return `Fewer would be better: ${bets(shorterIsBetter.legs.length)} would average ${dollars(shorterIsBetter.average)}, but the offer needs more.`;
  const fewer = choices.filter((c) => c.allowed && c.legs.length < best.legs.length).at(-1);
  if (!fewer) return choices.length > 1 ? "Fewer bets wouldn't average more." : null;
  return `Fewer bets win more often but average less: ${bets(fewer.legs.length)} would win ${Math.round(100 * fewer.chance)}% of the time and average ${dollars(fewer.average)}.`;
}

/**
 * The best 1 to 4 bets in different games for one boost, from live prices already stored (MS-177, ADR-185).
 * Owner only: callers check first.
 */
export function ParlayChoices({
  result,
  name,
  book,
  now,
}: {
  result: ParlayResult;
  /** The boost, for screen readers. */
  name: string;
  book: string;
  now: Date;
}) {
  const { best, choices, reason, stale } = result;
  const rest = choices.filter((c) => c !== best);
  const oldest = Math.min(...choices.map((c) => Date.parse(c.pricedAt)));
  const text = fewerText(result);
  return (
    <div className="space-y-2">
      {reason && <p className="text-sm text-muted">{reason}</p>}
      {choices.length > 0 && (
        <RefreshAt at={new Date(oldest + BOOST_RULE.stakeMinutes * 60_000).toISOString()} />
      )}
      {!TESTED_BOOKS.has(book) && choices.length > 0 && (
        <p className="text-sm text-warn">
          Not proven yet: the check behind these numbers covered five other books.
        </p>
      )}
      {best && (
        <ChoiceTable
          caption={`Best parlay for ${name}`}
          choices={[best]}
          result={result}
          now={now}
        />
      )}
      {text && <p className="text-sm">{text}</p>}
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-accent">
            {best ? "Other numbers of bets" : "The closest"}
          </summary>
          <ChoiceTable
            caption={`Other numbers of bets for ${name}`}
            choices={rest}
            result={result}
            now={now}
          />
        </details>
      )}
      {stale > 0 && choices.length > 0 && (
        <p className="text-xs text-muted">
          {stale} {stale === 1 ? "price was" : "prices were"} left out: over{" "}
          {BOOST_RULE.stakeMinutes} minutes old.
        </p>
      )}
    </div>
  );
}

function ChoiceTable({
  caption,
  choices,
  result,
  now,
}: {
  caption: string;
  choices: ParlayChoice[];
  result: ParlayResult;
  now: Date;
}) {
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full min-w-[760px] table-fixed text-sm phone-cards">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="w-[36%] py-1 pr-3 font-medium sm:max-xl:w-[28%]">
              Bets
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
          {choices.map((c) => (
            <ChoiceRow key={c.legs.length} choice={c} best={c === result.best} now={now} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function ChoiceRow({
  choice: c,
  best,
  now,
}: {
  choice: ParlayChoice;
  best: boolean;
  now: Date;
}) {
  const zone = await viewerZone();
  const cell = "px-3 py-2 text-right tabular-nums sm:max-lg:px-2";
  return (
    <tr className={`border-t border-line/60 align-top ${c.allowed ? "" : "text-muted"}`}>
      <th scope="row" className="py-2 pr-3 text-left font-normal">
        <span className="block text-xs text-muted">
          {bets(c.legs.length)}
          {best && <span className="font-medium text-best"> · highest average</span>}
          {!c.allowed && " · fewer than the offer needs"}
        </span>
        {c.legs.map((l) => (
          <span key={l.eventId} className="mt-1 block">
            <span className="font-medium">{legText(l)}</span> {formatAmericanOdds(l.americanPrice)}
            <span className="block text-xs text-muted">
              <GameAndTime
                away={l.awayTeam}
                home={l.homeTeam}
                time={formatKickoff(l.kickoff, zone)}
              />
            </span>
            <span className="block text-xs text-muted">{signed(l.value)} without the boost</span>
          </span>
        ))}
        <span className="mt-1 block text-xs text-muted">
          {priceAge((now.getTime() - Date.parse(c.pricedAt)) / 60_000, "Prices")}
        </span>
      </th>
      <td data-label="Price → boosted" className={`${cell} sm:max-lg:text-xs`}>
        {formatAmericanOdds(c.price)} → {formatAmericanOdds(c.boostedPrice)}
      </td>
      <td data-label="Chance" className={cell}>
        {Math.round(100 * c.chance)}%
      </td>
      <td data-label="Bet" className={cell}>
        {dollars(c.stake)}
      </td>
      <td data-label="Wins / loses" className={`phone-2 ${cell} sm:max-lg:text-xs`}>
        {dollars(c.win)} / {dollars(-c.stake)}
      </td>
      <td data-label="Swing" className={cell}>
        ±{dollars(Math.round(c.swing))}
      </td>
      <td
        data-label="Average"
        className={`phone-key ${cell} font-semibold ${c.average >= 0 ? "text-best" : "text-warn"}`}
      >
        {dollars(c.average)}
        <span className="block text-xs font-normal text-muted">{signed(c.averageShare)}</span>
      </td>
    </tr>
  );
}

/** What the numbers rest on. Once a page is enough. */
export function ParlayNotes() {
  return (
    <p className="max-w-4xl text-xs text-subtle">
      Evidence for parlays: no claim. They are estimates from live prices. On 104 days of 2020–24,
      the best three bets with a 25% boost were predicted to average +17.2% and averaged +17.3% at
      Pinnacle&apos;s closing price (95% range +15.9% to +18.6%), nearly all of it from the boost.
      Most of them lose. Swing is how far one result usually lands from the average. Every bet is in
      a different game; a tie drops it from the parlay.
    </p>
  );
}
