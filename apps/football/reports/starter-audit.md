# Expected starters and availability: audit (MS-060)

_Generated 2026-12-18 19:01 UTC · code `0b20739`. Starters: nflverse schedules (actual), depth charts, final injury reports and weekly rosters. Regular season and playoffs, every team-game with a known starter._

## Who actually started

The actual starter is the QB who took his team's first dropback (play-by-play). nflverse's schedule QB fields, which ratings-v1 reads as the actual starter, are filled with a projected starter before the game and aren't always corrected afterwards:

| Season | Team-games | Schedule QB field wrong |
| ------ | ---------- | ----------------------- |
| 2016   | 534        | 3 (0.6%)                |
| 2017   | 534        | 2 (0.4%)                |
| 2018   | 534        | 2 (0.4%)                |
| 2019   | 534        | 1 (0.2%)                |
| 2020   | 538        | 1 (0.2%)                |
| 2021   | 570        | 2 (0.4%)                |
| 2022   | 568        | 7 (1.2%)                |
| 2023   | 570        | 0 (0.0%)                |
| 2024   | 570        | 37 (6.5%)               |
| 2025   | 570        | 8 (1.4%)                |
| 2026   | 418        | 12 (2.9%)               |

## Who starts at QB

Share of team-games where the rule names the actual starter. R5 is ratings-v1's rule (ADR-036), run on the schedule QB fields as ratings-v1 does. R6 runs on play-by-play starters and adds reserve lists and departures from the roster, and from 2025 the timestamped depth chart's QB1 (design_v1_1.py). 2016–22 is the clean comparison; later seasons were seen while choosing R6.

| Rule                  | 2016–22            | 2023–24            | 2025              | 2026              |
| --------------------- | ------------------ | ------------------ | ----------------- | ----------------- |
| R5 (ratings-v1)       | 92.5% (284 misses) | 89.6% (119 misses) | 92.6% (42 misses) | 91.4% (36 misses) |
| R6, availability only | 93.5% (247 misses) | 92.5% (85 misses)  | 93.5% (37 misses) | 95.2% (20 misses) |
| R6 (ratings-v1.1)     | 93.5% (247 misses) | 92.5% (85 misses)  | 97.0% (17 misses) | 98.3% (7 misses)  |
| team-games            | 3812               | 1140               | 570               | 418               |

## Why R5 missed

First matching reason, from data available before kickoff (the game-day inactive list is not).

| Why R5 missed                                           | 2016–22 | 2023–24 | 2025 | 2026 | R6 right |
| ------------------------------------------------------- | ------- | ------- | ---- | ---- | -------- |
| an earlier starter returned (no chart or report signal) | 60      | 14      | 0    | 0    | 0 of 74  |
| no pre-game signal (late decision or game-day inactive) | 60      | 16      | 4    | 2    | 0 of 82  |
| weekly depth chart named him (benching or return)       | 50      | 22      | 0    | 0    | 0 of 72  |
| Questionable starter didn't play                        | 45      | 17      | 5    | 3    | 3 of 70  |
| previous starter on a reserve list (IR, PUP, suspended) | 40      | 11      | 6    | 5    | 50 of 62 |
| starter Out/Doubtful; another replacement started       | 12      | 5       | 1    | 2    | 1 of 20  |
| schedule misrecorded the previous starter               | 8       | 30      | 3    | 9    | 42 of 50 |
| first game of the season                                | 7       | 0       | 0    | 1    | 2 of 8   |
| previous starter had left the team                      | 2       | 4       | 1    | 4    | 10 of 11 |
| timestamped depth chart named him (benching or return)  | 0       | 0       | 22   | 10   | 32 of 32 |

## The live forward test (stored estimates)

