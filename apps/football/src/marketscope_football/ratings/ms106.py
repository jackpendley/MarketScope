"""MS-106 runner (design_ms106.py): player value 2.0, its validation and report.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms106 [--stage S]

Stages cache their outputs under fixtures/model/local/ms106/ so a later stage can be rerun without refitting
(engineering only: every choice is fixed by the design before the first run). Report: reports/ms106-player-value.md.
"""

from __future__ import annotations

import json
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106_data as md
from . import ms106_fit as mf
from .design_ms106 import (BOOTSTRAP, RECENT_TEAM_GAMES, CARRIER, CV_WINDOW, FEATURES, GROUPS, HALF_LIFE_SEASONS, HALF_LIVES,
                           KAPPA_WEEK, KAPPAS, MIN_EXPOSURE, MIN_RANK_PLAYS, MODELS, NAMED, POINTS_PER_WIN,
                           PRESENCE, RELIABILITY_SEASONS, REGULARS, ROLE_FEATURES, ROOKIE_PLAYS, SEED, SPM_ALPHA,
                           SPM_FIT_FROM, TARGET, TEST_SEASONS, WINDOW)

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms106-player-value.md"
CACHE = ROOT.parents[1] / "fixtures" / "model" / "local" / "ms106"
LINEUP_SEASONS = list(range(2016, 2026))
CURRENT = 2026
ALL_PRO = Path(__file__).resolve().parent / "all_pro_2016_2025.csv"
RECENT = RECENT_TEAM_GAMES


def _cache(name: str, build):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{name}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    obj = build()
    path.write_bytes(pickle.dumps(obj))
    return obj


# ---------- classes and exposures ----------

def player_classes(group: str) -> list[tuple[str, str]]:
    """(model, kind) pairs a player of this group has columns for."""
    side = md.SIDE[group]
    out = []
    for m in MODELS:
        if group in PRESENCE[m][side]:
            out.append((m, "off" if side == "offense" else "def"))
        if group in TARGET.get(m, ()):
            out.append((m, "tgt"))
        if group in CARRIER.get(m, ()):
            out.append((m, "car"))
    return out


def box_exposure(model: str, kind: str, sums: pd.DataFrame) -> pd.Series:
    """Exposure to a class from box-score sums (no lineups): presence on dropbacks ~ pass snaps, on runs ~ run
    snaps; targets; carries."""
    if kind == "tgt":
        return sums["targets"]
    if kind == "car":
        return sums["carries"]
    return sums["pass_snaps"] if model in ("PR", "PE") else sums["run_snaps"]


# ---------- A. fits ----------

def target_of(model: str, rows: pd.DataFrame) -> np.ndarray:
    return rows["was_pressure"].to_numpy(float) if model == "PR" else rows["epa"].to_numpy(float)


def choose_penalties(d: pd.DataFrame, pos: dict) -> dict:
    out = {}
    for m in MODELS:
        rows = mf.model_rows(d[d["season"].isin(CV_WINDOW)], m).reset_index(drop=True)
        dz = mf.design(rows, m, pos)
        lams, trace = mf.cv_penalties(dz, target_of(m, rows))
        out[m] = {"lambdas": lams, "trace": {c: {str(k): v for k, v in t.items()} for c, t in trace.items()}}
        print(f"penalties {m}: {lams}", flush=True)
    return out


def fit_set(d: pd.DataFrame, pos: dict, lams: dict, prior: dict | None) -> pd.DataFrame:
    """All three models on plays `d`: per (model, kind, player) value per exposure (points), exposure."""
    cost = mf.pressure_cost(d)
    frames = []
    for m in MODELS:
        rows = mf.model_rows(d, m).reset_index(drop=True)
        dz = mf.design(rows, m, pos)
        mu = mf.prior_vector(dz, prior, cost) if prior else None
        beta = mf.fit(dz, target_of(m, rows), lams[m]["lambdas"], mu)
        frames.append(mf.coefficient_values(dz, beta, cost))
    out = pd.concat(frames, ignore_index=True)
    out.attrs["cost"] = cost
    return out


def plays_on_field(d: pd.DataFrame, pos: dict) -> pd.Series:
    """player -> plays on the field on his group's side."""
    o = d[["off"]].explode("off")["off"].value_counts()
    df_ = d[["def"]].explode("def")["def"].value_counts()
    side = {p: md.SIDE.get(g) for p, g in pos.items()}
    out = {}
    for p, n in o.items():
        if side.get(p) == "offense":
            out[p] = n
    for p, n in df_.items():
        if side.get(p) == "defense":
            out[p] = n
    return pd.Series(out, dtype=float)


# ---------- B. box-score model ----------

def spm_matrix(feat: pd.DataFrame, role: pd.DataFrame, group: str, kept: dict) -> pd.DataFrame:
    cols = kept[group] + list(ROLE_FEATURES)
    return feat.join(role, how="left")[cols]


def fit_spm(targets: pd.DataFrame, feat: pd.DataFrame, role: pd.DataFrame, pos: dict, kept: dict,
            seasons: list[int]) -> dict:
    """Per (model, kind, group): weighted ridge of stage-1 values on standardized shrunk features + role features,
    player-seasons in `seasons` with window exposure >= MIN_EXPOSURE. Returns class -> (cols, mu, sd, coef)."""
    t = targets[targets["season"].isin(seasons) & (targets["exposure"] >= MIN_EXPOSURE)].copy()
    t["group"] = t["player"].map(pos)
    models = {}
    for (m, k, g), sub in t.groupby(["model", "kind", "group"]):
        if g not in GROUPS or len(sub) < 20:
            continue
        idx = pd.MultiIndex.from_arrays([sub["player"], sub["season"]])
        X = spm_matrix(feat, role, g, kept).reindex(idx)
        mu, sd = X.mean(), X.std().replace(0, 1).fillna(1)
        Z = ((X - mu) / sd).fillna(0.0).to_numpy()
        w = sub["exposure"].to_numpy(float)
        A = np.column_stack([np.ones(len(Z)), Z])
        W = w / w.mean()
        coef = np.linalg.solve(A.T @ (A * W[:, None]) + SPM_ALPHA * np.diag([0] + [1] * Z.shape[1]),
                               A.T @ (W * sub["value"].to_numpy(float)))
        models[(m, k, g)] = (list(X.columns), mu, sd, coef)
    return models


