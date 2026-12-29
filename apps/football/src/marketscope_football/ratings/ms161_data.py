"""MS-161 data (design_ms161.py): the extra Next Gen totals and routes per player-game, shrinkage constants taken only
from seasons that have a feature's data, and the in-season route estimate.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .design_ms161 import (FIRST_CONSTANT_SEASON, LEAN_SNAPS, MIN_LAST_CONSTANT_SEASON, MIN_PLAYER_SEASONS,
                           ROUTE_FIT_FROM, ROUTE_GROUPS, ROUTE_MIN_DROPBACKS)

EXTRA = ["ngscpoe_x_att", "iay_x_att", "sticks_x_att", "box8_x_att", "tlos_x_att", "roe_x_att", "cushion_x_tgt",
         "airshare_x_tgt", "xyac_x_rec"]


# ---------- player-game columns ----------

def add_columns(pg: pd.DataFrame, plays: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """MS-106's player-game frame plus EXTRA, receiving_yards and routes (his on-field dropbacks; 0 where the season
    has no lineups)."""
    from .player_data import ngs_extra, receiving_yards

    seasons = sorted(int(s) for s in pg["season"].unique())
    kw = {}
    for r in games.itertuples(index=False):
        kw[(r.season, r.week, r.home)] = kw[(r.season, r.week, r.away)] = r.game_id
    ng = ngs_extra(seasons)
    ng["game_id"] = [kw.get(k) for k in zip(ng["season"], ng["week"], ng["team"])]
    ng = ng.dropna(subset=["game_id"]).groupby(["game_id", "player"], as_index=False)[EXTRA].sum()
    ry = receiving_yards(seasons).groupby(["game_id", "player"], as_index=False)["receiving_yards"].sum()
    out = pg.merge(ng, on=["game_id", "player"], how="left").merge(ry, on=["game_id", "player"], how="left") \
        .merge(on_field_dropbacks(plays), on=["game_id", "player"], how="left")
    new = [*EXTRA, "receiving_yards", "routes"]
    out[new] = out[new].fillna(0.0)
    if len(out) != len(pg):
        raise ValueError("a player-game was repeated by a merge")
    out.index = pg.index
    return out


def on_field_dropbacks(plays: pd.DataFrame) -> pd.DataFrame:
    d = plays.loc[plays["kind"] == "db", ["game_id", "off"]].explode("off").dropna()
    return d.groupby(["game_id", "off"]).size().rename("routes").reset_index().rename(columns={"off": "player"})


# ---------- shrinkage ----------

def first_data_season(pg: pd.DataFrame, num: str) -> int | None:
    s = pg.loc[pg[num] != 0, "season"]
    return int(s.min()) if len(s) else None


def constants(pg: pd.DataFrame, features: dict, target: int) -> dict:
    """(group, feature) -> (pooled rate, k, first season with data) for values of season `target`: MS-106's
    split-half rule on the seasons that have the feature's data, none later than max(target - 1, 2019)."""
    last = max(target - 1, MIN_LAST_CONSTANT_SEASON)
    out = {}
    for grp, feats in features.items():
        g0 = pg[pg["group"] == grp]
        g0 = g0.assign(half=g0["week"] % 2)
        for name, num, den in feats:
            if num not in g0 or den not in g0:
                continue
            first = first_data_season(g0, num)
            if first is None:
                continue
            first = max(first, FIRST_CONSTANT_SEASON)
            g = g0[g0["season"].between(first, last)]
            fit = split_half(g, num, den)
            if fit:
                out[(grp, name)] = (*fit, first)
    return out


def split_half(g: pd.DataFrame, num: str, den: str, min_den: float = 5.0) -> tuple[float, float] | None:
    h = g.groupby(["player", "season", "half"])[[num, den]].sum().unstack("half")
    if h.empty or 0 not in h[den] or 1 not in h[den]:
        return None
    ok = (h[den][0] >= min_den) & (h[den][1] >= min_den)
    if ok.sum() < MIN_PLAYER_SEASONS:
        return None
    a, b = h[num][0][ok] / h[den][0][ok], h[num][1][ok] / h[den][1][ok]
    if a.std() == 0 or b.std() == 0:
        return None
    r = float(np.corrcoef(a, b)[0, 1])
    if not np.isfinite(r) or r <= 0:
        return None
    rho = 2 * r / (1 + r)
    n = float((h[den][0][ok] + h[den][1][ok]).mean())
    return float(g[num].sum() / g[den].sum()), n * (1 - rho) / rho


