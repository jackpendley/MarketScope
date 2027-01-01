"use client";

import {
  BOOST_RULE,
  formatAmericanOdds,
  SLIP_BETS,
  type BoostGame,
  type SlipBet,
} from "@marketscope/shared";
import { useEffect, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { checkSlip, readSlipScreenshot } from "@/app/portfolio/bonuses/actions";
import { useZone } from "@/components/time-zone";
import { dollars } from "@/lib/boosts-view";
import type { SlipAnswer } from "@/lib/server/slips";
import { toJpeg } from "@/lib/shrink-image";
import {
  MOST_LEGS,
  NEW_LEG,
  NEW_SLIP,
  OVER_BETS,
  parseSlip,
  PLAYER_BETS,
  SLIP_BOOKS,
  type SlipDraft,
  type SlipLegDraft,
} from "@/lib/slip";
import { formatKickoff, formatTimestamp } from "@/lib/time";

const FIELD = "mt-1 block w-full rounded border border-line bg-canvas px-2 py-1 text-sm text-fg";
const LABEL = "text-xs text-muted";
const percent = (x: number) => `${(100 * x).toFixed(1)}%`;
const nickname = (team: string) => team.split(" ").at(-1)!;

/**
 * Is a same-game parlay's price fair? (MS-177, ADR-185) A screenshot or typed bets in, the owner corrects them,
 * and the server judges the slip. Nothing about it is stored.
 */
export function SlipCheck({
  games,
  reads,
  creditsLeft,
}: {
  games: BoostGame[];
  /** Whether screenshots can be read here. */
  reads: boolean;
  creditsLeft: number;
}) {
  const zone = useZone();
  const [slip, setSlip] = useState<SlipDraft | null>(null);
  const [busy, setBusy] = useState<"reading" | "checking" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answered | null>(null);

  const change = (next: Partial<SlipDraft>) => {
    setSlip((s) => s && { ...s, ...next });
    setAnswer(null); // it was about another slip
    setError(null);
  };
  const changeLeg = (at: number, next: Partial<SlipLegDraft>) =>
    slip && change({ legs: slip.legs.map((l, i) => (i === at ? { ...l, ...next } : l)) });

  async function read(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // so the same picture can be chosen again
    if (!file) return;
    setBusy("reading");
    setError(null);
    setAnswer(null);
    try {
      const form = new FormData();
      form.set("image", await toJpeg(file), "slip.jpg");
      const result = await readSlipScreenshot(form);
      if (result.ok) setSlip(result.draft);
      else setError(result.error);
    } catch {
      setError("The picture couldn't be opened or sent.");
    }
    setBusy(null);
  }

  async function check(e: FormEvent) {
    e.preventDefault();
    const parsed = parseSlip(slip!);
    if ("error" in parsed) return setError(parsed.error);
    setBusy("checking");
    setError(null);
    setAnswer(null);
    try {
      const result = await checkSlip(parsed.slip);
      if (result.status === "failed") setError(result.reason);
      else setAnswer(result);
    } catch {
      setError("The site didn't answer. Try again.");
    }
    setBusy(null);
  }

  const game = games.find((g) => g.eventId === slip?.game);
  const cost = new Set(slip?.legs.flatMap((l) => (PLAYER_BETS.has(l.bet) ? [l.bet] : []))).size;
  return (
    <section aria-labelledby="slip" className="space-y-3">
      <div>
        <h2 id="slip" className="font-medium">
          Same-game slip check
        </h2>
        <p className="max-w-3xl text-sm text-muted">
          Whether a parlay of 2 or 3 bets in one game is priced fairly. Bets in one game affect each
          other, so their chances can&apos;t just be multiplied.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {reads && (
          <label
            className={`cursor-pointer rounded bg-accent px-3 py-1 text-sm font-medium text-canvas focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent hover:bg-accent/90 phone-button ${busy ? "pointer-events-none opacity-60" : ""}`}
          >
            Add a slip&apos;s screenshot
            <input
              type="file"
              accept="image/*"
              disabled={busy !== null}
              onChange={read}
              className="sr-only"
            />
          </label>
        )}
        {!slip && (
          <button
            type="button"
            onClick={() => setSlip(NEW_SLIP)}
            className="rounded border border-line px-3 py-1 text-sm hover:border-accent phone-button"
          >
            Type it in
          </button>
        )}
        <span role="status" className="text-sm text-muted">
          {busy === "reading" && "Reading the slip…"}
        </span>
      </div>

      {slip && (
        <form
          onSubmit={check}
          className="space-y-3 rounded-lg border border-line bg-surface p-3 text-sm"
        >
          <p className="text-muted">Check every value against the app before using the answer.</p>
          <div className="grid grid-cols-2 items-end gap-3 sm:grid-cols-5">
            <Select label="Book" value={slip.book} onChange={(book) => change({ book })}>
              <option value="">Choose</option>
              {SLIP_BOOKS.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.displayName}
                </option>
              ))}
            </Select>
            <div className="max-sm:order-first max-sm:col-span-2 sm:col-span-1">
              <Select label="Game" value={slip.game} onChange={(g) => change({ game: g })}>
                <option value="">Choose</option>
                {games.map((g) => (
                  <option key={g.eventId} value={g.eventId}>
                    {nickname(g.awayTeam)} @ {nickname(g.homeTeam)},{" "}
                    {formatKickoff(g.kickoff, zone)}
                  </option>
                ))}
              </Select>
            </div>
            <Text label="Slip's price" value={slip.price} onChange={(price) => change({ price })} />
            <Text
              label="Boosted price"
              placeholder="No boost"
              value={slip.boostedPrice}
              onChange={(boostedPrice) => change({ boostedPrice })}
            />
            <Text
              label="Bet ($)"
              decimal
              value={slip.stake}
              onChange={(stake) => change({ stake })}
            />
          </div>
          <ol className="space-y-3">
            {slip.legs.map((leg, i) => (
              <li key={i} className="border-t border-line/60 pt-3">
                <fieldset>
                  <div className="flex justify-between text-xs">
                    <legend className="float-left text-muted">
                      Bet {i + 1}
                      {answer?.status === "judged" && (
                        <span className="text-fg"> · {percent(answer.chances[i]!)} by itself</span>
                      )}
                    </legend>
                    {slip.legs.length > 1 && (
                      <button
                        type="button"
                        aria-label={`Remove bet ${i + 1}`}
                        onClick={() => change({ legs: slip.legs.filter((_, k) => k !== i) })}
                        className="text-muted underline hover:text-fg max-sm:min-h-11 max-sm:px-2"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                  <LegFields leg={leg} game={game} change={(next) => changeLeg(i, next)} />
                </fieldset>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={busy !== null}
              className="rounded bg-accent px-3 py-1 font-medium text-canvas hover:bg-accent/90 disabled:opacity-60 phone-button"
            >
              {busy === "checking" ? "Checking…" : "Check this slip"}
            </button>
            {slip.legs.length < MOST_LEGS && (
              <button
                type="button"
                onClick={() => change({ legs: [...slip.legs, NEW_LEG] })}
                className="rounded border border-line px-3 py-1 hover:border-accent phone-button"
              >
                Add a bet
              </button>
            )}
            <span className="text-xs text-muted">
              {cost > 0
                ? `Costs up to ${cost} ${cost === 1 ? "credit" : "credits"}; ${creditsLeft} left this month`
                : "Costs nothing: it uses prices already stored"}
            </span>
          </div>
        </form>
      )}
      {error && (
        <p role="alert" className="text-sm text-warn">
          {error}
        </p>
      )}
      {answer && <Verdict key={JSON.stringify(answer)} answer={answer} />}
    </section>
  );
}

type Answered = Exclude<SlipAnswer, { status: "failed" }>;

function LegFields({
  leg,
  game,
  change,
}: {
  leg: SlipLegDraft;
  game: BoostGame | undefined;
  change: (next: Partial<SlipLegDraft>) => void;
}) {
  const over = OVER_BETS.has(leg.bet);
  const team = leg.bet === "moneyline" || leg.bet === "spread" || leg.bet === "team_points";
  return (
    <div className="grid grid-cols-2 items-end gap-3 sm:grid-cols-4">
      <Select
        label="Kind of bet"
        value={leg.bet}
        onChange={(bet) => change({ bet: bet as SlipBet | "other" })}
      >
        {SLIP_BETS.map((b) => (
          <option key={b.id} value={b.id}>
            {b.label}
          </option>
        ))}
        <option value="other">Another kind</option>
      </Select>
      {PLAYER_BETS.has(leg.bet) && (
        <Text label="Player" words value={leg.player} onChange={(player) => change({ player })} />
      )}
      {team && (
        <Select
          label="Team"
          value={leg.team}
          onChange={(t) => change({ team: t as SlipLegDraft["team"] })}
        >
          <option value="">Choose</option>
          <option value="home">{game ? nickname(game.homeTeam) : "Home team"}</option>
          <option value="away">{game ? nickname(game.awayTeam) : "Away team"}</option>
        </Select>
      )}
      {over && (
        <Select
          label="Over or under"
          value={leg.side}
          onChange={(side) => change({ side: side as SlipLegDraft["side"] })}
        >
          <option value="over">Over</option>
          <option value="under">Under</option>
        </Select>
      )}
      {(over || leg.bet === "spread") && (
        <Text label="Line" value={leg.line} onChange={(line) => change({ line })} />
      )}
    </div>
  );
}

function Verdict({ answer }: { answer: Answered }) {
  const zone = useZone();
  const old = useTooOld(answer.status === "judged" ? answer.pricedAt : null);
  if (answer.status === "cannot")
    return (
      <div role="status" className="rounded-lg border border-line bg-surface p-3 text-sm">
        <p className="font-medium">Can&apos;t judge this slip</p>
        <p className="text-muted">{answer.reason}</p>
      </div>
    );
  if (old)
    return (
      <p role="status" className="text-sm text-warn">
        This answer used prices that are now over {BOOST_RULE.stakeMinutes} minutes old. Check the
        slip again.
      </p>
    );
  const { good } = answer;
  return (
    <div
      role="status"
      className={`space-y-2 rounded-lg border bg-surface p-3 text-sm ${good ? "border-best/50" : "border-line"}`}
    >
      <p className={`font-medium ${good ? "text-best" : "text-warn"}`}>
        {good ? "Good value" : "Not good value"}
        <span className="font-normal text-muted">
          {good
            ? " even at the cautious estimate"
            : answer.average > 0
              ? ": it only makes money if our estimate is exactly right"
              : ": it loses on average"}
        </span>
      </p>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Fact name="Price judged" value={formatAmericanOdds(answer.price)} />
        <Fact name="Fair price" value={formatAmericanOdds(answer.fairPrice)}>
          {percent(answer.chance)} chance
        </Fact>
        <Fact name="Cautious price" value={formatAmericanOdds(answer.cautiousPrice)}>
          {percent(answer.cautiousChance)} chance
        </Fact>
        <Fact
          name={`Average on ${dollars(answer.stake)}`}
          value={dollars(Number(answer.cautiousAverage.toFixed(2)))}
        >
          {dollars(Number(answer.average.toFixed(2)))} at our best estimate; wins{" "}
          {dollars(Number(answer.win.toFixed(2)))}
        </Fact>
      </dl>
      <p className="max-w-4xl text-xs text-subtle">
        Evidence: no claim. These are estimates from prices of{" "}
        {formatTimestamp(answer.pricedAt, zone)}. Multiplying the bets would say{" "}
        {percent(answer.multiplied)}. How bets move together was measured on 2018–21 and held up on
        2022–24, with our own estimates of each player instead of a sportsbook&apos;s, so a slip can
        look slightly better than it is. What sportsbooks charge for these slips has not been
        tested.
      </p>
    </div>
  );
}

/** Turns true when the price behind an answer passes 30 minutes, also after a phone was asleep. */
function useTooOld(pricedAt: string | null): boolean {
  const [old, setOld] = useState(false);
  useEffect(() => {
    if (!pricedAt) return;
    const end = Date.parse(pricedAt) + BOOST_RULE.stakeMinutes * 60_000;
    const look = () => setOld(Date.now() >= end);
    const timer = setTimeout(look, Math.max(0, end - Date.now()) + 500);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [pricedAt]);
  return old;
}

function Fact({ name, value, children }: { name: string; value: string; children?: ReactNode }) {
  return (
    <div>
      <dt className={LABEL}>{name}</dt>
      <dd className="font-semibold tabular-nums">
        {value}
        {children && <span className="block text-xs font-normal text-muted">{children}</span>}
      </dd>
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  children,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  children: ReactNode;
}) {
  return (
    <label className={LABEL}>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className={FIELD}>
        {children}
      </select>
    </label>
  );
}

function Text({
  label,
  value,
  onChange,
  placeholder,
  words,
  decimal,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  words?: boolean;
  /** Never negative, so the iPhone's number pad, which has no minus sign, will do. */
  decimal?: boolean;
}) {
  return (
    <label className={LABEL}>
      {label}
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        autoComplete="off"
        autoCorrect={words ? "off" : undefined}
        placeholder={placeholder}
        inputMode={decimal ? "decimal" : undefined}
        className={`${FIELD} ${words ? "" : "tabular-nums"}`}
      />
    </label>
  );
}
