# Fantasy and sweepstakes apps in Arizona (MS-177)

_Read on 2026-12-31. Research only: nothing here is built, bought or recommended, and no account was opened. **Analysis, not betting advice.**_

**In short**

- **The five fantasy apps say they are open to Arizonans, at 21.** We could confirm it on three companies' own pages (PrizePicks, Betr and Dabble; Betr's don't give the age).
- **Fliff and ReBet aren't.** Both exclude Arizona from play for prizes in their current rules.
- **PrizePicks' payout table is a floor, not a share of a pool.** Its rules say a winning lineup gets the listed payout without splitting it. So the usual break-even math applies to standard picks.
- **A public account's break-even odds check out:** −122 for three picks (all must win) and −119 for five or six flexible picks.
- **Those break-evens are hard to beat.** An ordinary −110 sportsbook price needs 52.4%. The best PrizePicks entry needs 54.2% on every pick.
- **The Odds API has their past lines from some time in 2024, not 2023,** for PrizePicks and Underdog. We found no "no touchdown" history.

## 1. Who may play, and how they pay

"Search copy" means the page refuses automated reading, so we saw only the excerpt in search results. Treat those as **not confirmed**.

| App              | Arizona, 21+                                                                                           | How it pays                                                                                                                                                                                                                                                                                            |
| ---------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| PrizePicks       | Yes, player picks and card packs only ([company][pp-az], [eligibility][pp-elig])                       | You are placed in a group. A winning lineup gets the **listed payout, not split**; the group's top score may get the top payout instead, which is split on ties. You get the higher of the two ([rules][pp-out]). Same-team, same-game, "demon" and "goblin" picks pay differently ([payouts][pp-pay]) |
| Underdog         | Yes, in its "Champions" format (search copy, not confirmed)                                            | Against other players. Payouts depend partly on how many win, and the company calls prize pools "guaranteed" (search copy, not confirmed). We found no table for Arizona                                                                                                                               |
| Betr             | Yes, **group play only** ([states][betr-az]). The age isn't on the pages we read                       | A perfect lineup gets its full payout, not split; a group's top score is split on ties ([group play][betr-group])                                                                                                                                                                                      |
| DraftKings Pick6 | Yes, 21 (search copy, not confirmed)                                                                   | A pool shared by winners, with a "base payout" as a minimum (search copy, not confirmed)                                                                                                                                                                                                               |
| Dabble           | Yes, 21 ([company][dabble])                                                                            | Published pay scales, at most $50,000 a lineup ([rules][dabble-rules]). Whether Arizona gets those or a contest against others: **not confirmed**                                                                                                                                                      |
| Fliff            | **No.** Its rules of November 30, 2026 exclude Arizona ([rules][fliff])                                | –                                                                                                                                                                                                                                                                                                      |
| ReBet            | **No.** Its rules exclude Arizona ([rules][rebet]). Other pages on its site disagree; the rules decide | –                                                                                                                                                                                                                                                                                                      |

**The regulator.** The Arizona Department of Gaming's site refuses automated reading, so none of this is confirmed there. Its search copy lists all five as licensed fantasy operators, on a page that may be years old. News reports say it ordered ReBet (June 2025) and Fliff (August 2025) to stop serving Arizona. Jack can check both in a browser: `gaming.az.gov/ewfs/approved-operators-retail-locations`.

## 2. What each entry has to win

The chance **every** pick needs for an entry to break even, if picks are independent and pay the standard table. "As odds" is the no-margin price that chance equals.

PrizePicks, from its table of December 10, 2026:

| Picks | All must win: pays | Each pick needs | As odds  | Flexible: pays     | Each pick needs | As odds  |
| ----- | ------------------ | --------------- | -------- | ------------------ | --------------- | -------- |
| 2     | 3×                 | 57.7%           | −137     | 2×, then 0.5×      | 61.8%           | −162     |
| 3     | 6×                 | **55.0%**       | **−122** | 3×, then 1×        | 57.7%           | −137     |
| 4     | 10×                | 56.2%           | −128     | 6×, then 1.5×      | 55.0%           | −122     |
| 5     | 20×                | 54.9%           | −122     | 10×, then 2×, 0.4× | **54.3%**       | **−119** |
| 6     | 37.5×              | 54.7%           | −121     | 25×, then 2×, 0.4× | **54.2%**       | **−118** |

