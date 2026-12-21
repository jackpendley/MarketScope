"""MS-067: player value for every position (design_ms067.py, merged before any value was computed) ->
reports/ms067-player-value.md and a local player-value table (fixtures/model/local/ms067_values.parquet).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms067
"""

from __future__ import annotations

import argparse
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.metrics import win_probability
from ..eval.run_benchmarks import prepare
from .design_ms067 import LAMBDAS, MIN_PLAYS, PRIOR_PLAYS, REPLACEMENT_RANKS, SEASONS, WINDOW
from .design_v1_2 import MEMORY_HALF_LIFE
from .ms064 import learned
from .player_data import (ftn_charting, ngs_rushing, pfr_defense, pfr_passing, play_values, player_stats_full)
from .player_value import (cv_lambda, design, plays, plays_on_field, player_positions, points_per_win, replacement,
                           ridge, values)

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms067-player-value.md"
TABLE = ROOT.parents[1] / "fixtures" / "model" / "local" / "ms067_values.parquet"
SPM_FIT = tuple(range(2018, 2023))  # player-seasons with a stage-1 target from a full 2016+ window, NGS-sourced
HOLDOUT = (2023, 2024, 2025)  # FTN-sourced lineups: C2's held-out validation
SPM_ALPHA = 1.0

# Box-score features per group: (name, numerator column, denominator column) summed over a player-season.
FEATURES = {
    "QB": [("epa_per_db", "passing_epa", "dropbacks"), ("cpoe", "cpoe_x_att", "attempts"),
           ("sack_rate", "sacks_suffered", "dropbacks"), ("pressure_to_sack", "sacked_pfr", "pressured"),
           ("qb_fault_sacks", "qb_fault", "dropbacks"), ("rush_epa", "rushing_epa", "plays")],
    "RB": [("rush_epa_per_carry", "rushing_epa", "carries"), ("carries_per_play", "carries", "plays"),
           ("targets_per_play", "targets", "plays"), ("rec_epa_per_target", "receiving_epa", "targets"),
           ("ryoe_per_att", "ryoe", "ngs_att")],
    "WR": [("targets_per_play", "targets", "plays"), ("air_yards_per_play", "receiving_air_yards", "plays"),
           ("rec_epa_per_play", "receiving_epa", "plays"), ("drops_per_target", "drops", "targets"),
           ("created_per_target", "created", "targets")],
    "OL": [("pass_pro", "olb_sum", "olb_games"), ("snap_rate", "plays", "team_plays")],
    "DL": [("pressures", "pressures", "plays"), ("sacks", "def_sacks", "plays"), ("qb_hits", "def_qb_hits", "plays"),
           ("tfl", "def_tackles_for_loss", "plays"), ("missed_tackle_rate", "missed", "tackles_pfr")],
    "DB": [("yards_allowed", "yards_allowed", "plays"), ("targets_allowed", "def_targets", "plays"),
           ("plays_on_ball", "ball", "plays"), ("tackles", "tackles_all", "plays")],
}
FEATURES["TE"] = FEATURES["WR"]
FEATURES["LB"] = FEATURES["DL"] + [("coverage_yards", "yards_allowed", "plays")]


def stage1(d: pd.DataFrame, target: str, lam: float | None = None) -> tuple[pd.DataFrame, float, dict]:
    sub = d[d[target].notna()].reset_index(drop=True)
    dz = design(sub)
    y = sub[target].to_numpy(float)
    err = {}
    if lam is None:
        lam, err = cv_lambda(dz, y, LAMBDAS)
    return values(dz, ridge(dz.X, y, dz.n_players, lam)), lam, err


