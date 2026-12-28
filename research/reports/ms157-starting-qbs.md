# MS-157: are starting quarterbacks valued properly?

_Pre-registered in `apps/football/src/marketscope_football/ratings/design_ms157.py` (c1fee67) before any quantity was computed. Code 10af730. Model estimates; walk-forward; 2016–22 is in-sample for the weights, 2025 was ratings-v1's one-time test season (seen). Openers from AusSportsBetting, local and research only._

## Rules

- **Q1:** in games where the model correctly expected a QB change (2023–26), the slope of the residual (actual − model) on the model's QB contribution. 0 = the QB term is the right size; above 0 = a change matters more than the model says.
- **Q2:** in a QB's first career start (2016–26), the debuting team's mean residual. Below 0 = the model rates debuts too high.

| rule | version      | estimate (game bootstrap)            | Holm p | direction         | claim |
| ---- | ------------ | ------------------------------------ | ------ | ----------------- | ----- |
| Q1   | ratings-v1.1 | +1.361 (-0.126 to +2.601), 155 games | 0.280  | under-valued      | no    |
| Q2   | ratings-v1.1 | -2.00 (-4.42 to +0.48), 122 games    | 0.321  | debuts over-rated | no    |
| Q1   | ratings-v3   | +1.421 (-0.315 to +3.160), 189 games | 0.321  | under-valued      | no    |
| Q2   | ratings-v3   | -1.63 (-4.10 to +0.84), 122 games    | 0.321  | debuts over-rated | no    |

## ratings-v1.1: detail

- **Q1 sample:** 155 games; season-block interval -0.088 to +2.573; the smallest slope this sample detects at 80% power is ±1.80.
- **Q2 sample:** 122 first starts; the detectable mean is ±3.48 points (13 of them in 2016, where a veteran's last start before 2012 would count).
- **Q3, the close:** slope of (close − model) on the QB contribution +0.537 (+0.203 to +0.841), 155 games (above 0: the close moves more than the model for the same change); slope of (actual − close) on it +0.825 (-0.575 to +1.962), 155 games (0: the close prices it right). First starts against the close: +0.17 (-2.18 to +2.55), 122 games.
- **Q4, who starts:** in 717 team-games with a change, the model expected someone else 48% of the time; mean absolute residual 10.4 when it was wrong against 10.6 when right.

## ratings-v3: detail

- **Q1 sample:** 189 games; season-block interval -0.345 to +2.565; the smallest slope this sample detects at 80% power is ±2.26.
- **Q2 sample:** 122 first starts; the detectable mean is ±3.46 points (13 of them in 2016, where a veteran's last start before 2012 would count).
- **Q3, the close:** slope of (close − model) on the QB contribution +0.709 (+0.337 to +1.115), 189 games (above 0: the close moves more than the model for the same change); slope of (actual − close) on it +0.712 (-0.944 to +2.370), 189 games (0: the close prices it right). First starts against the close: +0.17 (-2.18 to +2.55), 122 games.
- **Q4, who starts:** in 719 team-games with a change, the model expected someone else 39% of the time; mean absolute residual 10.0 when it was wrong against 10.5 when right.

## Q5: the largest anticipated QB swings (ratings-v3)

Points of the team's margin the model gave the change; the line's open-to-close move from that team's side, where an opener exists (news before the open isn't in it). Games where both teams changed starters are left out, since the model's QB term is the net of the two.

| game            | team | starter            | for                | model's QB term (team) | line move open→close (team) |
| --------------- | ---- | ------------------ | ------------------ | ---------------------- | --------------------------- |
| 2020_17_LAC_KC  | KC   | Chad Henne         | Patrick Mahomes    | -5.2                   | -3.5                        |
| 2019_08_GB_KC   | KC   | Matt Moore         | Patrick Mahomes    | -4.7                   | -2.0                        |
| 2024_12_SF_GB   | SF   | Brandon Allen      | Brock Purdy        | -4.0                   | -5.0                        |
| 2024_18_KC_DEN  | KC   | Carson Wentz       | Patrick Mahomes    | -3.8                   | -0.5                        |
| 2021_09_ARI_SF  | ARI  | Colt McCoy         | Kyler Murray       | -3.8                   | -8.0                        |
| 2024_18_SF_ARI  | SF   | Joshua Dobbs       | Brock Purdy        | -3.7                   | -5.5                        |
| 2016_07_NE_PIT  | PIT  | Landry Jones       | Ben Roethlisberger | -3.6                   | –                           |
| 2021_09_GB_KC   | GB   | Jordan Love        | Aaron Rodgers      | -3.6                   | -4.0                        |
| 2025_17_DEN_KC  | KC   | Chris Oladokun     | Gardner Minshew    | -3.4                   | -9.0                        |
| 2023_18_PIT_BAL | BAL  | Tyler Huntley      | Lamar Jackson      | -3.3                   | +0.5                        |
| 2025_05_HOU_BAL | BAL  | Cooper Rush        | Lamar Jackson      | -3.2                   | –                           |
| 2025_18_KC_LV   | LV   | Kenny Pickett      | Geno Smith         | +3.1                   | +2.0                        |
| 2019_17_PIT_BAL | BAL  | Robert Griffin III | Lamar Jackson      | -3.1                   | -3.0                        |
| 2017_15_PHI_NYG | PHI  | Nick Foles         | Carson Wentz       | -2.9                   | -0.0                        |
| 2022_16_PHI_DAL | PHI  | Gardner Minshew    | Jalen Hurts        | -2.9                   | -2.5                        |
