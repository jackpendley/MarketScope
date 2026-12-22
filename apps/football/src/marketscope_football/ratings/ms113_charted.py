"""MS-113 sections F, H and J6 (design_ms113.py): labels from the Big Data Bowl's charted plays (pressure allowed per
blocker, routes run by tight ends, coverage matchups), their split-half rates, and the ridge models that carry them
to every season through public features. Pure computation on frames the runner loads.

Everything returned here is derived from noncommercial data (ADR-129); the feature names are listed in
data_licenses.NONCOMMERCIAL_DERIVED.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .design_ms113 import CHARTED_ALPHA, ROUTE_CLIP

BLOCKER_GROUPS = ("OL", "TE", "RB")


def blocking_labels(b21: pd.DataFrame, b22: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """F1: per (edition, player, game_id): pass-block snaps and pressures allowed, for OL, TE and RB."""
    a = b21[b21["pff_role"] == "Pass Block"]
    allowed21 = a[["pff_hitAllowed", "pff_hurryAllowed", "pff_sackAllowed"]].fillna(0).sum(axis=1).clip(upper=1)
    x21 = pd.DataFrame({"edition": 2021, "player": a["player"], "game_id": a["game_id"], "allowed": allowed21})
    b = b22[b22["pressureAllowedAsBlocker"].notna()]
    x22 = pd.DataFrame({"edition": 2022, "player": b["player"], "game_id": b["game_id"],
                        "allowed": (pd.to_numeric(b["pressureAllowedAsBlocker"], errors="coerce") == 1).astype(float)})
    x = pd.concat([x21, x22], ignore_index=True).dropna(subset=["player"])
    x["group"] = x["player"].map(pos)
    x = x[x["group"].isin(BLOCKER_GROUPS)]
    return x.groupby(["edition", "player", "group", "game_id"], as_index=False).agg(snaps=("allowed", "size"),
                                                                                    allowed=("allowed", "sum"))


def split_rates(labels: pd.DataFrame, num: str = "allowed", den: str = "snaps") -> pd.DataFrame:
    """Per (edition, player, group): n (den), rate, and the rates over odd (a) and even (b) games in date order."""
    x = labels.sort_values("game_id").copy()
    x["half"] = x.groupby(["edition", "player"]).cumcount() % 2
    g = x.groupby(["edition", "player", "group"])
    out = g[[num, den]].sum().rename(columns={den: "n"})
    out["rate"] = out[num] / out["n"]
    for h, name in ((0, "a"), (1, "b")):
        part = x[x["half"] == h].groupby(["edition", "player", "group"])[[num, den]].sum()
        out[name] = (part[num] / part[den]).reindex(out.index)
    return out.reset_index()


def shrink(rate: pd.Series, n: pd.Series, reliability: float, weight_n: float | None = None) -> pd.Series:
    """Rate shrunk toward the snap-weighted mean: (rate x n + k x m) / (n + k), k = the snaps at which the measured
    split-half reliability would be one half (k = mean n x (1 - rel) / rel)."""
    m = float(np.average(rate, weights=n))
    if reliability <= 0:
        return pd.Series(m, index=rate.index)
    k = float(weight_n if weight_n is not None else n.mean()) * (1 - reliability) / reliability
    return (rate * n + k * m) / (n + k)


def ridge(X: pd.DataFrame, y: pd.Series, w: pd.Series, alpha: float = CHARTED_ALPHA) -> dict:
    """Weighted ridge on standardized features (intercept unpenalized). Missing features take the training mean."""
    mu, sd = X.mean(), X.std(ddof=0).replace(0, 1.0)
    Z = ((X.fillna(mu) - mu) / sd).to_numpy(float)
    Z = np.column_stack([np.ones(len(Z)), Z])
    W = w.to_numpy(float)
    pen = np.full(Z.shape[1], alpha)
    pen[0] = 0.0
    A = Z.T @ (Z * W[:, None]) + np.diag(pen)
    beta = np.linalg.solve(A, Z.T @ (y.to_numpy(float) * W))
    return {"mu": mu, "sd": sd, "beta": beta, "cols": list(X.columns), "ymean": float(np.average(y, weights=W))}


def predict(model: dict, X: pd.DataFrame) -> pd.Series:
    X = X.reindex(columns=model["cols"])
    Z = ((X.fillna(model["mu"]) - model["mu"]) / model["sd"]).to_numpy(float)
    return pd.Series(np.column_stack([np.ones(len(Z)), Z]) @ model["beta"], index=X.index)


def cross_fit(rates: pd.DataFrame, feats: pd.DataFrame, target: str = "shrunk") -> pd.Series:
    """F4: each edition's predictions from a model fitted on the other edition alone."""
    out = []
    for e in sorted(rates["edition"].unique()):
        tr, te = rates[rates["edition"] != e], rates[rates["edition"] == e]
        m = ridge(feats.loc[tr.index], tr[target], tr["n"])
        out.append(predict(m, feats.loc[te.index]))
    return pd.concat(out).reindex(rates.index)


