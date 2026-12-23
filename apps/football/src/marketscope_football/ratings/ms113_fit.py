"""MS-113 additions to MS-106's component plus-minus (design_ms113.py): directional run columns (E3), the class
order that includes them (E4), the empirical-Bayes penalty from charted protection (F2), posterior SDs (J4), and line
units with their allocation (G). Pure computation, no I/O."""

from __future__ import annotations

import numpy as np
import pandas as pd
import scipy.linalg as la
import scipy.sparse as sp

from . import ms106_fit as f6
from .design_ms113 import DIR_GROUPS


def class_order(model: str) -> list[str]:
    """MS-106's order with RU's directional classes after the offense presence classes."""
    order = f6.class_order(model)
    if model != "RU":
        return order
    i = max(j for j, c in enumerate(order) if c.startswith("RU:off:")) + 1
    return order[:i] + [f"RU:dir:{g}" for g in DIR_GROUPS] + order[i:]


def design(d: pd.DataFrame, model: str, pos: dict) -> f6.Design:
    """MS-106's design plus, for RU when d has a `dir` column, one weighted column per OL/TE (kind "dir")."""
    base = f6.design(d, model, pos)
    if model != "RU" or "dir" not in d:
        return base
    index: dict[str, int] = {}
    keys, classes, rows, cols, vals = [], [], [], [], []
    for i, w in enumerate(d["dir"]):
        for p, x in w.items():
            g = pos.get(p)
            if g not in DIR_GROUPS:
                continue
            j = index.get(p)
            if j is None:
                j = index[p] = len(keys)
                keys.append(("dir", p))
                classes.append(f"RU:dir:{g}")
            rows.append(i)
            cols.append(j)
            vals.append(x)
    D = sp.csr_matrix((vals, (rows, cols)), shape=(len(d), len(keys)))
    P, C = base.X[:, : base.n_cols], base.X[:, base.n_cols:]
    return f6.Design(sp.hstack([P, D, C]).tocsr(), base.keys + keys, np.concatenate([base.classes, classes]),
                     base.games, model)


def eb_penalty(rates: pd.DataFrame, sigma2: float) -> tuple[float, float, float]:
    """F2: (reliability, tau^2, lambda) from per-player split-half allowed rates. rates has columns a, b (odd- and
    even-game rates) and n (snaps). tau^2 = Spearman-Brown reliability x snap-weighted variance of the full rate;
    lambda = sigma2 / tau^2 (inf when tau^2 <= 0)."""
    r = rates.dropna(subset=["a", "b"])
    w = r["n"].to_numpy(float)

    def wcorr(x, y):
        mx, my = np.average(x, weights=w), np.average(y, weights=w)
        cov = np.average((x - mx) * (y - my), weights=w)
        return cov / np.sqrt(np.average((x - mx) ** 2, weights=w) * np.average((y - my) ** 2, weights=w))

    half = wcorr(r["a"].to_numpy(float), r["b"].to_numpy(float))
    rel = 2 * half / (1 + half) if half > -1 else -np.inf
    full = ((r["a"] + r["b"]) / 2).to_numpy(float)
    var = np.average((full - np.average(full, weights=w)) ** 2, weights=w)
    tau2 = rel * var
    return float(rel), float(tau2), float(sigma2 / tau2) if tau2 > 0 else float("inf")


def posterior_sd(dz: f6.Design, y: np.ndarray, beta: np.ndarray, lams: dict, cols: np.ndarray) -> np.ndarray:
    """J4: posterior SD of the selected penalized columns, sqrt(sigma^2 x diag((X'X + Lambda)^-1)), with sigma^2 the
    residual variance of the fit."""
    XtX, _ = f6.gram(dz.X, y)
    A = XtX.copy()
    A[np.diag_indices_from(A)] += f6.penalty_vector(dz, lams)
    factor = la.cho_factor(A, check_finite=False)
    resid = y - dz.X @ beta
    sigma2 = float(resid @ resid) / max(len(y) - 1, 1)
    E = np.zeros((A.shape[0], len(cols)))
    E[cols, np.arange(len(cols))] = 1.0
    inv = la.cho_solve(factor, E, check_finite=False)
    return np.sqrt(sigma2 * inv[cols, np.arange(len(cols))])


def line_values(units: pd.DataFrame, ol_points: pd.DataFrame, share_pr: float, share_ru: float) -> pd.DataFrame:
    """G3. units: per team-season `pr_points` (protection unit points) and `ru_points` (run unit points), index
    (season, team). ol_points: per lineman-season rows season, team, player, points (individual, every component),
    snaps. Returns the linemen with `allocated` (line share x unit points x his share of the team's OL snaps) and
    `published` = points + allocated; attrs["lines"] has each line's value (they sum by construction)."""
    o = ol_points.copy()
    unit = share_pr * units["pr_points"] + share_ru * units["ru_points"]
    tot = o.groupby(["season", "team"])["snaps"].transform("sum")
    key = pd.MultiIndex.from_arrays([o["season"], o["team"]])
    o["allocated"] = unit.reindex(key).fillna(0.0).to_numpy() * (o["snaps"] / tot).to_numpy()
    o["published"] = o["points"] + o["allocated"]
    lines = o.groupby(["season", "team"]).agg(individual=("points", "sum"), allocated=("allocated", "sum"))
    lines["unit"] = unit.reindex(lines.index).fillna(0.0)
    lines["line_value"] = lines["individual"] + lines["unit"]
    o.attrs["lines"] = lines
    return o
