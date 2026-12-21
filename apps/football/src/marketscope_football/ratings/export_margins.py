"""Out-of-sample model margins and totals for MS-068 (research/PREREGISTRATION.md Addendum X), written to a
local file the research package reads: fixtures/model/local/ms068_margins.parquet (gitignored).

Per game 2017-2026, with every fitted weight taken from earlier seasons only (the evaluation protocol's rolling
origin, extended back to 2017 so 2017-18 can serve as training rows for the research side's own fits):
- open_margin: ratings only (unit channels, special teams, home), OLS on 2016..s-1 of the walk-forward
  rating features. No QB or injury input: the week's news isn't known when lines open.
- close_margin: ratings-v1.2's full layer (QB, inactives, memory-matched availability, pairing), OLS on
  2016..s-1 of v1.2's recorded features.
- model_total: v1.2's total (total_a + total_b x raw expected points), total_a and total_b refitted on
  2016..s-1.
Plus the context the systems use: division, neutral site, rest days, kickoff.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_margins
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.data import load_schedules
from ..eval.run_benchmarks import last_season, prepare
from ..eval.walkforward import walk_forward
from .engine import FEATURES
from .factors import RecordingKalman
from .live import build_model
from .v1_2 import COLS
from .version import V1_2

OUT = Path(__file__).resolve().parents[5] / "fixtures" / "model" / "local" / "ms068_margins.parquet"
FIRST_FIT, FIRST_OUT = 2016, 2017
RATINGS_ONLY = list(FEATURES)  # pass, rush, succ, ppd, st


def recorded(games: pd.DataFrame, sigma: float) -> pd.DataFrame:
    model, _, _ = build_model(games, sigma, spec=V1_2, cls=RecordingKalman)
    preds = walk_forward(games, model, list(range(FIRST_FIT, int(games["season"].max()) + 1)), allow_test=True)
    X = pd.DataFrame(model.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    return X.join(preds.set_index("game_id")[["season", "week", "actual_margin", "actual_total", "total"]])


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, cols: list[str], y: str) -> np.ndarray:
    A = train[cols].to_numpy(float)
    beta, *_ = np.linalg.lstsq(A, train[y].to_numpy(float), rcond=None)
    return test[cols].to_numpy(float) @ beta


def main() -> None:
    games, sigma, _ = prepare()
    X = recorded(games, sigma)
    layer = json.loads(V1_2.params_path.read_text())["model"]["game"]
    X["raw_total"] = (X["total"] - layer["total_a"]) / layer["total_b"]
    X["one"] = 1.0
    out = []
    for s in range(FIRST_OUT, int(X["season"].max()) + 1):
        train, test = X[(X["season"] >= FIRST_FIT) & (X["season"] < s)], X[X["season"] == s]
        if test.empty:
            continue
        rows = pd.DataFrame(index=test.index)
        rows["open_margin"] = fit_predict(train, test, RATINGS_ONLY + ["home"], "actual_margin")
        rows["close_margin"] = fit_predict(train, test, COLS + ["home"], "actual_margin")
        tt = train.dropna(subset=["actual_total", "raw_total"])
        rows["model_total"] = fit_predict(tt, test.assign(raw_total=test["raw_total"].fillna(0.0)), ["one", "raw_total"],
                                          "actual_total")
        out.append(rows)
    m = pd.concat(out)
    g = games.set_index("game_id")
    sch = load_schedules(last_season()).set_index("game_id")
    m = m.join(g[["season", "week", "kickoff_utc", "home", "away", "neutral", "division", "game_type", "margin",
                  "total", "close_margin", "close_total"]].rename(
        columns={"margin": "actual_margin", "total": "actual_total", "close_margin": "nflverse_close_margin",
                 "close_total": "nflverse_close_total"}))
    m = m.join(sch[["home_rest", "away_rest"]])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    m.reset_index().to_parquet(OUT)
    print(f"wrote {len(m)} games ({m['season'].min()}-{m['season'].max()}) to {OUT}")


if __name__ == "__main__":
    main()