def shrunk(sums: pd.DataFrame, season: pd.Series, features: dict, const: dict) -> pd.DataFrame:
    """(num + k m) / (den + k) per row; missing before the feature's first season."""
    out = pd.DataFrame(index=sums.index)
    season = np.asarray(season)
    for grp, feats in features.items():
        rows = (sums["group"] == grp).to_numpy()
        for name, num, den in feats:
            if (grp, name) not in const:
                continue
            m, k, first = const[(grp, name)]
            v = (sums[num].to_numpy(float) + k * m) / (sums[den].to_numpy(float) + k)
            if name not in out:
                out[name] = np.nan
            col = out[name].to_numpy(copy=True)
            use = rows & (season >= first)
            col[use] = v[use]
            out[name] = col
    return out


def kept(const: dict, features: dict) -> dict:
    return {g: [n for n, _, _ in feats if (g, n) in const] for g, feats in features.items()}


# ---------- in-season routes ----------

def lean_matrix(x: pd.DataFrame, prev: pd.DataFrame, mean: float) -> np.ndarray:
    """x: rows with player, season, snaps, pass_snaps, targets, carries, side_plays."""
    key = pd.MultiIndex.from_arrays([x["player"], x["season"] - 1])
    p = prev.reindex(key)
    w = (p["snaps"].fillna(0) / (p["snaps"].fillna(0) + LEAN_SNAPS)).to_numpy()
    lean = w * (p["lean"].fillna(mean).to_numpy() - mean)
    ps, sn = x["pass_snaps"].to_numpy(float), x["snaps"].to_numpy(float)
    tps = np.divide(x["targets"].to_numpy(float), ps, out=np.zeros(len(x)), where=ps > 0)
    cps = np.divide(x["carries"].to_numpy(float), sn, out=np.zeros(len(x)), where=sn > 0)
    side = x["side_plays"].to_numpy(float)
    share = np.divide(sn, side, out=np.zeros(len(x)), where=side > 0)
    return np.column_stack([np.ones(len(x)), lean, tps, np.sqrt(tps), cps, share])


def fit_lean(done: pd.DataFrame, prev: pd.DataFrame) -> tuple[float, np.ndarray]:
    """The mean ratio of on-field dropbacks to (snaps x team dropback share), and the ridge's weights."""
    mean = float(done["routes"].sum() / done["pass_snaps"].sum())
    X, w = lean_matrix(done, prev, mean), done["pass_snaps"].to_numpy(float)
    w = w / w.mean()
    beta = np.linalg.solve(X.T @ (X * w[:, None]) + 1e-3 * np.eye(X.shape[1]),
                           X.T @ (w * done["lean"].to_numpy(float)))
    return mean, beta


def estimated_routes(rows: pd.DataFrame, seasons: pd.DataFrame) -> pd.Series:
    """Routes for season-to-date `rows` (player, season, group and box sums) from completed earlier seasons only.
    `seasons`: the same sums per finished player-season with true routes."""
    done = seasons[(seasons["pass_snaps"] >= ROUTE_MIN_DROPBACKS)].copy()
    done["lean"] = done["routes"] / done["pass_snaps"]
    prev = done.set_index(["player", "season"])[["lean", "snaps"]]
    out = pd.Series(0.0, index=rows.index)
    for g in ROUTE_GROUPS:
        for s in sorted(rows.loc[rows["group"] == g, "season"].unique()):
            tr = done[(done["group"] == g) & done["season"].between(ROUTE_FIT_FROM, s - 1)]
            te = rows[(rows["group"] == g) & (rows["season"] == s)]
            if len(tr) < MIN_PLAYER_SEASONS or te.empty:
                continue
            mean, beta = fit_lean(tr, prev)
            ps = te["pass_snaps"].to_numpy(float)
            out.loc[te.index] = np.clip(lean_matrix(te, prev, mean) @ beta, 0.0, 1.5) * ps
    return out