def predict_spm(models: dict, X: pd.DataFrame, cls: tuple) -> np.ndarray:
    cols, mu, sd, coef = models[cls]
    Z = ((X.reindex(columns=cols) - mu) / sd).fillna(0.0).to_numpy()
    return coef[0] + Z @ coef[1:]


def role_only(X: pd.DataFrame) -> pd.DataFrame:
    """Performance features set to NaN (their training mean): the role-and-market prediction."""
    X = X.copy()
    for c in X.columns:
        if c not in ROLE_FEATURES:
            X[c] = np.nan
    return X


def box_values(models: dict, sums: pd.DataFrame, feat: pd.DataFrame, role: pd.DataFrame, kept: dict,
               pen: tuple[dict, dict], only_role: bool = False) -> pd.DataFrame:
    """Per row of `sums` (indexed like feat, with group and box exposures): per-play value (points, against
    average) from the box-score model, and each component's points per play. pen = (group -> pooled rate m,
    shrunk penalty rate per row)."""
    out = pd.DataFrame(index=sums.index)
    out["per_play"] = 0.0
    snaps = sums["snaps"].where(sums["snaps"] > 0)
    for g in GROUPS:
        rows = sums["group"] == g
        if not rows.any():
            continue
        idx = sums.index[rows.to_numpy()]
        X = spm_matrix(feat.reindex(idx), role, g, kept)
        if only_role:
            X = role_only(X)
        for m, k in player_classes(g):
            if (m, k, g) not in models:
                continue
            v = predict_spm(models, X, (m, k, g))
            exp_ = box_exposure(m, k, sums.loc[rows]).to_numpy(float)
            col = f"{m}:{k}"
            out.loc[rows, col] = v * exp_ / snaps.loc[rows].to_numpy(float)
            out.loc[rows, col + ":per_exp"] = v
    comp = [c for c in out.columns if c.count(":") == 1]
    out["PEN"] = pen[1].reindex(out.index).fillna(0.0) - sums["group"].map(pen[0]).fillna(0.0)
    out["per_play"] = out[comp].fillna(0.0).sum(axis=1) + out["PEN"]
    return out


# ---------- values from lineup fits ----------

def lineup_values(fitv: pd.DataFrame, plays_n: pd.Series, pos: dict, pen_pp: pd.Series) -> pd.DataFrame:
    """Per player: per-play value (points, against average) and component points per play from a fit set."""
    f = fitv.copy()
    f["points"] = f["value"] * f["exposure"]
    comp = f.pivot_table(index="player", columns=["model", "kind"], values="points", aggfunc="sum")
    comp.columns = [f"{m}:{k}" for m, k in comp.columns]
    n = plays_n.reindex(comp.index)
    comp = comp.div(n, axis=0)
    comp["PEN"] = pen_pp.reindex(comp.index).fillna(0.0)
    comp["per_play"] = comp.fillna(0.0).sum(axis=1)
    comp["plays"] = n
    comp["group"] = comp.index.map(pos)
    return comp[comp["group"].isin(GROUPS) & comp["plays"].notna()]


def penalty_rates(sums: pd.DataFrame, rel: dict) -> tuple[dict, pd.Series]:
    """(group -> pooled penalty points per snap, shrunk rate per row)."""
    m = {g: rel[(g, "penalty_epa")][0] for g in GROUPS if (g, "penalty_epa") in rel}
    rate = pd.Series(np.nan, index=sums.index)
    for g in GROUPS:
        if (g, "penalty_epa") not in rel:
            continue
        mm, k = rel[(g, "penalty_epa")]
        rows = sums["group"] == g
        rate[rows] = (sums.loc[rows, "pen_epa"] + k * mm) / (sums.loc[rows, "snaps"] + k)
    return m, rate


# ---------- C4 replacement ----------

def pooled_replacement(pgp: pd.DataFrame, value_by_season: dict) -> dict:
    from .ms067b import fill_in_replacement

    num, den = {}, {}
    for s, g in pgp.groupby("season"):
        vals = value_by_season.get(s)
        if not vals:
            continue
        reps, n = fill_in_replacement(g, vals)
        for grp, r in reps.items():
            num[grp] = num.get(grp, 0.0) + r * n[grp]
            den[grp] = den.get(grp, 0) + n[grp]
    return {g: num[g] / den[g] for g in num if den[g] > 0}


# ---------- C3 role ----------

def ewma_plays(pg: pd.DataFrame, half_life: float) -> pd.Series:
    """Expected plays for each player-game from his earlier games that season with snaps (exponential weights by
    games, half-life `half_life`); his previous season's mean when he has none; NaN with neither."""
    g = pg[pg["snaps"] > 0].sort_values("kickoff")
    lam = 0.5 ** (1.0 / half_life)
    out = {}
    prev_mean = g.groupby(["player", "season"])["snaps"].mean()
    for (p, s), grp in g.groupby(["player", "season"]):
        num = den = 0.0
        for idx, x in zip(grp.index, grp["snaps"].to_numpy()):
            if den > 0:
                out[idx] = num / den
            else:
                out[idx] = prev_mean.get((p, s - 1), np.nan)
            num = lam * num + x
            den = lam * den + 1.0
    return pd.Series(out)


# ---------- validation helpers ----------

