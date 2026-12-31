# Can live betting add value? (MS-176)

**No, not with the prices we can get. The later weeks shouldn't be opened under this rule.** Weeks 1–9 of 2026, 136 games, game lines only. Rules: `research/PREREGISTRATION.md`, Addendum BO. Analysis, not betting advice.

Written by hand from two generated reports: `live-betting-weeks-1-9.md` (the registered study) and `live-betting-checks.md` (checks written after seeing it). The pregame question is in `sharp-average.md`.

## The numbers looked good

At Jack's five books, a price worth 2% to 10% at Pinnacle's no-vig price, still there 30 seconds later:

|                                      | Gaps  | Games | Value by Pinnacle five minutes on (95%) | Actual profit (95%)    |
| ------------------------------------ | ----- | ----- | --------------------------------------- | ---------------------- |
| **BO-1, any time in play**           | 4,534 | 136   | +3.6% (+1.8 to +5.4)                    | +3.7% (−1.4 to +8.7)   |
| BO-1, books' clocks moved 10 to 16 s | 3,707 | 136   | +3.6% (+1.6 to +5.7)                    | +4.2% (−1.4 to +9.6)   |
| **BO-2, halftime**                   | 189   | 95    | +1.6% (−2.2 to +5.1)                    | +7.0% (−11.6 to +25.3) |

BO-1 meets the two rows that were set as the condition for opening weeks 10–17. BO-2 doesn't.

## Why they can't be believed

1. **A registered check failed.** The same bets with other games' final scores must show no profit. They show +4.8%, as much as with their own scores (the difference is −1.2%, −7.2 to +4.8). So the actual profit says nothing about whether the prices were good.
2. **Pinnacle was mostly grading itself.** When a gap opened, the other sportsbooks valued the same price at +0.1%: it was Pinnacle that stood apart, not the book. Five minutes later, on the bets both could price, Pinnacle still said +4.4% and the other books said +1.8%; Kalshi said +2.5% where Pinnacle said +4.2%.
3. **Some prices weren't there.** About 1 in 9 bets were at a price that hadn't changed for over three minutes, and every source called those 6% good. Gaps over 10% are the clearest case: half hadn't changed for three minutes, and they "won" 28%. A book doesn't leave such prices up; the feed does. They are leftovers.
4. **The times are the collector's, not the books'.** Feeds send many lines at one instant, and the five books' run 4 to 16 seconds behind Pinnacle's. The value survives moving the clocks by 30 seconds but is gone at 60 (+0.1%, −2.9 to +3.1, with 43% of prices still there). Making the books' feeds look 60 seconds later than they were, on purpose, gives +4.0%. A late feed and a slow book look the same here.

## What a person could catch

With prices every 40 seconds and 23 seconds to get a bet down, about 28 bets a game would go through. Without the leftovers, the other books value them at **+0.9% (+0.3 to +1.6)** and Kalshi at **+1.5% (+0.6 to +2.2)**. That counts only the third or so of bets that everyone could still price five minutes later, and it was worked out after the fact. It leaves out bets the book refuses for reasons we can't see, limits, and any delay in the app.
So there may be a little value from Pinnacle moving first. It is too small, and this feed too rough, to say so.

- **Gaps are short.** Half last about 9 seconds or less; 18% last 30 seconds, 4% a minute and 0.5% two minutes.
- **Halftime is better for time, not for value.** Half of its gaps last 26 seconds or more and 24% last a minute, but there are fewer than two bets a game.
- **Pinnacle has no open line 45% of the time in play.** The one-game look said the same.
- **Exchanges** after fees at 30 seconds: Novig +1.9% (+0.3 to +3.6) in 63 games, ProphetX +2.0% (−1.2 to +5.3), Kalshi +1.3% (−1.2 to +3.7), all graded by Pinnacle, so with the same weakness.

## Should we go further?

**No, for sportsbooks.** Running weeks 10–17 would probably repeat BO-1's pass for the same wrong reasons, so a pass would tell us nothing. Those weeks stay unopened.

Better history from this feed wouldn't fix it. The only test worth having is our own record of live prices from the paid feed, with our own receipt times, compared with what an app shows at that moment. That costs credits and is a separate decision.

## The pregame question (BO-3)

**Yes, a little.** Three hours before kickoff, the average of Pinnacle, Novig and Kalshi was closer than Pinnacle alone to the last price of nine other books: a typical miss of 0.87 points against 0.95, on 258 lines in 136 games. Its squared miss was smaller by 0.13 (+0.06 to +0.21). It held at 6 hours and at 1 hour, and pointed the same way in all three markets (spreads only just). Pinnacle and Novig without Kalshi did as well.

Against actual results no difference can be seen (log loss better by 0.0002, −0.0008 to +0.0012). It is one half-season and about a tenth of a point, so nothing changes from it. Addendum BL isn't touched. Polymarket was compared for research on this computer only: added as a fourth source, it made no clear difference.

## Sources

OddsPapi's free history (no billable request), nflverse play-by-play (CC-BY 4.0).
