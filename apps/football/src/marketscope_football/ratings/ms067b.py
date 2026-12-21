"""MS-067b runner (design_ms067b.py): a season value and a forecast value for every player, and the model tests C3
(availability with forecast values) and C3b (the QB term from player value).

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms067b

Writes reports/ms067b-player-value.md and fixtures/model/local/ms067b_values.parquet (local; FTN-derived values are
CC-BY-SA 4.0). Reuses MS-067's plays, lineups, box-score model and point-in-time blend unchanged.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.linalg as sla

from ..eval.run_benchmarks import prepare
from ..pbp import load_season
from .design_ms067 import MIN_PLAYS, PRIOR_PLAYS, REPLACEMENT_RANKS, SEASONS
from .design_ms067b import (CV_PASSES, FORECAST_DECAYS, FORECAST_LAMBDAS, GROUPS, MIN_FILL_IN_PLAYS, RECENT_STARTS,
                            REGULARS, SEASON_LAMBDAS, TEST_SEASONS)
from .design_v1_2 import MEMORY_HALF_LIFE
from .ms064 import learned
from .ms067 import (SIDE, SPM_FIT, feature_frame, fit_spm, game_stats, predict_spm, priors, season_frame, targets_for,
                    window_sums)
from .player_value import (controls, design, plays, plays_on_field, player_positions, points_per_win, replacement,
                           ridge, values)

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms067b-player-value.md"
TABLE = ROOT.parents[1] / "fixtures" / "model" / "local" / "ms067b_values.parquet"
MS067_LAMBDA = 3000.0  # MS-067's grouped CV chose 3000 in every window (reports/ms067-player-value.md)
DEFAULT_FORECAST = (1.0, 3000.0)  # MS-067's window (equal weights, lambda 3000): seasons with no earlier selection data
FIRST_SELECTION = 2018
SEED = 2026
RESAMPLES = 2000


# ---------- ridge with per-player penalties, a prior and play weights ----------

def gram(X, y, w=None):
    if w is None:
        return (X.T @ X).toarray(), X.T @ y
    Xw = X.multiply(w[:, None]).tocsr()
    return (X.T @ Xw).toarray(), Xw.T @ y


def solve(XtX: np.ndarray, Xty: np.ndarray, n_players: int, pen_players: np.ndarray, mu: np.ndarray | None = None):
    """(X'WX + P) b = X'Wy + P mu, P = per-player penalties (controls get a tiny jitter)."""
    pen = np.full(len(Xty), 1e-6)
    pen[:n_players] = pen_players
    rhs = np.array(Xty, float)
    if mu is not None:
        rhs[:n_players] += pen_players * mu
    A = XtX.copy()
    A[np.diag_indices_from(A)] += pen
    return sla.solve(A, rhs, assume_a="pos")


def column_groups(dz, pos: dict) -> np.ndarray:
    g = np.empty(dz.n_players, dtype=object)
    for p, i in dz.off_index.items():
        g[i] = pos.get(p)
    for p, i in dz.def_index.items():
        g[i] = pos.get(p)
    return g


def prior_vector(dz, prior_value: dict) -> np.ndarray:
    mu = np.zeros(dz.n_players)
    for p, i in dz.off_index.items():
        mu[i] = prior_value.get((p, "offense"), 0.0)
    for p, i in dz.def_index.items():
        mu[i] = -prior_value.get((p, "defense"), 0.0)  # a defender's column is EPA allowed
    return mu


# ---------- A. season value ----------

def cv_group_lambdas(dz, y: np.ndarray, groups: np.ndarray, mu: np.ndarray, folds: int = 5) -> tuple[dict, float]:
    """Coordinate search over each group's penalty (SEASON_LAMBDAS), grouped 5-fold CV by game."""
    rng = np.random.default_rng(SEED)
    games = np.unique(dz.games)
    fold_of = dict(zip(games, rng.integers(0, folds, len(games))))
    f = np.array([fold_of[g] for g in dz.games])
    parts = []
    for k in range(folds):
        tr, te = f != k, f == k
        XtX, Xty = gram(dz.X[tr], y[tr])
        parts.append((XtX, Xty, dz.X[te], y[te]))

    def err(lams: dict) -> float:
        pen = np.array([lams.get(g, MS067_LAMBDA) for g in groups], float)
        return sum(float(((yt - Xt @ solve(XtX, Xty, dz.n_players, pen, mu)) ** 2).sum()) for XtX, Xty, Xt, yt in parts)

    lams = dict.fromkeys(GROUPS, MS067_LAMBDA)
    best = err(lams)
    for _ in range(CV_PASSES):
        for g in GROUPS:
            for cand in SEASON_LAMBDAS:
                if cand == lams[g]:
                    continue
                trial = {**lams, g: cand}
                e = err(trial)
                if e < best:
                    best, lams = e, trial
    return lams, best / len(y)


def player_game_plays(d: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """season, game_id, team, player, group, plays (on the field at his group's side)."""
    rows = []
    for side, col, team in (("offense", "off", "off_team"), ("defense", "def", "def_team")):
        e = d[["season", "game_id", team, col]].explode(col).rename(columns={col: "player", team: "team"})
        e["group"] = e["player"].map(pos)
        e = e[e["group"].map(SIDE) == side]
        rows.append(e.groupby(["season", "game_id", "team", "player", "group"]).size().rename("plays").reset_index())
    return pd.concat(rows, ignore_index=True)


def fill_in_replacement(pgp: pd.DataFrame, value: dict) -> tuple[dict, dict]:
    """(group -> replacement per-play value, group -> fill-in plays) for one season: fill-in plays are plays by a
    team's non-regulars at a group in games where one of its REGULARS[group] top players by plays didn't play."""
    reps, n = {}, {}
    for grp, g in pgp.groupby("group"):
        if grp not in REGULARS:
            continue
        tot = g.groupby(["team", "player"])["plays"].sum().reset_index()
        regs = tot.sort_values("plays", ascending=False).groupby("team").head(REGULARS[grp])
        reg_set = set(zip(regs["team"], regs["player"]))
        regs_by_team = regs.groupby("team")["player"].apply(set).to_dict()
        played = g.groupby(["team", "game_id"])["player"].apply(set)
        short = {(t, gid) for (t, gid), ps in played.items() if not regs_by_team.get(t, set()) <= ps}
        fill = g[[(t, gid) in short and (t, p) not in reg_set for t, gid, p in zip(g["team"], g["game_id"], g["player"])]]
        fill = fill.groupby("player")["plays"].sum()
        fill = fill[fill.index.map(lambda p: p in value)]
        n[grp] = int(fill.sum())
        if n[grp] > 0:
            reps[grp] = float(np.average([value[p] for p in fill.index], weights=fill.to_numpy()))
    return reps, n


def season_values(d: pd.DataFrame, pos: dict, models: dict, sframe: pd.DataFrame, season: int) -> tuple[pd.DataFrame, dict]:
    ds = d[d["season"] == season].reset_index(drop=True)
    dz = design(ds)
    y = ds["epa"].to_numpy(float)
    groups = column_groups(dz, pos)
    mu = prior_vector(dz, priors(models, sframe, season))
    lams, _ = cv_group_lambdas(dz, y, groups, mu)
    pen = np.array([lams.get(g, MS067_LAMBDA) for g in groups], float)
    XtX, Xty = gram(dz.X, y)
    v = values(dz, solve(XtX, Xty, dz.n_players, pen, mu))
    v["group"] = v["player"].map(pos)
    v = v[v["group"].map(SIDE) == v["side"]]
    return v.assign(season=season), lams


# ---------- B. forecast value ----------

def window_gram(d: pd.DataFrame, t: int, decay: float):
    """Design and play-weighted Gram matrix for the window ending t - 1 (the most recent season weight 1)."""
    win = d[(d["season"] >= max(SEASONS[0], t - 3)) & (d["season"] <= t - 1)].reset_index(drop=True)
    dz = design(win)
    XtX, Xty = gram(dz.X, win["epa"].to_numpy(float), decay ** (t - 1 - win["season"].to_numpy(float)))
    return dz, XtX, Xty


def window_fit(d: pd.DataFrame, t: int, decay: float, lam: float, mu_of: dict):
    dz, XtX, Xty = window_gram(d, t, decay)
    return dz, solve(XtX, Xty, dz.n_players, np.full(dz.n_players, lam), prior_vector(dz, mu_of))


def exploded(dt: pd.DataFrame) -> dict:
    return {col: dt[[col]].explode(col) for col in ("off", "def")}


def predict_plays(dt: pd.DataFrame, ex: dict, dz, b: np.ndarray, repl_value: dict, pos: dict) -> np.ndarray:
    """Predicted EPA of each play in `dt` from a window fit: players' coefficients (an unknown player at his group's
    replacement value, as a coefficient: a defender's is minus his value) plus the window's control effects."""
    beta = {"off": {p: b[i] for p, i in dz.off_index.items()}, "def": {p: b[i] for p, i in dz.def_index.items()}}
    out = controls(dt) @ b[dz.n_players:]
    for col, sign in (("off", 1.0), ("def", -1.0)):
        e = ex[col]
        bb = beta[col]
        coef = pd.Series([bb[p] if p in bb else sign * repl_value.get(pos.get(p), 0.0) for p in e[col]], index=e.index)
        out = out + coef.groupby(level=0).sum().reindex(dt.index, fill_value=0.0).to_numpy()
    return out


# ---------- shared ----------

def boot_p(values: pd.Series, seasons: pd.Series) -> float:
    """Two-sided p from the season-block bootstrap (evaluation protocol's resampling, seed 2026)."""
    v, s = np.asarray(values, float), np.asarray(seasons)
    groups = [v[s == k] for k in np.unique(s)]
    rng = np.random.default_rng(SEED)
    draws = np.array([np.concatenate([groups[i] for i in rng.choice(len(groups), len(groups))]).mean()
                      for _ in range(RESAMPLES)])
    return float(min(1.0, 2 * min((draws >= 0).mean(), (draws <= 0).mean())))


def qb_switch_slope(seasons, value: dict, qbs: set) -> tuple[float, float, float, int]:
    """V1: within-season QB changes, the offense's opponent-adjusted EPA per play against the season values'
    difference (the diagnostics' check 4), slope through the origin, team-season bootstrap."""
    frames = []
    for s in seasons:
        p = load_season(s)
        frames.append(p.filter(((p["qb_dropback"] == 1) | (p["rush"] == 1)) & p["play_type"].is_in(["pass", "run"])
                               & p["epa"].is_not_null()).select("season", "game_id", "posteam", "defteam", "epa",
                                                                "qb_dropback", "passer_id").to_pandas())
    qp = pd.concat(frames, ignore_index=True)
    prim = qp[qp["qb_dropback"] == 1].groupby(["season", "game_id", "posteam"])["passer_id"].agg(
        lambda x: x.value_counts().index[0] if x.notna().any() else None).rename("primary").reset_index()
    team = qp.groupby(["season", "game_id", "posteam", "defteam"]).agg(epa=("epa", "sum"), n=("epa", "size")).reset_index()
    dpp = team.groupby(["season", "defteam"]).agg(ea=("epa", "sum"), na=("n", "sum"))
    team = team.merge(prim, on=["season", "game_id", "posteam"]).join(dpp, on=["season", "defteam"])
    team["adj"] = team["epa"] / team["n"] - (team["ea"] - team["epa"]) / (team["na"] - team["n"])
    rows = []
    for (s, t), g in team.groupby(["season", "posteam"]):
        by = g.groupby("primary").agg(games=("game_id", "size"), plays=("n", "sum"),
                                      adj=("adj", lambda x: float(np.average(x, weights=g.loc[x.index, "n"]))))
        by = by[by["games"] >= 2].sort_values("games", ascending=False)
        for b in by.index[1:]:
            a = by.index[0]
            rows.append({"key": f"{s}-{t}", "obs": by.at[a, "adj"] - by.at[b, "adj"],
                         "pred": value.get((s, a), 0.0) - value.get((s, b), 0.0),
                         "w": 1 / (1 / by.at[a, "plays"] + 1 / by.at[b, "plays"])})
    sw = pd.DataFrame(rows)

    def fit(f):
        return float(np.sum(f["w"] * f["pred"] * f["obs"]) / np.sum(f["w"] * f["pred"] ** 2))
    keys = sw["key"].unique()
    idx = {k: sw[sw["key"] == k] for k in keys}
    rng = np.random.default_rng(SEED)
    boot = [fit(pd.concat([idx[keys[i]] for i in rng.integers(0, len(keys), len(keys))])) for _ in range(RESAMPLES)]
    return fit(sw), float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975)), len(sw)


