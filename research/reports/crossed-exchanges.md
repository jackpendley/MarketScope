# Does an exchange know which crossed prices are right? 2026, weeks 1–9 (MS-174)

_Generated 2026-12-31 18:17 UTC · commit `0c59014` · reproduce with `marketscope_research.crossed_exchanges`._

Addendum BM, last section and Amendment 1. **Exploratory: nothing here is claimed. Analysis, not betting advice.** Exchanges: Novig, ProphetX and Kalshi, after fees. 95% intervals, resampling games. The free feed can be late (Addendum BA), which makes old prices look available, so these values flatter.

## Game lines, 136 games

| Crossed prices                        | Count | With a value | Value at Pinnacle's last price |
| ------------------------------------- | ----- | ------------ | ------------------------------ |
| **All crossed prices**                | 65    | 34           | +6.3% (+4.3 to +8.5)           |
| Moneyline                             | 4     | 2            | –                              |
| Spreads                               | 40    | 23           | +5.7% (+3.7 to +7.8)           |
| Totals                                | 21    | 9            | –                              |
| $250+ on an exchange, which agrees    | 48    | 26           | +6.9% (+4.6 to +9.4)           |
| $250+ on an exchange, which doesn't   | 7     | 2            | –                              |
| No exchange with $250+ at the line    | 10    | 6            | –                              |
| $100+ on an exchange, which agrees    | 54    | 30           | +6.5% (+4.4 to +8.9)           |
| $100+ on an exchange, which doesn't   | 7     | 2            | –                              |
| No exchange with $100+ at the line    | 4     | 2            | –                              |
| $1,000+ on an exchange, which agrees  | 35    | 17           | +8.4% (+4.9 to +11.6)          |
| $1,000+ on an exchange, which doesn't | 8     | 3            | –                              |
| No exchange with $1,000+ at the line  | 22    | 14           | +4.7% (+2.4 to +7.0)           |

| Money behind it | Value where the exchange agrees, less where it doesn't |
| --------------- | ------------------------------------------------------ |
| $250            | too few                                                |
| $100            | too few                                                |
| $1,000          | too few                                                |

## Player stats, 0 games

Not answered yet: `lake.exchange_props` hasn't been run, and the files on disk have no exchange prices for player stats.
