# Provider Coverage — The Odds API

**Status: live-verified on 2026-10-16 (free Starter plan).** DraftKings, FanDuel, BetMGM, and Hard Rock (via its multi-state feed) return data. Hard Rock AZ is empty, and Caesars needs a paid plan.

**Update, 2026-12-21 (ADR-107):** a live run also returned theScore Bet (`espnbet`), BetRivers and Bally Bet for all 17 listed games, and Kalshi and ProphetX for 16, on the free plan. Caesars is no longer requested. Fanatics and Circa returned nothing in a moneyline probe (paid plans only), and neither did Novig.

**Update, 2026-12-30 (ADR-179):** on the paid plan, Caesars, Fanatics, theScore Bet, BetRivers, Bally Bet, Hard Rock and ProphetX returned all three markets for all 16 listed games and Kalshi for 15, typically updated within a minute. `hardrockbet_az` and `bet365` returned nothing. No vendor found lists Bet Desert Diamond or BetCris Arizona.

## Live findings (2026-10-16T01:21Z, one /odds call)

- **Cost confirmed:** `x-requests-last: 3` for `h2h,spreads,totals` × 5 named books. `/sports` and `/events` cost 0.
- **25 NFL events** returned: the current week plus next week. One game was in progress (a Thursday night kickoff).
- **DraftKings and FanDuel:** all 25 games, all three markets.
- **BetMGM:** only the current week (14 games, through Monday night). Next week's games aren't in its feed yet. Its in-progress game had no moneyline. **Coverage depends on time to kickoff**, so books can appear partway through a week.
- **Caesars (`williamhill_us`):** absent. This is expected on the free plan, per the docs.
- **Hard Rock AZ (`hardrockbet_az`):** absent. A 1-credit probe (`probe:books`, `h2h` only) found `hardrockbet` (IN / multi-state), `hardrockbet_fl`, and `hardrockbet_oh` each returning the 14 current-week games, while AZ returned 0. **Resolution (ADR-012):** collect both AZ and `hardrockbet`; the board shows AZ when present and otherwise the labeled IN feed.
- **Shape matches the docs:**
  - Outcome names exactly equal `home_team`/`away_team`, or `Over`/`Under`.
  - Every spread point is a half-point.
  - The deprecated bookmaker-level `last_update` is still present; we ignore it.
  - The in-progress game's `commence_time` had seconds (`00:15:50Z`), which suggests the provider updates it to the actual kickoff time. Event upserts must update `commence_time` (ADR-009 / MS-005).
- Zero events failed schema validation.
- **`last_update` is not a change marker** (observed 2026-10-16 in two runs 21 s apart): DraftKings' market `last_update` advanced while its line stayed the same. Treat it as "the book's market was refreshed", not "the price changed".

## Documentation review (2026-10-15)

