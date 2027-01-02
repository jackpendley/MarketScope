# Project Status

_Rewrite this file at the end of every session. Last updated: 2027-01-02, end of Phase 28. **ADR numbering is sequential:** take the next free number when a PR merges (latest: ADR-194; 113–119 are free; ADR-104 was never used)._

## Sessions and ownership (2026-12-21)

Jack ran four sessions at once on 2026-12-21; they were consolidated so that every result is merged and every follow-up is written here or in the ROADMAP. At consolidation: 0 open PRs, every merged branch deleted; the only active branch is Phase 19's.

| Line of work                                                        | Status                                | Open items                                                                                                         |
| ------------------------------------------------------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| Ratings, live pipeline and forward tests (Phase 16)                 | continues                             | ratings-v1.2 gate 2 (40 forward games); MS-068 forward test; MS-062 source leads; the Christmas multi-window check |
| Phase 19: every Arizona book, line shopping, +EV tests (MS-090–096) | continues (worktree `MarketScope-ev`) | MS-091 onward (ROADMAP Phase 19)                                                                                   |
| Phase 20: stability, speed, five tabs (MS-097–101, MS-155)          | done and closed                       | the play-by-play revision (Known issues)                                                                           |
| Phase 17: quant method layer (MS-069–075)                           | done and closed                       | dated follow-ups below                                                                                             |
| Phase 18: champion lens (MS-076–078)                                | done and closed                       | 2026 added to MS-077 after the Super Bowl                                                                          |

## Current milestone

**Phase 28: crossed prices, live betting, parlays and local times (MS-172–187, ADR-180–194), 2026-12-31 to 2027-01-02.** Next free: MS-188, ADR-195, Addendum BX, migration 0046.

- **Merged and live:** local times and the projections page, nflverse upkeep, crossed prices (live list and collection on, 40,000 credits a month), the "why this price" panel, the live betting study (closed: nothing usable) and boosted parlays.
- **PrizePicks (MS-180):** not proven, 76 sides in 2024. **Fantasy apps, second try (MS-183–185):** a rule on lines that differ from Pinnacle's is registered and coded, with one run to come; `fantasy_live` finds entries by hand; `fantasy-picks.yml` records them in January while `FANTASY_WATCH` is `on`. No alerts.
- **Yardstick for player stats (MS-186, ADR-193):** Pinnacle stays; FanDuel added nothing on 2023–24. ProphetX's new fee is in `fees.ts`. Ideas from posts Jack shared are listed in the ROADMAP.
- **Coin toss (MS-187, ADR-194):** a lead, not a rule. `toss_watch` is built and waits for Jack's yes to spend credits. Don't read who scored in 2026 games with it: first-touchdown prices for 2025–26 are sealed until MS-132.
- **Jobs without an open chat session (MS-181, MS-182, ADR-188):** `posted-picks.yml` reads two public accounts through X's API. It is off until the secrets `X_BEARER_TOKEN` and `PICK_ACCOUNTS` exist and the variable `PICK_WATCH` is `on`. Never read X with a browser robot: its rules forbid it.
- **2026's game lines are bought through week 16 and the start of week 17.** Addenda BL and BQ run once on January 5, from `scripts/mac/every-book-test.sh`.
- **After January 5:** if prices at ProphetX or Kalshi hold up after fees, register a test, then run a pretend-money worker in a Docker container. Jack holds any account, key and switch.
- **Then, January 5–6:** ROADMAP MS-132's final tests, crossed prices and the fantasy test, each once and stopping at week 17 (Addendum BU, ADR-192), and **cancel the paid odds plan before 2027-01-22**.

**Phase 27: real value alerts, boosts and quarterbacks (MS-163–171, ADR-171–179), 2026-12-30.**

- **Real value alerts passed their sealed test** (MS-168, ADR-176, Addendum BJ): prices predicted to be worth 1% or more in the last 3 days were worth +1.58% per unit at Pinnacle's close in 2025 (+0.49 to +2.66, 128 prices). The live checker, the alerts and the value finder use exactly that rule. **2025's game-line prices are now opened; its props and touchdown prices stay sealed for MS-132.**
- **The live checker is on** (since 2026-12-29), and a test notification reached Jack's phone. Alerts are quiet from midnight to 4 am Arizona time. To stop it, see `docs/DEPLOYMENT.md`.
- **Earlier prices and longer odds aren't proven** (MS-169, ADR-177, Addendum BK): −0.1% (−2.1 to +1.9) on 108 prices in 2025. Longer odds are out; early prices averaged +1.4% (−0.7 to +3.6). Don't search 2025's game lines again.
- **Next: Addendum BL** (MS-170) tests both on 2026, with BetRivers, theScore Bet, Bally Bet and Fanatics, once, after week 17.
- **Every Arizona book with a feed is valued live** (MS-171, ADR-179): six credits a check, monthly cap 100,000. A side only an untested book has is marked "Not proven yet", with no size or alert, until Addendum BL. bet365 isn't worth a feed; Desert Diamond posts Bally Bet's odds; BetCris needs a login.
- **Jack approved opening 2026's game lines for Addendum BL** (2026-12-30), once, after week 17's last game on January 4.
- **Bet sizes** (MS-170, ADR-178): half Kelly on the bankroll Jack enters in Account, on the tested list and its alerts only.
- **Boost finder** (MS-163, ADR-171): touchdown chances are lowered 4% after a check on 2023–24 prices; no claim. The page waits on `ANTHROPIC_API_KEY` and `ODDS_API_KEY_BOOSTS` in Vercel and a first real screenshot. The `collector boosts` command works without them.
- **Quarterbacks** (MS-165, ADR-173): ESPN is polled right before each estimate, and a starter who is out or doubtful no longer leads the page. The scorecard still scores the stored estimates.
- **ratings-v1.5 is the shown version** (MS-166, ADR-174). Review it after the season's last game.
- **The site opens on Ratings** (MS-167, ADR-175).

**Phase 26: player-prop price gaps to a yes or no (MS-126–133, ADR-139), started 2026-12-22.** Worktree `MarketScope-ev`.