The public account gives −122 for three picks and −119 for five or six flexible ones. **All three are right** (the six-pick one is −118.4).

Others with a published table. We can't say these are the tables an Arizonan gets:

| Entry                         | Pays                   | Each pick needs | As odds |
| ----------------------------- | ---------------------- | --------------- | ------- |
| Dabble, 3 picks, all must win | 6×                     | 55.0%           | −122    |
| Dabble, 6 picks, all must win | 40×                    | 54.1%           | −118    |
| Dabble, 5 picks, hedged       | 10×, then 1.5×, 0.4×   | 55.8%           | −126    |
| Dabble, 6 picks, hedged       | 25×, then 2.5×, 0.5×   | 53.2%           | −114    |
| Betr, 3 picks, all must win   | 5× (its group example) | 58.5%           | −141    |
| Betr, 5 picks, flexible       | 10×, then 2×, 0.4×     | 54.3%           | −119    |

**What this means.** At an even chance on every pick, a PrizePicks entry loses 25% to 41% on average. At 55%, five flexible picks make 5% and three all-must-win picks break even. The case for these apps is a line that is slow to move, so that a pick is worth 55% or more at a sportsbook's no-margin price. That can be tested, but we haven't tested it. Picks that help each other raise the average too, and the apps cut payouts for that.

## 3. Can we test it with past lines?

The Odds API lists PrizePicks, Underdog, Pick6 and Dabble (paid plans only), and Fliff and ReBet. It doesn't list Betr's US app. It says fantasy prices are "indicative only", and that history starts when it added each company, without saying when.

So we asked, for one game on each date and only for which books and markets exist. **Cost: 43 credits** of the 99 allowed.

| One game on       | Receiving yards                | Anytime touchdown | Other touchdown markets (all four fantasy apps) |
| ----------------- | ------------------------------ | ----------------- | ----------------------------------------------- |
| November 12, 2023 | Fliff only                     | Fliff only        | not asked                                       |
| November 10, 2024 | PrizePicks, Underdog and Fliff | Fliff only        | not asked                                       |
| December 15, 2024 | not asked                      | not asked         | none                                            |

- **Yardage picks could be tested on part of 2024.** Pick6 and Dabble had nothing on that date. Where PrizePicks and Underdog begin isn't known.
- **"No touchdown" picks can't be tested from this source** as far as these games show. The other touchdown markets we asked for were rushing plus receiving, receiving, and "2 or more".

## 4. If Jack wants more

Each needs a separate yes:

1. Open the regulator's page and the PrizePicks, Underdog and Pick6 entry screens in Arizona, and note the payouts shown. Free, about 10 minutes.
2. Buy 2024 yardage lines for PrizePicks and Underdog and compare them with Pinnacle's price at the same moment. Our 2023 and 2024 prices are already used for many questions, so a good result would still need new games.

[pp-az]: https://www.prizepicks.com/states/arizona
[pp-elig]: https://www.prizepicks.com/help-center/eligibility
[pp-out]: https://www.prizepicks.com/help-center/potential-outcomes
[pp-pay]: https://www.prizepicks.com/help-center/payouts
[betr-az]: https://help.betr.app/en/articles/9461963-which-states-does-betr-operate-in
[betr-group]: https://help.betr.app/en/articles/9740768-betr-picks-group-play-faqs
[dabble]: https://www.dabble.com/
[dabble-rules]: https://help.dabblefantasy.com/en/articles/12051143-general-game-rules
[fliff]: https://getfliff.com/sweepstakes-rules
[rebet]: https://rebet.app/sweeps-rules/

_Also used: the Odds API's [list of bookmakers](https://the-odds-api.com/sports-odds-data/bookmaker-apis.html) and [guide](https://the-odds-api.com/liveapi/guides/v4/); Betr's [flexible payouts](https://help.betr.app/en/articles/16805326-what-is-the-difference-between-flex-play-and-perfect-play). News on the regulator's orders: [SBC Americas](https://sbcamericas.com/2025/08/15/arizona-regulator-enforcement-fliff/), [Covers](https://www.covers.com/industry/stake-and-six-other-operators-issued-cease-and-desist-letters-in-arizona-june-30-2025) (headlines and search excerpts only)._
