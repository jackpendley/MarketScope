"""MS-113 sections F and H (design_ms113.py, Amendment A in design_ms113a.py): labels from the Big Data Bowl's charted
plays (pressure allowed per blocker, routes run by tight ends), their split-half rates, and the ridge models that
carry them to every season through public features. Pure computation on frames the runner loads.

Everything returned here is derived from noncommercial data (ADR-129); the feature names are listed in
data_licenses.NONCOMMERCIAL_DERIVED.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .design_ms113 import CHARTED_ALPHA, ROUTE_CLIP

BLOCKER_GROUPS = ("OL", "TE", "RB")


def _flag(x: pd.Series) -> pd.Series:
    """A Big Data Bowl true/false column (bool, 1/0 or "True"/"False") as 1.0/0.0, missing stays missing."""
    s = x.map(lambda v: v if pd.isna(v) else str(v).strip().lower() in ("true", "1", "1.0"))
    return s.astype(float)


def _on_dropbacks(df: pd.DataFrame, dropbacks: pd.DataFrame) -> pd.DataFrame:
    keys = set(zip(dropbacks["game_id"], dropbacks["play_id"].astype(int)))
    return df[[(g, int(p)) in keys for g, p in zip(df["game_id"], df["play_id"])]]


def blocking_labels(b21: pd.DataFrame, b27: pd.DataFrame, dropbacks: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """F1 (Amendment A2): per (edition, player, game_id): pass-block snaps and pressures allowed, for OL, TE and RB.
    2021 (PFF): rows with pff_role "Pass Block". 2023-25 (NGS, edition = season): rows on dropbacks with
    pressure_allowed recorded and no route run."""
    a = b21[b21["pff_role"] == "Pass Block"]
    allowed21 = a[["pff_hitAllowed", "pff_hurryAllowed", "pff_sackAllowed"]].fillna(0).sum(axis=1).clip(upper=1)
    x21 = pd.DataFrame({"edition": 2021, "player": a["player"], "game_id": a["game_id"], "allowed": allowed21})
    b = _on_dropbacks(b27, dropbacks)
    pressure = _flag(b["pressure_allowed"])
    b = b[pressure.notna() & b["route_ran"].isna()]
    x27 = pd.DataFrame({"edition": b["season"], "player": b["player"], "game_id": b["game_id"],
                        "allowed": pressure.loc[b.index]})
    x = pd.concat([x21, x27], ignore_index=True).dropna(subset=["player"])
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


def route_labels(b27: pd.DataFrame, dropbacks: pd.DataFrame, pos: dict, cohort: set) -> pd.DataFrame:
    """H1 (Amendment B1): per (player, season) for cohort TEs: dropbacks on the field (dropbacks' "off" lineups)
    and routes run (a 2027-edition row with route_ran recorded on one of those dropbacks)."""
    on = dropbacks[["game_id", "play_id", "season", "off"]].explode("off").rename(columns={"off": "player"})
    on = on[on["player"].isin(cohort) & (on["player"].map(pos) == "TE")]
    ran = b27[b27["route_ran"].notna()][["game_id", "play_id", "player"]].assign(route=1.0)
    ran["play_id"] = ran["play_id"].astype(float)
    x = on.assign(play_id=on["play_id"].astype(float)).merge(ran.drop_duplicates(), how="left",
                                                             on=["game_id", "play_id", "player"])
    return x.assign(route=x["route"].fillna(0.0)).groupby(["player", "season"]).agg(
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


def ol_pressure_share(b21: pd.DataFrame, pos: dict) -> float:
    """G2 (Amendment A7): plays with a pressure allowed by an offensive lineman over plays with any charted pressure
    (a defender's hit, hurry or sack), 2021 only. Pressures no blocker is charged with count as not-OL."""
    x = b21.assign(group=b21["player"].map(pos))
    pressed = x[x[["pff_hit", "pff_hurry", "pff_sack"]].fillna(0).sum(axis=1) > 0][["game_id", "play_id"]]
    allowed = (x["group"] == "OL") & (x["pff_role"] == "Pass Block") & \
        (x[["pff_hitAllowed", "pff_hurryAllowed", "pff_sackAllowed"]].fillna(0).sum(axis=1) > 0)
    p = pressed.drop_duplicates()
    a = x[allowed][["game_id", "play_id"]].drop_duplicates().merge(p, on=["game_id", "play_id"])
    return len(a) / len(p) if len(p) else float("nan")
