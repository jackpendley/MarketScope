import type { Metadata } from "next";
import { PhoneIntro } from "@/components/phone-intro";
import { AppLink as Link } from "@/components/app-link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { listGamesBetween, listLastPinnacle, listUserBets, listUserBooks } from "@marketscope/db";
import {
  formatAmericanOdds,
  formatPoint,
  MY_BOOK_OPTIONS,
  PROP_STATS,
  propStat,
} from "@marketscope/shared";
import { DataUnavailable } from "@/components/data-states";
import { SaveForm } from "@/components/save-form";
import {
  BET_TYPES,
  gradeBet,
  groupTotals,
  PROP_RESULTS,
  totals,
  type BetTotals,
  type GradedBet,
} from "@/lib/bets-view";
import { myBookIds } from "@/lib/my-books";
import { signed, STRATEGIES, strategyInfo } from "@/lib/portfolio-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { currentOwnerId } from "@/lib/server/owner";
import { viewerZone } from "@/lib/server/zone";
import { formatKickoff } from "@/lib/time";
import { addBet, removeBet, savePropResult } from "./actions";
import { bettingWindow } from "./window";

export const metadata: Metadata = { title: "My Bets" };

const FIELD = "mt-1 block w-full rounded border border-line bg-canvas px-2 py-1 text-fg";
const HEADING = "text-sm font-medium uppercase tracking-wide text-muted";
const bookName = (id: string) => MY_BOOK_OPTIONS.find((b) => b.id === id)?.displayName ?? id;
const dollars = (x: number) => `${x < 0 ? "−" : ""}$${Math.abs(x).toFixed(2)}`;
const gain = (x: number) => (x > 0 ? `+${dollars(x)}` : dollars(x));

const percent = (x: number | null) => (x === null ? "–" : `${signed(100 * x, 1)}%`);
const RESULT_LABELS = { win: "won", loss: "lost", push: "push", void: "void (didn't play)" };

function describe(b: GradedBet): string {
  if (b.market === "prop") {
    const stat = propStat(b.stat)?.label.toLowerCase() ?? b.stat;
    return b.side === "yes" ? `${b.player}, ${stat}` : `${b.player} ${b.side} ${b.line} ${stat}`;
  }
  if (b.market === "total") return `${b.side === "over" ? "Over" : "Under"} ${b.line}`;
  const team = b.side === "home" ? b.homeTeam : b.awayTeam;
  return b.market === "moneyline" ? `${team} to win` : `${team} ${formatPoint(b.line, "spreads")}`;
}

