"""MS-154: teams that recently fell short of the market's expectations, 1999–2024 (research/PREREGISTRATION.md Addendum BF). Needs no database.

    .venv/bin/python -m marketscope_research.run_shortfall --out reports/shortfall.md

Closing lines are nflverse's, a labeled benchmark. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import mos_forecasts as mos
from . import provenance
from .exchange_orders import interval, pct
from .run_early_totals import table

LAST, LEAST = 8, 4
GAPS, GAP = (3.0, 5.0, 7.0), 5.0
SEASONS = (1999, 2024)
SPLIT = 2012


def games(d: pd.DataFrame) -> pd.DataFrame:
    """`ats`: home margin less the closing spread (nflverse's spread is points the home side gives). `ou`: points less the total."""
    d = d[d["season"].between(*SEASONS)].dropna(subset=["home_score", "away_score", "spread_line"]).sort_values(["gameday", "game_id"], kind="stable")
    margin = d["home_score"] - d["away_score"]
    return d.assign(ats=margin - d["spread_line"], ou=d["home_score"] + d["away_score"] - d["total_line"]).reset_index(drop=True)


def before(g: pd.DataFrame, col: str) -> tuple[pd.Series, pd.Series]:
    """Each side's average over its last eight games that season, this one left out. A team's `ats` is from its own side."""
    sign = -1 if col == "ats" else 1
    long = pd.concat([pd.DataFrame({"i": g.index, "season": g["season"], "team": g["home_team"], "x": g[col], "home": True}),
                      pd.DataFrame({"i": g.index, "season": g["season"], "team": g["away_team"], "x": sign * g[col], "home": False})]).sort_values("i", kind="stable")
    long["mean"] = long.groupby(["season", "team"])["x"].transform(lambda x: x.shift().rolling(LAST, min_periods=LEAST).mean())
    return tuple(long[long["home"] == h].set_index("i")["mean"] for h in (True, False))


def paid(won: pd.Series, odds: pd.Series) -> pd.Series:
    """Profit per unit. `won` is the margin of the bet; zero is a push."""
    o = odds.fillna(-110).astype(float)
    win = np.where(o > 0, o / 100, 100 / o.abs())
    return pd.Series(np.select([won > 0, won < 0], [win, -1.0], 0.0), won.index)


def spreads(g: pd.DataFrame, gap: float) -> pd.DataFrame:
    home, away = before(g, "ats")
    d = g.assign(diff=home - away)
    d = d[d["diff"].abs() >= gap]
    on_home = d["diff"] < 0  # the home side has fallen shorter
    points = d["ats"].where(on_home, -d["ats"])
    return d.assign(points=points, value=paid(points, d["home_spread_odds"].where(on_home, d["away_spread_odds"])))


def totals(g: pd.DataFrame, gap: float) -> pd.DataFrame:
    """Both teams' games finishing under what the market expected: take the over, and the reverse."""
    g = g.dropna(subset=["total_line"]).reset_index(drop=True)
    home, away = before(g, "ou")
    d = g.assign(diff=(home + away) / 2)
    d = d[d["diff"].abs() >= gap]
    over = d["diff"] < 0
    points = d["ou"].where(over, -d["ou"])
    return d.assign(points=points, value=paid(points, d["over_odds"].where(over, d["under_odds"])))


def report(g: pd.DataFrame, commit: str) -> str:
    main = spreads(g, GAP)
    one = interval(main)
    row = lambda n, d: [n, f"{len(d):,}", pct(interval(d)), f"{d['points'].mean():+.2f}"]  # noqa: E731
    rows = [row(f"Spreads, gap {x:.0f}+", spreads(g, x)) for x in GAPS] + [row(f"Spreads, gap {GAP:.0f}+, {n}", main[m]) for n, m in ((f"1999–{SPLIT - 1}", main["season"] < SPLIT), (f"{SPLIT}–2024", main["season"] >= SPLIT))]
    rows += [row(f"Totals, gap {x:.0f}+", totals(g, x)) for x in GAPS]
    return "\n".join(["# Teams that recently fell short of the market's expectations, 1999–2024 (MS-154)", "", f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_shortfall`._", "",
        f"Rules: `research/PREREGISTRATION.md`, Addendum BF. {len(g):,} games. 97.5% intervals, resampling games, at closing lines. **Analysis, not betting advice.**", "",
        f"**BF-1, the team that has fallen shorter, when the averages differ by 5 points or more: {pct(one)} per unit on {len(main):,} bets. It {'holds' if one and one[1] > 0 else 'does not hold'}.**", "",
        table(["Bets", "Count", "Profit per unit", "Points against the line"], rows), "", "Only gaps of 5 on spreads are the test. The rest is shown beside it and never claimed.", "", "_Schedules, results and closing lines: nflverse (CC-BY 4.0)._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not mos.SCHEDULE.exists():
        mos.schedule()
    g = games(pd.read_csv(mos.SCHEDULE, low_memory=False))
    args.out.write_text(report(g, provenance.git_state(mos.REPO)[0]))
    provenance.write_run_record(args.out, provenance.run_record("ms154-shortfall", inputs=[{"table": "nflverse games", "rows": len(g)}]))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
