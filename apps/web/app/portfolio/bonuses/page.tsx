import { liveGames, listUserBooks, type GameRow } from "@marketscope/db";
import {
  findParlays,
  formatAge,
  formatAmericanOdds,
  formatPoint,
  meetsMinimum,
} from "@marketscope/shared";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { AppLink as Link } from "@/components/app-link";
import { BoostFinder } from "@/components/boost-finder";
import { DataUnavailable, Notice } from "@/components/data-states";
import { FilterForm } from "@/components/filter-form";
import { ParlayChoices, ParlayNotes } from "@/components/parlay-finder";
import { SlipCheck } from "@/components/slip-check";
import {
  alonePlans,
  bonusForm,
  bonusPlans,
  OFFER_TYPES,
  parseMinimum,
  parseOffer,
  typedPlan,
  type AlonePlan,
  type BonusForm,
  type BonusPlan,
  type TypedPlan,
} from "@/lib/bonus";
import { toNormalizedQuote } from "@/lib/game-data";
import { myBookIds } from "@/lib/my-books";
import { MAX_GAMES } from "@/lib/params";
import { isConnectionError } from "@/lib/server/api";
import { readerConfigured } from "@/lib/server/boost-reader";
import { BOOST_LIMITS, boostPage, pricesConfigured } from "@/lib/server/boosts";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { hasSyntheticData, loadGamesWithQuotes } from "@/lib/server/games";
import { currentOwnerId } from "@/lib/server/owner";
import { toGame } from "@/lib/server/slips";
import { SHOP_BOOKS, type ShopSide } from "@/lib/shop";
import { viewerZone } from "@/lib/server/zone";
import { liveLegs } from "@/lib/slip";
import { formatKickoff } from "@/lib/time";
import { RECHECK_MINUTES } from "@/lib/value-finder";

export const metadata: Metadata = { title: "Boost and Bonus Finder" };

const DAYS = 7; // most bonus bets expire within a week
const SHOWN = 15;
const SHOWN_ALONE = 10;
const FIELD = "mt-1 block rounded border border-line bg-canvas px-2 py-1 text-fg";
const dollars = (x: number) => `${x < 0 ? "−" : ""}$${Math.abs(x).toFixed(2)}`;

/** What the form doesn't ask about a boost. */
const NO_LIMITS = {
  ...{ id: "typed", title: "", kind: "single" as const, maxExtra: null, minLegs: null },
  ...{ minLegOdds: null, markets: [], games: [], teams: [], players: [] },
  ...{ gameDay: null, expiresAt: null },
};

type InGame<T> = T & { game: GameRow; ageMinutes: number };
type Plan = InGame<BonusPlan>;
type Alone = InGame<AlonePlan>;

function describe(p: Pick<Plan, "game" | "market">, side: ShopSide): string {
  const team = (side.selection === "HOME" ? p.game.homeTeam : p.game.awayTeam).split(" ").at(-1);
  if (p.market === "totals") return `${side.selection === "OVER" ? "Over" : "Under"} ${side.point}`;
  return p.market === "h2h" ? `${team} to win` : `${team} ${formatPoint(side.point!, "spreads")}`;
}

/**
 * The owner's profit boosts from screenshots (MS-163, ADR-171), then any one offer worked out by hand and
 * hedged across the owner's books, so the profit is fixed (MS-095, ADR-108).
 */