def game_stats(seasons: list[int], games: pd.DataFrame, refresh: bool | set[int] = False) -> pd.DataFrame:
    """Per player-game: every numerator and denominator the box-score features use. Exposure ("plays") is the
    player's snaps on his side of the ball (snap counts, available every season including 2026). `refresh` re-reads
    those seasons' nflverse files (live estimates, ratings-v1.4)."""
    from ..pbp import load_season
    from .player_data import snap_counts

    sc = snap_counts(seasons, refresh)
    off = sc["group"].isin(["ol", "skill", "rb", "qb"])
    sc["plays"] = np.where(off, sc["offense_snaps"], sc["defense_snaps"])
    team_plays = sc[off].groupby(["game_id", "team"])["offense_snaps"].max().rename("team_plays")
    g = sc[["game_id", "team", "player", "plays"]].join(team_plays, on=["game_id", "team"])
    ps = player_stats_full(seasons, refresh)
    ps["dropbacks"] = ps["attempts"].fillna(0) + ps["sacks_suffered"].fillna(0)
    ps["cpoe_x_att"] = ps["passing_cpoe"].fillna(0) * ps["attempts"].fillna(0)
    ps["tackles_all"] = ps["def_tackles_solo"].fillna(0) + ps["def_tackle_assists"].fillna(0)
    ps["ball"] = ps["def_interceptions"].fillna(0) + ps["def_pass_defended"].fillna(0)
    keep = ["dropbacks", "attempts", "passing_epa", "cpoe_x_att", "sacks_suffered", "rushing_epa", "carries", "targets",
            "receiving_air_yards", "receiving_epa", "def_sacks", "def_qb_hits", "def_tackles_for_loss", "ball",
            "tackles_all"]
    g = g.merge(ps[["game_id", "player"] + keep], on=["game_id", "player"], how="outer")
    pf = pfr_passing(seasons, refresh).rename(columns={"sacked": "sacked_pfr"})[["game_id", "player", "pressured", "sacked_pfr"]]
    g = g.merge(pf, on=["game_id", "player"], how="left")
    dfn = pfr_defense(seasons, refresh).rename(columns={"tackles": "tackles_pfr", "targets": "def_targets"})
    g = g.merge(dfn[["game_id", "player", "pressures", "missed", "tackles_pfr", "yards_allowed", "def_targets"]],
                on=["game_id", "player"], how="left")
    kw = {}
    for r in games.itertuples(index=False):
        kw[(r.season, r.week, r.home)] = kw[(r.season, r.week, r.away)] = r.game_id
    ng = ngs_rushing(seasons, refresh)
    ng["game_id"] = [kw.get((s, w, t)) for s, w, t in zip(ng["season"], ng["week"], ng["team"])]
    g = g.merge(ng.dropna(subset=["game_id"])[["game_id", "player", "ryoe", "attempts"]]
                .rename(columns={"attempts": "ngs_att"}), on=["game_id", "player"], how="left")
    ftn = ftn_charting(seasons, refresh).merge(play_values(seasons, refresh)[["game_id", "play_id", "receiver_player_id"]],
                                      on=["game_id", "play_id"], how="left")
    passers = pd.concat([load_season(s).select("game_id", "play_id", "passer_id").to_pandas() for s in seasons if s >= 2022])
    ftn = ftn.merge(passers, on=["game_id", "play_id"], how="left")
    rec = ftn.groupby(["game_id", "receiver_player_id"])[["is_drop", "is_created_reception"]].sum().reset_index() \
        .rename(columns={"receiver_player_id": "player", "is_drop": "drops", "is_created_reception": "created"})
    qf = ftn.groupby(["game_id", "passer_id"])["is_qb_fault_sack"].sum().reset_index() \
        .rename(columns={"passer_id": "player", "is_qb_fault_sack": "qb_fault"})
    g = g.merge(rec, on=["game_id", "player"], how="left").merge(qf, on=["game_id", "player"], how="left")
    olb = ol_game_multipliers(seasons, games, refresh)
    g = g.merge(olb, on=["game_id", "player"], how="left")
    g["olb_games"] = g["olb_sum"].notna().astype(float)
    g["season"] = g["game_id"].str[:4].astype(int)
    k = games.set_index("game_id")["kickoff_utc"]
    g["kickoff"] = g["game_id"].map(k)
    num = [c for c in g.columns if c not in ("game_id", "team", "player", "season", "kickoff")]
    g[num] = g[num].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    return g.dropna(subset=["kickoff"])