export default async function BetsPage() {
  const zone = await viewerZone();
  await connection();
  let owner: string | null;
  let bets: GradedBet[] = [];
  let games: Awaited<ReturnType<typeof listGamesBetween>> = [];
  let mine: Set<string> = new Set();
  const now = new Date();
  try {
    owner = await currentOwnerId();
    if (owner) {
      const db = getDb();
      const { from, to } = bettingWindow(now);
      const [logged, last, inWindow, marked] = await Promise.all([
        listUserBets(db, owner),
        listLastPinnacle(db, owner),
        listGamesBetween(db, from, to),
        listUserBooks(db, owner),
      ]);
      bets = logged.map((b) => gradeBet(b, last));
      games = inWindow;
      mine = new Set(myBookIds(marked));
    }
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  if (!owner) notFound();

  const upcoming = games.filter((g) => Date.parse(g.kickoffUtc) > now.getTime());
  const started = games.filter((g) => Date.parse(g.kickoffUtc) <= now.getTime()).reverse();
  const books = [...MY_BOOK_OPTIONS].sort(
    (a, b) => Number(mine.has(b.id)) - Number(mine.has(a.id)),
  );
  const overall = totals("All bets", bets);

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <p className="text-sm">
          <Link href="/portfolio" className="text-accent underline">
            ← Paper Portfolio
          </Link>
          <Link href="/portfolio/bonuses" className="ml-4 text-accent underline max-sm:hidden">
            Boost and bonus finder
          </Link>
        </p>
        <h1 className="text-xl font-semibold tracking-tight">My Bets</h1>
        <PhoneIntro className="max-w-3xl text-sm text-muted">
          A record of bets you placed yourself. Only you can see it, and nothing here places a bet.
          Game bets are graded from the final score; you type in how a prop ended. Closing value is
          what your price was worth at the last Pinnacle price we saw before kickoff. If it stays
          above zero over many bets, your prices are good, and it shows that long before the profit
          does.
        </PhoneIntro>
      </div>

      <section aria-labelledby="add" className="space-y-3">
        <h2 id="add" className={HEADING}>
          Add a bet
        </h2>
        <SaveForm action={addBet} className="max-w-3xl space-y-3 text-sm">
          <div className="grid gap-3 max-sm:grid-cols-2 max-sm:items-end sm:grid-cols-3">
            <label className="max-sm:col-span-2 sm:col-span-2">
              Game
              <select name="game" required defaultValue="" className={FIELD}>
                <option value="" disabled>
                  Choose a game
                </option>
                {[
                  { label: "Upcoming", list: upcoming },
                  { label: "Started or finished", list: started },
                ].map(
                  ({ label, list }) =>
                    list.length > 0 && (
                      <optgroup key={label} label={label}>
                        {list.map((g) => (
                          <option key={g.gameId} value={g.gameId}>
                            {g.awayTeam} @ {g.homeTeam}, {formatKickoff(g.kickoffUtc, zone)}
                          </option>
                        ))}
                      </optgroup>
                    ),
                )}
              </select>
            </label>
            <label className="max-sm:col-span-2">
              Bet
              <select name="type" required defaultValue="spread:away" className={FIELD}>
                {BET_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Line (not for moneylines or touchdowns)
              <input name="line" placeholder="-3.5 or 44.5" autoComplete="off" className={FIELD} />
            </label>
            <label>
              Odds
              <input
                name="price"
                required
                placeholder="-110"
                autoComplete="off"
                className={FIELD}
              />
            </label>
            <label>
              Stake ($)
              <input
                name="stake"
                required
                inputMode="decimal"
                placeholder="25"
                autoComplete="off"
                className={FIELD}
              />
            </label>
            <label>
              Book
              <select name="book" required defaultValue={books[0]?.id} className={FIELD}>
                {books.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.displayName}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Player (props only)
              <input name="player" autoComplete="off" maxLength={60} className={FIELD} />
            </label>
            <label>
              Prop counts
              <select name="stat" defaultValue="" className={FIELD}>
                <option value="">Not a prop</option>
                {PROP_STATS.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="max-sm:col-span-2">
              Most the book allowed ($, optional)
              <input
                name="maxStake"
                inputMode="decimal"
                placeholder="250"
                autoComplete="off"
                className={FIELD}
              />
            </label>
            <label className="max-sm:col-span-2 sm:col-span-2">
              Strategy followed (optional)
              <select name="strategy" defaultValue="" className={FIELD}>
                <option value="">None</option>
                {STRATEGIES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="flex items-center gap-2 max-sm:min-h-11">
            <input type="checkbox" name="bonus" /> Bonus bet (a win pays the profit only, a loss
            costs nothing)
          </label>
          <button
            type="submit"
            className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90 phone-button"
          >
            Save bet
          </button>
        </SaveForm>
      </section>

      {bets.length > 0 && (
        <>
          <TotalsTable
            title="Totals"
            rows={[
              overall,
              ...groupTotals(bets, (b) => b.bookId).map((t) => ({ ...t, key: bookName(t.key) })),
            ]}
          />
          <TotalsTable
            title="By strategy"
            rows={groupTotals(bets, (b) => b.strategy ?? "").map((t) => ({
              ...t,
              key: t.key ? strategyInfo(t.key).label : "No strategy",
            }))}
          />
          <BetTable bets={bets} now={now.getTime()} />
        </>
      )}
      {bets.length === 0 && <p className="text-sm text-muted">No bets logged yet.</p>}
    </div>
  );
}

function TotalsTable({ title, rows }: { title: string; rows: readonly BetTotals[] }) {
  return (
    <section className="space-y-2">
      <h2 className={HEADING}>{title}</h2>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[760px] text-sm phone-cards wide-scroll">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              <th scope="col" className="px-4 py-2 font-medium">
                {title === "Totals" ? "Book" : "Strategy"}
              </th>
              {[
                "Bets",
                "Won–lost–pushed",
                "Staked",
                "Profit",
                "Return",
                "From bonuses",
                "Closing value",
                "Line value",
              ].map((h) => (
                <th key={h} scope="col" className="px-3 py-2 text-right font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.key} className="border-t border-line/60 text-right tabular-nums">
                <th scope="row" className="whitespace-nowrap px-4 py-2 text-left font-normal">
                  {t.key}
                </th>
                <td data-label="Bets" className="px-3 py-2">
                  {t.bets}
                  {t.open > 0 && <span className="text-xs text-muted"> ({t.open} open)</span>}
                </td>
                <td data-label="Won–lost–pushed" className="px-3 py-2">
                  {t.wins}–{t.losses}–{t.pushes}
                </td>
                <td data-label="Staked" className="px-3 py-2">
                  {dollars(t.staked)}
                </td>
                <td data-label="Profit" className="px-3 py-2 phone-key">
                  {gain(t.cashProfit)}
                </td>
                <td data-label="Return" className="px-3 py-2">
                  {t.roi === null ? "–" : `${signed(100 * t.roi, 1)}%`}
                </td>
                <td data-label="From bonuses" className="px-3 py-2">
                  {gain(t.bonusProfit)}
                </td>
                <td data-label="Closing value" className="px-3 py-2">
                  {percent(t.meanCloseValue)}
                  {t.priced > 0 && <span className="text-xs text-muted"> ({t.priced})</span>}
                </td>
                <td data-label="Line value" className="px-3 py-2">
                  {t.meanClv === null ? "–" : signed(t.meanClv)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {title === "Totals" && (
        <p className="text-xs text-subtle">
          Staked, profit and return count settled cash bets. Bonus bets are kept apart so they
          don&apos;t look like skill. Closing value is an estimate averaged over the bets in
          brackets, those with a Pinnacle price from the last 6.5 hours before kickoff. Line value
          is the average in points against the nflverse closing line, for spreads and totals.
        </p>
      )}
    </section>
  );
}

function PropResultForm({ bet }: { bet: GradedBet }) {
  return (
    <form action={savePropResult} className="flex items-center gap-2">
      <input type="hidden" name="id" value={bet.id} />
      <select
        key={bet.result ?? ""}
        name="result"
        defaultValue={bet.result ?? ""}
        aria-label={`Result of ${describe(bet)}`}
        className="rounded border border-line bg-canvas px-1 py-0.5 text-fg sm:w-20"
      >
        <option value="">open</option>
        {PROP_RESULTS.map((r) => (
          <option key={r} value={r}>
            {RESULT_LABELS[r]}
          </option>
        ))}
      </select>
      <button type="submit" className="text-xs text-accent underline phone-button">
        Save
      </button>
    </form>
  );
}

async function BetTable({ bets, now }: { bets: readonly GradedBet[]; now: number }) {
  const zone = await viewerZone();
  return (
    <section className="space-y-2">
      <h2 id="bets" className={HEADING}>
        Bets
      </h2>
      <div className="relative overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[900px] text-sm phone-cards wide-scroll">
          <caption className="sr-only">Every logged bet, latest game first</caption>
          <thead>
            <tr className="text-left text-xs text-muted">
              {[
                "Kickoff",
                "Game",
                "Bet",
                "Odds",
                "Book",
                "Stake",
                "Most allowed",
                "Result",
                "Profit",
                "Closing value",
                "Line value",
              ].map((h) => (
                <th key={h} scope="col" className="px-2 py-2 font-medium">
                  {h}
                </th>
              ))}
              <th scope="col" className="px-2 py-2">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {bets.map((b) => (
              <tr key={b.id} className="border-t border-line/60 tabular-nums">
                <td className="whitespace-nowrap py-2 pl-3 pr-2 text-xs text-muted">
                  {formatKickoff(b.kickoffUtc, zone)}
                </td>
                <td data-label="Game" className="whitespace-nowrap px-2 py-2">
                  {b.awayTeam} <span className="text-muted">@</span> {b.homeTeam}
                </td>
                <td
                  data-label="Bet"
                  className={`px-2 py-2 ${b.market === "prop" ? "min-w-36 !whitespace-normal" : ""}`}
                >
                  {describe(b)}
                </td>
                <td data-label="Odds" className="px-2 py-2">
                  {formatAmericanOdds(b.price)}
                </td>
                <td data-label="Book" className="whitespace-nowrap px-2 py-2">
                  {bookName(b.bookId)}
                </td>
                <td data-label="Stake" className="whitespace-nowrap px-2 py-2">
                  {dollars(b.stake)}
                  {b.bonusBet && <span className="text-xs text-muted"> bonus</span>}
                </td>
                <td data-label="Most allowed" className="whitespace-nowrap px-2 py-2">
                  {b.maxStake === null ? "–" : dollars(b.maxStake)}
                </td>
                <td
                  data-label="Result"
                  className={`px-2 py-2 ${b.market === "prop" && Date.parse(b.kickoffUtc) <= now ? "phone-wide" : ""}`}
                >
                  {b.market === "prop" && Date.parse(b.kickoffUtc) <= now ? (
                    <PropResultForm bet={b} />
                  ) : (
                    (b.result ?? <span className="text-muted">open</span>)
                  )}
                </td>
                <td data-label="Profit" className="px-2 py-2">
                  {/* Room for a profit from the start, or saving a result would push the row onto more lines. */}
                  <span className="sm:inline-block sm:min-w-[5.25rem]">
                    {b.profit === null ? "–" : gain(b.profit)}
                  </span>
                </td>
                <td data-label="Closing value" className="px-2 py-2">
                  {percent(b.closeValue)}
                </td>
                <td data-label="Line value" className="px-2 py-2">
                  {b.clv === null ? "–" : signed(b.clv)}
                </td>
                <td className="whitespace-nowrap px-2 py-2 phone-wide">
                  <details>
                    <summary className="cursor-pointer text-xs text-muted">Remove</summary>
                    <form action={removeBet}>
                      <input type="hidden" name="id" value={b.id} />
                      <button
                        type="submit"
                        className="text-xs text-accent underline max-sm:min-h-11 max-sm:text-sm"
                      >
                        Remove for good
                      </button>
                    </form>
                  </details>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