Sources: [v4 guide](https://the-odds-api.com/liveapi/guides/v4/), [bookmaker list](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html), [pricing](https://the-odds-api.com/).

| Book               | Key              | Region | Plan note (per docs)        | Live (2026-10-16)       |
| ------------------ | ---------------- | ------ | --------------------------- | ----------------------- |
| DraftKings         | `draftkings`     | us     | —                           | ✅ 25/25 games          |
| FanDuel            | `fanduel`        | us     | —                           | ✅ 25/25 games          |
| BetMGM             | `betmgm`         | us     | —                           | ✅ current week only    |
| Caesars            | `williamhill_us` | us     | **Paid subscriptions only** | ❌ absent (free plan)   |
| Hard Rock Bet (AZ) | `hardrockbet_az` | us2    | —                           | ❌ absent (unexplained) |

Other Hard Rock keys exist (`hardrockbet`, `hardrockbet_fl`, `hardrockbet_oh`). We collect `hardrockbet_az` (preferred, per the product spec) plus `hardrockbet` as the fallback (ADR-012).

**Cost model (documented):**

- `/odds` costs `markets × regions`.
- The `bookmakers` parameter counts as one region per group of 10 books, and takes priority over `regions`.
- Our request (`h2h,spreads,totals` × 5 named books) should cost **3 credits**. The us2 region of Hard Rock adds nothing.
- `/sports` and `/events` are free, and so are requests that return no events.
- Historical odds are paid-only at `10 × markets × regions` (30 credits per snapshot for us), with 5-minute resolution since September 2022.

**Response notes (documented):**

- Market-level `last_update` is the update timestamp to use.
- Bookmaker-level `last_update` is deprecated.
- Outcomes carry `name`, `price`, and `point` (spreads/totals).

**Rate limiting:** HTTP 429 with no documented Retry-After. Docs advise spacing requests over several seconds. Our client backs off exponentially, up to 3 attempts.

## What "absent" means

A book or market missing from a response means **the provider did not return it for that request**. It does not prove the sportsbook isn't offering the market. Caesars will be absent on the free plan by design.

## Live verification log

Appended by `pnpm verify:provider --spend`. Summaries only, no prices; raw responses stay in gitignored `fixtures/the-odds-api/local/`.

### Live verification — 2026-10-16T01:21:46.474Z

- Events returned: 25 (rejected by schema: 0, already started: 1)
- Response time: 264 ms
- Credits: this request 3, used 3, remaining 497

| Book                                  | Events with data | Moneyline | Spread | Total | Latest market update     |
| ------------------------------------- | ---------------- | --------- | ------ | ----- | ------------------------ |
| DraftKings (`draftkings`)             | 25               | 25        | 25     | 25    | 2026-10-16T01:21:45.000Z |
| FanDuel (`fanduel`)                   | 25               | 25        | 25     | 25    | 2026-10-16T01:21:22.000Z |
| BetMGM (`betmgm`)                     | 14               | 13        | 14     | 14    | 2026-10-16T01:20:56.000Z |
| Caesars (`williamhill_us`)            | 0                | 0         | 0      | 0     | —                        |
| Hard Rock Bet (AZ) (`hardrockbet_az`) | 0                | 0         | 0      | 0     | —                        |

Normalization issues: MARKET_MISSING × 1, BOOKMAKER_MISSING × 61

<details><summary>Market availability by game (M = moneyline, S = spread, T = total)</summary>

| Game                                        | Kickoff (UTC)            | DraftKings | FanDuel | BetMGM | Caesars | Hard Rock Bet (AZ) |
| ------------------------------------------- | ------------------------ | ---------- | ------- | ------ | ------- | ------------------ |
| Seattle Seahawks @ Denver Broncos (started) | 2026-10-16T00:15:50.000Z | MST        | MST     | ST     | —       | —                  |
| Houston Texans @ Jacksonville Jaguars       | 2026-10-18T13:30:00.000Z | MST        | MST     | MST    | —       | —                  |
| Chicago Bears @ Atlanta Falcons             | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| Baltimore Ravens @ Cleveland Browns         | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| Carolina Panthers @ Philadelphia Eagles     | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| Tennessee Titans @ Indianapolis Colts       | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| New York Jets @ New England Patriots        | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| New Orleans Saints @ New York Giants        | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| Pittsburgh Steelers @ Tampa Bay Buccaneers  | 2026-10-18T17:00:00.000Z | MST        | MST     | MST    | —       | —                  |
| Arizona Cardinals @ Los Angeles Rams        | 2026-10-18T20:05:00.000Z | MST        | MST     | MST    | —       | —                  |
| Buffalo Bills @ Las Vegas Raiders           | 2026-10-18T20:25:00.000Z | MST        | MST     | MST    | —       | —                  |
| Los Angeles Chargers @ Kansas City Chiefs   | 2026-10-18T20:25:00.000Z | MST        | MST     | MST    | —       | —                  |
| Dallas Cowboys @ Green Bay Packers          | 2026-10-19T00:20:00.000Z | MST        | MST     | MST    | —       | —                  |
| Washington Commanders @ San Francisco 49ers | 2026-10-20T00:15:00.000Z | MST        | MST     | MST    | —       | —                  |
| New England Patriots @ Chicago Bears        | 2026-10-23T00:15:00.000Z | MST        | MST     | —      | —       | —                  |
| Pittsburgh Steelers @ New Orleans Saints    | 2026-10-25T13:30:00.000Z | MST        | MST     | —      | —       | —                  |
| San Francisco 49ers @ Atlanta Falcons       | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Cincinnati Bengals @ Baltimore Ravens       | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Tampa Bay Buccaneers @ Carolina Panthers    | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Cleveland Browns @ Tennessee Titans         | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| New York Giants @ Houston Texans            | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Indianapolis Colts @ Minnesota Vikings      | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Miami Dolphins @ New York Jets              | 2026-10-25T17:00:00.000Z | MST        | MST     | —      | —       | —                  |
| Green Bay Packers @ Detroit Lions           | 2026-10-25T20:25:00.000Z | MST        | MST     | —      | —       | —                  |
| Los Angeles Rams @ Las Vegas Raiders        | 2026-10-25T20:25:00.000Z | MST        | MST     | —      | —       | —                  |

</details>

---

# OddsPapi evaluation (2026-10-17)

Candidate free source for **historical** data (`https://api.oddspapi.io`, free plan: 250 billable requests/month). Docs and terms were read on 2026-10-17.

## Documented facts

- `/v4/historical-odds` is **free and never counts against the quota**. It has a 5-second cooldown, takes max 3 bookmakers per call, and returns one fixture per call. History is available "since January 2026".
- Billable endpoints include `/v4/fixtures` (2 s cooldown; `tournamentId=31` is NFL), `/v4/markets`, `/v4/bookmakers`, and `/v4/sports`. `/v4/account` is free and reports `request_limit`/`request_count`.
- **Terms:** "You may not resell, repackage, or redistribute our data as a standalone product." API keys are personal. The terms say nothing about storage, retention, or display.

## Probe findings (about 7 billable requests used)

- **Book slugs:** `draftkings`, `fanduel`, `betmgm`, `caesars`, `hardrockbet` (one feed, not AZ-specific), `pinnacle`, `circasports`.
- **Granularity:** a full price history per line move, with `createdAt`, decimal `price`, `limit`, and `active`. One game (GB–CHI, Oct 11) held 524K DraftKings entries back to **2026-07-28** (around the opener), covering every alternate line, quarters, halves, team totals, props, and in-play.
- **Encoding:**
  - Full game is `period = "result"`.
  - Spreads are "Handicap (incl. overtime)", **one market per line**, and the market `handicap` is the **home team's line**.
  - Moneyline is market 141.
  - Totals are "Total (incl. overtime)" with Over/Under outcomes.
  - `participant1` is the home team.
- **No main-line flag.** Inferring the main line as the one priced closest to even matched our collector's line in **30 of 32** cases.
  - **Not for Pinnacle** (MS-149): The Odds API keeps the line it names and moves the price, so the two showed the same Pinnacle spread only 62% of the time in week 5 of 2026. The prices agree. Never time or count main-line changes across providers.

## Validation against our own observations (CHI @ ATL, 192 observations, ±2¢)

| Book       | Agreement                                        |
| ---------- | ------------------------------------------------ |
| FanDuel    | 48/48 (100%)                                     |
| DraftKings | 44/48 (92%)                                      |
| Hard Rock  | 41/48 (85%); different state feeds               |
| BetMGM     | 21/48 (44%); OddsPapi misses many BetMGM updates |

Sign convention test: home line = `handicap` matched 53/64 spread observations; the opposite matched 0/64.

## Implications

- **Usable** for DraftKings, FanDuel, Hard Rock, and likely Caesars and Pinnacle (not validated; we have no Odds API data for them). Treat BetMGM from OddsPapi as unreliable.
- Volume is huge: about 90 MB of JSON per game for six books. Never store raw payloads (the Supabase free tier is 500 MB). Keep only derived, pregame, full-game main-line changes.
- Keep it a **separate `source`**. Never mix it with Odds API observations inside one snapshot.

## Import (2026-10-17)

`pnpm --filter @marketscope/collector import:oddspapi` (ADR-026) backfills completed games that kicked off before live collection began, as derived 6-hourly plus near-close snapshots with `source = 'oddspapi'`. Books: DraftKings, FanDuel, Caesars, Hard Rock, and Pinnacle (reference). BetMGM is excluded.

## nflverse closing lines vs our consensus (MS-026, 2026-10-18)

nflverse publishes one closing spread, total and moneyline per game. Its `spread_line` is **positive when the home team is favored**; we store `−spread_line`. Compared against our last observed pregame board consensus for the 79 completed linked games (all imported; snapshots 5 minutes before kickoff), from `research/reports/close-vs-consensus.md`:

| Check                                | Result                |
| ------------------------------------ | --------------------- |
| Correlation                          | 0.996                 |
| Same favorite                        | 98.7%                 |
| Spread exact / within 0.5 / within 1 | 65.8% / 93.7% / 98.7% |
| Totals within 1                      | 100%                  |

**Conclusion:** the sign convention is confirmed, and the nflverse close is a sound benchmark for seasons we hold no odds for (2016–2025). Only one game differed by more than 1 point (2026 Week 3 LA @ DEN, 2.75). Live-collected games join this check as they complete.

## OddsPapi ghost markets (found 2026-10-22, ADR-064)

- **What happens:** OddsPapi sometimes keeps a sportsbook market marked `active` after the book has stopped updating it.
- **Example:** Caesars' −10 spread for one week-7 game was last updated on 1 September, a look-ahead line. It was still "active" at −115/−115 at kickoff on 18 October, when Caesars' real line was −7.
- **Why it matters:** our main-line rule (`pickMain`: both sides active, closest to even) picks such a ghost whenever it is closer to even than the real line. That affects `line_moves` and the replay page.
- **How often:** in the lake (93 games, final 7 days, 15-minute grid), a monotone-coherence rule changes the chosen main line at 0.2–0.9% of points for the retail books (5–14 games each) and almost never for Pinnacle, Circa or Bookmaker.eu.
- **What it misses:** a ghost priced almost level with the real line passes the rule.
- **What we do about it:**
  - Studies use the coherence rule plus corroboration against our own The Odds API snapshots (Addenda R and S).
  - The collector (MS-058, ADR-065) applies two rules: a main line is near even with a normal margin, and of two near-even lines 2+ points apart with almost the same probability, the staler one is a ghost. Corrections go to `line_move_fixes`, and the replay page shows them; `line_moves` stays as registered.
  - Checked against The Odds API: no regressions, and every 2-point-or-more miss removed. It cannot see a ghost that is the book's only near-even market.

## Polymarket through OddsPapi (MS-075a, 2026-12-21, ADR-102)

- **Access:** OddsPapi's free `/v4/historical-odds` serves Polymarket one outcome per call (`bookmakers=polymarket&outcomeId=…`); with more than one book or no outcome it answers HTTP 400. No billable request.
- **Coverage:** moneylines (market 141, outcomes 141 home and 142 away) for all 209 lake games, both sides each, about 7,400 price changes per game, starting a median 40 days before kickoff, each with a size.
- **Agreement:** the no-vig home probability is within a median 0.5 points of Pinnacle's at 48, 24, 6 and 1 hours before kickoff, and never more than 3 points away.
- **Margin:** 1.0% before fees (a one-cent spread) and 3.3% after the 5% taker fee on sports (0.05 × p × (1 − p) per share). Kalshi is 4.1–4.2% after its fee, Novig 0.5%.
- **Not loaded:** spreads and totals (one call per handicap per side), and Polymarket's own API, which we never call.
- Report: `research/reports/polymarket-coverage.md`.