def ol_game_multipliers(seasons: list[int], games: pd.DataFrame, refresh: bool | set[int] = False) -> pd.DataFrame:
    """game_id, player, olb_sum: MS-066's OL-b multiplier for each lineman-game (point in time)."""
    from .availability_adj import load_snaps
    from .ms066 import dropbacks, ridge_multiplier

    press = pfr_passing(seasons, refresh).groupby(["game_id", "team"])[["pressured"]].sum()
    rate = (press["pressured"] / dropbacks(seasons).reindex(press.index)).dropna()
    snaps = load_snaps(seasons, refresh)
    rid = ridge_multiplier(games, snaps, rate, sign=-1.0)
    ol = snaps[snaps["group"] == "ol"][["game_id", "player"]].copy()
    ol["olb_sum"] = [rid.get((g, p)) for g, p in zip(ol["game_id"], ol["player"])]
    return ol.dropna(subset=["olb_sum"])


def feature_frame(stats: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """player, season, group, plays, and each group's features (ratios; NaN when the denominator is 0)."""
    s = stats.copy()
    s["group"] = s["player"].map(pos)
    out = []
    for grp, feats in FEATURES.items():
        g = s[s["group"] == grp].copy()
        for name, num, den in feats:
            n = g[num] if num in g else 0.0
            dd = g[den] if den in g else np.nan
            g[name] = (pd.to_numeric(n, errors="coerce").fillna(0.0)
                       / pd.to_numeric(dd, errors="coerce").where(lambda v: v > 0))
        out.append(g)
    return pd.concat(out)  # keeps the caller's index (rows outside the modeled groups are dropped)


def fit_spm(frame: pd.DataFrame, target: pd.Series) -> dict:
    """Per group: standardized features (NaN -> the group mean), weighted ridge (alpha SPM_ALPHA) on stage-1 values,
    weights = plays. Returns group -> (feature names, means, sds, coefficients, intercept)."""
    models = {}
    for grp, feats in FEATURES.items():
        names = [f for f, _, _ in feats]
        g = frame[(frame["group"] == grp) & frame.index.isin(target.index) & (frame["plays"] >= MIN_PLAYS)]
        if len(g) < 20:
            continue
        X = g[names].astype(float)
        mu, sd = X.mean(), X.std().replace(0, 1).fillna(1)
        Z = ((X - mu) / sd).fillna(0.0).to_numpy()
        y = target.loc[g.index].to_numpy(float)
        w = g["plays"].to_numpy(float)
        A = np.column_stack([np.ones(len(Z)), Z])
        W = w / w.mean()
        coef = np.linalg.solve(A.T @ (A * W[:, None]) + SPM_ALPHA * np.diag([0] + [1] * Z.shape[1]), A.T @ (W * y))
        models[grp] = (names, mu, sd, coef)
    return models


def predict_spm(models: dict, frame: pd.DataFrame) -> pd.Series:
    out = pd.Series(np.nan, index=frame.index)
    for grp, (names, mu, sd, coef) in models.items():
        g = frame[frame["group"] == grp]
        if g.empty:
            continue
        Z = ((g[names].astype(float) - mu) / sd).fillna(0.0).to_numpy()
        out[g.index] = coef[0] + Z @ coef[1:]
    return out


SIDE = {"QB": "offense", "RB": "offense", "WR": "offense", "TE": "offense", "OL": "offense", "DL": "defense",
        "LB": "defense", "DB": "defense"}
AVAIL_GROUP = {"ol": "OL", "skill": None, "rb": "RB", "front7": None, "db": "DB"}  # pg group -> value group


def numeric_cols(gs: pd.DataFrame) -> list[str]:
    return [c for c in gs.columns if c not in ("game_id", "team", "player", "season", "kickoff")]


def season_frame(gs: pd.DataFrame, pos: dict) -> pd.DataFrame:
    agg = gs.groupby(["player", "season"])[numeric_cols(gs)].sum()
    agg["games"] = gs.groupby(["player", "season"])["game_id"].nunique()
    f = feature_frame(agg.reset_index(), pos)
    return f.set_index(["player", "season"])


def window_sums(gs: pd.DataFrame, queries: pd.DataFrame, days: int = 365) -> pd.DataFrame:
    """For each query (player, kickoff): sums of every numeric column over the player's games in
    [kickoff - days, kickoff), plus the number of those games."""
    cols = numeric_cols(gs)
    out = np.zeros((len(queries), len(cols) + 1))
    gs = gs.sort_values(["player", "kickoff"])
    span = pd.Timedelta(days=days).value
    by_player = {p: g for p, g in gs.groupby("player")}
    qt = pd.DatetimeIndex(pd.to_datetime(queries["kickoff"], utc=True)).as_unit("ns").asi8
    for p, idx in queries.groupby("player").indices.items():
        g = by_player.get(p)
        if g is None:
            continue
        t = pd.DatetimeIndex(g["kickoff"]).as_unit("ns").asi8
        cs = np.vstack([np.zeros(len(cols) + 1), np.cumsum(np.column_stack([g[cols].to_numpy(float),
                                                                            np.ones(len(g))]), axis=0)])
        hi = np.searchsorted(t, qt[idx], side="left")
        lo = np.searchsorted(t, qt[idx] - span, side="left")
        out[idx] = cs[hi] - cs[lo]
    return pd.DataFrame(out, columns=cols + ["games"], index=queries.index)


def stage3(d: pd.DataFrame, lam: float, prior_value: dict) -> pd.DataFrame:
    """Ridge toward each player's prior per-play value (value-signed: a defender's prior column is -value)."""
    from .player_value import design, ridge, values

    sub = d[d["epa"].notna()].reset_index(drop=True)
    dz = design(sub)
    prior = np.zeros(dz.n_players)
    for p, i in dz.off_index.items():
        prior[i] = prior_value.get((p, "offense"), 0.0)
    for p, i in dz.def_index.items():
        prior[i] = -prior_value.get((p, "defense"), 0.0)
    return values(dz, ridge(dz.X, sub["epa"].to_numpy(float), dz.n_players, lam, prior))


def targets_for(s1: dict, frame: pd.DataFrame) -> pd.Series:
    """Player-season -> his stage-1 per-play value from the window ending that season, on his group's side."""
    out = {}
    for (p, s), grp in frame["group"].items():
        v = s1.get(s)
        if v is None or grp not in SIDE:
            continue
        hit = v.get((p, SIDE[grp]))
        if hit is not None:
            out[(p, s)] = hit
    return pd.Series(out, dtype=float)


def priors(models: dict, frame: pd.DataFrame, season: int) -> dict:
    """(player, side) -> the box-score model's per-play value for his `season` features."""
    f = frame.xs(season, level="season", drop_level=False) if season in frame.index.get_level_values("season") else None
    if f is None:
        return {}
    pred = predict_spm(models, f.reset_index().set_index(["player", "season"]))
    return {(p, SIDE[g]): float(v) for (p, _), v, g in zip(pred.index, pred.to_numpy(), f["group"]) if g in SIDE
            and np.isfinite(v)}


def point_in_time_values(season: int, d: pd.DataFrame, gs: pd.DataFrame, sframe: pd.DataFrame, s1: dict, lam: float,
                         pos: dict, queries: pd.DataFrame) -> pd.Series:
    """Points per game above replacement for each query (player, kickoff) in `season`, using only earlier data:
    box-score model and plus-minus prior from seasons before `season`, box-score rates over the previous 365 days."""
    tgt = targets_for(s1, sframe[sframe.index.get_level_values("season") < season])
    models = fit_spm(sframe.loc[tgt.index], tgt)
    win = d[(d["season"] >= max(SEASONS[0], season - WINDOW)) & (d["season"] < season)]
    c1 = {}
    if len(win):
        v = stage3(win, lam, priors(models, sframe, season - 1))
        c1 = {(p, sd): val for p, sd, val in zip(v["player"], v["side"], v["value"])}
    last = sframe[sframe.index.get_level_values("season") == season - 1]
    rv = pd.DataFrame([{"season": season - 1, "group": g, "plays": pl_, "value": c1.get((p, SIDE.get(g)), np.nan)}
                       for (p, _), g, pl_ in zip(last.index, last["group"], last["plays"]) if g in SIDE])
    repl = replacement(rv.dropna(), REPLACEMENT_RANKS) if len(rv) else {}
    ws = window_sums(gs, queries)
    q = queries.assign(group=queries["player"].map(pos)).join(ws)
    ff = feature_frame(q, pos)
    c2 = predict_spm(models, ff.assign(season=season)).reindex(q.index)
    out = pd.Series(0.0, index=queries.index)
    for i, p, grp, n, games, c2v in zip(q.index, q["player"], q["group"], q["plays"], q["games"], c2):
        if grp not in SIDE:
            continue
        side = SIDE[grp]
        r = repl.get((season - 1, grp), 0.0)
        c1v = c1.get((p, side))
        w = n / (n + PRIOR_PLAYS)
        if c1v is None and not np.isfinite(c2v):
            v = r
        elif c1v is None:
            v = c2v
        elif not np.isfinite(c2v):
            v = c1v
        else:
            v = w * c2v + (1 - w) * c1v
        per_game = n / games if games else 0.0
        out[i] = (v - r) * per_game
    return out


def main() -> None:
    from ..eval.metrics import score_table
    from .evaluation_protocol import TEST_SEASONS, season_block_ci
    from .export_margins import recorded
    from .margin_dist import MarginDistribution
    from .ms065 import load_usage
    from .study_matrix import player_games
    from .v1_2 import COLS
    from .version import V1_2
    import json

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=REPORT)
    args = ap.parse_args()
    t0 = datetime.now(timezone.utc)
    games, sigma, _ = prepare()
    pos = player_positions()
    d = plays(list(SEASONS))
    print(f"{len(d)} plays with lineups", flush=True)

    # C1 stage 1, every window ending 2016-25 (EPA; lambda by grouped CV), and WPA for the report.
    s1, lams, s1_wpa = {}, {}, {}
    for e in SEASONS:
        win = d[(d["season"] > e - WINDOW) & (d["season"] <= e)]
        v, lam, _ = stage1(win, "epa")
        s1[e] = {(p, sd): val for p, sd, val in zip(v["player"], v["side"], v["value"])}
        lams[e] = lam
        if e >= 2018:
            w, _, _ = stage1(win, "wpa", lam)
            s1_wpa[e] = {(p, sd): val for p, sd, val in zip(w["player"], w["side"], w["value"])}
        print(f"window ending {e}: lambda {lam:g} ({(datetime.now(timezone.utc) - t0).seconds}s)", flush=True)

    # C2, the box-score model (report version: fitted on 2018-22, validated on the FTN seasons 2023-25).
    gs = game_stats(list(range(2013, int(games["season"].max()) + 1)), games)
    sframe = season_frame(gs, pos)
    tgt = targets_for(s1, sframe)
    fit_idx = [k for k in tgt.index if k[1] in SPM_FIT]
    models = fit_spm(sframe.loc[fit_idx], tgt.loc[fit_idx])
    hold = sframe[sframe.index.get_level_values("season").isin(HOLDOUT) & (sframe["plays"] >= MIN_PLAYS)]
    hold = hold[hold.index.isin(tgt.index)]
    pred = predict_spm(models, hold)
    val_rows = []
    for grp in FEATURES:
        m = (hold["group"] == grp) & pred.notna()
        if m.sum() > 10:
            val_rows.append((grp, int(m.sum()), float(np.corrcoef(pred[m], tgt.loc[hold.index[m]])[0, 1])))

    # Report values: stage 3 for windows ending 2018-25, units, replacement, WAR, WPA.
    ppw = points_per_win(games, list(SEASONS))
    rows = []
    for e in range(2018, 2026):
        win = d[(d["season"] > e - WINDOW) & (d["season"] <= e)]
        v3 = stage3(win, lams[e], priors(models, sframe, e))
        vv = {(p, sd): val for p, sd, val in zip(v3["player"], v3["side"], v3["value"])}
        season_rows = sframe[sframe.index.get_level_values("season") == e]
        for (p, s), g, plays_, games_ in zip(season_rows.index, season_rows["group"], season_rows["plays"],
                                             season_rows["games"]):
            if g not in SIDE or (p, SIDE[g]) not in vv:
                continue
            rows.append({"player": p, "season": e, "group": g, "plays": plays_, "games": games_,
                         "value": vv[(p, SIDE[g])], "wpa_play": s1_wpa[e].get((p, SIDE[g]), np.nan)})
    vals = pd.DataFrame(rows)
    repl = replacement(vals, REPLACEMENT_RANKS)
    vals["per_game_plays"] = vals["plays"] / vals["games"].where(vals["games"] > 0)
    vals["par_per_game"] = (vals["value"] - [repl.get((s, g), 0.0) for s, g in zip(vals["season"], vals["group"])]) \
        * vals["per_game_plays"]
    vals["war"] = vals["par_per_game"] * vals["games"] / ppw
    vals["wpa_per_game"] = vals["wpa_play"] * vals["per_game_plays"]
    TABLE.parent.mkdir(parents=True, exist_ok=True)
    vals.to_parquet(TABLE)
    # Stability: the box-score model's value in consecutive seasons (non-overlapping data), by group.
    sv = predict_spm(models, sframe).rename("c2").to_frame().join(sframe[["group", "plays"]])
    sv = sv[sv["plays"] >= MIN_PLAYS].reset_index()
    nxt = sv.assign(season=sv["season"] - 1)[["player", "season", "c2"]].rename(columns={"c2": "c2_next"})
    pair = sv.merge(nxt, on=["player", "season"])
    stab = [(g, len(f), float(f["c2"].corr(f["c2_next"]))) for g, f in pair.groupby("group") if len(f) > 20]

    # C3: point-in-time values in v1.2's availability term, rolling origin.
    usage = load_usage(list(range(2013, int(games["season"].max()) + 1)))
    pg = player_games(games, int(games["season"].max()), inactives=True, role_shares=usage[usage["group"] == "skill"])
    pg["kickoff"] = pg["game_id"].map(games.set_index("game_id")["kickoff_utc"])
    a = np.array([learned(m, i, MEMORY_HALF_LIFE) for m, i in zip(pg["missed_idx"], pg["idx"])])
    pg["w"] = pg["p"].to_numpy() - a
    need = pg[(pg["season"] >= 2017) & (pg["w"].abs() > 1e-9)]
    pg["value"] = 0.0
    for s in range(2017, int(games["season"].max()) + 1):
        q = need[need["season"] == s][["player", "kickoff"]]
        if len(q):
            pg.loc[q.index, "value"] = point_in_time_values(s, d, gs, sframe, s1, lams[min(max(s - 1, 2016), 2025)], pos, q)
        print(f"point-in-time values {s}: {len(q)} rows", flush=True)
    term = (pg["w"] * pg["value"]).groupby([pg["game_id"], pg["team"]]).sum().to_dict()
    X = recorded(games, sigma)
    g = games.set_index("game_id").loc[X.index]
    X["avail_value"] = [term.get((gid, h), 0.0) - term.get((gid, aw), 0.0) for gid, h, aw in zip(g.index, g["home"], g["away"])]
    base_cols = COLS + ["home"]
    cand_cols = [c for c in COLS if not c.startswith("avail_mem_")] + ["avail_value", "home"]
    p12 = json.loads(V1_2.params_path.read_text())["model"]["margin_dist"]
    dist = MarginDistribution(p12["scale"], p12["weights"])
    preds, weights = [], {}
    for s in TEST_SEASONS:
        tr, te = X[(X["season"] >= 2017) & (X["season"] < s)], X[X["season"] == s]
        if te.empty:
            continue
        for name, cols in (("ratings-v1.2", base_cols), ("v1.2 + player value", cand_cols)):
            beta, *_ = np.linalg.lstsq(tr[cols].to_numpy(float), tr["actual_margin"].to_numpy(float), rcond=None)
            m = te[cols].to_numpy(float) @ beta
            if name != "ratings-v1.2":
                weights[s] = float(beta[cols.index("avail_value")])
            preds.append(pd.DataFrame({"model": name, "game_id": te.index, "season": s, "margin": m,
                                       "p_home": dist.p_home(m), "actual_margin": te["actual_margin"].to_numpy(),
                                       "home_win": np.where(te["actual_margin"] > 0, 1.0, np.where(te["actual_margin"] < 0, 0.0, 0.5)),
                                       "actual_total": te["actual_total"].to_numpy()}))
    P = pd.concat(preds, ignore_index=True)
    sc = score_table(P.drop(columns=["season"]), "ratings-v1.2").set_index("model").loc["v1.2 + player value"]
    wide = P.pivot(index="game_id", columns="model")
    err_b = (wide[("margin", "ratings-v1.2")] - wide[("actual_margin", "ratings-v1.2")]).abs()
    err_c = (wide[("margin", "v1.2 + player value")] - wide[("actual_margin", "ratings-v1.2")]).abs()
    seasons_of = wide[("season", "ratings-v1.2")]
    mae_block = season_block_ci(err_c - err_b, seasons_of)

    def ll(p, y):
        p = np.clip(p, 1e-9, 1 - 1e-9)
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    yb = wide[("home_win", "ratings-v1.2")]
    ll_block = season_block_ci(ll(wide[("p_home", "v1.2 + player value")], yb) - ll(wide[("p_home", "ratings-v1.2")], yb),
                               seasons_of)
    kept = bool(sc["d_margin_mae"] <= 0 and sc["d_log_loss"] <= 0)
    significant = bool(mae_block[2] < 0)

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    L = ["# MS-067: player value for every position", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}`. Design pre-registered in `ratings/design_ms067.py` "
         "(ef9a2ac, merged before any value was computed); scored under the evaluation protocol (a9d5b45). Lineups: "
         "nflverse participation, 2016–22 NGS-sourced, 2023–25 FTN Data via nflverse (CC-BY-SA 4.0); player values "
         "derived from them are published under CC-BY-SA 4.0. Model estimates, not betting advice._", "",
         "## Result", "",
         f"**{'Passes' if kept else 'Does not pass'} the rule** (rolling origin 2019–26, against ratings-v1.2 refitted the "
         f"same way): Δ margin MAE {sc['d_margin_mae']:+.3f} (game bootstrap {sc['d_margin_mae_lo']:+.3f} to "
         f"{sc['d_margin_mae_hi']:+.3f}; season blocks {mae_block[1]:+.3f} to {mae_block[2]:+.3f}), Δ log loss "
         f"{sc['d_log_loss']:+.4f} (season blocks {ll_block[1]:+.4f} to {ll_block[2]:+.4f}), {int(sc['games'])} games. "
         f"{'Significant (season-block interval below 0).' if significant else 'Not significant.'}", "",
         "Fitted weight of the value term (expected about −1: a point of missing value costs a point): "
         + ", ".join(f"{s} {w:+.2f}" for s, w in weights.items()) + ".", "",
         "## C1: lineup plus-minus", "",
         f"Ridge lambda by grouped 5-fold cross-validation per window: " + ", ".join(f"{e} {lams[e]:g}" for e in SEASONS)
         + f". Points per win (2016–25): {ppw:.1f}.", "",
         "## C2: box-score model (fitted 2018–22)", "",
         "| Group | Held-out player-seasons 2023–25 | Correlation with plus-minus |", "|---|---|---|",
         *[f"| {g} | {n} | {r:+.2f} |" for g, n, r in val_rows], "",
         "Stability, the box-score value in consecutive seasons (players with ≥ 200 snaps in both):", "",
         "| Group | Pairs | Year-to-year r |", "|---|---|---|", *[f"| {g} | {n} | {r:+.2f} |" for g, n, r in stab], "",
         "## Leaders, 2025 (points per game above replacement; WAR over the season)", ""]
    v25 = vals[vals["season"] == 2025]
    names = __import__("marketscope_football.ratings.qb", fromlist=["player_names"]).player_names()
    for grp in ("QB", "RB", "WR", "TE", "OL", "DL", "LB", "DB"):
        top = v25[(v25["group"] == grp) & (v25["plays"] >= MIN_PLAYS)].nlargest(5, "par_per_game")
        L.append(f"**{grp}:** " + "; ".join(f"{names.get(r.player, r.player)} {r.par_per_game:+.2f} ({r.war:+.1f} WAR)"
                                             for r in top.itertuples()) + ".")
    L += ["", "## Deviations recorded before computation", "",
          "- Point-in-time values for 2017–18 (training rows for the first test seasons) use the shorter windows that "
          "exist (2016; 2016–17), so every value uses only earlier seasons. Both models in C3 are fitted on 2017…s−1.",
          "- WPA plus-minus reuses the EPA window's cross-validated lambda.",
          "- Box-score exposure is snaps (available for 2026), not lineup plays.", ""]
    args.out.write_text("\n".join(L))
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main()