def season_block_ci(df: pd.DataFrame, col: str, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    seasons = df["season"].unique()
    by = {s: df.loc[df["season"] == s, col].to_numpy() for s in seasons}
    stats = []
    for _ in range(BOOTSTRAP):
        pick = rng.choice(seasons, len(seasons))
        stats.append(np.concatenate([by[s] for s in pick]).mean())
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def fmt(x: float, nd: int = 3) -> str:
    return "–" if x is None or not np.isfinite(x) else f"{x:+.{nd}f}"


def table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for r in df.itertuples(index=False):
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    return "\n".join(lines)


# ---------- pipeline ----------

def season_sums(pg: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    num = [c for c in pg.columns if pg[c].dtype.kind in "fi" and c not in ("season", "week")]
    s = pg.groupby(keys)[num].sum()
    s["group"] = pg.groupby(keys)["group"].first()
    s["games"] = pg[pg["snaps"] > 0].groupby(keys)["game_id"].nunique()
    s["games"] = s["games"].fillna(0)
    return s


def prior_dict(models: dict, feat: pd.DataFrame, role: pd.DataFrame, kept: dict, season: int) -> dict:
    """(model, kind, player) -> the box-score model's value per exposure from `season`'s features."""
    out = {}
    f = feat.xs(season, level="season", drop_level=False) if season in feat.index.get_level_values(1) else None
    if f is None:
        return out
    for g in GROUPS:
        rows = f[f["group"] == g] if "group" in f else None
        if rows is None or rows.empty:
            continue
        X = spm_matrix(rows.drop(columns=["group"]), role, g, kept)
        for m, k in player_classes(g):
            if (m, k, g) in models:
                v = predict_spm(models, X, (m, k, g))
                out.update({(m, k, p): float(x) for (p, _), x in zip(X.index, v) if np.isfinite(x)})
    return out


def ms067b_per_play(doc: dict, season: int, queries: pd.DataFrame, gs: pd.DataFrame, pos: dict) -> pd.Series:
    """MS-067b's forecast blend per play (against average, before replacement) for (player, kickoff) queries:
    point_values without the replacement subtraction and the per-game conversion."""
    from .design_ms067 import PRIOR_PLAYS
    from .ms067 import feature_frame, predict_spm as spm067, window_sums
    from .player_values_v1_4 import _models_from

    entry = doc["seasons"].get(str(season))
    out = pd.Series(np.nan, index=queries.index)
    if entry is None or queries.empty:
        return out
    c1, reps, models = entry["c1"], entry["replacement"], _models_from(entry["spm"])
    q = queries.assign(group=queries["player"].map(pos)).join(window_sums(gs, queries))
    c2 = spm067(models, feature_frame(q, pos).assign(season=season)).reindex(q.index)
    for i, p, grp, n, c2v in zip(q.index, q["player"], q["group"], q["plays"], c2):
        c1v = c1.get(p)
        w = n / (n + PRIOR_PLAYS) if n == n else 0.0
        if c1v is None and not np.isfinite(c2v):
            v = reps.get(grp, 0.0)
        elif c1v is None:
            v = c2v
        elif not np.isfinite(c2v):
            v = c1v
        else:
            v = w * c2v + (1 - w) * c1v
        out[i] = v
    return out


def main() -> None:  # noqa: C901 (one pre-registered pipeline, kept in order)
    from ..eval.run_benchmarks import prepare
    from .ms067 import game_stats
    from .ms067b import player_game_plays
    from .player_value import player_positions
    from .player_values_v1_4 import load as load_067b
    from .qb import player_names

    stage = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else "all"
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    games, _, _ = prepare()
    pos, names = player_positions(), player_names()
    wk = games.set_index("game_id")["week"]

    def build_pg():
        pg = md.add_derived(md.player_games(list(range(2013, CURRENT + 1)), games), pos)
        pg = pg[pg["group"].isin(GROUPS)].copy()
        pg["week"] = pg["game_id"].map(wk)
        return pg.reset_index(drop=True)

    pg = _cache("player_games", build_pg)
    rel = _cache("reliability", lambda: md.reliability(pg, RELIABILITY_SEASONS))
    kept = md.kept_features(rel)
    print("kept features:", {g: len(v) for g, v in kept.items()}, flush=True)
    ss = season_sums(pg, ["player", "season"])
    feat = md.shrunk_features(ss, rel).join(ss[["group"]])
    role = _cache("role", lambda: md.role_features(pg, list(range(2016, CURRENT + 1)),
                                                   set(pg.loc[pg["season"] >= 2016, "player"])))
    d = _cache("plays", lambda: md.plays(LINEUP_SEASONS))
    pens = _cache("penalties", lambda: choose_penalties(d, pos))
    if stage == "penalties":
        return
    pen_m, pen_rate = penalty_rates(ss, rel)

    def window(e):
        return d[(d["season"] > e - WINDOW) & (d["season"] <= e)]

    def stage1():
        rows = []
        for e in range(SPM_FIT_FROM, LINEUP_SEASONS[-1] + 1):
            f = fit_set(window(e), pos, pens, None)
            rows.append(f.assign(season=e))
            print(f"stage 1 window ending {e}: cost {f.attrs['cost']:.3f}", flush=True)
        return pd.concat(rows, ignore_index=True)

    targets = _cache("stage1", stage1)
    # Each season's box-score model is fitted on 2018 to the season before (2016-18, which have none: 2018-19).
    spm = _cache("spm", lambda: {s: fit_spm(targets, feat.drop(columns=["group"]), role, pos, kept,
                                            list(range(SPM_FIT_FROM, s)) if s > SPM_FIT_FROM
                                            else [SPM_FIT_FROM, SPM_FIT_FROM + 1])
                                 for s in range(2016, CURRENT + 1)})

    def pen_pp(sums: pd.DataFrame) -> pd.Series:
        m, r = penalty_rates(sums, rel)
        return (r - sums["group"].map(m)).droplevel("season") if "season" in sums.index.names else \
            r - sums["group"].map(m)

    def season_values():
        out = {}
        for s in LINEUP_SEASONS:
            ds = d[d["season"] == s]
            prior = prior_dict(spm[s], feat, role, kept, s)
            f = fit_set(ds, pos, pens, prior)
            sums_s = ss.xs(s, level="season", drop_level=False)
            v = lineup_values(f, plays_on_field(ds, pos), pos, pen_pp(sums_s))
            v["games"] = ss["games"].xs(s, level="season").reindex(v.index)
            out[s] = v
            print(f"season values {s}: {len(v)} players", flush=True)
        return out

    sv = _cache("season_values", season_values)

    def window_values():
        out = {}
        for e in range(SPM_FIT_FROM, LINEUP_SEASONS[-1] + 1):
            dw = window(e)
            prior = prior_dict(spm[e + 1], feat, role, kept, e)
            f = fit_set(dw, pos, pens, prior)
            wsums = season_sums(pg[(pg["season"] > e - WINDOW) & (pg["season"] <= e)], ["player"])
            out[e] = lineup_values(f, plays_on_field(dw, pos), pos, pen_pp(wsums))
            print(f"window values ending {e}: {len(out[e])} players", flush=True)
        return out

    wv = _cache("window_values", window_values)
    if stage == "fits":
        return
    pgp = player_game_plays(d, pos)
    rep_season = pooled_replacement(pgp, {s: v["per_play"].to_dict() for s, v in sv.items()})
    print("season replacement:", {g: round(x, 4) for g, x in rep_season.items()}, flush=True)

    # 2026 season value: the box-score model alone.
    s26 = ss.xs(CURRENT, level="season", drop_level=False)
    m26, r26 = penalty_rates(s26, rel)
    b26 = box_values(spm[CURRENT], s26, feat.drop(columns=["group"]), role, kept, (m26, r26))
    b26 = b26.droplevel("season")
    b26["plays"] = s26["snaps"].droplevel("season")
    b26["games"] = s26["games"].droplevel("season")
    b26["group"] = s26["group"].droplevel("season")
    sv_all = {**sv, CURRENT: b26}

    # ---------- C2 forecast quality for every player-game 2019-2026 ----------
    pgc = pg[(pg["season"] >= 2019)].sort_values(["kickoff"]).copy()
    num = [c for c in pgc.columns if pgc[c].dtype.kind in "fi" and c not in ("season", "week")]
    cum = pgc.groupby(["player", "season"])[num].cumsum() - pgc[num]
    cum["group"] = pgc["group"]
    cum_feat = md.shrunk_features(cum, rel)
    role_rows = role.reindex(pd.MultiIndex.from_arrays([pgc["player"], pgc["season"]]))
    role_rows.index = pgc.index
    cur = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        rows = pgc["season"] == s
        mm, rr = penalty_rates(cum.loc[rows], rel)
        bv = box_values(spm[s], cum.loc[rows], cum_feat.loc[rows], role_rows.loc[rows], kept, (mm, rr))
        cur.loc[rows] = bv["per_play"]
    n_c = cum["snaps"]
    # Priors: the window value ending s-1, else the role-and-market prediction.
    share = {}
    hist = ss[ss.index.get_level_values("season").isin(LINEUP_SEASONS)]
    for g in GROUPS:
        h = hist[hist["group"] == g]
        tot = h["snaps"].sum()
        share[g] = {c: float(h[c].sum() / tot) for c in ("pass_snaps", "run_snaps", "targets", "carries")}
    prior = pd.Series(np.nan, index=pgc.index)
    n_w = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        rows = pgc.index[pgc["season"] == s]
        w = wv.get(s - 1)
        if w is not None:
            prior.loc[rows] = pgc.loc[rows, "player"].map(w["per_play"]).to_numpy()
            n_w.loc[rows] = pgc.loc[rows, "player"].map(w["plays"]).to_numpy()
        miss = rows[prior.loc[rows].isna().to_numpy()]
        if len(miss):
            pseudo = pd.DataFrame(index=miss)
            pseudo["group"] = pgc.loc[miss, "group"]
            pseudo["snaps"] = 1000.0
            for c in ("pass_snaps", "run_snaps", "targets", "carries"):
                pseudo[c] = [share[g][c] * 1000.0 for g in pseudo["group"]]
            pseudo["pen_epa"] = [pen_m.get(g, 0.0) * 1000.0 for g in pseudo["group"]]
            mm, rr = penalty_rates(pseudo, rel)
            bv = box_values(spm[s], pseudo, cum_feat.loc[miss], role_rows.loc[miss], kept, (mm, rr), only_role=True)
            prior.loc[miss] = bv["per_play"].to_numpy()
            n_w.loc[miss] = ROOKIE_PLAYS

    def q_of(kappa):
        a = kappa * n_w
        return (a * prior + n_c * cur.fillna(0.0)) / (a + n_c).where(lambda x: x > 0)

    # kappa per group and test season, from earlier seasons' week-9 values against C1.
    first9 = pgc[pgc["week"] >= KAPPA_WEEK].sort_values("kickoff").drop_duplicates(["player", "season"])
    kappa = {2019: dict.fromkeys(GROUPS, 1.0)}
    errs = {k: q_of(k) for k in KAPPAS}
    for s in range(2020, CURRENT + 1):
        kappa[s] = {}
        for g in GROUPS:
            best, best_e = 1.0, None
            for k in KAPPAS:
                e = 0.0
                for t in range(2019, s):
                    if t not in sv:
                        continue
                    r = first9[(first9["season"] == t) & (first9["group"] == g)]
                    c1 = r["player"].map(sv[t]["per_play"])
                    pl_ = r["player"].map(sv[t]["plays"])
                    ok = c1.notna() & errs[k].loc[r.index].notna()
                    e += float((pl_[ok] * (errs[k].loc[r.index][ok] - c1[ok]) ** 2).sum())
                if best_e is None or e < best_e:
                    best, best_e = k, e
            kappa[s][g] = best
    q = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        for g in GROUPS:
            rows = (pgc["season"] == s) & (pgc["group"] == g)
            q[rows] = errs[kappa[s][g]][rows]
    q = q.fillna(prior)
    pgc["q"] = q
    print("kappa:", kappa, flush=True)

    # Forecast replacement: fill-ins' q at the games they filled in (2019-25).
    pgp2 = pgp[pgp["season"] >= 2019]
    qmap = {(gid, p): x for gid, p, x in zip(pgc["game_id"], pgc["player"], pgc["q"])}
    # MS-067b's fill-in rule (fill_in_replacement), applied to each fill-in's value at the game he filled in.
    num_, den_ = {}, {}
    for (s, grp), g in pgp2.groupby(["season", "group"]):
        if grp not in REGULARS:
            continue
        tot = g.groupby(["team", "player"])["plays"].sum().reset_index()
        regs = tot.sort_values("plays", ascending=False).groupby("team").head(REGULARS[grp])
        reg_set = set(zip(regs["team"], regs["player"]))
        regs_by_team = regs.groupby("team")["player"].apply(set).to_dict()
        played = g.groupby(["team", "game_id"])["player"].apply(set)
        short = {k for k, ps in played.items() if not regs_by_team.get(k[0], set()) <= ps}
        for t, gid, p, n in zip(g["team"], g["game_id"], g["player"], g["plays"]):
            if (t, gid) in short and (t, p) not in reg_set and (gid, p) in qmap and np.isfinite(qmap[(gid, p)]):
                num_[grp] = num_.get(grp, 0.0) + qmap[(gid, p)] * n
                den_[grp] = den_.get(grp, 0) + n
    rep_fore = {g: num_[g] / den_[g] for g in num_ if den_[g] > 0}
    print("forecast replacement:", {g: round(x, 4) for g, x in rep_fore.items()}, flush=True)

    # ---------- R5 role ----------
    hl_rows = pg[(pg["season"].isin(HALF_LIFE_SEASONS)) & (pg["snaps"] > 0)]
    r5 = {}
    for h in HALF_LIVES:
        e = ewma_plays(pg[pg["season"].isin([s - 1 for s in HALF_LIFE_SEASONS] + list(HALF_LIFE_SEASONS))], h)
        e = e.reindex(hl_rows.index)
        ok = e.notna()
        r5[h] = float((e[ok] - hl_rows.loc[ok[ok].index, "snaps"]).abs().mean())
    half_life = min(r5, key=r5.get)
    print("half-life MAE:", r5, "->", half_life, flush=True)

    # ---------- R1 team reconstruction ----------
    doc = load_067b()
    gs = game_stats(list(range(2018, CURRENT + 1)), games)
    old = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        rows = pgc["season"] == s
        qs = pgc.loc[rows, ["player", "kickoff"]]
        old.loc[rows] = ms067b_per_play(doc, int(s), qs, gs, pos).to_numpy()
    pgc["q_old"] = old
    pgc["share"] = pgc["snaps"] / pgc["side_plays"].where(pgc["side_plays"] > 0)
    pl_ = pgc[pgc["snaps"] > 0]
    xs = {}
    for col in ("q", "q_old"):
        v = pl_[col].fillna(0.0) * pl_["share"].fillna(0.0)
        xs[col] = v.groupby([pl_["game_id"], pl_["team"], pl_["side"]]).sum().unstack("side")
    mix = md.team_play_mix(list(range(2019, CURRENT + 1)))
    opp = games.set_index("game_id")[["home", "away"]]
    mix["opp"] = np.where(mix["team"] == mix["game_id"].map(opp["home"]), mix["game_id"].map(opp["away"]),
                          mix["game_id"].map(opp["home"]))
    mix["season"] = mix["game_id"].str[:4].astype(int)
    for col in ("q", "q_old"):
        x = xs[col]
        mix[f"{col}_off"] = [x["offense"].get((g, t), np.nan) for g, t in zip(mix["game_id"], mix["team"])]
        mix[f"{col}_def"] = [x["defense"].get((g, o), np.nan) for g, o in zip(mix["game_id"], mix["opp"])]
    mix = mix.dropna(subset=["q_off", "q_def", "q_old_off", "q_old_def", "epa_per_play"])
    r1_rows, coefs = [], []
    for s in TEST_SEASONS:
        tr, te = mix[(mix["season"] >= 2019) & (mix["season"] < s)], mix[mix["season"] == s]
        if te.empty:
            continue
        row = te[["game_id", "team", "season", "epa_per_play", "n_plays"]].copy()
        for col in ("q", "q_old"):
            A = np.column_stack([np.ones(len(tr)), tr[f"{col}_off"], tr[f"{col}_def"]])
            beta = np.linalg.lstsq(A, tr["epa_per_play"], rcond=None)[0]
            At = np.column_stack([np.ones(len(te)), te[f"{col}_off"], te[f"{col}_def"]])
            row[f"err_{col}"] = (te["epa_per_play"] - At @ beta) ** 2
            fixed = tr["epa_per_play"].mean() + te[f"{col}_off"] - te[f"{col}_def"]
            row[f"errfix_{col}"] = (te["epa_per_play"] - fixed) ** 2
            coefs.append({"season": s, "values": col, "a": beta[0], "b": beta[1], "c": beta[2]})
        row["err_null"] = (te["epa_per_play"] - tr["epa_per_play"].mean()) ** 2
        r1_rows.append(row)
    r1 = pd.concat(r1_rows, ignore_index=True)
    r1["delta"] = r1["err_q"] - r1["err_q_old"]
    r1_delta = float(r1["delta"].mean())
    r1_ci = season_block_ci(r1, "delta")
    coefs = pd.DataFrame(coefs)

    # ---------- R3 stability, R4 All-Pro ----------
    old_season = pd.DataFrame(json.loads((Path(__file__).resolve().parent / "season_values_ms067b.json")
                                         .read_text())["rows"])
    old_season["per_play"] = old_season["ppg"] * old_season["games"] / old_season["plays"].where(
        old_season["plays"] > 0)
    new_season = []
    for s, v in sv.items():
        x = v[["per_play", "plays", "group", "games"]].copy()
        x["season"] = s
        x["war"] = (x["per_play"] - x["group"].map(rep_season)) * x["plays"] / POINTS_PER_WIN
        new_season.append(x.reset_index().rename(columns={"index": "player"}))
    new_season = pd.concat(new_season, ignore_index=True)
    if "player" not in new_season:
        new_season = new_season.rename(columns={new_season.columns[0]: "player"})

    def y2y(df):
        out = {}
        k = df[df["plays"] >= MIN_RANK_PLAYS].set_index(["player", "season"])
        for g in GROUPS:
            a = k[k["group"] == g]["per_play"]
            prev = a.copy()
            prev.index = pd.MultiIndex.from_arrays([prev.index.get_level_values(0),
                                                    prev.index.get_level_values(1) + 1])
            j = pd.concat([a.rename("now"), prev.rename("prev")], axis=1).dropna()
            out[g] = float(j["now"].corr(j["prev"])) if len(j) > 10 else np.nan
        return out

    r3_new, r3_old = y2y(new_season), y2y(old_season)
    ap = pd.read_csv(ALL_PRO, comment="#")

    def pct(df):
        k = df[df["plays"] >= MIN_RANK_PLAYS].copy()
        k["pct"] = k.groupby(["season", "group"])["war"].rank(pct=True)
        return k.set_index(["player", "season"])["pct"]

    p_new, p_old = pct(new_season), pct(old_season)
    ap_idx = pd.MultiIndex.from_arrays([ap["gsis_id"], ap["season"]]).unique()
    pair = pd.DataFrame({"new": p_new.reindex(ap_idx), "old": p_old.reindex(ap_idx)}).dropna()
    pair["group"] = pair.index.get_level_values(0).map(pos)
    pair["delta"] = pair["new"] - pair["old"]
    rng = np.random.default_rng(SEED)
    boots = [pair["delta"].to_numpy()[rng.integers(0, len(pair), len(pair))].mean() for _ in range(BOOTSTRAP)]
    r4_delta, r4_ci = float(pair["delta"].mean()), (float(np.percentile(boots, 2.5)),
                                                     float(np.percentile(boots, 97.5)))

    # ---------- current view as of the last game (R6) ----------
    last = pgc[pgc["season"] == CURRENT]
    tot_now = last.groupby("player")[num].sum()
    tot_now["group"] = last.groupby("player")["group"].first()
    feat_now = md.shrunk_features(tot_now, rel)
    role_now = role.xs(CURRENT, level="season").reindex(tot_now.index)
    mm, rr = penalty_rates(tot_now, rel)
    cur_now = box_values(spm[CURRENT], tot_now, feat_now, role_now, kept, (mm, rr))["per_play"]
    # The season's prior (window value ending 2025, else role-and-market) is the same on every 2026 row.
    first_rows = last.sort_values("kickoff").drop_duplicates("player")
    pr_now = pd.Series(prior.loc[first_rows.index].to_numpy(), index=first_rows["player"]).reindex(tot_now.index)
    nw_now = pd.Series(n_w.loc[first_rows.index].to_numpy(), index=first_rows["player"]).reindex(tot_now.index)
    kap = tot_now["group"].map(kappa[CURRENT])
    nc_now = tot_now["snaps"]
    q_now = (kap * nw_now * pr_now + nc_now * cur_now.fillna(0)) / (kap * nw_now + nc_now)
    # Expected plays next game: the exponentially weighted mean including his latest game.
    lam = 0.5 ** (1.0 / half_life)
    exp_next = {}
    for p, grp in last[last["snaps"] > 0].sort_values("kickoff").groupby("player"):
        num_e = den_e = 0.0
        for x in grp["snaps"]:
            num_e, den_e = lam * num_e + x, lam * den_e + 1
        exp_next[p] = num_e / den_e
    latest_team = last[last["snaps"] > 0].sort_values("kickoff").drop_duplicates("player", keep="last") \
        .set_index("player")["team"]
    team_recent = {t: set(sorted(g["game_id"].unique())[-RECENT:]) for t, g in last.groupby("team")}
    played = last[last["snaps"] > 0].groupby("player")["game_id"].apply(set)
    recent_ok = {p: bool(played.get(p, set()) & team_recent.get(t, set())) for p, t in latest_team.items()}
    now = pd.DataFrame({"group": tot_now["group"], "team": latest_team, "q": q_now,
                        "expected_plays": pd.Series(exp_next), "recent": pd.Series(recent_ok)})
    now["current_value"] = (now["q"] - now["group"].map(rep_fore)) * now["expected_plays"]
    now["season_plays"] = nc_now
    now["season_games"] = last[last["snaps"] > 0].groupby("player")["game_id"].nunique()
    s26v = b26.copy()
    s26v["war"] = (s26v["per_play"] - s26v["group"].map(rep_season)) * s26v["plays"] / POINTS_PER_WIN
    now["season_war"] = s26v["war"].reindex(now.index)
    now["season_ppg"] = (s26v["war"] * POINTS_PER_WIN / s26v["games"].where(s26v["games"] > 0)).reindex(now.index)
    elig = now["season_plays"] >= MIN_RANK_PLAYS
    now["season_rank"] = now[elig].groupby("group")["season_war"].rank(ascending=False, method="min")
    now["current_rank"] = now[now["recent"] == True].groupby("group")["current_value"].rank(  # noqa: E712
        ascending=False, method="min")

    # ---------- save ----------
    CACHE.mkdir(parents=True, exist_ok=True)
    new_season.to_parquet(CACHE / "season_values.parquet")
    now.assign(name=now.index.map(names)).to_parquet(CACHE / "current_2026.parquet")
    pgc[["game_id", "player", "season", "group", "q", "q_old", "snaps"]].to_parquet(CACHE / "forecast_q.parquet")
    with open(CACHE / "run.json", "w") as fh:
        json.dump({"code": code, "kappa": {str(k): v for k, v in kappa.items()}, "half_life": half_life,
                   "replacement_season": rep_season, "replacement_forecast": rep_fore,
                   "penalties": {m: pens[m]["lambdas"] for m in MODELS}, "r1": [r1_delta, *r1_ci],
                   "r4": [r4_delta, *r4_ci]}, fh, indent=1)

    write_report(code=code, pens=pens, rel=rel, kept=kept, targets=targets, rep_season=rep_season,
                 rep_fore=rep_fore, kappa=kappa, r5=r5, half_life=half_life, r1=r1, r1_delta=r1_delta,
                 r1_ci=r1_ci, coefs=coefs, r3=(r3_new, r3_old), pair=pair, r4=(r4_delta, r4_ci), now=now,
                 sv=sv_all, names=names, pos=pos)


COMPONENT_LABEL = {"PR:off": "pass protection / pocket", "PR:def": "pass rush", "PE:off": "passing / routes",
                   "PE:tgt": "receiving (targets)", "PE:def": "coverage", "RU:off": "run blocking / run game",
                   "RU:car": "rushing (carries)", "RU:def": "run defense", "PEN": "penalties"}


def components_text(row: pd.Series, plays: float) -> str:
    parts = []
    for c, lab in COMPONENT_LABEL.items():
        v = row.get(c)
        if v is not None and np.isfinite(v) and abs(v * plays) >= 0.5:
            parts.append((abs(v * plays), f"{lab} {v * plays:+.1f}"))
    return "; ".join(p for _, p in sorted(parts, reverse=True)[:3]) or "–"


def old_board(names: dict) -> pd.DataFrame:
    """The site's board as it stood (MS-067b forecast value as of 2026-12-22 12:00 UTC)."""
    from datetime import datetime, timezone

    from ..eval.run_benchmarks import prepare
    from .player_value import player_positions
    from .player_value_site import forecast_rows

    games, _, _ = prepare()
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
    return forecast_rows(now, CURRENT, games, player_positions(), names).set_index("player")


def write_report(*, code, pens, rel, kept, targets, rep_season, rep_fore, kappa, r5, half_life, r1, r1_delta, r1_ci,
                 coefs, r3, pair, r4, now, sv, names, pos) -> None:
    r4_delta, r4_ci = r4
    passed = (r1_delta <= 0) and (r4_delta >= 0)
    lines = [f"# MS-106 player value 2.0: results\n",
             f"_Pre-registered in `ratings/design_ms106.py` (f2a34e4) before any value was computed; plan in "
             f"`docs/PLAYER_VALUE.md`. Code {code}. Values are model estimates in EPA points; derived from FTN Data via "
             f"nflverse (2023–25 lineups), CC-BY-SA 4.0._\n",
             "## Decision\n",
             f"- **R1, team reconstruction (rule: Δ ≤ 0):** pooled Δ MSE {r1_delta:+.5f} (season blocks "
             f"{r1_ci[0]:+.5f} to {r1_ci[1]:+.5f}), {len(r1)} team-games 2020–2026. "
             f"{'Passes' if r1_delta <= 0 else 'Fails'}.",
             f"- **R4, All-Pro panel (rule: Δ ≥ 0):** mean percentile {pair['new'].mean():.3f} vs "
             f"{pair['old'].mean():.3f}, Δ {r4_delta:+.3f} ({r4_ci[0]:+.3f} to {r4_ci[1]:+.3f}), {len(pair)} "
             f"All-Pro player-seasons. {'Passes' if r4_delta >= 0 else 'Fails'}.",
             f"- **Outcome:** {'the site switches to MS-106 (MS-107).' if passed else 'MS-106 is published as a result; the site keeps MS-067b values and ships only the display fixes.'}\n"]
    # R1 by season
    t = r1.groupby("season").agg(games=("delta", "size"), mse_new=("err_q", "mean"), mse_old=("err_q_old", "mean"),
                                 mse_null=("err_null", "mean"), delta=("delta", "mean"),
                                 fixed_new=("errfix_q", "mean"), fixed_old=("errfix_q_old", "mean")).reset_index()
    for c in t.columns[2:]:
        t[c] = t[c].map(lambda x: f"{x:.5f}")
    lines += ["## R1: team reconstruction, out of sample\n",
              "Each team-game's offensive EPA per play from the snap-weighted sum of its players' forecast quality "
              "(and the opposing defense's), fitted on earlier seasons. `fixed` uses a = training mean, b = 1, "
              "c = −1 (no fitting). `null` is the training mean alone.\n", table(t), ""]
    cf = coefs.copy()
    for c in ("a", "b", "c"):
        cf[c] = cf[c].map(lambda x: f"{x:+.3f}")
    lines += ["### R2: fitted coefficients (b = 1 and c = −1 would mean values are on the points scale)\n",
              table(cf), ""]
    # R3
    r3n, r3o = r3
    lines += ["## R3: year-to-year correlation of season value per play (players with 200+ plays both seasons)\n",
              table(pd.DataFrame({"group": GROUPS, "MS-106": [fmt(r3n[g], 2) for g in GROUPS],
                                  "MS-067b": [fmt(r3o[g], 2) for g in GROUPS]})), ""]
    # R4 by group
    g4 = pair.groupby("group").agg(n=("delta", "size"), new=("new", "mean"), old=("old", "mean")).reset_index()
    g4["new"], g4["old"] = g4["new"].map(lambda x: f"{x:.2f}"), g4["old"].map(lambda x: f"{x:.2f}")
    lines += ["## R4: All-Pro panel, mean percentile by season WAR within position\n", table(g4), ""]
    # Method facts
    lam_rows = [{"class": c, "lambda": f"{v:g}"} for m in MODELS for c, v in pens[m]["lambdas"].items()]
    lines += ["## A: penalties chosen by cross-validation on 2016–18\n",
              "Unit lambda 1e9 means cross-validation removed the team-season columns.\n", table(pd.DataFrame(lam_rows)),
              ""]
    rel_rows = [{"group": g, "feature": n, "pooled rate": f"{rel[(g, n)][0]:.4f}", "k (half-reliability)":
                 f"{rel[(g, n)][1]:.0f}"} for g in GROUPS for n, _, _ in FEATURES[g] if (g, n) in rel]
    dropped = [f"{g}:{n}" for g in GROUPS for n, _, _ in FEATURES[g] if (g, n) not in rel]
    lines += ["## B2: shrinkage constants (split-half, 2016–18)\n",
              "A rate on k exposures is half signal, half position mean.\n", table(pd.DataFrame(rel_rows)), "",
              f"Dropped (no data in 2016–18 or reliability ≤ 0): {', '.join(dropped) or 'none'}.\n"]
    lines += ["## C: replacement, kappa and role\n",
              "Replacement per play (season value / forecast): " + ", ".join(
                  f"{g} {rep_season.get(g, np.nan):+.4f} / {rep_fore.get(g, np.nan):+.4f}" for g in GROUPS) + ".\n",
              "Kappa (weight on the window value) for 2026: " + ", ".join(
                  f"{g} {kappa[CURRENT][g]:g}" for g in GROUPS) + ".\n",
              "R5, expected plays next game, mean absolute error on 2016–18 by half-life (games): " + ", ".join(
                  f"{h:g}: {e:.2f}" for h, e in r5.items()) + f". Chosen: {half_life:g}.\n"]
    # R6 named players
    try:
        ob = old_board(names)
    except Exception as exc:  # the old board is context; the report doesn't depend on it
        print("old board unavailable:", exc)
        ob = pd.DataFrame()
    inv = {}
    for k, v in names.items():
        inv.setdefault(v, []).append(k)
    b26 = sv[CURRENT]
    rows = []
    for n in NAMED:
        for p in inv.get(n, []):
            if p not in now.index:
                continue
            r = now.loc[p]
            comp = components_text(b26.loc[p], b26.loc[p, "plays"]) if p in b26.index else "–"
            rows.append({"player": n, "group": r["group"],
                         "old rank": int(ob["rank"].get(p)) if p in ob.index and pd.notna(ob["rank"].get(p)) else "–",
                         "2026 games": int(r["season_games"]), "2026 plays": int(r["season_plays"]),
                         "season WAR": fmt(r["season_war"], 2),
                         "season rank": int(r["season_rank"]) if pd.notna(r["season_rank"]) else "–",
                         "quality /100": fmt(100 * r["q"], 2),
                         "expected plays": f"{r['expected_plays']:.0f}" if pd.notna(r["expected_plays"]) else "–",
                         "current pts/game": fmt(r["current_value"], 2),
                         "current rank": int(r["current_rank"]) if pd.notna(r["current_rank"]) else "–",
                         "2026 components (season points)": comp})
    lines += ["## R6: the players Jack named (2026, through the latest game)\n",
              "Old rank: the site's MS-067b board. Season: 2026 to date, box-score estimate (no 2026 lineups yet). "
              "Current: forecast quality above replacement × expected plays next game; ranked among players who "
              "played in one of their team's last 3 games.\n", table(pd.DataFrame(rows)), ""]
    # leaderboards
    lines.append("## 2026 leaders\n")
    for g in GROUPS:
        k = now[(now["group"] == g)]
        s_top = k.dropna(subset=["season_rank"]).sort_values("season_rank").head(10)
        c_top = k.dropna(subset=["current_rank"]).sort_values("current_rank").head(10)
        lines.append(f"**{g}.** Season WAR: " + ", ".join(
            f"{names.get(p, p)} {r['season_war']:.2f}" for p, r in s_top.iterrows()) + ".  ")
        lines.append("Current points per game: " + ", ".join(
            f"{names.get(p, p)} {r['current_value']:+.2f}" for p, r in c_top.iterrows()) + ".\n")
    lines.append("## 2025 season WAR leaders (lineups)\n")
    s25 = sv[2025].copy()
    s25["war"] = (s25["per_play"] - s25["group"].map(rep_season)) * s25["plays"] / POINTS_PER_WIN
    for g in GROUPS:
        top = s25[(s25["group"] == g) & (s25["plays"] >= MIN_RANK_PLAYS)].sort_values("war", ascending=False).head(8)
        lines.append(f"- **{g}:** " + ", ".join(f"{names.get(p, p)} {r['war']:.2f}" for p, r in top.iterrows()))
    lines += ["", "## Deviations\n",
              "- The QB time-to-throw and aggressiveness features use `ngs_pass_att` as their denominator (the design "
              "wrote `ngs_att`, which MS-067's frame already uses for rushing attempts). Same quantity, renamed.",
              "- `drops` is PFR's count from 2018 and FTN's before (PFR starts in 2018).",
              "- Box-score models for season values of 2016–18 are fitted on 2018–19 (the design's 'seasons before "
              "the one predicted' is empty for them); these seasons enter only R3 and R4.", ""]
    REPORT.write_text("\n".join(lines) + "\n")
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
