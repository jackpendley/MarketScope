"""MS-106 component plus-minus (design_ms106.py, section A): pure computation, no I/O.

Three ridge models on lineup plays, each with its own columns and a penalty per column class:
- PR, pressure on dropbacks: offense QB/RB/TE/OL presence, every defender;
- PE, passing beyond pressure: offense QB/RB/WR/TE presence, the targeted receiver, LB/DB presence;
- RU, designed runs: all 22 on the field plus the ball carrier.
Each also has an offense and a defense team-season ("unit") column. Coefficients are in the model's own units
(pressure probability for PR, EPA for PE and RU); values() turns them into points per play, positive = good.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import scipy.linalg as la
import scipy.sparse as sp

from .design_ms106 import (CARRIER, CV_FOLDS, CV_PASSES, LAMBDAS, MODELS, PRESENCE, SEED, START_LAMBDA, TARGET,
                           UNIT_OFF)
from .player_value import controls

CONTROL_PEN = 1e-6


@dataclass
class Design:
    X: sp.csr_matrix
    keys: list[tuple[str, str]]  # (kind, id) per penalized column: kind in off, def, tgt, car, uoff, udef
    classes: np.ndarray  # class name per penalized column
    games: np.ndarray
    model: str

    @property
    def n_cols(self) -> int:
        return len(self.keys)


def model_rows(d: pd.DataFrame, model: str) -> pd.DataFrame:
    """The plays each model is fitted on."""
    if model == "PR":
        return d[(d["kind"] == "db") & d["was_pressure"].notna()]
    if model == "PE":
        return d[d["kind"] == "db"]
    return d[d["kind"] == "run"]


def model_controls(d: pd.DataFrame, model: str) -> np.ndarray:
    """MS-067's situation controls (with intercept) plus shotgun and no-huddle; PE adds was_pressure and a
    not-recorded indicator."""
    cols = [controls(d), d[["shotgun", "no_huddle"]].fillna(0).to_numpy(float)]
    if model == "PE":
        wp = d["was_pressure"]
        cols.append(np.column_stack([wp.fillna(0).to_numpy(float), wp.isna().to_numpy(float)]))
    return np.hstack(cols)


def column_class(model: str, kind: str, group: str | None) -> str:
    return f"{model}:unit" if kind in ("uoff", "udef") else f"{model}:{kind}:{group}"


def class_order(model: str) -> list[str]:
    """Every class a model can have, in the fixed visiting order of the cross-validation search."""
    out = [column_class(model, "off", g) for g in PRESENCE[model]["offense"]]
    out += [column_class(model, "tgt", g) for g in TARGET.get(model, ())]
    out += [column_class(model, "car", g) for g in CARRIER.get(model, ())]
    out += [column_class(model, "def", g) for g in PRESENCE[model]["defense"]]
    return out + [column_class(model, "uoff", None)]


def design(d: pd.DataFrame, model: str, pos: dict) -> Design:
    """Sparse design for one model's plays (d already filtered by model_rows): penalized columns, then controls."""
    off_g, def_g = set(PRESENCE[model]["offense"]), set(PRESENCE[model]["defense"])
    tgt_g, car_g = set(TARGET.get(model, ())), set(CARRIER.get(model, ()))
    index: dict[tuple[str, str], int] = {}
    keys, classes, rows, cols = [], [], [], []

    def col(kind: str, ident: str, group: str | None) -> int:
        k = (kind, ident)
        j = index.get(k)
        if j is None:
            j = index[k] = len(keys)
            keys.append(k)
            classes.append(column_class(model, kind, group))
        return j

    seasons = d["season"].to_numpy()
    for i, (o, df_, tgt, car, ot, dt, s) in enumerate(zip(d["off"], d["def"], d["target"], d["carrier"],
                                                          d["off_team"], d["def_team"], seasons)):
        for p in o:
            g = pos.get(p)
            if g in off_g:
                rows.append(i)
                cols.append(col("off", p, g))
        for p in df_:
            g = pos.get(p)
            if g in def_g:
                rows.append(i)
                cols.append(col("def", p, g))
        if isinstance(tgt, str) and pos.get(tgt) in tgt_g:
            rows.append(i)
            cols.append(col("tgt", tgt, pos[tgt]))
        if isinstance(car, str) and pos.get(car) in car_g:
            rows.append(i)
            cols.append(col("car", car, pos[car]))
        rows += [i, i]
        cols += [col("uoff", f"{s}:{ot}", None), col("udef", f"{s}:{dt}", None)]
    P = sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(d), len(keys)))
    C = sp.csr_matrix(model_controls(d, model))
    return Design(sp.hstack([P, C]).tocsr(), keys, np.array(classes), d["game_id"].to_numpy(), model)


def penalty_vector(dz: Design, lams: dict) -> np.ndarray:
    """Per-column penalty: each penalized column its class's lambda, controls a tiny jitter."""
    n_ctrl = dz.X.shape[1] - dz.n_cols
    pen = np.array([lams.get(c, START_LAMBDA) for c in dz.classes], float)
    return np.concatenate([pen, np.full(n_ctrl, CONTROL_PEN)])


