# Do team results inflate individual linemen? (exploratory)

_Not a registered test. MS-106 season values (the site's), regulars with at least 500 plays in the season, 2016–25. Model estimates._

- **Team share:** how much of the spread in a group's values is explained by which team-season the player was on, against the share expected by chance when players are shuffled between teams (a team has only a few regulars per group, so the chance share is well above zero).
- **Team EPA:** correlation of value per play with the team's offensive EPA per play (defense: EPA allowed, negated).
- **Movers:** year-to-year correlation for regulars who changed teams against those who stayed. A value that belongs to the team doesn't follow the player to a new team.

| group | regular seasons | team share R2 | by chance (shuffled) | excess | corr with team EPA/play | stayers y2y | stayers n | movers y2y | movers n |
| ----- | --------------- | ------------- | -------------------- | ------ | ----------------------- | ----------- | --------- | ---------- | -------- |
| QB    | 303             | 1.00          | 0.99                 | +0.01  | +0.72                   | +0.56       | 174       | +0.05      | 24       |
| RB    | 244             | 0.91          | 0.93                 | -0.03  | +0.47                   | +0.22       | 98        | +0.18      | 15       |
| WR    | 801             | 0.41          | 0.41                 | -0.01  | +0.31                   | +0.36       | 383       | +0.28      | 88       |
| TE    | 354             | 0.83          | 0.81                 | +0.01  | +0.26                   | +0.49       | 157       | +0.09      | 24       |
| OL    | 1624            | 0.61          | 0.21                 | +0.40  | +0.46                   | +0.36       | 826       | +0.24      | 166      |
| DL    | 910             | 0.53          | 0.36                 | +0.17  | +0.32                   | +0.30       | 410       | +0.07      | 94       |
| LB    | 946             | 0.62          | 0.36                 | +0.27  | +0.48                   | +0.26       | 431       | +0.22      | 116      |
| DB    | 1568            | 0.62          | 0.20                 | +0.42  | +0.66                   | +0.28       | 749       | +0.08      | 194      |

For linemen: team share 0.61 against 0.21 by chance; correlation with team offense +0.46; year to year +0.36 for stayers and +0.24 for movers (166).
