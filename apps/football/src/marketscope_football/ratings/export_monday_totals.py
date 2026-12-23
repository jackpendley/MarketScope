"""Expected totals as they stood on the Monday and Tuesday before each game, with the roof, the quarterbacks and past
closing totals (research/PREREGISTRATION.md Addendum AS), written to fixtures/model/local/ms138_totals.parquet (gitignored).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_monday_totals [--through 2024]

T0 is pace times points per drive; T1 adds the roof, T2 the quarterbacks and T3 the teams' past closing totals. T3 uses
market inputs, so it is research only and never the site's total. Weights are fitted on earlier seasons, from 2016.
"""

from __future__ import annotations

import argparse
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_football.eval.run_benchmarks import prepare
from marketscope_football.ratings import export_early as ee
from marketscope_football.ratings.live import build_model
from marketscope_football.ratings.version import V1_2

LOCAL = Path(__file__).resolve().parents[5] / "fixtures" / "model" / "local"
OUT, ROOFS = LOCAL / "ms138_totals.parquet", LOCAL / "roofs.parquet"
COVERED, FIXED = ("dome", "closed"), {"dome": 1.0, "outdoors": 0.0}
COLUMNS = {"T0": ["one", "raw_total"]}
COLUMNS |= {"T1": [*COLUMNS["T0"], "roof"], "T2": [*COLUMNS["T0"], "roof", "qb_sum"], "T3": [*COLUMNS["T0"], "roof", "qb_sum", "past"]}
TUNE = (2013, 2019)
GRID = {"noise": (1.0, 2.0, 4.0, 8.0), "week": (0.05, 0.1, 0.3, 0.6), "season": (1.0, 3.0, 6.0)}
KEEP = 0.6  # how much of a team's rating carries into the next season


def load_roofs(through: int, path: Path = ROOFS) -> pd.DataFrame:
    if not path.exists():
        import nflreadpy as nfl

        path.parent.mkdir(parents=True, exist_ok=True)
        nfl.load_schedules(list(range(2006, through + 1))).select(["game_id", "season", "stadium_id", "roof"]).write_parquet(path)
    d = pd.read_parquet(path)
    if d["season"].max() < through:
        raise SystemExit(f"{path} ends in {d['season'].max()}: remove it and run again.")
    return d


def expected_roof(d: pd.DataFrame) -> pd.Series:
    """By game_id: 1 under a fixed dome, 0 in an open stadium, and for a retractable roof the share of its games
    played closed in earlier seasons (every retractable roof's share when it has none)."""
    moving = d[~d["roof"].isin(FIXED)]
    out = d["roof"].map(FIXED)
    for season, g in moving.groupby("season"):
        past = moving[(moving["season"] < season) & moving["roof"].notna()]
        shut = past["roof"].isin(COVERED)
        share = shut.groupby(past["stadium_id"]).mean()
        out.loc[g.index] = g["stadium_id"].map(share).fillna(shut.mean() if len(past) else 0.5)
    return pd.Series(out.to_numpy(float), index=d["game_id"])


