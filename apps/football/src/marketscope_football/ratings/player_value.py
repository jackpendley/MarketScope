"""MS-067 player value (design_ms067.py): lineup plus-minus (RAPM) on every play, a box-score model per position,
and points and wins above replacement. Pure computation; the runner is ms067.py.

A play's EPA is modelled as the sum of the effects of the 11 offensive players on the field, the 11 defenders,
and the situation (down, distance, field position, win probability, home). A defender's coefficient is EPA allowed,
so negative is good; player "value" below is always signed so that positive is good.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import polars as pl
import scipy.sparse as sp

from ..availability import POSITION_GROUPS
from ..pbp import load_season
from ..schedules import FRANCHISE
from .player_data import participation, play_values

GROUP_OF = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE", "OL": "OL", "DL": "DL", "LB": "LB",
            "DB": "DB"}


def _fr(t):
    return FRANCHISE.get(t, t)


def player_positions() -> dict[str, str]:
    """gsis_id -> position group (QB, RB, WR, TE, OL, DL, LB, DB) from nflverse players."""
    from .observations import CACHE_DIR
    import nflreadpy as nfl

    path = CACHE_DIR / "players_positions.parquet"
    if not path.exists():
        nfl.load_players().select("gsis_id", "position").drop_nulls().write_parquet(path)
    p = pd.read_parquet(path)
    grp = p["position"].map(POSITION_GROUPS).map(GROUP_OF)
    return dict(zip(p["gsis_id"], grp))


def plays(seasons: list[int]) -> pd.DataFrame:
    """Pass and run plays with on-field players: game_id, play_id, season, week, off_team, def_team, home (offense at
    home), epa, wpa, down, ydstogo, yardline_100, wp, off, def (lists of gsis ids)."""
    frames = []
    for s in seasons:
        d = load_season(s).filter(((pl.col("qb_dropback") == 1) | (pl.col("rush") == 1))
                                  & pl.col("play_type").is_in(["pass", "run"]) & pl.col("epa").is_not_null()
                                  & pl.col("down").is_not_null()) \
            .select("game_id", "play_id", "season", "week", "posteam", "defteam", "home_team", "epa", "down", "ydstogo",
                    "yardline_100", "wp").to_pandas()
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    part = participation(seasons)
    d = d.merge(part, on=["game_id", "play_id"], how="inner")
    pv = play_values(seasons)[["game_id", "play_id", "wpa"]]
    d = d.merge(pv, on=["game_id", "play_id"], how="left")
    d["home"] = (d["posteam"] == d["home_team"]).astype(float)
    d["off_team"], d["def_team"] = d["posteam"].map(_fr), d["defteam"].map(_fr)
    d["off"] = d["offense_players"].str.split(";")
    d["def"] = d["defense_players"].str.split(";")
    return d.drop(columns=["offense_players", "defense_players", "posteam", "defteam", "home_team"])


def controls(d: pd.DataFrame) -> np.ndarray:
    """Situation controls: down 2-4, distance (capped at 20) / 10, field-position bins, win-probability bins, home."""
    cols = [(d["down"] == k).astype(float) for k in (2, 3, 4)]
    cols.append(d["ydstogo"].clip(upper=20) / 10.0)
    for lo in range(10, 100, 10):
        cols.append(((d["yardline_100"] >= lo) & (d["yardline_100"] < lo + 10)).astype(float))
    for lo in (0.2, 0.4, 0.6, 0.8):
        cols.append((d["wp"] >= lo).astype(float))
    cols.append(d["home"].astype(float))
    cols.append(pd.Series(1.0, index=d.index))
    return np.column_stack([c.to_numpy(float) for c in cols])


@dataclass
class Design:
    X: sp.csr_matrix
    n_players: int
    off_index: dict[str, int]
    def_index: dict[str, int]
    games: np.ndarray


def design(d: pd.DataFrame) -> Design:
    """Sparse design: one column per offensive player, one per defender (separate), then the controls."""
    off_index, def_index = {}, {}
    for lst in d["off"]:
        for p in lst:
            off_index.setdefault(p, len(off_index))
    n_off = len(off_index)
    for lst in d["def"]:
        for p in lst:
            def_index.setdefault(p, n_off + len(def_index))
    n_players = n_off + len(def_index)
    rows, cols = [], []
    for i, (o, df_) in enumerate(zip(d["off"], d["def"])):
        for p in o:
            rows.append(i)
            cols.append(off_index[p])
        for p in df_:
            rows.append(i)
            cols.append(def_index[p])
    P = sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(d), n_players))
    C = sp.csr_matrix(controls(d))
    return Design(sp.hstack([P, C]).tocsr(), n_players, off_index, def_index, d["game_id"].to_numpy())


def _solve(XtX: np.ndarray, Xty: np.ndarray, n_players: int, lam: float, prior: np.ndarray | None) -> np.ndarray:
    pen = np.zeros(len(Xty))
    pen[:n_players] = lam
    pen[n_players:] = 1e-6
    mu = np.zeros(len(Xty))
    if prior is not None:
        mu[:n_players] = prior
    A = XtX.copy()
    A[np.diag_indices_from(A)] += pen
    return np.linalg.solve(A, Xty + pen * mu)


def ridge(X: sp.csr_matrix, y: np.ndarray, n_players: int, lam: float, prior: np.ndarray | None = None) -> np.ndarray:
    """Ridge on the player columns only (controls unpenalized but for a tiny jitter), shrinking players toward
    `prior` (zero by default): solves (X'X + lam P) b = X'y + lam P prior."""
    return _solve((X.T @ X).toarray(), X.T @ y, n_players, lam, prior)


def cv_lambda(dz: Design, y: np.ndarray, lambdas, folds: int = 5, seed: int = 2026) -> tuple[float, dict]:
    """Lambda with the lowest out-of-fold squared error, folds grouped by game (each fold's X'X built once)."""
    games = np.unique(dz.games)
    rng = np.random.default_rng(seed)
    fold_of = dict(zip(games, rng.integers(0, folds, len(games))))
    f = np.array([fold_of[g] for g in dz.games])
    sse = dict.fromkeys(lambdas, 0.0)
    for k in range(folds):
        tr, te = f != k, f == k
        Xtr = dz.X[tr]
        XtX, Xty = (Xtr.T @ Xtr).toarray(), Xtr.T @ y[tr]
        for lam in lambdas:
            b = _solve(XtX, Xty, dz.n_players, lam, None)
            sse[lam] += float(((y[te] - dz.X[te] @ b) ** 2).sum())
    err = {lam: v / len(y) for lam, v in sse.items()}
    return min(err, key=err.get), err


def values(dz: Design, b: np.ndarray) -> pd.DataFrame:
    """player, side (offense/defense), per-play value (positive is good)."""
    rows = [(p, "offense", float(b[i])) for p, i in dz.off_index.items()] + \
           [(p, "defense", -float(b[i])) for p, i in dz.def_index.items()]
    return pd.DataFrame(rows, columns=["player", "side", "value"])


def plays_on_field(d: pd.DataFrame) -> pd.DataFrame:
    """player, season, side, plays, games (distinct games on the field)."""
    rows = []
    for side, col in (("offense", "off"), ("defense", "def")):
        e = d[["season", "game_id", col]].explode(col).rename(columns={col: "player"})
        g = e.groupby(["player", "season"]).agg(plays=("game_id", "size"), games=("game_id", "nunique")).reset_index()
        rows.append(g.assign(side=side))
    return pd.concat(rows, ignore_index=True)


def points_per_win(games: pd.DataFrame, seasons) -> float:
    """1 / slope of team season wins (ties half) on season point differential."""
    g = games[games["season"].isin(seasons) & games["margin"].notna() & (games["game_type"] == "REG")]
    rows = []
    for side, s in (("home", 1.0), ("away", -1.0)):
        m = s * g["margin"]
        rows.append(pd.DataFrame({"season": g["season"], "team": g[side], "pd": m,
                                  "win": np.where(m > 0, 1.0, np.where(m < 0, 0.0, 0.5))}))
    t = pd.concat(rows).groupby(["season", "team"]).sum()
    x, y = t["pd"].to_numpy(), t["win"].to_numpy()
    slope = ((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum()
    return float(1 / slope)


def replacement(vals: pd.DataFrame, ranks: dict) -> dict:
    """(season, group) -> replacement per-play value: the mean value of players ranked below the top ranks x 32 by
    plays on the field (players with at least 50 plays)."""
    out = {}
    for (s, grp), g in vals[vals["plays"] >= 50].groupby(["season", "group"]):
        k = int(round(ranks.get(grp, 2) * 32))
        below = g.sort_values("plays", ascending=False).iloc[k:]
        out[(s, grp)] = float(below["value"].mean()) if len(below) else float(g["value"].quantile(0.1))
    return out