def main() -> None:
    from ..eval.metrics import score_table
    from .evaluation_protocol import season_block_ci
    from .export_margins import recorded
    from .margin_dist import MarginDistribution
    from .ms065 import load_usage
    from .qb import player_names
    from .qb_fit import qb_inputs
    from .study_matrix import player_games
    from .v1_2 import COLS
    from .version import V1_2

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    t0 = datetime.now(timezone.utc)

    def log(msg):
        print(f"[{(datetime.now(timezone.utc) - t0).seconds:>5}s] {msg}", flush=True)

    games, sigma, _ = prepare()
    pos = player_positions()
    qbs = {p for p, g in pos.items() if g == "QB"}
    names = player_names()
    d = plays(list(SEASONS))
    log(f"{len(d)} plays with lineups")

    # MS-067's stage 1 (window of 3 at its cross-validated lambda) and box-score model, unchanged.
    s1 = {}
    for e in SEASONS:
        win = d[(d["season"] > e - 3) & (d["season"] <= e)].reset_index(drop=True)
        dz = design(win)
        v = values(dz, ridge(dz.X, win["epa"].to_numpy(float), dz.n_players, MS067_LAMBDA))
        s1[e] = {(p, sd): val for p, sd, val in zip(v["player"], v["side"], v["value"])}
    gs = game_stats(list(range(2013, int(games["season"].max()) + 1)), games)
    sframe = season_frame(gs, pos)
    tgt = targets_for(s1, sframe)
    fit_idx = [k for k in tgt.index if k[1] in SPM_FIT]
    models_report = fit_spm(sframe.loc[fit_idx], tgt.loc[fit_idx])
    log("stage 1 and box-score model")

    # ---------- A. season values ----------
    pgp = player_game_plays(d, pos)
    pof = plays_on_field(d)
    ppw = points_per_win(games, list(SEASONS))
    sv_rows, lam_rows, repl_rows = [], {}, {}
    for s in SEASONS:
        v, lams = season_values(d, pos, models_report, sframe, s)
        val = dict(zip(v["player"], v["value"]))
        reps, nfill = fill_in_replacement(pgp[pgp["season"] == s], val)
        fallback = replacement(v.merge(pof[pof["season"] == s][["player", "side", "plays"]], on=["player", "side"]),
                               REPLACEMENT_RANKS)
        for g in GROUPS:
            if nfill.get(g, 0) < MIN_FILL_IN_PLAYS or g not in reps:
                reps[g] = fallback.get((s, g), 0.0)
        lam_rows[s], repl_rows[s] = lams, (reps, nfill)
        sv_rows.append(v.assign(replacement=v["group"].map(reps)))
        log(f"season values {s}: lambdas {lams}")
    sv = pd.concat(sv_rows, ignore_index=True).merge(pof, on=["player", "season", "side"], how="left")
    sv["per_game_plays"] = sv["plays"] / sv["games"].where(sv["games"] > 0)
    sv["par_per_game"] = (sv["value"] - sv["replacement"]) * sv["per_game_plays"]
    sv["war"] = sv["par_per_game"] * sv["games"] / ppw

    # V1-V3.
    sv_qb = {(r.season, r.player): r.value for r in sv[sv["group"] == "QB"].itertuples()}
    v1 = qb_switch_slope(list(SEASONS), sv_qb, qbs)
    pairs = sv[sv["plays"] >= MIN_PLAYS][["player", "season", "group", "value"]]
    nxt = pairs.assign(season=pairs["season"] - 1).rename(columns={"value": "next"})[["player", "season", "next"]]
    stab = pairs.merge(nxt, on=["player", "season"]).groupby("group").apply(
        lambda f: pd.Series({"pairs": len(f), "r": f["value"].corr(f["next"])}))
    q25 = sv[(sv["group"] == "QB") & (sv["season"] == 2025) & (sv["plays"] >= 250)].sort_values("war", ascending=False)
    q25 = q25.reset_index(drop=True)
    rank = {names.get(p, p): i + 1 for i, p in enumerate(q25["player"])}
    log(f"V1 slope {v1[0]:.2f} ({v1[1]:.2f} to {v1[2]:.2f})")

    # ---------- B. forecast values: nested (decay, lambda) ----------
    fits, sse = {}, {}
    for t in range(FIRST_SELECTION, int(games["season"].max()) + 1):
        tg = targets_for(s1, sframe[sframe.index.get_level_values("season") < t])
        models_t = fit_spm(sframe.loc[tg.index], tg)
        mu_of = priors(models_t, sframe, t - 1)
        dt = d[d["season"] == t].reset_index(drop=True)
        ex = exploded(dt) if len(dt) else None
        for dec in FORECAST_DECAYS:
            dz, XtX, Xty = window_gram(d, t, dec)
            mu = prior_vector(dz, mu_of)
            for lam in FORECAST_LAMBDAS:
                b = solve(XtX, Xty, dz.n_players, np.full(dz.n_players, lam), mu)
                v = values(dz, b)
                v["group"] = v["player"].map(pos)
                v = v[v["group"].map(SIDE) == v["side"]]
                reps, nfill = fill_in_replacement(pgp[pgp["season"] == t - 1], dict(zip(v["player"], v["value"])))
                fits[(t, dec, lam)] = (v, reps, models_t)
                if len(dt):
                    sse[(t, dec, lam)] = float(((dt["epa"].to_numpy(float) - predict_plays(dt, ex, dz, b, reps, pos)) ** 2).sum())
        log(f"forecast fits for {t}")
    choice = {}
    for s in range(2017, int(games["season"].max()) + 1):
        ts = [t for t in range(FIRST_SELECTION, s)]
        if not ts:
            choice[s] = DEFAULT_FORECAST
            continue
        tot = {(dec, lam): sum(sse[(t, dec, lam)] for t in ts) for dec in FORECAST_DECAYS for lam in FORECAST_LAMBDAS}
        choice[s] = min(tot, key=tot.get)

    def pit_values(season: int, queries: pd.DataFrame) -> pd.Series:
        """Per-play forecast value for each (player, kickoff) query in `season`: the chosen window blended with the
        box-score model's 365-day rates (MS-067's blend). Unknown players: their group's replacement."""
        dec, lam = choice[season]
        if (season, dec, lam) in fits:
            v, reps, models = fits[(season, dec, lam)]
        else:  # 2017: MS-067's window (2016 only) at its lambda, equal weights
            tg = targets_for(s1, sframe[sframe.index.get_level_values("season") < season])
            models = fit_spm(sframe.loc[tg.index], tg)
            dz, b = window_fit(d, season, dec, lam, priors(models, sframe, season - 1))
            v = values(dz, b)
            v["group"] = v["player"].map(pos)
            v = v[v["group"].map(SIDE) == v["side"]]
            reps, _ = fill_in_replacement(pgp[pgp["season"] == season - 1], dict(zip(v["player"], v["value"])))
        c1 = dict(zip(v["player"], v["value"]))
        ws = window_sums(gs, queries)
        q = queries.assign(group=queries["player"].map(pos)).join(ws)
        c2 = predict_spm(models, feature_frame(q, pos).assign(season=season)).reindex(q.index)
        out = pd.Series(np.nan, index=queries.index)
        for i, p, grp, n, c2v in zip(q.index, q["player"], q["group"], q["plays"], c2):
            if grp not in SIDE:
                continue
            c1v = c1.get(p)
            w = n / (n + PRIOR_PLAYS) if n == n else 0.0
            if c1v is None and not np.isfinite(c2v):
                out[i] = reps.get(grp, 0.0)
            elif c1v is None:
                out[i] = c2v
            elif not np.isfinite(c2v):
                out[i] = c1v
            else:
                out[i] = w * c2v + (1 - w) * c1v
        return out, reps, ws

    # ---------- C. model tests ----------
    usage = load_usage(list(range(2013, int(games["season"].max()) + 1)))
    pg = player_games(games, int(games["season"].max()), inactives=True, role_shares=usage[usage["group"] == "skill"])
    pg["kickoff"] = pg["game_id"].map(games.set_index("game_id")["kickoff_utc"])
    a = np.array([learned(m, i, MEMORY_HALF_LIFE) for m, i in zip(pg["missed_idx"], pg["idx"])])
    pg["w"] = pg["p"].to_numpy() - a
    pg["value"] = 0.0
    starters, _ = qb_inputs(games, int(games["season"].max()), spec=V1_2)
    starters = starters.sort_values(["kickoff_utc", "game_id", "team"]).reset_index(drop=True)
    hist = {}
    recent = []
    for r in starters.itertuples(index=False):
        recent.append(list(hist.get(r.team, [])[-RECENT_STARTS:]))
        if isinstance(r.actual_qb, str):
            hist.setdefault(r.team, []).append(r.actual_qb)
    starters["recent"] = recent
    team_plays = d.groupby(["season", "game_id", "off_team"]).size().groupby("season").mean().to_dict()
    qb_feat = {}
    for s in range(2017, int(games["season"].max()) + 1):
        need = pg[(pg["season"] == s) & (pg["w"].abs() > 1e-9)]
        if len(need):
            pv, reps, ws = pit_values(s, need[["player", "kickoff"]])
            grp = need["player"].map(pos)
            per_game = (ws["plays"] / ws["games"].where(ws["games"] > 0)).fillna(0.0)
            pg.loc[need.index, "value"] = ((pv - grp.map(reps).fillna(0.0)) * per_game).fillna(0.0).to_numpy()
        st = starters[starters["season"] == s]
        ids = {(gid, t): [x for x in [e, al] + rec if isinstance(x, str)]
               for gid, t, e, al, rec in zip(st["game_id"], st["team"], st["exp_qb"], st["alt_qb"], st["recent"])}
        q = pd.DataFrame([(gid, t, p) for (gid, t), ps in ids.items() for p in set(ps)], columns=["game_id", "team", "player"])
        if len(q):
            q["kickoff"] = q["game_id"].map(games.set_index("game_id")["kickoff_utc"])
            qv, qreps, _ = pit_values(s, q[["player", "kickoff"]])
            val = {(g, p): v for g, p, v in zip(q["game_id"], q["player"], qv)}
            r_qb = qreps.get("QB", 0.0)
            tp = team_plays.get(min(s - 1, max(team_plays)), 62.0)
            for row in st.itertuples(index=False):
                get = lambda p: val.get((row.game_id, p), r_qb) if isinstance(p, str) else r_qb  # noqa: E731
                exp = row.p_exp * get(row.exp_qb) + (1 - row.p_exp) * get(row.alt_qb)
                base = np.mean([get(p) for p in row.recent]) if row.recent else exp
                qb_feat[(row.game_id, row.team)] = (exp - base) * tp
        log(f"point-in-time values {s} (decay {choice[s][0]:g}, lambda {choice[s][1]:g})")
    term = (pg["w"] * pg["value"]).groupby([pg["game_id"], pg["team"]]).sum().to_dict()
    X = recorded(games, sigma)
    g = games.set_index("game_id").loc[X.index]
    X["avail_value"] = [term.get((gid, h), 0.0) - term.get((gid, aw), 0.0) for gid, h, aw in zip(g.index, g["home"], g["away"])]
    X["qb_value"] = [qb_feat.get((gid, h), 0.0) - qb_feat.get((gid, aw), 0.0) for gid, h, aw in zip(g.index, g["home"], g["away"])]
    base_cols = COLS + ["home"]
    no_mem = [c for c in COLS if not c.startswith("avail_mem_")]
    variants = {"C3": (no_mem + ["avail_value", "home"], "avail_value"),
                "C3b": ([c if c != "qb" else "qb_value" for c in COLS] + ["home"], "qb_value"),
                "C3 + C3b": ([c if c != "qb" else "qb_value" for c in no_mem] + ["avail_value", "home"], None)}
    p12 = json.loads(V1_2.params_path.read_text())["model"]["margin_dist"]
    dist = MarginDistribution(p12["scale"], p12["weights"])
    preds, weights = [], {k: {} for k in variants}
    for s in TEST_SEASONS:
        tr, te = X[(X["season"] >= 2017) & (X["season"] < s)], X[X["season"] == s]
        if te.empty:
            continue
        for name, (cols, wcol) in [("ratings-v1.2", (base_cols, None)), *variants.items()]:
            beta, *_ = np.linalg.lstsq(tr[cols].to_numpy(float), tr["actual_margin"].to_numpy(float), rcond=None)
            m = te[cols].to_numpy(float) @ beta
            if wcol:
                weights[name][s] = float(beta[cols.index(wcol)])
            preds.append(pd.DataFrame({"model": name, "game_id": te.index, "season": s, "margin": m,
                                       "p_home": dist.p_home(m), "actual_margin": te["actual_margin"].to_numpy(),
                                       "home_win": np.where(te["actual_margin"] > 0, 1.0, np.where(te["actual_margin"] < 0, 0.0, 0.5)),
                                       "actual_total": te["actual_total"].to_numpy()}))
    P = pd.concat(preds, ignore_index=True)
    table = score_table(P.drop(columns=["season"]), "ratings-v1.2").set_index("model")
    wide = P.pivot(index="game_id", columns="model")
    seasons_of = wide[("season", "ratings-v1.2")]
    yb = wide[("home_win", "ratings-v1.2")]

    def ll(p, y):
        p = np.clip(p, 1e-9, 1 - 1e-9)
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    res = {}
    for name in variants:
        dm = (wide[("margin", name)] - wide[("actual_margin", "ratings-v1.2")]).abs() \
            - (wide[("margin", "ratings-v1.2")] - wide[("actual_margin", "ratings-v1.2")]).abs()
        dl = ll(wide[("p_home", name)], yb) - ll(wide[("p_home", "ratings-v1.2")], yb)
        sc = table.loc[name]
        res[name] = {"sc": sc, "mae": season_block_ci(dm, seasons_of), "ll": season_block_ci(dl, seasons_of),
                     "p": boot_p(dm, seasons_of), "kept": bool(sc["d_margin_mae"] <= 0 and sc["d_log_loss"] <= 0)}
    # Holm across the two registered variants.
    ordered = sorted(["C3", "C3b"], key=lambda k: res[k]["p"])
    for i, k in enumerate(ordered):
        adj = min(1.0, max(res[o]["p"] * (2 - j) for j, o in enumerate(ordered[: i + 1])))
        res[k]["p_holm"] = adj
        res[k]["significant"] = bool(adj < 0.05 and res[k]["sc"]["d_margin_mae"] < 0)

    # ---------- outputs ----------
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    sv.to_parquet(TABLE)
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    on_scale = v1[1] <= 1 <= v1[2]
    L = ["# MS-067b: season value and forecast value for every player", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in "
         "`ratings/design_ms067b.py` (e1e3d0c, merged before any value was computed); scored under the evaluation "
         "protocol (a9d5b45). Lineups: nflverse participation, 2016–22 NGS-sourced, 2023–25 FTN Data via nflverse "
         "(CC-BY-SA 4.0); player values derived from them are published under CC-BY-SA 4.0. Model estimates, not "
         "betting advice._", "", "## Result: the model tests (rolling origin 2019–26, against ratings-v1.2 refitted the same way)", "",
         "| Variant | Rule | Δ margin MAE (season blocks) | Δ log loss (season blocks) | Holm p | Weight by test season |",
         "| --- | --- | --- | --- | --- | --- |"]
    for name in variants:
        r = res[name]
        sc = r["sc"]
        rule = ("passes" if r["kept"] else "fails") if name != "C3 + C3b" else "reported"
        holm = f"{r['p_holm']:.3f}" if "p_holm" in r else "–"
        w = ", ".join(f"{s} {x:+.2f}" for s, x in weights[name].items()) if weights[name] else "–"
        L.append(f"| {name} | {rule}{' (significant)' if r.get('significant') else ''} | {sc['d_margin_mae']:+.3f} "
                 f"({r['mae'][1]:+.3f} to {r['mae'][2]:+.3f}) | {sc['d_log_loss']:+.4f} ({r['ll'][1]:+.4f} to "
                 f"{r['ll'][2]:+.4f}) | {holm} | {w} |")
    L += ["", f"{int(res['C3']['sc']['games'])} games. A variant is kept for ratings-v1.4 if both differences are ≤ 0; "
          "significant if its Holm-adjusted season-block p is below 0.05 with a lower MAE. Expected weights: about −1 "
          "for the availability term (a point of missing value costs a point), about +1 for the QB term.", "",
          "## A. Season value (what he did)", "",
          f"**V1, scale:** offenses that changed QB within a season moved {v1[0]:.2f}× the season values' difference "
          f"(95% interval {v1[1]:.2f} to {v1[2]:.2f}, {v1[3]} pairs; MS-067's window value: 3.69). "
          + ("The interval contains 1: the season value is on the points scale." if on_scale else
             "The interval excludes 1, so the season value is published with this slope stated beside it (no rescaling)."),
          "", "Penalties chosen by cross-validation (λ per group):", "",
          "| Season | " + " | ".join(GROUPS) + " |", "| --- |" + " --- |" * len(GROUPS)]
    L += [f"| {s} | " + " | ".join(f"{lam_rows[s][g]:g}" for g in GROUPS) + " |" for s in SEASONS]
    L += ["", "Replacement level per play (fill-ins: non-regulars playing when a regular was out):", "",
          "| Season | " + " | ".join(GROUPS) + " |", "| --- |" + " --- |" * len(GROUPS)]
    L += [f"| {s} | " + " | ".join(f"{repl_rows[s][0].get(g, float('nan')):+.3f}" for g in GROUPS) + " |" for s in SEASONS]
    L += ["", "**V2, stability** (season value in consecutive seasons, ≥ 200 plays in both): "
          + ", ".join(f"{g} {r.r:+.2f} ({int(r.pairs)})" for g, r in stab.iterrows()) + ".", "",
          f"**V3:** Mahomes ranks {rank.get('Patrick Mahomes', '–')} and Tagovailoa {rank.get('Tua Tagovailoa', '–')} "
          f"of {len(q25)} QBs (≥ 250 plays) by 2025 season WAR (MS-067's window: 1st and 2nd).", "",
          "## Season leaders, 2025 (points per game above replacement; WAR)", ""]
    v25 = sv[sv["season"] == 2025]
    for grp in GROUPS:
        top = v25[(v25["group"] == grp) & (v25["plays"] >= MIN_PLAYS)].nlargest(6, "war")
        L.append(f"**{grp}:** " + "; ".join(f"{names.get(r.player, r.player)} {r.par_per_game:+.2f} ({r.war:+.1f} WAR)"
                                             for r in top.itertuples()) + ".")
    L += ["", "## B. Forecast value (what to expect)", "",
          "Season decay and penalty chosen per season from earlier seasons only (squared error predicting each play's "
          "EPA in the next season):", "", "| Season | Decay | λ |", "| --- | --- | --- |"]
    L += [f"| {s} | {c[0]:g} | {c[1]:g} |" for s, c in choice.items()]
    L += ["", "## Notes", "",
          f"- Stage 1 uses MS-067's cross-validated λ ({MS067_LAMBDA:g}, chosen in every window) without repeating the CV.",
          "- Seasons before any selection data (2017, 2018) use MS-067's window: equal weights, λ 3000.",
          "- C3b's expected starter enters as v1.2 weights it (probability he plays × his value + the alternative's), "
          "values × the league's offensive plays per team-game in the previous season; a QB with no value is at "
          "replacement.", ""]
    args.out.write_text("\n".join(L))
    log("done")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