The QB each stored estimate showed on the Matchups page, from its last estimate before kickoff, against the actual starter. An estimate is a snapshot: news after it (an Out designation on Friday's report, a benching) reaches the page only at the next run.

**ratings-v1:** the last estimate before kickoff named the actual starter for 90.1% of 242 team-games (median 20 h before kickoff).

| Week | Team | Shown             | Started            | Hours before kickoff | Why                                                     | R6 today |
| ---- | ---- | ----------------- | ------------------ | -------------------- | ------------------------------------------------------- | -------- |
| 7    | NYG  | Jameis Winston    | J.J. McCarthy      | 24                   | timestamped depth chart named him (benching or return)  | right    |
| 7    | SEA  | Drew Lock         | Sam Darnold        | 7                    | schedule misrecorded the previous starter               | right    |
| 7    | TB   | Jalon Daniels     | Baker Mayfield     | 24                   | timestamped depth chart named him (benching or return)  | right    |
| 8    | BAL  | Tyler Huntley     | Lamar Jackson      | 24                   | timestamped depth chart named him (benching or return)  | right    |
| 8    | PHI  | Jalen Hurts       | Tanner McKee       | 7                    | schedule misrecorded the previous starter               | right    |
| 9    | ARI  | Jacoby Brissett   | Gardner Minshew    | 3                    | previous starter had left the team                      | right    |
| 9    | BAL  | Tyler Huntley     | Joe Fagnano        | 5                    | starter Out/Doubtful; another replacement started       | right    |
| 9    | CLE  | Deshaun Watson    | Shedeur Sanders    | 24                   | Questionable starter didn't play                        | wrong    |
| 9    | PHI  | Tanner McKee      | Joe Milton III     | 24                   | Questionable starter didn't play                        | right    |
| 10   | ARI  | Gardner Minshew   | Carson Beck        | 2                    | previous starter on a reserve list (IR, PUP, suspended) | right    |
| 10   | BAL  | Joe Fagnano       | Jacoby Brissett    | 2                    | timestamped depth chart named him (benching or return)  | right    |
| 10   | CLE  | Shedeur Sanders   | Deshaun Watson     | 23                   | timestamped depth chart named him (benching or return)  | right    |
| 10   | LV   | Kirk Cousins      | Fernando Mendoza   | 2                    | previous starter had left the team                      | right    |
| 10   | MIA  | Malik Willis      | Kyle McCord        | 23                   | previous starter on a reserve list (IR, PUP, suspended) | right    |
| 10   | MIN  | Carson Wentz      | Kirk Cousins       | 23                   | timestamped depth chart named him (benching or return)  | right    |
| 11   | ARI  | Gardner Minshew   | Josh Johnson       | 22                   | schedule misrecorded the previous starter               | wrong    |
| 11   | BAL  | Tyler Huntley     | Jacoby Brissett    | 22                   | schedule misrecorded the previous starter               | right    |
| 12   | IND  | Daniel Jones      | Anthony Richardson | 21                   | previous starter had left the team                      | right    |
| 12   | PIT  | Aaron Rodgers     | Mason Rudolph      | 22                   | previous starter had left the team                      | right    |
| 13   | ARI  | Josh Johnson      | Kedon Slovis       | 24                   | no pre-game signal (late decision or game-day inactive) | wrong    |
| 13   | CLE  | Deshaun Watson    | Shedeur Sanders    | 21                   | previous starter on a reserve list (IR, PUP, suspended) | right    |
| 13   | LAC  | DJ Uiagalelei     | Justin Herbert     | 21                   | timestamped depth chart named him (benching or return)  | right    |
| 13   | SF   | Mac Jones         | Brock Purdy        | 21                   | Questionable starter didn't play                        | right    |
| 14   | ATL  | Michael Penix Jr. | Andy Dalton        | 13                   | previous starter on a reserve list (IR, PUP, suspended) | right    |

**Upcoming games** where the latest stored estimate's QB differs from R6 on today's files:
none.

## Non-QB absences

Expected absences in starter-equivalents (sum over position groups and team-games). ratings-v1 counted injury-report statuses and reserve lists; a starter who was released or traded still counted as playing.

| Era     | Absence counted by ratings-v1 | Added by v1.1 (departed players) | Team-games changed |
| ------- | ----------------------------- | -------------------------------- | ------------------ |
| 2016–22 | 5,407                         | +309 (5.7%)                      | 1358 of 3812       |
| 2023–24 | 1,555                         | +88 (5.7%)                       | 382 of 1140        |
| 2025    | 783                           | +53 (6.7%)                       | 194 of 570         |
| 2026    | 544                           | +43 (8.0%)                       | 137 of 418         |
