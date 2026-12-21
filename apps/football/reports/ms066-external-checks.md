# MS-066 external check: offensive linemen

_Research only. Play-level pass-protection plus-minus from on-field lineups (nflverse participation 2020–22, NGS-sourced; FTN-sourced 2023+ not used), ridge λ = 50 with defense-season effects, linemen with ≥ 500 dropbacks on the field (224)._

| Free measure                                       | Linemen | Pearson r with play-level plus-minus | Spearman ρ |
| -------------------------------------------------- | ------- | ------------------------------------ | ---------- |
| OL-b game-level plus-minus (snaps x team pressure) | 224     | +0.41                                | +0.42      |
| OL-a market prior (contract)                       | 224     | +0.17                                | +0.14      |

Paid gate (design_ms066.py): open if every |r| < 0.3 → **closed**.
ESPN's published pass-block win rates were not copied: their tables cover only the top-ranked linemen, and copying them by hand isn't reproducible; this check uses the play-level plus-minus alone.