- **Lead:** prop prices 2% better than Pinnacle's, on Jack's five books: +4.0% (+1.8 to +6.2) on 2023–24, exploratory. The final test is MS-132, on sealed 2025 and 2026.
- **Paid data:** cap 7.0M credits in total; `lake.theoddsapi plan` lists what isn't bought yet. Credits reset 2027-01-01 (check the balance first). **Cancel before 2027-01-22.**
- **MS-127 is done** (ADR-140): inconclusive; only touchdowns go to the final test.
- **MS-128 is done** (ADR-141): the plain rule at six looks is frozen in `prop_rule.json`. Its true edge is probably 1–2%, so the final test may well end "not proven".
- **MS-131, first half done:** half of new prop gaps are still there after 10 minutes (20 games, 5-minute history). No recorder or paid GitHub key is needed.
- **Credits:** about 18,000 left in December, kept as a reserve. 2026 is bought through the games played so far; rerun `fetch` for `main`, `props` and `extra` after each week.
- **MS-130 (Kalshi) is closed** (ADR-159): Jack downloaded the developer agreement, and it doesn't allow this research through the API. MS-151 used prices we already hold instead.
- **Limit orders on exchanges lose** (MS-151, ADR-159): −2.4% once filled. Prices worth +2% are gone within about 30 seconds, so no automatic watcher is built.
- **Coaches' words** (MS-152, ADR-160): GDELT's open archive, 2023–24. Only 197 player-weeks say anything about a role; playing time is inconclusive and prices show nothing to use. No regular pull.
- **Rain unders for passing and rushing wait for the sealed seasons** (MS-153, ADR-161): `run_rain_unders --final` once, after the final test.
- **Recent shortfall against the spread is closed** (MS-154, ADR-162): nothing in 26 seasons.
- **First touchdowns at +1000 or shorter get their own sealed test** (MS-159, ADR-167): rehearsed at +35.0% on 452 bets, a flattering figure. `run_short_firsts --final` once, after the rain unders.
- **A team's first touchdown has a fair price** (MS-159): `team_first --hours 24 --cap 48`, then `--seen` for each price Jack reads in an app. Our feeds don't carry that market; The Rundown does (ADR-167), and nothing is bought. It has no saved prices yet.
- **Next Gen Stats are on the player and game pages** (MS-160, ADR-168): context only, because they didn't improve any forecast. The daily football job fills `nfl_advanced_stats`.
- **TruMedia-style stats are rebuilt from free data** (MS-161, ADR-169): `/players/stats`, seasons since 2016, with routes labeled an estimate. Production holds 3,396 rows (checked 2026-12-29).
- **ratings-v5 failed gate 1** (MS-162, ADR-170; ROADMAP Phase 24c). Valuing an expected QB change and first starts with weights fitted on results didn't help. Learned from the close, a QB change is worth about twice v3's weight and a first start about 0.8 points less; that variant is research only (football rule 7) and wasn't better on 2026. No live version changed.
- **Free lineman data** (ROADMAP Phase 24c, `docs/DATA_SOURCES.md`): SIS DataHub's free blown-block tables are view-only, and we don't pull them. Jack's choice: ask SIS for a research license, hand-copy a local validation panel, or pay for PFF/SIS.
- **Player value stays MS-106** (MS-161): repairing its input errors or adding all public Next Gen fields doesn't predict better. A narrow repair for the 2027 rebuild needs its own registration.
- **The boost finder is done** (ADR-142): `/portfolio/bonuses` values an offer hedged and not hedged.
- **First touchdowns are a new lead** (MS-134, ADR-143): +8.9% at the last look, +18.0% (−1.0 to +36.8) in profit, 2023–24. The rule is frozen in `touchdown_rule.json`. 2+ touchdowns are dropped.
- **Review of 2026-12-23:** findings and order of work are in ROADMAP Phase 26 (MS-135–140). MS-135 is done: Addendum AR and `run_final_test` replace the old design (ADR-144).
- **Rain unders passed on 26 seasons (MS-144, ADR-151):** +11.2% (+1.8 to +20.1) on 503 games; wind isn't proven. The forward test `rain-under` is live since 2026-12-25: `paper place-rain` runs after each odds collection and depends on the Iowa State forecast archive. It has no positions yet. Houston at Philadelphia fit the rule but came before the merge, so it is the first entry on ADR-151's list of missed games. On 2026-12-26 a hung archive connection stopped three paper runs; the step now has a time limit and runs after grading.
- **The OddsJam comparison (ADR-150):** the method is the same, Pinnacle alone is right for props, and the props rule loses its value at a price 0.02 worse. Two separate tests remain registered (Addendum AV, `run_next_tests`); the final test is unchanged.
- **The bet log takes props and shows closing value (MS-142):** `collect:props` saves Pinnacle's last price for logged props within 40 minutes of kickoff. Check after the first logged prop that a `props:close:…` run completed.
- **The live list is ready** (`live_props`, 11 credits a game, first touchdowns included; `--record` keeps what the app showed; run it twice to see what moved): run it about 6 hours before kickoff, when books and Pinnacle have props up, and have Jack check about 20 prices in the apps.
- **The final test's follow-ups are written and rehearsed** (`run_follow_ups`, Addendum AX, ADR-152): Monday totals; the short list, then anytime touchdowns. AN-1 is dropped, because recent injury reports carry no time.
- **The final test also asks if the edge lasts** (MS-148, Addendum AZ, ADR-156): AZ-1 keeps AR-1's bets whose price is still up at the next look, because Jack takes the listed price or passes. MS-133's page and MS-140 need both to pass.
- **S1 is withdrawn, S2 stays in points only** (MS-149, Addendum BA, ADR-157): on paid 2020–24 prices Pinnacle was first in 26.9% of matched changes, not 74%, because the two feeds name different main lines. New studies should measure movement at a fixed line. S3's card carries a caution; it has no retest.
- **The pick log is ready** (`pick_log`, MS-145, ADR-153): log each first-touchdown pick from the account Jack follows, from 2026-12-27 on (31 credits, 30 at the close). Any pick can be added late, but only until the paid plan ends. The study's files are in the gitignored `live/nflfirsttds/`.
- **Situations on player props are closed** (MS-150, Addendum BB, ADR-158): 3,027 rules on 2023–24, none better than luck.
- **The two missing data checks are written** (MS-146, Addendum AY, ADR-154): `prop_check` (is the free prop history real?) and `own_prices` (AD-1). Neither has compared anything yet.
- **Next:** the app price check (about 20 prices; it began on December 25). The watcher's `live:kickoff:…` collections ran on December 24 and 25; check that a paper run now follows each one (ADR-145). After the last regular-season game, follow the order in ROADMAP MS-132.
- **Monday totals (MS-138, ADR-147):** the estimate's error fell from 10.61 to 10.45. The rule was worth +1.1% (+0.1 to +2.2) on 2021–24, just over its bar, so `monday_totals_rule.json` enters the final test, right after AR-1 on its own branch at 2.5% (Addendum AU, ADR-149). The evidence is thin.
- **The touchdown model (MS-139, ADR-148) adds nothing to Pinnacle's price.** A null; it isn't used.
- **Data checks (MS-136, ADR-145):** `data-health.yml` runs daily and fails, which sends an email, when data is late or missing.
- **Paid history backup:** rerun `scripts/history-backup.sh` after each purchase (Jack's iCloud Drive holds the first copy, verified 2026-12-23).

**Phase 25: MarketScope on a phone (MS-123–125, ADR-135), started 2026-12-22.** Built in a cloud session on `claude/adoring-goldberg-abdsku`; it touches only `apps/web` and docs.

- **Done:** the phone shell (MS-123), the daily pages (MS-124) and everything else (MS-125). Desktop is pixel-identical.
- **Next:** Jack is testing on his iPhone. His first fix is in (2026-12-28): ratings on a sideways phone fit, one line per team. Research and Signals are still very long on a phone (about 30,000 px); paging them would change desktop too, so it waits for his feedback.
- **For other sessions:** merge `main` before your next change in `apps/web`. A new or changed table needs a phone pattern (`app/phone.css`; ADR-135 says which). `e2e/mobile.spec.ts` fails if a page doesn't fit.

**Phase 24b: starting QBs, values relative to team, the timed price of a player (MS-156–158), done 2026-12-27.** ADR-164 to 166; ROADMAP Phase 24b.

- **Free lineman data:** none charts every lineman. The 2026 Big Data Bowl tracks no blockers, the 2019 tracking was withdrawn, and SIS DataHub's free tier is view-only. Paid charting (PFF, SIS Pro) is Jack's decision.
- **MS-156** (ADR-165): linemen's values are inflated by team-season (0.61 against 0.21 by chance), but part of that is real. A lineman's team share follows him to a new team, and removing it makes linemen track charted protection worse. **The site keeps MS-106.** DBs' shared value is the team's; a DB-only version can be registered if Jack wants it.
- **MS-157** (ADR-164): no rule claims. The QB term looks too small (slope +1.4) and debuts about 2 points over-rated, both short of the bar. The close prices a QB change about 1.6 times as heavily as the model. A heavier-QB version would need its own registration.
- **MS-158** (ADR-166, Amendment A): from the Sunday-evening open, the line moves about ¼ point per point of our value (claimed). 71% of that comes before Friday's report, and the inactive list barely moves it.
- **Still due:** gate 2 for v3 and v1.2 after week 18 (12 and 14 forward games on 2026-12-27); rebuild the frozen player-value files once nflverse publishes 2026 lineups; MS-077 after the Super Bowl.

**Phase 24: linemen, blockers and absences (MS-113, MS-114, ratings-v4), done 2026-12-22.** ADR-129 to 132; plan in `docs/PLAYER_VALUE.md` §8 and ROADMAP. No migration was needed.

- **Big Data Bowl data** (ADR-129, amended): Kaggle withdrew the 2024 and 2025 editions, so MS-113 uses the 2023 edition (2021 PFF charting) and the 2027 edition (NGS charting of the 2023–25 rookies).
  - Jack accepted both competitions' rules; the files are in `fixtures/bdb/local/` (gitignored).
  - The Kaggle CLI is signed in through the browser (`kaggle auth login`).
- **MS-113 player value 3.0 failed** (ADR-130; Amendments A and B registered before use):
  - team reconstruction ties (Δ MSE +0.00002, rule ≤ 0) and the panel ties;
  - OL stability (0.28 vs 0.33) and held-out charted protection (0.13 vs 0.28) fail.
  - Linemen do differ (charted reliability 0.65), but play data can't place it on the right lineman. **The site keeps MS-106.**
- **MS-114 absences** (ADR-131):
  - half of games have at least 1 point of missing value;
  - the market moves about ⅓ point per point of value after the open (a lower bound, untimed openers);
  - v1.2's residual falls 0.38 per point (detectable).
  - `ratings.value_history` writes the shared point-in-time player-value history (local; the props work can read it).
- **ratings-v4 failed gate 1** (ADR-132): 2026 +0.030 MAE against v3. The value term (−0.26, SE 0.42) adds little beyond v3's memory terms. A published null.
- **Matchup "if he plays / if he's out"** (#208): the shown estimate restated with one absence at zero or full, with win and cover chances from the version's own margin distribution. Regenerate `apps/web/lib/generated/margin-distributions.json` with `python -m marketscope_football.ratings.margin_dist` if a version's params change; a test checks it.
- **Open leads:**
  - a timed version of MS-114's market price on the paid history or the 2026 lake;
  - paid lineman charting (PFF or SIS) is the only route left for individual linemen, and needs Jack's decision.

**Phase 24: remove the limits (MS-115–122), started 2026-12-22.** Worktree `MarketScope-ev`; numbers from ADR-133, Addendum AK and migration 0036 (the player-value session has MS-113/114, ADR-129 to 132 and migration 0035).

- **Why nothing beat luck** (`research/reports/limits-audit.md`): one season of prices, and only 9% of good prices stand at the factory's eight fixed times.
- **MS-115 done:** Jack bought the 5M plan on 2026-12-22; 3,383,970 credits bought every planned pull for 2020–25. The test week cost what was planned, and the paid history matches 99.3% of our own live quotes. The free feed matched only 82% of DraftKings' (Addendum AK, Amendment 1).
- **MS-116 failed** (Addendum AK, ADR-136): prices 1% better than Pinnacle's were worth +1.06% on 2020–22 and −0.43% (−0.82 to −0.05) on the 2023–24 check. The model that picks among them failed too. The value finder no longer shows stakes. The one lead is prices 3% better (+1.23% on 203), never claimed.
- **MS-117 built, and stays off since MS-116 failed** (ADR-134, ADR-136): `live-prices.yml` checks nine books against Pinnacle every minute, stores only better prices (`price_alerts`), and alerts Jack's phone. `docs/DEPLOYMENT.md` has the steps to turn it on.
- **MS-120 done, nothing passes** (Addendum AL, ADR-137): the model adds nothing to the prop market on 2023–24 (+0.022), betting the blend is near zero (+0.4%), and prop prices 2% better than Pinnacle's returned +2.1% (+0.2 to +4.1, 7,519 bets), which misses after correcting for three tests. That last one is the best lead and gets one independent retest in MS-122.
- **MS-119 and MS-121 done** (Addenda AM and AN, ADR-138), on exact times. Monday spreads: nothing (−0.2%). Monday totals: +1.3% (+0.0 to +2.4), a near miss. US prices lagging injury news: +2.3% (+0.3 to +4.9) but only 31 bets in five seasons, so a finalist for MS-122 and no more.
- **Next:** Phase 26. The paid files live in the main checkout: set `ODDS_HISTORY_DIR` to its `fixtures/the-odds-api/local/history`.
- **Dates:** the plan renews about 2027-01-22; cancel before then.

**Phase 23: the system factory (MS-108–112), 2026-12-22; `/portfolio` is live, and its open items moved to Phase 24.** Addenda AI and AJ, ADR-128, worktree `MarketScope-ev`.

- **MS-108 (#187):** early totals on 2026 are inconclusive (+0.49% at the first line, −3.49% on Tuesday).
- **MS-109 (#189):** `research/src/marketscope_research/factory/` makes every one- to three-condition system and tests it against luck. 3,651,898 rules, 36,390 distinct systems with enough games, none passed; the control group fails as it should, and a planted 5% edge is found.
- **MS-110 (#191):** `/portfolio` shows the funnel, a searchable list and a page per system. The hand-picked systems and teasers moved to `/portfolio/benchmarks`. Migration 0034 adds `factory_runs` and `factory_systems`; `system-factory.yml` refreshes `prices` and `closing` at 11:45 UTC. The `openers` slate needs a local spreadsheet, so it is stored by hand (`factory.run --slates openers --store`).
- **Next:** more slates, each under its own addendum: the twelve Arizona books in the lake, moneylines, related markets and weather. Player value 2.0 is finished, and every live page already reads it. For props, expected snaps help and player quality does not (`research/reports/prop-values-exploration.md`); register a version 2 before any week 10+ prop price is read. Then the quarterback term in the model total. Injury weights add nothing with the old values; retest with the new ones.
- **Disclose at confirmation:** the exploratory scan read 2026 weeks 10–15, which overlap AC-1's confirmation weeks. AC-1's rule was already frozen; its report must say so (the code now prints it).

**Phase 22: player value 2.0 (MS-106–107, ADR-127), 2026-12-22.** Plan and results: `docs/PLAYER_VALUE.md`.

- **Why:** Jack's review of `/players` (a 2-game QB 6th, backup RBs high, Kyren Williams above Corum, 365-day games, line ranks like team ranks). The diagnostics (`apps/football/reports/ms106-diagnostics.md`) found seven defects in MS-067b's values.
- **MS-106 (pre-registered `ratings/design_ms106.py`):**
  - **Method:** pressure, passing and run components; position-specific penalties; penalties charged to the player; every rate shrunk by its reliability; role and market priors; season, forecast and current views.
  - **Both rules pass:** team reconstruction Δ MSE −0.0011 (not significant), All-Pro panel +0.019. QB values are now on the points scale.
  - **Not fixable with free data:** individual linemen and blocking TEs (cross-validation gives individual linemen the heaviest penalty).
- **MS-107 (site):**
  - migration 0033 adds quality, expected plays, components and the `current` kind;
  - `/players` opens on season value (ranked by WAR), with a current view;
  - player pages show components;
  - the daily `ingest player-values` reads the frozen `ratings/player_values_ms106.json` (rebuild it before the 2027 season).

**ratings-v3 (ADR-122, ADR-126), 2026-12-22.**

- **Pinned files:** the pre-nflfastR 7.0 play-by-play 2012–25 is pinned by checksum and backed up in the private bucket.
- **v3 is live as a candidate:** v1.2's design re-fitted on 7.0 is non-inferior in 3 of 4 comparisons; against v1.1 in 2026 it's +0.101, missing the bound by 0.001.
- **Builds kept apart:** it runs in its own build (`MARKETSCOPE_PBP_BUILD=7`, a separate Actions cache).
- **Gate 2:** 40 forward games.

**Phase 21: a portfolio you can follow (MS-102–105), 2026-12-22.** Our ADRs are 124 and 125.

- **MS-102:** teasers are two-leg tickets (`paper_teasers`) that could really have been placed, settled at a price the reader picks. At −125 the main system is 12–11, −1.4 units. DraftKings' own rules say −135, where the average leg only breaks even; Jack still has to check the price in each app.
- **MS-103:** every system is described on `/systems#guide` and when chosen on `/portfolio` (`lib/systems-guide.ts`, `run_f10_model.py`).
- **MS-104:** the owner's "This week" board values every system's pick against live Pinnacle.
- **MS-105 discovery (Addendum AG, weeks 1–9):** AG-1 slope +0.018 (+0.009 to +0.028) and AG-2 weight +0.24 (+0.05 to +0.44) pass; AG-3 fails (−3.8% at the close). Mixing model and market at the right weight returned +7.2% (−1.2% to +15.8%, 558 bets) at a 2% cutoff, one of three tried. Addendum AH registers that rule for week 10 onward.
- **After the last game:** download the later prop weeks, then run `run_props_model --phase confirmation` once (AG and AH). It needs `fixtures/oddspapi/local/props_model_ms105.pkl` (SHA-256 in the fit report); don't delete it. AC, AE and AD-1 (`own_prices --final`) run at the same time. "The last game" is the Super Bowl: the code refuses earlier.

**Phase 20: stability, speed, five tabs (MS-097–101), done 2026-12-21.**

- **MS-097 (#165, ADR-110):** the hangs came from postgres.js pipelining through Supabase's transaction pooler. The site now uses node-postgres with time limits. After any change to the client, run `pnpm --filter @marketscope/db pool-check` against production; CI has no pooler.
- **MS-098 (#168):** no link prefetching (`AppLink`, enforced by lint), index lookups for the ratings version and freshness, cached `/data` coverage, loading states.
- **MS-099 (#170, ADR-111):** five tabs from `lib/navigation.ts`; `/nfl` holds Board and Best price; `/shop` redirects.
- **MS-100:** charts already load only where they are shown; zod no longer reaches the browser.
- **MS-101 (ADR-112):** the ratings and projections jobs write only the seasons whose content changed.

**Phase 19 (ROADMAP), started 2026-12-21; MS-090 to MS-095 built.** Our ADRs are 106–109, 120 and 121.

- **MS-090–093 (ADR-106 to 109):** storage thinned from 452 to 284 MB (check `/data` before adding large tables), ten books in the live feed, the owner role and My books, the portfolio at any book's price, and a log of real bets.
- **MS-094 discovery (#169, Addendum AC):** crossed prices met their registered rule (+3.28%, 86 positions), but only 1 of the 6 we could check against our own snapshots showed the same line and price, so the card says inconclusive. Pinnacle leans failed (−0.30%). The soccer rule never bet.
- **Live Pinnacle (#171, ADR-120, Addendum AD):** a reference only, never in consensus or v1 signals. It lets AD-1 test the crossed-price rule forward on prices we saw ourselves.
- **MS-095 (#172, ADR-121):** the value finder (`/nfl?view=value`), the bonus calculator (`/portfolio/bonuses`) and the brief on each game page. All three are owner-only and check `currentOwnerId()` themselves.
- **MS-096 props, discovery (Addendum AE):** crossed prop prices met their rule (+2.87%, 456 positions), but the other retail closes say +0.6% and the bets returned −4.7% (−13.0% to +4.0%), so the card says inconclusive. Unders broke even (−0.2%).
- **No near-live prices from OddsPapi:** its docs now limit free history to finished games, so the permission email was dropped. Caesars, bet365 and Fanatics stay history-only.

**Phase 18: the champion lens (MS-076–078), done 2026-12-21.**

- **MS-076a (#144, ADR-097):** the Season/Week pickers on `/ratings`, `/projections`, `/matchups` and team pages follow the chosen season (`components/season-week-picker.tsx`). A past season opens on its final snapshot (after the Super Bowl). A hidden `from` field keeps it working without JavaScript.
- **MS-076b (#146):** completed seasons show each playoff team's exit round ("★ Champion", "Lost SB", …) from `seasonOutcomes` (`nfl_games` finals, franchise-mapped), on every week of that season. They are hindsight labels; the ratings stay point-in-time.
- **MS-076c (#148):** ratings archive 2003–15 (`ingest ratings-archive`). The filter burns in from 2002 with frozen params and writes only 2003–15. The stored 2016+ ratings are unchanged. The extended replay differs from them by up to 0.15 AdjEM in 2016 (special teams' slow carryover from the 2012 start), under 0.002 from 2023; tolerance 0.2. Production holds 2003–2026 for v1, v1.1 and v1.2, plus nflverse schedules 2003–15 (3,471 games). Game context stays 2016+ (`CONTEXT_FROM`: old stadiums aren't in the venue list).
- **MS-077 (#149 pre-registration, Addendum AB; #151 results, ADR-099), descriptive:**
  - Before the playoffs the champion ranked top 5 in 15 of 23 seasons, #1 in 2: about as well as Elo, SRS and point differential (within noise).
  - After the Super Bowl our #1 is the champion 8 of 23 times against Elo's 17: tables built on results count the playoff wins themselves (KenPom's pattern).
  - On all 265 playoff games the models are within noise of each other, and the close is best.
  - The pre-playoff simulation gave the eventual champion 13.5% on average, against a uniform 8.0%.
  - No rating changes (Jack's decision: the champion is an evaluation lens only). Lead for later: in 7 of 14 missed champions, someone other than the main QB started the last regular-season game.
  - Report `apps/football/reports/champion-lens.md`; card on `/research` (34 studies now).
- **MS-076d (#155):** projections for the 2003–15 archive (`ingest projections-archive`, written to production; `/projections` labels them as ratings-only).
- **MS-078 (#156 pre-registration, #159 results, ADR-103):** backup-QB games in the rating filters. K1 chose no down-weighting (KAPPA 1) in all 8 test seasons, identical to v1.1; K2 (last two regular-season weeks) passes the rule at −0.003 MAE but isn't significant (Holm p 0.30). No rating change; K2 is eligible only bundled into a future pre-registered version. Report `reports/ms078-backup-qb.md`; `/research` card (35 studies).

**Phase 17: the quantitative method layer (MS-069–075), done 2026-12-21.** From two public quant notes (Jack's X posts):

- MS-069 shared quant core: `pricing.ts` and `quant.py` held to one parity fixture (ADR-090).
- MS-070 evidence ladder and power on every `/research` card (ADR-092).
- MS-071 trials ledger: 74 registered, 73 run, 17 claims against about 1.8 by chance, 8 confirmed (ADR-094).
- MS-072 hypothetical quarter-Kelly sizing at evidence level 4 only (0 today), the `/portfolio` risk fan and the `/methods` calculator (ADR-096).
- MS-073 no favorite–longshot bias at the close, slope 1.03 in both periods (Addendum Y, ADR-098).
- MS-074 best-price hold 1.9–3.4% against 4.6–4.8% at one book; middles land 4.1% against an 8.2% break-even; locks unverified (Addendum Z, descriptive, ADR-100).
- MS-075 Polymarket moneylines as a research-lake add-on via OddsPapi's free history, local research only and never on the site (Jack's decision after the terms check, ADR-102); almost never the best price after its fee; its K1 test not registered (a power check showed the sign).

**Phase 16: injuries, news, player value and the model against the market (MS-061–068).**

- **Live now:**
  - ratings-v1.1 is shown. ratings-v1.2 (ADR-085) runs as a candidate in every run; gate 2 comes after 40 forward games.
  - Kickoff windows run as a looping game-day watcher (ADR-101), because GitHub fired 3 of about 110 ten-minute triggers on 2026-12-21. It writes a post-inactives estimate per window (ADR-084); only `estimate_kind = post_inactives` closes a window (migration 0026; the bug was found by Jack's assistant Dot). Hourly news and odds collection still lose scheduled runs; an external scheduler (token secret, Jack's approval) is the fallback.
  - ratings-v1.4 (v1.2 + forecast-value availability) failed gate 1 (ADR-105: +0.113 MAE on 2023–24), a published null; v1.2 stays the live candidate.
  - **Player value on the site** (#157): `/players`, `/players/[id]` and team pages, written daily by `ingest player-values` (football-data.yml) from the CC-BY-SA files `ratings/season_values_ms067b.json` and `player_values_v1_4.json`; migration 0028 applied to production (13,758 season rows, 2,174 forecast rows).
  - `postgame.yml` refreshes ratings, projections and estimates when nflverse publishes play-by-play.
  - Free news: ESPN hourly (`NEWS_ESPN=on`, ADR-083) and Sleeper daily.
- **MS-063–066 (ADRs 080, 082, 086):**
  - the line prices a missing QB;
  - long absences and receiver target shares pass barely and are in v1.2;
  - of 24 free advanced-stat candidates only the OL pass-protection plus-minus passes (r +0.41 with on-field lineup plus-minus);
  - ratings-v1.3 (v1.2 + OL) failed gate 1 (ADR-087).
- **MS-067 (ADR-091), player value for every position:**
  - lineup plus-minus (343k plays, 2016–25) with box-score priors;
  - points and wins above replacement for every player (`fixtures/model/local/ms067_values.parquet`; FTN-derived values are CC-BY-SA, ADR-088);
  - in the model: −0.005, not significant, but the weight converges to the expected −1 as seasons accumulate.
- **MS-068 (ADR-089), the model against the line (2016–2026, rolling origin):**
  - nothing against the close;
  - the line moves toward the model from the opener (+0.38 per point, every season), and CLV grows with the disagreement;
  - hypothetical returns are positive only at 5+ points (59 games).
  - The forward test runs in the paper portfolio: `place-openers`, strategies `model-edge-open-3/-5/-prop`, stake column (migration 0027). It counts only positions placed within 12 h of their quote, so the first 13 are excluded.
- **QB diagnostics → MS-067b (ADR-091 amendment, ADR-093):** MS-067's values are forecast-scale (on the points scale out of sample, compressed ~3.7× in-season). MS-067b's season value fixes the Tagovailoa artifact (21st, Mahomes 4th) but is still compressed 2.8× for QBs; C3 (forecast-value availability) passes the rule, not significant; C3b (QB term from player value) fails. ratings-v1.4 was pre-registered from C3 only and failed gate 1 (ADR-105).
- **MS-068 confirmation (Addendum AA, ADR-095):** free 2022–25 openers. AusSportsBetting's spreadsheet (Jack downloaded it; bet365 2022–24 eligible, betr 2025 not) and one approved ESPN pull (~850 requests; ESPN BET openers from Nov 2023; 2025 ineligible). E2 (the line moves toward the model, +0.23) and D3 (line-move CLV +0.8 to +1.2) confirmed on 2022–24; E2-5 (return at 5+) not (+7.9%, 77 bets). Bridge: the effect needs early openers. The Odds API ($59) stays optional, for Pinnacle openers at a fixed lead time.
- **American spelling** across the repo (#137); CLAUDE.md carries the rule.
- **Evaluation protocol** (a9d5b45): rolling origin with test seasons 2019–26 and season-block intervals, for every new study.
- **/research** shows MS-063–068 cards on the MS-070 evidence ladder.

## Done so far

- **Phases 0–6:**
  - board, collector, API/UI, Supabase/Vercel, replay
  - signals and the outlier study
  - OddsPapi backfill, `/data`, EXPLAIN review

  ADRs 001–027.

- **Phase 7 (MS-024/025):**
  - Market-movement ML: pre-registered gate, leakage audit, baselines plus logistic regression.
  - v1: test AUC 0.72, but the Brier and log-loss gains are not yet distinguishable from the constant. Direction: no skill.
  - Results in `docs/MODEL_CARD.md`.
- **MS-026** (PRs #21/#22):
  - `nfl_teams`, `nfl_games`, `nfl_ingest_runs`; 3,033 games 2016–2026; all odds events linked.
  - nflverse close vs our consensus: r = 0.996, so it serves as the benchmark for 2016–25.
- **MS-027:**
  - **#23, team-game stats:**
    - Play-by-play Parquet cache with a manifest.
    - `nfl_team_game_stats`: 5,682 team-games, raw EPA plus the model channel (luck-adjusted, capped, WP-weighted EPA), Five Factors, pace/PROE, drives, special teams (ADR-029).
    - Counts match nflverse team stats 100%; EPA r = 0.996.
  - **#25, availability:**
    - `nfl_player_game_snaps` and `nfl_injury_reports`, a point-in-time history. Live rows have been captured twice daily since 2026-10-18 (ADR-030).
    - P(plays | status): Out 0%, Doubtful 0.9%, Questionable 68%. The practice-status gradient weakened in 2023–25.
  - **#26, coaching:**
    - `nfl_coaching_staff`: 1,473 sourced, validated spans; exactly one HC, offensive and defensive play-caller per team-week (ADR-031).
    - **nflverse head coaches are stale for 2024+ interims and the 2026 season.**
    - Offensive play-callers are sourced for 69% of team-weeks, defensive for 10%.
  - **Daily `football-data.yml`:** 13:00 UTC runs everything; 23:00 UTC runs injuries only. Uses the existing `DATABASE_URL` secret.
- **MS-028** (#27):
  - **Weather:** `nfl_weather_forecasts`, Open-Meteo Previous Runs forecasts at leads 0/1/3/7 days for 2024+, 546 games.
    - Temperature r = 0.98 at 1 day.
    - Wind r = 0.74 at 1 day but 0.34 at 7 days.
  - **Context:** `nfl_game_context` (6,066 team-games): rest, travel, time zones, body clock, altitude, road streaks, coaching tenure.
  - **Venues:** a 49-venue catalog, with overrides for nflverse's mislabeled 2025 international games (ADR-032).
  - Week-18 incentives move to MS-034.
  - Footer now credits Open-Meteo and the injury/snap sources.
- **MS-029** (#28): evaluation harness in `apps/football/src/marketscope_football/eval/` (ADR-033).
  - Walk-forward runner: results removed before `predict`; the runner refuses 2025 unless MS-032's one-time run asks.
  - Pre-registered `eval/design.py`; paired game-bootstrap scoring; ablation runner.
  - 2023–24 margin MAE: close 9.84, Elo 10.33, SRS 10.37, market-implied 10.37, naive 11.16. Elo/SRS trail the close by ≈ 0.5 (paired CI ±0.25).
  - Report: `apps/football/reports/benchmarks.md`; summary in RATINGS.md Results.

- **MS-030** (#29): Kalman unit ratings in `apps/football/src/marketscope_football/ratings/` (ADR-034).
  - One filter per channel: pass, rush, success rate, points per drive (offense/defense + league mean); special teams.
  - ML fit on 2016–22, frozen in `ratings/params.json`; burn-in from 2012 (play-by-play 2012–15 now cached).
  - **2023–24: ties Elo/SRS** (MAE 10.33; paired CIs ±0.2). Better in weeks 1–4 (−0.31 vs SRS). The bar (beat Elo/SRS) is not met by unit ratings alone.
  - Ablations: none of luck/cap/WP weighting/channels/play-caller continuity is distinguishable; the filter beats a half-life ridge (+0.17).
  - Report: `apps/football/reports/kalman-ratings.md`, including current ratings through 2026 week 6.
  - New dependency: scipy 1.16.3.

- **MS-030b** (#30): the KenPom contract (ADR-035).
  - `rating_snapshots` (migration 0012, RLS): AdjEM/AdjO/AdjD/AdjST/AdjPace with SEs and ranks, luck + decomposition, SOS (played, remaining, non-division), Five Factors, prior weight. Every team after every week since 2016 (≈ 7.4k rows); `ingest ratings` rebuilds it daily (Actions cache for play-by-play).
  - A pace filter feeds AdjPace and totals: 2023–24 total MAE 10.22, −0.36 vs naive, +0.26 vs the close.
  - Luck fits: logistic on per-game net adjusted EPA (home term kept: home teams beat their efficiency by ≈ 1.4 pts); Pythagorean exponent 2.79.
  - Classic KenPom agrees with the Kalman ranks: ≈ 0.6 at week 4, ≈ 0.92 at the end of the season.
  - Report: `apps/football/reports/ratings-contract.md`, with the current table and model estimates for next week.

- **MS-031a** (#31): QB layer (ADR-036).
  - Expected starter: previous starter, injury report (Out/Doubtful → depth chart), week-1 depth chart; Questionable plays 64%. Names the actual starter 92% of the time (vs 88%).
  - QB ratings (shrunk, decayed adjusted EPA/dropback; replacement −0.106), team QB baseline, game feature.
  - 2023–24: overall null (Δ −0.00); QB-change games −0.19 (CI −0.53 to +0.16); oracle starter would add 0.08.
  - Play-by-play cache now includes `passer_id` (Actions cache key bumped to `pbp-v2`).

- **MS-031b** (#32): non-QB availability (ADR-037).
  - Expected absences per group (OL, WR/TE, RB, front 7, DB) = Σ P(miss | report or IR) × recent snap share; OLS positional values (OL −0.72, WR/TE −0.84, front 7 −0.55, DB −0.57; RB −2.41 noisy).
  - **2023–24 model MAE 10.25** (Elo 10.33, SRS 10.37, close 9.84); availability +0.08 (CI −0.00 to +0.17); vs Elo −0.08 and vs SRS −0.12, CIs include 0.
  - Report next-week estimates show QB and absence contributions.

- **MS-032a** (#33, rebase-merged to keep the pre-registration commits): factor selection and probabilities (ADR-038; rules pre-registered in separate commits).
  - None of 10 candidates kept (rest, bye, travel, time zones, body clock, altitude, division, playoffs, new HC, new play-caller); RB absence dropped.
  - Key-number margin distribution adopted (3 → 2.9×, 7 → 2.0×, ties 0.04×).
  - The model's cover probabilities vs the close are worse than a coin flip (no information against the market).

- **MS-032b** (#34, rebase-merged; #35 docs): ratings-v1 (ADR-039).
  - Frozen: params sha256 `c2f6ed74…` pinned and test-guarded.
  - **2025 test (once): MAE 10.06** (Elo 10.19, SRS 10.19, market-implied 10.30, close 9.67); vs Elo −0.13 (CI −0.42 to +0.17); vs close +0.39 (CI +0.07 to +0.70). Cover probabilities vs the close worse than a coin flip.
  - `model_runs` + `model_predictions` (migration 0013); daily `ingest predictions` (append-only, before kickoff) and `ingest model-runs`.
  - Parameter-comparison table in RATINGS.md.

- **MS-033a** (#36): ratings UI (ADR-040).
  - `/ratings`: KenPom table with week time machine, sortable ranks, AFC/NFC filter, ± SE, diverging rank shading.
  - `/teams/[abbr]`: ratings header, AdjEM trend with SE band, Five Factors with ranks, luck decomposition, schedule (opponent ranks then/now, last pre-kickoff model estimate), coaching staff.
  - `/api/ratings`; `queries/ratings.ts` with integration tests; synthetic ratings seed (`synthetic-demo`) and e2e tests; EXPLAIN on production (< 10 ms each).

- **MS-033b** (#37): matchups, scorecard and game panel (ADR-041).
  - `/matchups`: a week's games (default: the next week with an unplayed game) with model scores, win probability, a contribution waterfall (ratings, home, QB, absences), expected QBs, the board consensus (or the nflverse close once final), and quality/excitement scores.
  - `/model`: the live forward test (last pre-kickoff estimate vs result and close: margin MAE, Brier, total MAE, paired bootstrap CIs from 30 games, weekly table, calibration from 50) and the 2025 test record from `model_runs`.
  - Game pages: a model panel for the linked football game. `/api/matchups`, `/api/model`; `queries/model.ts` with integration tests; nav adds Matchups.
  - Forward test so far: 18 estimates, 0 scored (it began with today's week-6 late games).

- **MS-034** (#38): season simulation (ADR-042).
  - `ratings/simulate.py` (pure: posterior strength draws with full covariance + weekly drift, key-number games, NFL tiebreakers through SOS then coin flip, bracket with re-seeding) and `ratings/project.py` (point-in-time inputs from the running model; next week = full model estimate; final-week rest for clinched #1 seeds).
  - Game noise 12.64 (fitted 13.05 minus rating-error variance 10.55 pts², 2016–22) in `ratings/simulation.json`.
  - Tiebreakers reproduce every 2016–24 playoff field and Wild Card matchup (fixture `tests/fixtures/results_2016_2024.csv`).
  - Backtest 2016–24 (`reports/season-sim.md`): vs home-field coin flips, Brier playoffs −0.0077, division −0.018, #1 seed −0.005, wins MAE −0.22 (all CIs exclude 0); calibrated (70–80% → 69%); Super Bowl no skill; rating uncertainty ≈ no effect on scores.
  - `season_projections` (migration 0014, RLS), daily `ingest projections` (every week since 2016; 10k sims current season, 2k history); `/projections`, team-page season outlook (win distribution, odds by week), `/api/projections`; nav adds Projections.

- **MS-035a** (#39, rebase-merged; #40 fixed the SHA references): research studies (ADR-043).
  - `research/PREREGISTRATION.md` (R1–R7) committed and pushed before any study code.
  - `football_studies.py` + `run_football_studies.py` → `research/reports/football-studies-v1.md`:
    - **R1:** consensus 6 days out as accurate as the close (+0.03, −0.26 to +0.28; 77 games); no book beats the consensus.
    - **R3:** inconclusive (29 of the 30 windy games the gate needs); the market lowers totals ≈ 0.19 pts per mph.
    - **R4:** ratings carry no information beyond the close (claim not met; 2023–24 slope −0.11). Exploratory: 2026 consensus moves toward the ratings (+0.10 per pt of gap).
    - **R5:** market does not overrate lucky teams; luck does not persist.

- **MS-035b (#41, rebase-merged so the addendum stays first):** R6, R7 and the `/research` page (ADR-044).
  - **Addendum A** to `research/PREREGISTRATION.md` (145a5de on `main`; first pushed as 9314b78 in PR #41), committed before any R6 or R7 code. It fixes:
    - R6's weight rule: the Brier-optimal weight on the previous 4 week slots, model weight capped at 0.60.
    - R7's measure: observed points per drive, because filtered ratings already embed play-caller continuity in their reversion.
    - The continuity definitions.
  - **R6** (`apps/football/.../ratings/blend.py`, `run_blend.py` → `research/reports/r6-model-market-blend.md`, 570 games, 2023–24 walk-forward, frozen params):
    - Result: the blend is **worse** than the close, Δ Brier +0.0026 (+0.0006 to +0.0047).
    - The weight was 0 in 30 of 44 weeks.
    - A fixed 35% model weight was also worse. nfelo's gain does not replicate.
  - **R7** (`football_studies.py`, `run_playcaller_study.py` → `research/reports/r7-play-caller.md`, 256 pairs):
    - Play-caller: no continuity effect once the QB is held fixed, +0.02 (−0.22 to +0.25).
    - QB continuity matters: +0.33 (+0.04 to +0.61).
    - Defense: no effect.
    - Scheme: 19 movers, nothing clear.
    - Implication: ratings-v1's play-caller-keyed reversion probably proxies QB changes. That is a candidate for a future version.
  - **`/research`:** a static page from `lib/research-studies.ts`, with numbers copied from the reports and unit-tested for consistency. The nav link is enabled, plus e2e and mobile checks.

- **MS-035c, part 1 (#43): coaching-data audit (ADR-045).** Prompted by Jack's spot checks.
  - **Week-by-week coordinator audit:** `coaching_audit.py` compares each game with Wikipedia staff-template revision history. It found 13 missing mid-season coordinator changes (e.g. 2025 NYJ Wilks → Harris; 2017 OAK, 2018 ARI/MIN/TB, 2019 LAC, 2020 ATL/LV/NYJ, 2022 CAR/IND, 2024 NYJ, 2025 NYG). It now reports 0 unexplained (`reports/coaching-audit.md`).
  - **Defensive head coaches checked one by one:** 21 sourced overrides: Allen (NO 2022–24), Eberflus (CHI 2024), Quinn (ATL 2016 from week 13), Ryans (HOU 2025 weeks 1–3), Kuhr (NE 2025 from week 2), Ulbrich (NYJ 2024), Patricia (DET 2019), Saleh (TEN), Minter (BAL), Hafley (MIA 2026).
    - Verified correct: Flores (MIN), Payton taking over from Webb in DEN week 5 2026, Ryans taking over in HOU in October 2026, and Glenn (NYJ 2026).
  - **New basis `shared`:** BUF 2016 and 2025, DET 2019, ATL 2020. Team pages now show "calls defense (assumed)" for rule-only rows and "(shared)" for split calling.
  - **Effect:** defensive rule-only weeks drop from 90% to 86%. On 2023–24, margins move 0.05 pts on average; MAE goes from 10.268 to 10.259. R6 is unchanged (+0.0026).

- **MS-035c, part 2 (#44, rebase-merged so addendum B stays first): historical injury studies (ADR-046).**
  - **Addendum B** (00d778b on `main`; first pushed as f431f0a in PR #44), committed before any code.
  - **R2h** (`ratings/injury_priced.py`, `run_injury_priced.py`; 2016–24 walk-forward, 2,367 games): ATS residual per point of the model's availability adjustment is +0.11 (−0.27 to +0.50), so no claim. The close has priced injuries by kickoff.
  - **R2w** (`football_studies.injury_events`/`r2w`, `run_injury_moves.py`; 2026 weeks 1–6, 77 games, 80 events): the consensus moved **+0.40 pts toward the opponent per newly-out starter** (+0.14 to +0.73). **Claim met**, the first in MS-035. Non-QB only: +0.30 (added after the result, labeled). Only 5 QB events.
  - **R7 re-run** on the corrected production staff: unchanged (+0.02, −0.23 to +0.25; QB +0.33).
  - **`/research`** now lists 9 studies (R2h and R2w added).

- **MS-036 (#46, rebase-merged so the design commit stays first): football features in the market-movement model (ADR-047).**
  - Pre-registered design `ml/design_football.py` (9c3ef34 on `main`; first pushed as 85fd030 in PR #46).
  - Point-in-time features (`ml/football_features.py`, with a leakage test): rating gap, in-game injury signal from snap counts, forecast wind and change, rest and travel.
  - Same v1 protocol (`ml/experiment_football.py`, `run_market_football.py`, `research/reports/market-football-v1.md`, MODEL_CARD §1b):
    - **Will it move:** no lift (Δ Brier +0.0011, −0.0015 to +0.0039).
    - **Direction:** worse (+0.0373, +0.0045 to +0.0776), overfit on 152 training rows.
    - **Exploratory:** the injury family came closest (−0.0025, −0.0052 to 0.0000).
    - **Forward check:** pending (13 and 6 live games labeled; needs 15).

- **MS-037 (this PR): portfolio release (ADR-048).**
  - **Architecture:** ARCHITECTURE.md rewritten (Mermaid system diagram, pipeline, schema overview, boundaries, security model).
  - **README and case study:** README rewritten with screenshots; new `docs/CASE_STUDY.md`.
  - **Accessibility:** `e2e/a11y.spec.ts` runs axe-core WCAG 2.1 AA checks on every page. Fixed `--color-subtle` contrast, secondary text on rank cells (`rankText`) and color-only links, and added a skip link (ACCESSIBILITY.md).
  - **Screenshots:** `e2e/screenshots.spec.ts` (opt-in) captures the synthetic database into `docs/screenshots/` (14 images, 3.9 MB).
  - **Secret audit:** clean (SECURITY.md): no secret value or pattern anywhere in history, and no env file ever committed.
  - **Wording:** "password-protected", not "private" (Jack confirmed the site is public behind the password).

- **MS-038 (#49): invite-only accounts (ADR-049).** Rolled out 2026-10-19: `BETTER_AUTH_SECRET` added on Vercel (separate values for Production and Preview), migration 0015 applied, and Jack's account created.
- **MS-038b (#50): password rule.** At least 9 characters, plus a capital letter and a special character (`lib/password-policy.ts`, server hook plus CLI plus form, tested).
  - **Library:** Better Auth 1.7.7 (username or email + password), with the five `auth_*` tables (migration 0015, RLS).
  - **Proxy:** session-checking, failing closed without `BETTER_AUTH_SECRET` on Vercel.
  - **Pages:** `/login` (polished card, show/hide password, generic errors) and `/account` (change password, sign out). The header shows the user and "Sign out".
  - **Account CLI:** `pnpm --filter @marketscope/web users list | create | reset-password | sign-out`, with a hidden prompt and confirmation for non-local databases.
  - **Hardening:** 5 attempts a minute per IP (in Postgres), same-origin guard on `/api/auth/*` writes, origin check forced on, open-redirect guard on `next`, allowed hosts.
  - **Tests:** `tests/auth.integration.test.ts` (hashing, sign-in by username or email, generic failures, rate limit, no sign-up, origin, reset ends sessions); unit tests for the redirect, message and same-origin helpers; e2e auth specs and a signed-in session for the rest.

- **MS-038 rollout finished:** Jack signed in; `BASIC_AUTH_USER` and `BASIC_AUTH_PASSWORD` were deleted from Vercel.
- **MS-040 (#51): ML Lab page and chart text alternatives.**
  - `/ml-lab` shows the market-movement experiments with verdicts checked against the claim rule.
  - Line-history charts get screen-reader summaries, and the rating trend gets a data-bearing label.
- **MS-039 (#52, rebase-merged): ratings-v2, not adopted (ADR-050).**
  - Design `ratings/design_v2.py` (adc7fdf on `main`) plus a clarification (e7a5372), both pushed before the fit (as bae64e9 and 1f9b3ba).
  - QB-keyed offensive reversion: 2016–22 likelihood 38.4 vs 38.6 for v1's structure refitted on the same data, so the rule fails. 2023–24: Δ MAE −0.005 (−0.035 to +0.026).
  - Fitted carryover is higher when the QB changes, because the game layer's QB term already models the new starter.
  - Report `apps/football/reports/ratings-v2.md`; no `params_v2.json`.

- **MS-041 (#54): data-source evaluation (`docs/DATA_SOURCES.md`, ADR-051).**
  - **OddsPapi** (free, tested): minute-level history with limits for Pinnacle, Circa, Bookmaker.eu/BetCRIS, Kalshi, Novig, ProphetX and SBOBet, plus the US retail books. No WebSocket on the free plan.
  - **The Odds API:** plans run $30/$59/$119/$249. Historical data goes back to 2020 in 5-minute snapshots since September 2022 (paid only). Pinnacle is in `eu`, with a delay; no Circa.
  - **SportsGameOdds Pro** ($299): sub-minute, with Pinnacle and Circa.
  - **Splits:** Sportradar (licensed, quote) or SharpAPI ($229, DraftKings/Circa, 48 h history, terms to confirm).
  - **Recommendation:** stay free for MS-042/043; then The Odds API at $59/month for live 5–10-minute snapshots, and optionally one month at $119 for a 2022–25 backfill.
  - **Security:** the OddsPapi account endpoint echoed the API key into the session; Jack rotated it on 2026-10-19.

- **MS-042 (#55, #56): minute-level line moves (ADR-052).**
  - `line_moves` (migration 0016): one row per change to a book's main line, both sides and reference-book limits together; suspensions of 60 s or more are rows without prices. Changes under 1 s apart are merged; 14 days before kickoff are kept.
  - Books: Pinnacle, Circa, Bookmaker.eu (references, never on the board) plus DraftKings, FanDuel, Caesars, Hard Rock.
  - Backfilled all 92 finished 2026 games: 132,952 rows, 23 MB (about 70 MB a season). Cross-check against the stored snapshots: 99.99% match.
  - The import was re-run as v2 after v1's rows turned out to be half FanDuel limit changes.
  - Replay page: a "Minute-level line moves" panel with step charts per book (references dashed), ranges, and a change log showing which book posted each number first.
  - Nightly `line-moves.yml` at 11:00 UTC (repo secret `ODDSPAPI_API_KEY`, approved and set 2026-10-19).

- **MS-043 discovery (#57, rebase-merged; ADR-053).**
  - Pre-registration Addendum C (`dd570b1`) before code; code and tests (`fa4afd5`) before the first run; Addendum D (`3acbccf`) registers a post-hoc split for confirmation only. SHAs are main's after the rebase merge (#57).
  - Results on weeks 1–6 (91 games):
    - **S1:** Pinnacle moved first in 0.741 (0.680–0.798) of matched changes with retail books.
    - **S2:** stale retail numbers +0.44 (+0.36–+0.52) points of CLV, mostly the half-point head start; hypothetical cover 53.7% vs 52.9% break-even.
    - **S3:** steam continues +0.17 (+0.01–+0.34) points.
  - All three are "discovery claims" on `/research`; signals wait for confirmation.

- **MS-044 (#59, rebase-merged; ADR-054): Wong teasers.**
  - Addendum E (`d431cb9`) before code; code (`33238e4`) before the first run. SHAs are main's after the rebase merge (#59).
  - Primary (V0, 2016–25): 75.7% (72.5–78.9%) of 687 legs vs the −125 break-even of 74.5%: **no claim**. V1 (total ≤ 49) 76.8%; V2 (also road teams) 80.2% but weaker in 2024–25.
  - 2026 to date at −125: +0.2 units at the nflverse close, −1.6 at Caesars' own lines (16 teasers).
  - Engine `research/backtest.py`, systems `systems.py`, runner `run_systems.py`; `/systems` page from a generated JSON.

- **MS-045a (#61, rebase-merged; ADR-055): system catalog F1–F10.**
  - Addendum F (`b41edfb`) before code; code (`2c75e7e`) before the first run (main's SHAs).
  - 0 of 10 supported (Holm plus a 2024–25 check). Best: F8 primetime unders, 54.7%, not significant. F10 (walk-forward ML) 48.6%, no better than the rules. Re-run in MS-045b after fixing a neutral-site context join; the first run's F10 "worse than chance" claim was an artifact and is withdrawn (ADR-055).
  - `/systems` now shows the catalog table.

- **MS-045b (#63, ADR-056): paper portfolio.**
  - `paper_positions` (migrations 0017/0018): placement immutable by trigger, live rows undeletable, quotes and live placement before kickoff.
  - `research/paper.py` places (live), reconstructs (finished games) and grades (result, Pinnacle close, CLV). `paper-portfolio.yml` places after each collection and grades at 11:30 UTC.
  - `/portfolio`: cumulative units and mean CLV by strategy, a strategy table with backtest verdicts, and open and graded positions. Synthetic positions in the e2e seed.
  - Found and fixed a neutral-site context join in the catalog loader; re-run unchanged at 0 of 10, and F10's earlier "worse than chance" claim withdrawn (ADR-055).
  - Production: 245 reconstructed positions for weeks 1–7, all graded; live placement starts with the next game inside the 6-hour window.

- **MS-046 discovery (#64, rebase-merged; ADR-057): ML on minute-level market state.**
  - Addendum G (`02360c6`) before code; code (`7a103bf`) before the first run; Addendum H (`b980392`) before any confirmation game (main's SHAs).
  - **G1** (Pinnacle direction): worse than the baseline, +0.417 log loss (+0.153 to +0.697). **G2** (price-aware retail value): model selections +0.0% (−1.9 to +2.0); the no-model rule −2.0%; all numbers −4.6%.
  - **Price-aware re-score of S2:** −2.0% (−2.7 to −1.3); at −110 or better −0.6% (−1.5 to +0.3). Points CLV overstated stale numbers.
  - `/research` adds M1 and M2 and the price-aware line on S2.
  - **OddsPapi:** its free history endpoint returns near-real-time logs for upcoming games (Pinnacle's latest entry was 17 s old). An email asking whether polling is acceptable is drafted for Jack (to contact@55-tech.com, from the OddsPapi terms page).

- **MS-047 discovery (#66, rebase-merged; ADR-058): injury-report windows.**
  - Addendum I (`50762d0`) before code; code (`9fb408f`) before the first run (main's SHAs).
  - **I1:** Pinnacle's move in the game-status filing window was +0.02 points per net newly-out starter (−0.00 to +0.05): no claim. **I2:** 18 cases against a gate of 50: inconclusive.
  - **Exploratory:** about two-thirds of the injury move is priced four days out, before the official designation.
  - `/research` adds I1 and I2.

- **MS-050 discovery (#68, rebase-merged; ADR-059): openers and totals, price-aware.**
  - Addendum J (`b48baf6`) before code; code (`ba56350`) before the first run (main's SHAs).
  - **J1 openers:** 21 cases, −2.3% (−6.3 to +1.8), no claim. **J2 stale totals:** −1.8% (−2.5 to −1.1). **J3 better-than-Pinnacle totals:** −3.0%.
  - `/research` adds O1 and T1 and a summary paragraph for the market studies.

- **MS-051 (#70, rebase-merged; ADR-060): exchanges.**
  - Addendum K (`32c2199`) before the import and code; code (`bb9d71d`) before the first run; Addendum L (`6df5a39`) before any confirmation game (main's SHAs).
  - **Import:** Novig, ProphetX and Kalshi spreads and totals, 217k rows, about 46 MB (database 181 MB). Five Kalshi histories and one Novig history were too large to parse; they are skipped and recorded.
  - **K1** stale exchange prices −1.2% (−1.6 to −0.8) after fees; **K2** −3.0%. Novig +0.4% (−0.2 to +0.9), exploratory, registered as K1n.
  - `/research` adds X1.

- **Phase 13 so far (#73, rebase-merged; ADRs 061–063).**
  - Addenda M (`9ccff2d`) and N/O (`0def715`) were committed before their code (`524f8cf`, `69ff544`); main's SHAs.
  - **MS-052 research lake** (`research/src/marketscope_research/lake/`):
    - streaming parse; Parquet per game plus DuckDB; a Python port of the main-line rules;
    - `lake build|check|status`;
    - local under `fixtures/oddspapi/local/lake` (rebuildable, gitignored; about 1 GB a season with exchanges).
  - **MS-053 engine v2:** kernel margin model (−0.130 log loss; the total doesn't help margins), kernel total model (−0.094), Shin devig. Frozen in `fair_value_params.json`.
  - **MS-055a:** model-priced teaser legs 74.5% on 2023–25, break-even. `wong-model` paper strategy added.
  - **MS-057:** slope +0.116 (+0.048 to +0.189), a discovery claim; early-line value −1.0%. Paid-data gate: wait for confirmation.

- **MS-054 and MS-055b discovery (this PR, ADR-064).**
  - Addenda P and Q before code (`f31fc81`, `dd81c16` before the first runs); Addendum R (`a4d3c87`) and S (`a12b8af`) before any confirmation game.
  - **Lake:** built for all 93 finished games; `lake check` 100% for nine books, Kalshi 99.93%.
  - **A** (moneyline vs the book's own spread): −4.9%, the opposite.
  - **B** (retail above the sharp consensus, same line):
    - as registered: +3.6% (+2.3 to +4.8);
    - with the coherence rule: +3.0% engine-scored, and +2.2% (−0.1 to +4.3) direct-scored.
    - Caesars' strongest positions were ghost markets: a −10 last updated on 1 September, still "active" at kickoff.
  - **MS-055b:** +4.3% as registered; −3.6% against the sharp books' own same-line prices. Withdrawn. Within 1 point of the main line: +1.6%, confirmation only.
  - `/research` adds C1, C2 and A1 (24 studies); `docs/PROVIDER_COVERAGE.md` documents ghost markets.

- **Confirmation runbook (this PR, merge commit for run records; ADR-078).**
  - Addendum V sensitivities and run records in every confirmation runner; `run_confirmation_summary` writes the Holm table and `apps/web/lib/generated/confirmation-family.json`.
  - Lake rebuilt through week 15: `lake-587e825f59f93bd9`, 209 fixtures, `lake verify` ok.
  - Reports: `*-confirmation.md` (sharp-market, market-ml, injury-windows, openers-totals, exchanges, model-open, cross-market, alt-ladders), `fair-value-v3-stability.md` (no flag), `confirmation-summary.md`, `r7-play-caller-pbp-starters.md`.
  - `/research`: confirmation blocks on 14 cards with Holm verdicts; `/api/model?version=`.
- **MS-061 (#102): injuries on the matchups (ADR-079).** See "Current milestone".
- **MS-060 (#97 pre-registration, rebase-merged; #98 fit, reruns and live): ratings-v1.1 (ADR-077).** See "Current milestone". Reports: `apps/football/reports/starter-audit.md`, `ratings-v1.1.md`; research `r2h-injuries-priced-v1.1.md`, `r6-model-market-blend-v1.1.md`. Migration 0022 adds `nfl_games.home_starter_qb_id`/`away_starter_qb_id`.

## Tests

- **Football pytest:** 194+ (unit, plus integration against the migrated test DB).
- **Research pytest:** 427+, including the Phase 17 quant, lake add-on and study tests.
- **TS:** db 63, shared (incl. the pricing fixture), collector 92, web 160+ (unit + integration), e2e 68 (the season-switch and champion tests from MS-076).

## Quotas

- **Odds API:** about 12 credits/day from the cron (≈ 372 of 500/month).
- **OddsPapi:** 14 of 250 this month; the nightly line-move job adds about 2 a day (fixtures + market catalog). History calls are free. Open-Meteo, Wikipedia and nflverse: free, no keys.

## Data (production, Supabase)

- **Size:** 452 MB of Supabase's 500 MB on 2026-12-21 before MS-090's exchange thinning (rehearsed: 371 → 252 MB for `line_moves`); see `/data` for the current figure. Earlier: 186 MB (2026-10-22: `line_moves` 69 MB, `odds_observations` 57 MB); earlier breakdown: 181 MB: `line_moves` 69 MB (books 23 MB, exchanges about 46 MB), the other odds tables ≈ 75 MB, football tables ≈ 20 MB, auth and the rest small.
- **Migrations:** 0000–0041 (0041 `live_quotes`; 0040 `user_bankrolls`; 0039 `live_snapshots` and closing values in `price_alerts`; 0038 boosts; 0037 `nfl_advanced_stats`; 0036 props and last prices in `user_bets`; 0031 the `props` run type; 0030 `user_bets`; 0029 owner role and `user_books`; 0028 player values; 0025 ESPN fantasy status; 0026 `model_predictions.estimate_kind`; 0027 `paper_positions.stake`; 0020 adds the `partial` ingestion status; 0021 adds prediction provenance; 0022 adds play-by-play starters to `nfl_games`; 0023 adds `nfl_game_availability`; 0024 adds its value and return-rate columns and the news tables).
- **Ratings archive:** `rating_snapshots` holds 2003–2026 for ratings-v1, v1.1 and v1.2 (16,864 rows per version on 2026-12-21); `nfl_games` holds 2003+ (2003–15 for the archive and studies; football context, weather and injuries stay 2016+).
- **Research lake (local):** core dataset `lake-d8c16c6a2c57a5d7` (211 files) plus the Polymarket add-on `polymarket-0233646d9adc1971` (209 games, moneylines; `addons/polymarket/`, not in snapshots; rebuild with `lake addon-build --venue polymarket`), backed up to the private `lake-snapshots` bucket and restore-verified on 2026-12-20; `lake verify` checks every file hash. The confirmation records cite `lake-587e825f59f93bd9`. Discovery cards cite `lake-2d40bfbafd04b8f2` (93 fixtures).

## Waiting on Jack (parked until he decides)

- **Odds API key as a Vercel secret** for the manual refresh button. Without it most value-finder visits show leads but no stakes. The credit cap stays at 400 until then (475 is approved).
- **Paid opener history** (ADR-089, ADR-095): The Odds API, $59–119 for one month, only for Pinnacle openers at a fixed lead time; MS-068 is already confirmed on free 2022–24 openers.
- **External scheduler** for hourly news and odds runs that GitHub drops (needs a token secret).
- **Best-price hold on game pages** (MS-074), after its second run.
- **Polymarket anywhere on the site:** not allowed (ADR-102); research lake only.
- **MS-048** live collector and alerts (needs a near-real-time feed), **MS-049** reverse line movement (needs licensed splits), **X API** for reporters' posts (MS-062, only if the free feeds leave a measured gap).

## Known issues / open decisions

- **nflverse's 7.0 play-by-play (ADR-122, ADR-126):** the pre-7.0 files are pinned (`pbp_pins.json`, `pbp verify`) and backed up in the private bucket. If the Actions cache loses them, the jobs restore them from the public release `pbp-nflfastr-pre7` (`pbp ensure`; no key). v1.x estimates for 2026 games after about 2026-12-17 mix builds.
- **Player value limits (ADR-127):** individual offensive linemen and blocking tight ends aren't separable with free data. FTN's pressure flag (2023+) differs from NGS's, so pressure values compare within a window, not across 2022/23.
- **Vercel's free plan limits deployments per day** (hit 2026-12-21): merges then don't reach the site until it resets. Preview builds of every branch push count too.

- **nflverse quirks found:**
  - schedule QB fields are projected starters, not always corrected after the game (ADR-077; use `*_starter_qb_id`)
  - stale head coaches for 2024+ interims and the 2026 season
  - 2025 international venues labeled with the home team's stadium
  - typos (e.g. "Jay Rosburg")

  The pipeline works around all four (ADR-031/032/077).

- **Defensive play-callers** are mostly the coordinator default (90% of team-weeks), so treat defensive-caller findings as provisional. This includes R7's defense result.
- **Research page upkeep:** `/research` is static; update `apps/web/lib/research-studies.ts` whenever a study is re-run (R2, R3).
- **Live injury history** begins 2026-10-18 (Week 6). Earlier weeks are final reports only.
- **Market model v2:** re-run once the live forward check has ≥ 15 games.
- **Generated reports:** run `pnpm exec prettier --write research/reports apps/football/reports apps/football/src/marketscope_football/ratings/params.json` after regenerating.
- `docs/PERFORMANCE.md` thresholds still apply. GitHub disables scheduled workflows after 60 days without repo activity: the last gap (2026-10-22 to 2026-12-18) came within 3 days of it.
- **News between official reports** (a ruling reported before Friday's injury report, or a starter named before the depth chart changes) reaches the model only when nflverse has it. The free feeds (ADR-081) now show it on the injuries page within a day (Sleeper) or an hour (ESPN); no model uses them until ratings-v1.2 is pre-registered.
- **GitHub occasionally never builds a PR's merge ref** (#100: mergeable stayed UNKNOWN, no CI). Closing and reopening didn't help, and neither did an empty commit; a new PR from a new branch did.

## Next task

**Dated (owner: whichever session is open then; commands in CLAUDE.md):**

- **The full list for January and February is in ROADMAP, "Dated work, January and February 2027".**
- **Christmas check, done 2026-12-26:** all six games from December 24 to 26 got exactly one `post_inactives` estimate per live version, 56 to 81 minutes before kickoff. From December 25 on, ratings refreshed after every nflverse release: 13 to 55 minutes later twice and 3 hours 24 minutes later once, overnight, when no watcher was running. On December 25 and 26 nflverse published only overnight, not between games, so ratings waited for the next morning.
- **After week 18 (about 2027-01-11):** the ROADMAP's Phase 17 checklist: refresh the lake (`lake build`, `lake addon-build --venue polymarket`, `lake verify`); MS-074's second run (update ADR-100); MS-073's Y5 venues with Polymarket (exploratory); MS-056's confirmation; MS-035's gates (R3 wind, live R2).
- **After the last 2026 game:** AC-1 and AC-2 confirmation, and AD-1's scoring at the sharp close (`own_prices --final`, after building the lake and its `arizona` add-on). AD-1 had 13 positions after its first five days and needs 29 (`own_prices --counts`).
- **After Super Bowl LXI (mid-February 2027):** add 2026 to MS-077: rerun `ratings.champion_study` with 2026 in `SEASONS`, labeled as an extension of Addendum AB.

**Ongoing:**

1. **Forward evaluation:** ratings-v1.2's and ratings-v3's gate 2 at 40 forward games each; the model-edge paper strategies (positions placed within 12 h only; sized only if confirmed); each news feed's lead over nflverse and its starter accuracy (MS-062).
2. **Phase 19:** confirm the first collection with Pinnacle stored its quotes at 3 credits and made no signals from them; confirm the first `props:receptions:*` runs around the Christmas Eve game; then, once 30 games with a snapshot are final (about 2027-01-05), run Addendum AF's comparison (match rates only): `lake build`, `lake.props --snapshotted`, then `prop_check --out` once; `prop_check --counts` says when it is ready. **The $59 gate is not met:** no strategy is confirmed, and props can be studied free.
3. **Model cards** as forward-test games accumulate.

**Player value:** rebuild `ratings/player_values_ms106.json` and the season file after an MS-106 rerun and before the 2027 season (the frozen file serves one season). A unit-level line value (the model's team columns) could be shown later, labeled descriptive.

**Pre-registration default:** rolling origin 2019–26 (evaluation protocol), season-block intervals, Holm within families, confirmation on weeks 7–18 (standing rule), a power statement in every addendum (ADR-092), and every new test added to `research/trials_registry.json`.