def solve(XtX: np.ndarray, Xty: np.ndarray, pen: np.ndarray, mu: np.ndarray | None = None) -> np.ndarray:
    """Ridge toward mu: (X'X + diag(pen)) b = X'y + pen * mu (Cholesky; the system is positive definite)."""
    A = XtX.copy()
    A[np.diag_indices_from(A)] += pen
    rhs = Xty + (pen * mu if mu is not None else 0.0)
    return la.cho_solve(la.cho_factor(A, check_finite=False), rhs, check_finite=False)


def gram(X: sp.csr_matrix, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (X.T @ X).toarray(), X.T @ y


def fit(dz: Design, y: np.ndarray, lams: dict, mu: np.ndarray | None = None) -> np.ndarray:
    XtX, Xty = gram(dz.X, y)
    full_mu = None
    if mu is not None:
        full_mu = np.concatenate([mu, np.zeros(dz.X.shape[1] - dz.n_cols)])
    return solve(XtX, Xty, penalty_vector(dz, lams), full_mu)


def cv_penalties(dz: Design, y: np.ndarray, folds: int = CV_FOLDS, passes: int = CV_PASSES,
                 grid: tuple = LAMBDAS, seed: int = SEED, order: list[str] | None = None) -> tuple[dict, dict]:
    """Coordinate search for one lambda per class: start every class at START_LAMBDA, visit classes in
    class_order (or `order`, for designs with extra classes), set each to the grid value (units: grid + UNIT_OFF)
    with the lowest out-of-fold squared error given the others, `passes` passes. Folds are grouped by game. Returns
    (class -> lambda, class -> {lambda: mse})."""
    present = set(dz.classes)
    order = [c for c in (order or class_order(dz.model)) if c in present]
    games = np.unique(dz.games)
    rng = np.random.default_rng(seed)
    fold_of = dict(zip(games, rng.integers(0, folds, len(games))))
    f = np.array([fold_of[g] for g in dz.games])
    XtX, Xty = gram(dz.X, y)
    parts = []
    for k in range(folds):
        Xk = dz.X[f == k]
        Gk, gk = gram(Xk, y[f == k])
        parts.append((XtX - Gk, Xty - gk, Xk, y[f == k]))
    lams = dict.fromkeys(order, START_LAMBDA)
    trace: dict = {}

    def mse(trial: dict) -> float:
        pen = penalty_vector(dz, trial)
        sse = 0.0
        for A, b, Xk, yk in parts:
            beta = solve(A, b, pen)
            sse += float(((yk - Xk @ beta) ** 2).sum())
        return sse / len(y)

    for _ in range(passes):
        for c in order:
            cands = grid + (UNIT_OFF,) if c.endswith(":unit") else grid
            errs = {lam: mse({**lams, c: lam}) for lam in cands}
            lams[c] = min(errs, key=errs.get)
            trace[c] = errs
    return lams, trace


def exposures(dz: Design) -> np.ndarray:
    """Rows each penalized column is active on (plays on the field, targets or carries)."""
    return np.asarray(dz.X[:, : dz.n_cols].sum(axis=0)).ravel()


def pressure_cost(d: pd.DataFrame) -> float:
    """EPA lost to a pressure: minus the was_pressure coefficient of dropback EPA on it and the situation controls."""
    rows = d[(d["kind"] == "db") & d["was_pressure"].notna()]
    X = np.column_stack([rows["was_pressure"].to_numpy(float), controls(rows)])
    beta = np.linalg.lstsq(X, rows["epa"].to_numpy(float), rcond=None)[0]
    return float(-beta[0])


def coefficient_values(dz: Design, beta: np.ndarray, cost: float, keep_units: bool = False) -> pd.DataFrame:
    """One row per penalized player column: kind, player, class, coefficient, and value per exposure in points
    (positive = good for the player's side). Unit columns are dropped unless keep_units (MS-113 G1; their "player"
    is "season:team" and a defense unit's value is from the defense's side)."""
    kinds = np.array([k for k, _ in dz.keys])
    ids = np.array([i for _, i in dz.keys])
    b = beta[: dz.n_cols]
    keep = np.ones(len(kinds), bool) if keep_units else ~np.isin(kinds, ["uoff", "udef"])
    sign = np.where(np.isin(kinds, ["def", "udef"]), -1.0, 1.0)
    if dz.model == "PR":  # b is pressure probability; offense: -b x cost, defense: +b x cost
        val = -sign * b * cost
    else:  # b is EPA for the offense
        val = sign * b
    out = pd.DataFrame({"model": dz.model, "kind": kinds, "player": ids, "cls": dz.classes, "coef": b,
                        "value": val, "exposure": exposures(dz)})
    return out[keep].reset_index(drop=True)


def prior_vector(dz: Design, prior: dict, cost: float) -> np.ndarray:
    """Prior mean per penalized column from per-exposure values keyed by (model, kind, player); converted back to
    the model's coefficient scale (the inverse of coefficient_values). Units and unknown players: 0."""
    mu = np.zeros(dz.n_cols)
    for j, (kind, ident) in enumerate(dz.keys):
        v = prior.get((dz.model, kind, ident))
        if v is None or not np.isfinite(v):
            continue
        sign = -1.0 if kind == "def" else 1.0
        mu[j] = (-sign * v / cost) if dz.model == "PR" else sign * v
    return mu


__all__ = ["MODELS", "Design", "class_order", "coefficient_values", "cv_penalties", "design", "exposures", "fit",
           "model_rows", "pressure_cost", "prior_vector"]