export default async function BonusesPage(props: PageProps<"/portfolio/bonuses">) {
  await connection();
  const form = bonusForm(await props.searchParams);
  const now = new Date();
  let data;
  try {
    const db = getDb();
    const owner = await currentOwnerId();
    if (owner) {
      const [marked, games, boosts, live] = await Promise.all([
        listUserBooks(db, owner),
        loadGamesWithQuotes(db, {
          from: now.toISOString(),
          to: new Date(now.getTime() + DAYS * 24 * 3_600_000).toISOString(),
          limit: MAX_GAMES,
        }),
        boostPage(db, owner, now),
        liveGames(db, now.toISOString()),
      ]);
      data = { mine: new Set(myBookIds(marked)), games, boosts, live };
    }
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  if (!data) notFound();
  const { mine, games, boosts, live } = data;
  const legs = liveLegs(live);

  const offer = parseOffer(form);
  const minimum = parseMinimum(form);
  const error = !offer.ok ? offer.error : !minimum.ok ? minimum.error : null;
  const plans: Plan[] = [];
  const alone: Alone[] = [];
  // A boosted price belongs to one named bet, which only the typed prices can describe.
  if (offer.ok && minimum.ok && form.type !== "special") {
    for (const { game, quotes } of games) {
      const newest = quotes.reduce((max, x) => (x.observedAt > max ? x.observedAt : max), "");
      const ageMinutes = (now.getTime() - Date.parse(newest)) / 60_000;
      const normalized = quotes.map((x) => toNormalizedQuote(game, x));
      const inGame = <T extends BonusPlan | AlonePlan>(found: T[]) =>
        found
          .filter((p) => meetsMinimum(p.use.americanPrice, minimum.value))
          .map((p) => ({ ...p, game, ageMinutes }));
      plans.push(...inGame(bonusPlans(normalized, offer.value, form.book, mine)));
      alone.push(...inGame(alonePlans(normalized, offer.value, form.book)));
    }
    plans.sort((a, b) => b.profit - a.profit);
    alone.sort((a, b) => b.expected - a.expected);
  }
  const typed = offer.ok ? typedPlan(form, offer.value) : null;
  const oldest = Math.max(0, ...[...plans, ...alone].map((p) => p.ageMinutes));

  return (
    <div className="space-y-5 max-sm:space-y-4">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Boost and Bonus Finder</h1>
        <p className="max-w-3xl text-sm text-muted">
          Where a boost, bonus bet or sign-up offer is worth the most. Only your account can see
          this page.
        </p>
      </div>

      {hasSyntheticData(games) && (
        <Notice tone="warn" title="Synthetic data: not real odds.">
          This database contains generated demo history for development and testing.
        </Notice>
      )}

      <BoostFinder
        boosts={boosts.boosts}
        legs={boosts.legs}
        live={legs}
        checkedAt={boosts.checkedAt}
        now={now}
        reads={{
          ready: readerConfigured(),
          left: Math.max(0, BOOST_LIMITS.readsPerMonth - boosts.usage.reads),
        }}
        prices={{
          ready: pricesConfigured(),
          left: Math.max(0, BOOST_LIMITS.creditsPerMonth - boosts.usage.credits),
        }}
      />

      <SlipCheck
        games={live.map(toGame)}
        reads={readerConfigured()}
        creditsLeft={Math.max(0, BOOST_LIMITS.creditsPerMonth - boosts.usage.credits)}
      />

      <div>
        <h2 className="font-medium">One offer, worked out by hand</h2>
        <p className="max-w-3xl text-sm text-muted">
          Hedge it at another of{" "}
          <Link href="/account#my-books" className="underline">
            your books
          </Link>{" "}
          for the same profit whichever side wins, or leave it unhedged for a higher average and a
          real chance of losing.
        </p>
      </div>

      <OfferForm form={form} />

      {error ? (
        <Notice tone="warn" title={error} />
      ) : (
        <>
          {typed && (
            <section aria-labelledby="typed" className="space-y-1">
              <h2 id="typed" className="font-medium">
                With your prices
              </h2>
              {typed.ok ? <TypedResult plan={typed.value} /> : <p>{typed.error}</p>}
            </section>
          )}
          {form.type === "special" ? (
            !typed && (
              <Notice title="Type in three prices.">
                The boosted price, the same bet&apos;s price before the boost, and the other
                side&apos;s price. This works for props too. A parlay can&apos;t be valued this way.
              </Notice>
            )
          ) : (
            <>
              {oldest > RECHECK_MINUTES && (
                <Notice tone="warn" title={`These prices are up to ${formatAge(oldest)} old.`}>
                  Look up the prices in the apps and type them in above before using them. To hedge,
                  place neither bet until both prices are on screen.
                </Notice>
              )}
              <section aria-labelledby="plans" className="space-y-2">
                <h2 id="plans" className="font-medium">
                  Hedged: the same profit either way
                </h2>
                {plans.length === 0 ? (
                  <Notice title="No matching pair of prices.">
                    This needs the offer&apos;s book and another of your books on opposite sides of
                    the same line in the next {DAYS} days. Mark more books as registered, or type in
                    prices above.
                  </Notice>
                ) : (
                  <PlanTable plans={plans.slice(0, SHOWN)} />
                )}
              </section>
              <section aria-labelledby="alone" className="space-y-2">
                <h2 id="alone" className="font-medium">
                  Not hedged: the highest average, an estimate
                </h2>
                {alone.length === 0 ? (
                  <Notice title="Nothing to compare.">
                    This needs a price at the offer&apos;s book and Pinnacle&apos;s price for the
                    same line, both from the newest snapshot.
                  </Notice>
                ) : (
                  <AloneTable plans={alone.slice(0, SHOWN_ALONE)} />
                )}
              </section>
              {form.type === "boost" && offer.ok && minimum.ok && (
                <section aria-labelledby="parlay" className="space-y-2">
                  <h2 id="parlay" className="font-medium">
                    As a parlay: the best 1 to 4 bets in different games
                  </h2>
                  <div className="rounded-lg border border-line bg-surface p-3">
                    <ParlayChoices
                      name="this offer"
                      book={form.book}
                      now={now}
                      result={findParlays(
                        {
                          ...NO_LIMITS,
                          book: form.book,
                          percent: 100 * offer.value.boost,
                          maxStake: offer.value.amount,
                          minOdds: minimum.value,
                        },
                        legs,
                        now,
                      )}
                    />
                  </div>
                  <ParlayNotes />
                </section>
              )}
            </>
          )}
        </>
      )}

      <p className="max-w-4xl text-xs text-subtle">
        The profit is fixed only if both bets are accepted at these prices and both books settle the
        game the same way. A tie or a push breaks it: on whole-number lines, a pushed bonus bet may
        not be returned. Check the offer&apos;s minimum odds, expiry and maximum stake. Underdogs
        keep more of a bonus bet but need a larger hedge. Exchange prices are after fees. Averages
        use Pinnacle&apos;s price without its margin as the chance of winning, ignore pushes, and
        say nothing about any one bet.
      </p>
    </div>
  );
}

function OfferForm({ form }: { form: BonusForm }) {
  return (
    <FilterForm
      action="/portfolio/bonuses"
      className="space-y-3 rounded-lg border border-line bg-surface px-4 py-3 text-sm max-sm:p-3"
    >
      <div className="flex flex-wrap items-end gap-x-5 gap-y-3 max-sm:grid max-sm:grid-cols-2 max-sm:gap-x-3">
        <label className="text-xs text-muted max-sm:col-span-2">
          Offer
          <select
            key={form.type}
            name="type"
            defaultValue={form.type}
            className={`${FIELD} text-sm max-sm:w-full`}
          >
            {Object.entries(OFFER_TYPES).map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-muted">
          Offer&apos;s book
          <select
            key={form.book}
            name="book"
            defaultValue={form.book}
            className={`${FIELD} text-sm max-sm:w-full`}
          >
            {SHOP_BOOKS.map((b) => (
              <option key={b.id} value={b.id}>
                {b.displayName}
              </option>
            ))}
          </select>
        </label>
        <NumberField name="amount" label="Amount ($)" value={form.amount} />
        <NumberField name="conversion" label="Refund worth (%)" value={form.conversion} />
        <NumberField name="boost" label="Boost (%)" value={form.boost} />
        <NumberField name="minOdds" label="Minimum odds (optional)" value={form.minOdds} />
      </div>
      <div className="flex flex-wrap items-end gap-x-5 gap-y-3 max-sm:grid max-sm:grid-cols-2 max-sm:gap-x-3">
        <NumberField name="price" label="Offer's price (optional)" value={form.price} />
        <NumberField name="hedgePrice" label="Other side's price" value={form.hedgePrice} />
        <NumberField name="regular" label="Price before the boost" value={form.regular} />
        <button
          type="submit"
          className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90 phone-button max-sm:col-span-2"
        >
          Calculate
        </button>
      </div>
      <p className="text-xs text-muted">
        We have no prices for bet365, Desert Diamond or BetCris: type both prices in for those.
        &ldquo;Refund worth&rdquo;, &ldquo;Boost&rdquo; and &ldquo;Price before the boost&rdquo;
        apply only to those offer types.
      </p>
    </FilterForm>
  );
}

function NumberField({ name, label, value }: { name: string; label: string; value: string }) {
  return (
    <label className="text-xs text-muted">
      {label}
      <input
        key={value}
        name={name}
        defaultValue={value}
        autoComplete="off"
        // Prices need a minus sign, which the iPhone's number pad does not have.
        inputMode={/price|regular|odds/i.test(name) ? undefined : "decimal"}
        className={`${FIELD} w-28 text-sm tabular-nums max-sm:w-full`}
      />
    </label>
  );
}

function TypedResult({ plan }: { plan: TypedPlan }) {
  return (
    <div className="space-y-1 text-sm">
      <p>
        Hedged: bet <strong className="tabular-nums">{dollars(plan.hedgeStake)}</strong> on the
        other side. {plan.profit >= 0 ? "Profit" : "Result"} either way:{" "}
        <strong className={`tabular-nums ${plan.profit >= 0 ? "text-best" : "text-warn"}`}>
          {dollars(plan.profit)}
        </strong>
        .
      </p>
      <p>
        {plan.expected === null || plan.chance === null ? (
          "Not hedged: enter both sides' normal prices from the same book to estimate the average."
        ) : (
          <>
            Not hedged: an average of{" "}
            <strong className={`tabular-nums ${plan.expected >= 0 ? "text-best" : "text-warn"}`}>
              {dollars(plan.expected)}
            </strong>
            , if it wins {Math.round(100 * plan.chance)}% of the time. That chance is an estimate
            from the two normal prices.
          </>
        )}
      </p>
    </div>
  );
}

async function AloneTable({ plans }: { plans: Alone[] }) {
  const zone = await viewerZone();
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full min-w-[720px] text-sm phone-cards">
        <caption className="sr-only">The offer with no hedge, highest average profit first</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Game
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Use the offer on
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Chance
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              If it wins / loses
            </th>
            <th scope="col" className="px-4 py-2 text-right font-medium">
              Average
            </th>
          </tr>
        </thead>
        <tbody>
          {plans.map((p) => (
            <tr
              key={`${p.game.id}|${p.market}|${p.side.selection}|${p.side.point}`}
              className="border-t border-line/60 align-top"
            >
              <th scope="row" className="px-4 py-2 text-left font-normal">
                {p.game.awayTeam} @ {p.game.homeTeam}
                <span className="block text-xs text-muted">
                  {formatKickoff(p.game.commenceTime, zone)}
                </span>
              </th>
              <td data-label="Use the offer on" className="whitespace-nowrap px-3 py-2">
                {describe(p, p.side)}
                <span className="block text-xs text-muted">
                  {formatAmericanOdds(p.use.americanPrice)} {p.use.bookName}
                </span>
              </td>
              <td data-label="Chance" className="px-3 py-2 text-right tabular-nums">
                {Math.round(100 * p.chance)}%
              </td>
              <td data-label="If it wins / loses" className="px-3 py-2 text-right tabular-nums">
                {dollars(p.win)} / {dollars(p.lose)}
              </td>
              <td
                data-label="Average"
                className={`phone-key px-4 py-2 text-right font-semibold tabular-nums ${p.expected >= 0 ? "text-best" : "text-warn"}`}
              >
                {dollars(p.expected)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

async function PlanTable({ plans }: { plans: Plan[] }) {
  const zone = await viewerZone();
  return (
    <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
      <table className="w-full min-w-[720px] text-sm phone-cards">
        <caption className="sr-only">Ways to use the offer, most profit first</caption>
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="px-4 py-2 font-medium">
              Game
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Use the offer on
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              Bet the other side
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">
              Other side&apos;s stake
            </th>
            <th scope="col" className="px-4 py-2 text-right font-medium">
              Profit either way
            </th>
          </tr>
        </thead>
        <tbody>
          {plans.map((p) => (
            <tr
              key={`${p.game.id}|${p.market}|${p.side.selection}|${p.side.point}`}
              className="border-t border-line/60 align-top"
            >
              <th scope="row" className="px-4 py-2 text-left font-normal">
                {p.game.awayTeam} @ {p.game.homeTeam}
                <span className="block text-xs text-muted">
                  {formatKickoff(p.game.commenceTime, zone)}
                </span>
              </th>
              <td data-label="Use the offer on" className="whitespace-nowrap px-3 py-2">
                {describe(p, p.side)}
                <span className="block text-xs text-muted">
                  {formatAmericanOdds(p.use.americanPrice)} {p.use.bookName}
                </span>
              </td>
              <td data-label="Bet the other side" className="whitespace-nowrap px-3 py-2">
                {describe(p, p.other)}
                <span className="block text-xs text-muted">
                  {formatAmericanOdds(p.against.americanPrice)} {p.against.bookName}
                </span>
              </td>
              <td data-label="Other side’s stake" className="px-3 py-2 text-right tabular-nums">
                {dollars(p.hedgeStake)}
              </td>
              <td
                data-label="Profit"
                className={`phone-key px-4 py-2 text-right font-semibold tabular-nums ${p.profit >= 0 ? "text-best" : "text-warn"}`}
              >
                {dollars(p.profit)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
