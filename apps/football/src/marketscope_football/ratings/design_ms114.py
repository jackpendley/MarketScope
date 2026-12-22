"""Pre-registered design for MS-114: player absences, the market's price of a player, and a point-in-time value
history. Fixed on 2026-12-22 BEFORE any MS-114 quantity below was computed. It runs after MS-113's decision and
uses the player values the site publishes after it ("the published model": MS-113 if it switched, else MS-106).
The game-model candidate (ratings-v4) is a separate pre-registration that follows this one.

Why (Jack, 2026-12-22): "a key player like Puka not playing affects the Rams' probability of winning / covering
the spread. I know you've said this has negligible effect, but I believe we can explore this further."

Known before this design: ratings-v1.2/v3 value a missing non-QB by group and role (avail_mem_*; v3 skill weight
-2.52 per full target share); MS-067/067b's value term passed its rule twice without significance (weight -> -0.87
by 2026); ratings-v1.4 failed gate 1 (ADR-105); R2h: the close prices the injury term; R2w: the consensus moved
about 0.4 points per newly-out starter in 2026 weeks 1-6. Margin noise is about 13.5 points (SD), so a correct
2-point adjustment in a tenth of games moves MAE by about 0.01: accuracy alone can't show whether absences matter.
This study asks three sharper questions: how often absences are large, whether the market prices players the way
our values do, and whether either the model or the market misprices them.

DATA: the published model's values; PFR snap counts (who played); nflverse schedules and closes; opening and
closing spreads from AusSportsBetting (2012-25, local, research only) and Sportsbook Reviews (2016-21, local,
research only); MS-068's walk-forward model margins (export_margins.py: v1.2's close-time margin per game, every
weight from earlier seasons).

C3. VALUE HISTORY (built first; the shared output). One row per (team-game, player) for 2019-2026 regular and
postseason games, for every player who has played for the team earlier that season and not since for another team
("on the team" by games before kickoff only):
- as_of = kickoff; quality q = the published model's forecast quality at that game (C2 of MS-106/113); expected
  plays = its exponentially weighted mean of his plays before the game (the published half-life); current value
  v = (q - forecast replacement) x expected plays, x the published calibration (MS-113 J3) when it applies.
- A player who missed games carries his latest q and expected plays from before the game (same season); a
  player with no game this season yet is not listed.
- played = PFR offensive or defensive snaps > 0 in the game (special-teams-only counts as absent).
Written to fixtures/model/local/value_history.parquet (local: values derived from FTN and Big Data Bowl data).

C1. EXPOSURE AND POWER (reported only, no rule).
- Missing value M(team-game) = sum of v over listed players who didn't play, counting only players with expected
  plays >= MIN_EXPECTED_PLAYS; D = M(home) - M(away).
- Reported: the distribution of M and |D| 2019-2026 (shares of games with |D| >= 1, 2, 3 points); per season.
- Power: the slope of the game residual (actual home margin - MS-068's walk-forward close-time margin) on D, its
  standard error, and the minimum detectable slope at 80% power (two-sided 5%), pooled 2019-2025.
- Stars: per season, the top STAR_SHARE of non-QBs by season-start v. Games a star missed: count, v1.2 residual
  mean with a game-bootstrap interval, split into the first game missed and later games.

C2. THE MARKET'S PRICE OF A PLAYER (rule; the market-implied value).
- News(team-game) = sum over listed players (expected plays >= MIN_EXPECTED_PLAYS) of v x (missed this game -
  missed the team's previous game that season). A team's first game of a season has no news (excluded).
  N = News(home) - News(away). Lost value is positive news, so a market that prices players as our values do moves
  the home margin by -1 point per point of N.
- Move = closing home margin - opening home margin (AusSportsBetting; the opener is the first posted line).
- Model: Move = a + b x N, OLS, games with both lines. The market-implied scale is -b.
- Family (Holm at FAMILY_ALPHA): C2a pooled slope b; C2b slopes by group in one regression (N split into QB, RB,
  WR/TE, OL, front seven DL/LB, DB).
- Discovery 2019-21, confirmation 2022-25. A claim needs the season-block interval of b to exclude 0 in discovery
  AND the confirmation slope to have the same sign with its interval excluding 0. Reported beside each: whether
  -b's interval includes 1 (the market and our values agree on the scale).
- Robustness (reported): Sportsbook Reviews openers and closes 2019-21; without QBs; with |N| capped at 5.
- 2026 (forward, labeled): the same regression on 2026 games with both lines.

C5. MISPRICING (reported; expected null, as R2h found for the old injury term).
- C5a: actual home margin - closing home margin regressed on D (all missing value at kickoff), 2019-2025, slope
  with both intervals. A slope away from 0 would mean the close under- or over-prices absences on our scale.
- C5b: the same with the model's residual (actual - MS-068 close-time margin) instead: does v1.2 under- or
  over-price absences?
- C5c (descriptive): for games with |N| >= 1, the mean move aligned with N's sign (points of line value that news
  after the opener carried). Not a betting result: the news time isn't known here.

Deviations are reported in the results ADR.
"""

from __future__ import annotations

VALUE_SEASONS = tuple(range(2019, 2027))
MIN_EXPECTED_PLAYS = 10.0
STAR_SHARE = 0.10
GROUP_SPLIT = {"QB": "QB", "RB": "RB", "WR": "WR/TE", "TE": "WR/TE", "OL": "OL", "DL": "DL/LB", "LB": "DL/LB",
               "DB": "DB"}
DISCOVERY = (2019, 2020, 2021)
CONFIRMATION = (2022, 2023, 2024, 2025)
FORWARD = (2026,)
FAMILY_ALPHA = 0.05
BOOTSTRAP = 2000
SEASON_RESAMPLES = 2000
NEWS_CAP = 5.0
SEED = 2026