def route_labels(b22: pd.DataFrame, dropbacks: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """H1: per TE, dropbacks on the field (BDB rows on dropback plays) and routes run (wasRunningRoute = 1)."""
    keys = set(zip(dropbacks["game_id"], dropbacks["play_id"].astype(int)))
    x = b22[[(g, int(p)) in keys for g, p in zip(b22["game_id"], b22["play_id"])]]
    x = x[x["player"].map(pos) == "TE"]
    route = (pd.to_numeric(x["wasRunningRoute"], errors="coerce") == 1).astype(float)
    return pd.DataFrame({"player": x["player"], "route": route}).groupby("player").agg(
        snaps=("route", "size"), routes=("route", "sum"))


def route_rate(model: dict, X: pd.DataFrame) -> pd.Series:
    return predict(model, X).clip(*ROUTE_CLIP)


def loo_corr(X: pd.DataFrame, y: pd.Series, w: pd.Series) -> float:
    """Leave-one-out correlation of a ridge's predictions with y (H2's report)."""
    pred = pd.Series(index=y.index, dtype=float)
    for i in y.index:
        m = ridge(X.drop(index=i), y.drop(index=i), w.drop(index=i))
        pred[i] = float(predict(m, X.loc[[i]]).iat[0])
    return float(np.corrcoef(pred, y)[0, 1])


def coverage_labels(b22: pd.DataFrame, dropbacks: pd.DataFrame) -> pd.DataFrame:
    """J6: per (player, game_id) for defenders with a primary coverage matchup on a dropback: coverage snaps, and
    the play's EPA when the targeted receiver was his matchup (from the defense's side: EPA allowed)."""
    db = dropbacks.set_index(["game_id", "play_id"])[["target", "epa"]]
    db.index = pd.MultiIndex.from_arrays([db.index.get_level_values(0), db.index.get_level_values(1).astype(int)])
    x = b22[b22["matchup"].notna()].copy()
    key = pd.MultiIndex.from_arrays([x["game_id"], x["play_id"].astype(int)])
    x["target"] = db["target"].reindex(key).to_numpy()
    x["epa"] = db["epa"].reindex(key).to_numpy()
    x = x[x["epa"].notna()]
    x["allowed"] = np.where(x["target"] == x["matchup"], x["epa"], 0.0)
    return x.groupby(["player", "game_id"], as_index=False).agg(snaps=("allowed", "size"), allowed=("allowed", "sum"))


def ol_pressure_share(b21: pd.DataFrame, b22: pd.DataFrame, pos: dict) -> float:
    """G2: plays with a pressure allowed by an offensive lineman over plays with any charted pressure (a defender's
    hit, hurry or sack in 2021; causedPressure in 2022), both editions pooled. Pressures no blocker is charged with
    count as not-OL."""
    def plays(df, pressed, allowed):
        x = df.assign(group=df["player"].map(pos))
        p = x[pressed(x)][["game_id", "play_id"]].drop_duplicates()
        a = x[(x["group"] == "OL") & allowed(x)][["game_id", "play_id"]].drop_duplicates()
        return len(p), len(a.merge(p, on=["game_id", "play_id"]))

    n21, a21 = plays(b21, lambda x: x[["pff_hit", "pff_hurry", "pff_sack"]].fillna(0).sum(axis=1) > 0,
                     lambda x: (x["pff_role"] == "Pass Block") &
                     (x[["pff_hitAllowed", "pff_hurryAllowed", "pff_sackAllowed"]].fillna(0).sum(axis=1) > 0))
    n22, a22 = plays(b22, lambda x: pd.to_numeric(x["causedPressure"], errors="coerce") == 1,
                     lambda x: pd.to_numeric(x["pressureAllowedAsBlocker"], errors="coerce") == 1)
    return (a21 + a22) / (n21 + n22) if n21 + n22 else float("nan")