def past_totals(games: pd.DataFrame, asked: pd.DataFrame, noise: float, week: float, season: float) -> np.ndarray:
    """The closing total that earlier closing totals imply, for each row of `asked` (home, away, season, t). A Kalman
    filter of one rating per team plus a league level; a closing total counts once its game has kicked off."""
    teams = {t: i for i, t in enumerate(sorted(set(games["home"]) | set(games["away"])))}
    n = len(teams)
    x, P = np.r_[np.zeros(n), 44.0], np.diag(np.r_[np.full(n, 4.0), 4.0])
    each = np.arange(n)
    seen = games.dropna(subset=["close_total"])
    events = [(k, 1, i) for i, k in enumerate(seen["kickoff_utc"])] + [(t, 0, i) for i, t in enumerate(asked["t"])]
    past = list(zip(seen["home"], seen["away"], seen["close_total"].astype(float), seen["season"], seen["week"]))
    rows = list(zip(asked["home"], asked["away"], asked["season"], asked["week"]))
    out, slot = np.full(len(rows), np.nan), None
    for _, kind, i in sorted(events):  # an estimate made at a kickoff doesn't see that game
        s, w = (past[i][3], past[i][4]) if kind else (rows[i][2], rows[i][3])
        if slot is None or (s, w) > slot:
            if slot is not None and s > slot[0]:
                x[:n] *= KEEP
                P[:n, :] *= KEEP
                P[:, :n] *= KEEP
                P[each, each] += season
                P[n, n] += 1.0
            P[each, each] += week
            P[n, n] += 0.05
            slot = (s, w)
        a, b = (teams[past[i][0]], teams[past[i][1]]) if kind else (teams[rows[i][0]], teams[rows[i][1]])
        if not kind:
            out[i] = x[a] + x[b] + x[n]
            continue
        h = np.zeros(n + 1)
        h[[a, b, n]] = 1.0
        gain = P @ h / (h @ P @ h + noise)
        x = x + gain * (past[i][2] - h @ x)
        P = P - np.outer(gain, h @ P)
    return out


def tune(games: pd.DataFrame) -> dict[str, float]:
    """The variances with the smallest squared error against each game's own close on TUNE, estimated on Monday."""
    g = games[games["season"].between(TUNE[0] - 4, TUNE[1])].dropna(subset=["close_total"])
    asked = g.assign(t=[ee.moments(k)["monday"] for k in g["kickoff_utc"]])
    scored = asked["season"].to_numpy() >= TUNE[0]
    miss = {v: float(((past_totals(g, asked, *v) - asked["close_total"].to_numpy(float))[scored] ** 2).mean()) for v in product(*GRID.values())}
    return dict(zip(GRID, min(miss, key=miss.get)))


def weigh(x: pd.DataFrame) -> pd.DataFrame:
    """T0 to T3, each season's weights fitted on earlier ones."""
    x, parts = x.assign(one=1.0), []
    for (s, when), test in x[x["season"] >= ee.FIRST_OUT].groupby(["season", "when"]):
        train = x[(x["season"] < s) & (x["when"] == when)]
        parts.append(test.assign(**{k: ee.fit_predict(train, test, c, "actual_total") for k, c in COLUMNS.items()}))
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--through", type=int, default=ee.LAST_OUT)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    model, starters, _ = build_model(games, sigma, spec=V1_2)
    model.avail, model.extras = None, ()
    d = ee.early(games, model, starters, args.through)
    d = d.merge(games[["game_id", "home", "away"]].rename(columns={"home": "home_team", "away": "away_team"}), on="game_id")
    best = tune(games)
    known = games[games["season"].between(TUNE[0] - 4, args.through)]
    d["past"] = past_totals(known, d[["season", "week", "t", "home_team", "away_team"]].rename(columns={"home_team": "home", "away_team": "away"}), **best)
    d["roof"] = d["game_id"].map(expected_roof(load_roofs(int(games["season"].max()))))
    d = weigh(d)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    d[["game_id", "season", "week", "when", "t", "actual_total", *COLUMNS]].to_parquet(args.out)
    print("past closing totals:", best)
    rng = np.random.default_rng(2026)
    for when, g in d[d["season"] <= ee.LAST_OUT].groupby("when"):
        miss = {k: (g["actual_total"] - g[k]).abs().to_numpy() for k in COLUMNS}
        draws = rng.integers(0, len(g), (5000, len(g)))
        for k, m in miss.items():
            low, high = np.percentile((m - miss["T0"])[draws].mean(axis=1), [2.5, 97.5])
            print(f"{when} {k}: {len(g)} games, average error {m.mean():.3f}, against T0 {(m - miss['T0']).mean():+.3f} ({low:+.3f} to {high:+.3f})")


if __name__ == "__main__":
    main()
