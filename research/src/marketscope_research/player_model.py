"""MS-105 projections: gradient-boosted means, and the chance of going over a line from past games with a similar
projection (Addendum AG). Trained on 2016-2025 only."""

from __future__ import annotations

from itertools import product

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_poisson_deviance

from .player_features import STATS, eligible, features

SEED = 2026
SELECT = (2022, 2023, 2024)
CHECK = 2025
FIRST_OUT_OF_SEASON = 2019
GRID = tuple({"max_leaf_nodes": n, "min_samples_leaf": m, "max_iter": i}
             for n, m, i in product((7, 15), (50, 200), (75, 150)))
WIDTHS = (0.05, 0.10, 0.20)
FLOOR = 0.05


def fit(d: pd.DataFrame, stat: str, params: dict, extra: tuple[str, ...] = ()) -> HistGradientBoostingRegressor:
    m = HistGradientBoostingRegressor(loss="poisson", learning_rate=0.05, l2_regularization=1.0, early_stopping=False,
                                      random_state=SEED, **params)
    return m.fit(d[[*features(stat), *extra]].to_numpy(float), d[stat].clip(lower=0))


def predict(m: HistGradientBoostingRegressor, d: pd.DataFrame, stat: str, extra: tuple[str, ...] = ()) -> np.ndarray:
    return np.maximum(m.predict(d[[*features(stat), *extra]].to_numpy(float)), FLOOR)


def rolling(d: pd.DataFrame, stat: str, params: dict, seasons, extra: tuple[str, ...] = ()) -> pd.DataFrame:
    """Each season predicted by a model fitted on the seasons before it."""
    out = []
    for y in seasons:
        test = d[d["season"] == y]
        out.append(test.assign(mean=predict(fit(d[d["season"] < y], stat, params, extra), test, stat, extra)))
    return pd.concat(out, ignore_index=True)


def p_over(library: pd.DataFrame, stat: str, means: np.ndarray, lines: np.ndarray, width: float) -> np.ndarray:
    """The share of the library's games that went over the line, weighted by how close each projection was (a
    normal kernel on the log of the mean)."""
    lib, actual = np.log(library["mean"].to_numpy()), library[stat].to_numpy()
    out = np.empty(len(means))
    for i, (m, line) in enumerate(zip(np.log(means), lines, strict=True)):
        w = np.exp(-0.5 * ((lib - m) / width) ** 2)
        out[i] = (w @ (actual > line) + 0.5) / (w.sum() + 1.0)
    return out


def log_loss(p: np.ndarray, won: np.ndarray) -> float:
    return float(-np.mean(np.where(won, np.log(p), np.log(1 - p))))


def near_line(mean: np.ndarray) -> np.ndarray:
    """A half-point line near the middle of each projection's range, standing in for a market line."""
    return np.floor(0.9 * mean) + 0.5


def select(d: pd.DataFrame, stat: str) -> dict:
    """Pick the trees by Poisson deviance and the kernel width by log loss, both on 2022-24 rolling."""
    scores = []
    for params in GRID:
        r = rolling(d, stat, params, SELECT)
        scores.append((float(mean_poisson_deviance(r[stat].clip(lower=0), r["mean"])), params))
    deviance, params = min(scores, key=lambda x: x[0])
    past = rolling(d, stat, params, range(FIRST_OUT_OF_SEASON, CHECK + 1))
    widths = []
    for w in WIDTHS:
        losses = []
        for y in SELECT:
            test = past[past["season"] == y]
            lines = near_line(test["mean"].to_numpy())
            p = p_over(past[past["season"] < y], stat, test["mean"].to_numpy(), lines, w)
            losses.append(log_loss(p, test[stat].to_numpy() > lines))
        widths.append((float(np.mean(losses)), w))
    return {"params": params, "deviance": deviance, "width": min(widths)[1], "past": past}


def check(past: pd.DataFrame, stat: str, width: float) -> dict:
    """2025, read once: error against a plain weighted average, and calibration."""
    t = past[past["season"] == CHECK]
    lines = near_line(t["mean"].to_numpy())
    p = p_over(past[past["season"] < CHECK], stat, t["mean"].to_numpy(), lines, width)
    won = t[stat].to_numpy() > lines
    base = t[f"{stat}_10"].clip(lower=FLOOR)
    bins = pd.DataFrame({"p": p, "won": won}).assign(q=lambda x: pd.qcut(x["p"], 5, labels=False, duplicates="drop"))
    return {"n": len(t), "mae": float((t[stat] - t["mean"]).abs().mean()), "base_mae": float((t[stat] - base).abs().mean()),
            "deviance": float(mean_poisson_deviance(t[stat].clip(lower=0), t["mean"])),
            "base_deviance": float(mean_poisson_deviance(t[stat].clip(lower=0), base)),
            "bias": float((t["mean"] - t[stat]).mean()), "log_loss": log_loss(p, won),
            "base_log_loss": log_loss(np.full(len(won), won.mean()), won),
            "calibration": bins.groupby("q").agg(p=("p", "mean"), won=("won", "mean"), n=("p", "size")).values.tolist()}


def train(d: pd.DataFrame) -> dict[str, dict]:
    out = {}
    for stat in STATS:
        e = eligible(d[d["season"] <= CHECK], stat)
        s = select(e, stat)
        out[stat] = {**s, "check": check(s["past"], stat, s["width"]), "model": fit(e, stat, s["params"]), "rows": len(e)}
    return out
