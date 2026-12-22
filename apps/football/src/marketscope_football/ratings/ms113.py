"""MS-113 runner (design_ms113.py): player value 3.0, its validation and report.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms113 [--stage S]

MS-106's inputs (player games, reliability, role, plays) are identical by design and are read from MS-106's cache
when it exists. Stages cache their outputs under fixtures/model/local/ms113/ (engineering only: every choice is fixed
by the design before the first run). Needs Jack's Big Data Bowl download in fixtures/bdb/local/ (ADR-129).
Report: reports/ms113-player-value.md.
"""

from __future__ import annotations

import json
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106 as m6
from . import ms106_data as md
from . import ms106_fit as f6
from . import ms113_charted as ch
from . import ms113_fit as f13
from . import ms113_line as ln
from .design_ms106 import (CV_WINDOW, HALF_LIFE_SEASONS, HALF_LIVES, KAPPA_WEEK, KAPPAS, MIN_RANK_PLAYS, MODELS,
                           POINTS_PER_WIN, RELIABILITY_SEASONS, REGULARS, ROOKIE_PLAYS, SEED, SPM_FIT_FROM,
                           TEST_SEASONS, WINDOW)
from .design_ms106 import GROUPS as G6
from .design_ms113 import (CHARTED_FEATURES, GARBAGE_WEIGHT, GARBAGE_WP, MIN_BLOCK_SNAPS, MIN_EB_PLAYERS,
                           MIN_TE_PASS_SNAPS, NAMED, NAMED_LINES, SLOT_ORDER, ST_REGULAR_GAMES, TE_ROUTE_FEATURES,
                           Z_INTERVAL)

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms113-player-value.md"
CACHE = ROOT.parents[1] / "fixtures" / "model" / "local" / "ms113"
CACHE106 = m6.CACHE
LINEUP_SEASONS = m6.LINEUP_SEASONS
CURRENT = m6.CURRENT
PRO_BOWL = Path(__file__).resolve().parent / "pro_bowl_2016_2025.csv"
ESPN_LOCAL = ROOT.parents[1] / "fixtures" / "espn" / "local" / "win_rates.csv"


def _cache(name: str, build, source: Path = CACHE):
    path = source / f"{name}.pkl"
    if path.exists():
        with open(path, "rb") as fh:
            return pickle.load(fh)
    out = build()
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / f"{name}.pkl", "wb") as fh:
        pickle.dump(out, fh)
    return out


def _shared(name: str, build):
    """An MS-106 input, identical by design: MS-106's cached copy if present, else built and cached here."""
    return _cache(name, build, CACHE106 if (CACHE106 / f"{name}.pkl").exists() else CACHE)


# ---------- fits (E, F, G1, J4, J5) ----------

def weights(rows: pd.DataFrame, garbage: bool) -> np.ndarray | None:
    if not garbage:
        return None
    wp = rows["wp"].to_numpy(float)
    return np.where((wp < GARBAGE_WP) | (wp > 1 - GARBAGE_WP), GARBAGE_WEIGHT, 1.0)


def fit_model(dz: f6.Design, y: np.ndarray, lams: dict, mu: np.ndarray | None, w: np.ndarray | None) -> np.ndarray:
    """MS-106's ridge, with optional play weights (J5): rows scaled by sqrt(w)."""
    if w is None:
        return f6.fit(dz, y, lams, mu)
    s = np.sqrt(w)
    scaled = f6.Design(dz.X.multiply(s[:, None]).tocsr(), dz.keys, dz.classes, dz.games, dz.model)
    return f6.fit(scaled, y * s, lams, mu)


def charted_prior_values(charted: dict | None, cost: float, prior: dict) -> dict:
    """F3/H3: replace the box-score prior of PR offense columns for OL, TE and RB by the charted prior,
    delta (allowed-rate deviation, pressure probability) -> value per exposure -delta x cost."""
    if not charted:
        return prior
    out = dict(prior)
    for p, delta in charted.items():
        if np.isfinite(delta):
            out[("PR", "off", p)] = -delta * cost
    return out


def fit_set(d: pd.DataFrame, pos: dict, lams: dict, prior: dict | None, charted: dict | None = None,
            garbage: bool = False, sd: bool = False) -> pd.DataFrame:
    """All three models on plays `d` with MS-113's columns: per (model, kind, player) value per exposure, exposure,
    units kept (kinds uoff/udef, player "season:team"), and posterior SD of the value when sd."""
    cost = f6.pressure_cost(d)
    pri = charted_prior_values(charted, cost, prior or {}) if (prior or charted) else None
    frames = []
    for m in MODELS:
        rows = f6.model_rows(d, m).reset_index(drop=True)
        dz = f13.design(rows, m, pos)
        mu = f6.prior_vector(dz, pri, cost) if pri else None
        y = m6.target_of(m, rows)
        beta = fit_model(dz, y, lams[m]["lambdas"], mu, weights(rows, garbage))
        v = f6.coefficient_values(dz, beta, cost, keep_units=True)
        if sd:
            scale = cost if m == "PR" else 1.0
            v["sd"] = f13.posterior_sd(dz, y, beta, lams[m]["lambdas"], np.arange(dz.n_cols)) * scale
        frames.append(v)
    out = pd.concat(frames, ignore_index=True)
    out.attrs["cost"] = cost
    return out


def players_only(fitv: pd.DataFrame) -> pd.DataFrame:
    return fitv[~fitv["kind"].isin(["uoff", "udef"])]


def units_of(fitv: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    """G1 per team-season: protection, run, passing-scheme, pass-rush and run-defense unit points."""
    u = fitv[fitv["kind"].isin(["uoff", "udef"])].copy()
    u[["season", "team"]] = u["player"].str.split(":", expand=True)
    u["season"] = u["season"].astype(int)
    db = d[d["kind"] == "db"].groupby(["season", "off_team"]).size()
    runs = d[d["kind"] == "run"].groupby(["season", "off_team"]).size()
    db_against = d[d["kind"] == "db"].groupby(["season", "def_team"]).size()
    runs_against = d[d["kind"] == "run"].groupby(["season", "def_team"]).size()
    out = {}
    for (m, k), g in u.groupby(["model", "kind"]):
        key = pd.MultiIndex.from_arrays([g["season"], g["team"]])
        n = {("PR", "uoff"): db, ("PE", "uoff"): db, ("RU", "uoff"): runs, ("PR", "udef"): db_against,
             ("PE", "udef"): db_against, ("RU", "udef"): runs_against}[(m, k)]
        out[f"{m}:{k}"] = pd.Series(g["value"].to_numpy() * n.reindex(key).fillna(0).to_numpy(), index=key)
    t = pd.DataFrame(out)
    t.index.names = ["season", "team"]
    return t.rename(columns={"PR:uoff": "pr_points", "RU:uoff": "ru_points", "PE:uoff": "pass_scheme",
                             "PR:udef": "pass_rush", "RU:udef": "run_defense", "PE:udef": "coverage_unit"})


def lineup_values(fitv: pd.DataFrame, plays_n: pd.Series, pos: dict, pen_pp: pd.Series) -> pd.DataFrame:
    """MS-106's per-player values from a fit set (components per play), plus `sd` (per play) when present."""
    f = players_only(fitv)
    out = m6.lineup_values(f, plays_n, pos, pen_pp)
    if "sd" in f:
        var = (f["sd"] * f["exposure"]) ** 2
        tot = var.groupby(f["player"]).sum() ** 0.5
        out["sd"] = (tot.reindex(out.index) / out["plays"]).fillna(0.0)
    return out


# ---------- F, H, J6 charted inputs ----------

def penalty_counts(seasons: list[int]) -> pd.DataFrame:
    """Per (player, season): offensive holding and false-start counts (accepted penalties)."""
    from .player_data import penalty_players

    p = penalty_players(seasons)
    p["season"] = p["game_id"].str[:4].astype(int)
    p["holding"] = (p["penalty_type"] == "Offensive Holding").astype(float)
    p["false_start"] = (p["penalty_type"] == "False Start").astype(float)
    return p.groupby(["player", "season"])[["holding", "false_start"]].sum()


def unit_pressure(d: pd.DataFrame, pos: dict) -> pd.DataFrame:
    """Per (player, season) for OL/TE/RB: his team's pressure rate on dropbacks with him on and off the field."""
    db = d[(d["kind"] == "db") & d["was_pressure"].notna()]
    team = db.groupby(["season", "off_team"])["was_pressure"].agg(["sum", "size"])
    e = db[["season", "off_team", "off", "was_pressure"]].explode("off")
    e = e[e["off"].map(pos).isin(ch.BLOCKER_GROUPS)]
    on = e.groupby(["off", "season", "off_team"])["was_pressure"].agg(["sum", "size"])
    t = team.reindex(pd.MultiIndex.from_arrays([on.index.get_level_values(1), on.index.get_level_values(2)]))
    off_n = t["size"].to_numpy() - on["size"].to_numpy()
    out = pd.DataFrame({"unit_pressure_on": on["sum"] / on["size"],
                        "unit_pressure_off": np.where(off_n > 0, (t["sum"].to_numpy() - on["sum"].to_numpy())
                                                      / np.maximum(off_n, 1), np.nan)}, index=on.index)
    out = out.groupby(level=[0, 1]).mean()
    out.index.names = ["player", "season"]
    return out


def slot_share(d: pd.DataFrame, charts: dict, pos: dict, roster_pos: dict) -> pd.Series:
    """Per (player, season): share of his plays at LT or RT (E1 on every play)."""
    tack, tot = {}, {}
    for off, team, gid, s in zip(d["off"], d["off_team"], d["game_id"], d["season"]):
        ol = [p for p in off if pos.get(p) == "OL"]
        for p, sl in ln.assign_slots(ol, charts.get((gid, team), {}), roster_pos).items():
            tot[(p, s)] = tot.get((p, s), 0) + 1
            tack[(p, s)] = tack.get((p, s), 0) + (sl in ("LT", "RT"))
    idx = pd.MultiIndex.from_tuples(list(tot), names=["player", "season"])
    return pd.Series([tack[k] / tot[k] for k in tot], index=idx)


def charted_features(ss: pd.DataFrame, role: pd.DataFrame, pens: pd.DataFrame, unit: pd.DataFrame,
                     tackle: pd.Series) -> pd.DataFrame:
    """CHARTED_FEATURES per (player, season) for blockers; rates per snap or pass snap."""
    f = pd.DataFrame(index=ss.index)
    pc = pens.reindex(ss.index).fillna(0.0)
    f["holding_rate"] = pc["holding"] / ss["pass_snaps"].where(ss["pass_snaps"] > 0)
    f["false_start_rate"] = pc["false_start"] / ss["snaps"].where(ss["snaps"] > 0)
    f = f.join(unit, how="left").join(role, how="left")
    f["tackle"] = (tackle.reindex(f.index) > 0.5).astype(float).where(tackle.reindex(f.index).notna())
    return f.reindex(columns=list(CHARTED_FEATURES))


def te_route_features(ss: pd.DataFrame, feat: pd.DataFrame, role: pd.DataFrame, heavy: pd.Series,
                      weight: pd.Series) -> pd.DataFrame:
    f = pd.DataFrame(index=ss.index)
    f["run_snap_share"] = ss["run_snaps"] / ss["snaps"].where(ss["snaps"] > 0)
    f["snap_rate"] = ss["snaps"] / ss["team_plays"].where(ss["team_plays"] > 0)
    f["heavy_personnel_share"] = heavy.reindex(ss.index)
    f["weight"] = ss.index.get_level_values(0).map(weight)
    f = f.join(feat[[c for c in ("targets_per_pass_snap", "air_yards_per_pass_snap", "rec_epa_per_pass_snap")
                     if c in feat]], how="left").join(role[["log_draft_pick"]], how="left")
    return f.reindex(columns=list(TE_ROUTE_FEATURES))


def heavy_share(seasons: list[int], pos: dict) -> pd.Series:
    """Per (player, season) for TEs: share of his snaps in personnel with 2+ TEs or a fullback (participation)."""
    import nflreadpy as nfl

    rows = []
    for s in seasons:
        p = nfl.load_participation([s]).select("offense_personnel", "offense_players").to_pandas()
        heavy = p["offense_personnel"].fillna("").str.contains(r"[2-9] TE|1 FB|2 FB", regex=True)
        e = pd.DataFrame({"players": p["offense_players"].fillna("").str.split(";"), "heavy": heavy}).explode("players")
        e = e[e["players"].map(pos) == "TE"]
        g = e.groupby("players")["heavy"].mean()
        rows.append(pd.DataFrame({"player": g.index, "season": s, "share": g.to_numpy()}))
    x = pd.concat(rows, ignore_index=True)
    return x.set_index(["player", "season"])["share"]


# ---------- I special teams ----------

def st_events(seasons: list[int]) -> pd.DataFrame:
    """Per kicking play: game_id, player, season, role (K, P, RET), points (K: field-goal points over expected from
    MS-066's make-by-distance model, extra points made minus the season's rate; P: punt EPA for the punting side;
    RET: return EPA for the receiving side), each centered on the season's mean for its role."""
    from ..pbp import load_season
    from .ms066 import fg_poe
    from .player_data import special_teams

    st = special_teams(seasons)
    epa = pd.concat([load_season(s).select("game_id", "play_id", "epa").to_pandas() for s in seasons])
    st = st.merge(epa, on=["game_id", "play_id"], how="left")
    st["season"] = st["game_id"].str[:4].astype(int)
    fg = fg_poe(seasons)
    rows = [pd.DataFrame({"game_id": fg["game_id"], "player": fg["player"], "role": "K", "points": fg["poe"]})]
    xp = st[st["play_type"] == "extra_point"].dropna(subset=["kicker_player_id"])
    made = (xp["extra_point_result"] == "good").astype(float)
    rows.append(pd.DataFrame({"game_id": xp["game_id"], "player": xp["kicker_player_id"], "role": "K",
                              "points": made - made.groupby(xp["season"]).transform("mean")}))
    pu = st[(st["play_type"] == "punt") & st["epa"].notna()].dropna(subset=["punter_player_id"])
    rows.append(pd.DataFrame({"game_id": pu["game_id"], "player": pu["punter_player_id"], "role": "P",
                              "points": pu["epa"]}))
    for col, typ in (("kickoff_returner_player_id", "kickoff"), ("punt_returner_player_id", "punt")):
        r = st[(st["play_type"] == typ) & st[col].notna() & st["epa"].notna()]
        rows.append(pd.DataFrame({"game_id": r["game_id"], "player": r[col], "role": "RET", "points": -r["epa"]}))
    ev = pd.concat(rows, ignore_index=True)
    ev["season"] = ev["game_id"].str[:4].astype(int)
    ev["points"] -= ev.groupby(["season", "role"])["points"].transform("mean")
    return ev


def st_values(ev: pd.DataFrame, rel_seasons=RELIABILITY_SEASONS) -> pd.DataFrame:
    """Per (player, season, role): attempts, games, raw points, and points shrunk by the role's split-half
    reliability (B2's rule; points are centered, so shrunk = raw x n / (n + k), k = attempts at which reliability is
    one half, from rel_seasons; no reliability -> 0)."""
    e = ev.sort_values("game_id").copy()
    e["half"] = e.groupby(["player", "season", "role"]).cumcount() % 2
    out = e.groupby(["player", "season", "role"]).agg(raw=("points", "sum"), attempts=("points", "size"),
                                                      games=("game_id", "nunique"))
    ks = {}
    for role, g in e[e["season"].isin(rel_seasons)].groupby("role"):
        h = g.groupby(["player", "season", "half"])["points"].mean().unstack("half").dropna()
        n = g.groupby(["player", "season"]).size().reindex(h.index)
        r = float(np.corrcoef(h[0], h[1])[0, 1]) if len(h) > 10 else 0.0
        rel = 2 * r / (1 + r) if r > 0 else 0.0
        ks[role] = float(n.mean()) * (1 - rel) / rel if rel > 0 else np.inf
    k = out.index.get_level_values("role").map(ks).to_numpy(float)
    n = out["attempts"].to_numpy(float)
    out["points"] = np.where(np.isfinite(k), out["raw"].to_numpy() * n / (n + np.where(np.isfinite(k), k, 0)), 0.0)
    out.attrs["k"] = ks
    return out


# ---------- validation helpers ----------

def panel(pos: dict) -> pd.DataFrame:
    """R4: All-Pro (first or second team) or Pro Bowl (starter or reserve) player-seasons; `all_pro` flags the
    former."""
    ap = pd.read_csv(m6.ALL_PRO, comment="#")
    pb = pd.read_csv(PRO_BOWL, comment="#")
    pb = pb[pb["selection"].isin(["starter", "reserve"])]
    a = pd.DataFrame({"player": ap["gsis_id"], "season": ap["season"], "all_pro": True})
    b = pd.DataFrame({"player": pb["gsis_id"], "season": pb["season"], "all_pro": False})
    x = pd.concat([a, b]).groupby(["player", "season"], as_index=False)["all_pro"].max()
    x["group"] = x["player"].map(pos)
    return x


def percentile(df: pd.DataFrame) -> pd.Series:
    k = df[df["plays"] >= MIN_RANK_PLAYS].copy()
    k["pct"] = k.groupby(["season", "group"])["war"].rank(pct=True)
    return k.set_index(["player", "season"])["pct"]


def y2y(df: pd.DataFrame, groups) -> dict:
    out = {}
    k = df[df["plays"] >= MIN_RANK_PLAYS].set_index(["player", "season"])
    for g in groups:
        a = k[k["group"] == g]["per_play"]
        prev = a.copy()
        prev.index = pd.MultiIndex.from_arrays([prev.index.get_level_values(0), prev.index.get_level_values(1) + 1])
        j = pd.concat([a.rename("now"), prev.rename("prev")], axis=1).dropna()
        out[g] = float(j["now"].corr(j["prev"])) if len(j) > 10 else np.nan
    return out


def boot_ci(x: np.ndarray, seed: int = SEED, n: int = 2000) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    b = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(n)]
    return float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


def spearman(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a, b], axis=1).dropna()
    return float(j.iloc[:, 0].rank().corr(j.iloc[:, 1].rank())) if len(j) > 5 else np.nan


# ---------- pipeline ----------

def prior_dict(models: dict, feat: pd.DataFrame, role: pd.DataFrame, kept: dict, season: int) -> dict:
    """MS-106's priors plus the directional classes (B3's rule applied to RU:dir:OL and RU:dir:TE)."""
    out = m6.prior_dict(models, feat, role, kept, season)
    if season not in feat.index.get_level_values(1):
        return out
    f = feat.xs(season, level="season", drop_level=False)
    for g in ("OL", "TE"):
        rows = f[f["group"] == g]
        if rows.empty or ("RU", "dir", g) not in models:
            continue
        X = m6.spm_matrix(rows.drop(columns=["group"]), role, g, kept)
        v = m6.predict_spm(models, X, ("RU", "dir", g))
        out.update({("RU", "dir", p): float(x) for (p, _), x in zip(X.index, v) if np.isfinite(x)})
    return out


def charted_deltas(model: dict, X: pd.DataFrame, mean_rate: float, route: pd.Series | None = None) -> pd.Series:
    """Charted prior per (player, season): predicted allowed rate minus the group mean; TEs x (1 - route rate)."""
    d = ch.predict(model, X) - mean_rate
    if route is not None:
        d = d * (1 - route.reindex(d.index).fillna(route.mean() if len(route) else 0.5))
    return d


def by_season(delta: pd.Series) -> dict:
    out: dict = {}
    for (p, s), x in delta.items():
        out.setdefault(int(s), {})[p] = float(x)
    return out


def merge_charted(*parts: dict) -> dict:
    out: dict = {}
    for part in parts:
        for s, v in part.items():
            out.setdefault(s, {}).update(v)
    return out


def main() -> None:  # noqa: C901 (one pre-registered pipeline, kept in order)
    import copy

    import nflreadpy as nfl

    from ..eval.run_benchmarks import prepare
    from ..pbp import load_season
    from .ms067b import player_game_plays
    from .player_data import (bdb_2021_blocking, bdb_2022_player_play, depth_slots, pbp_direction,
                              snap_counts)
    from .player_value import controls, player_positions
    from .qb import player_names

    stage = sys.argv[sys.argv.index("--stage") + 1] if "--stage" in sys.argv else "all"
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    games, _, _ = prepare()
    pos, names = player_positions(), player_names()
    wk = games.set_index("game_id")["week"]
    seasons = list(range(2016, CURRENT + 1))

    def build_pg():
        pg = md.add_derived(md.player_games(list(range(2013, CURRENT + 1)), games), pos)
        pg = pg[pg["group"].isin(G6)].copy()
        pg["week"] = pg["game_id"].map(wk)
        return pg.reset_index(drop=True)

    pg = _shared("player_games", build_pg)
    rel = _shared("reliability", lambda: md.reliability(pg, RELIABILITY_SEASONS))
    kept = {g: list(v) for g, v in md.kept_features(rel).items()}
    ss = m6.season_sums(pg, ["player", "season"])
    feat = md.shrunk_features(ss, rel).join(ss[["group"]])
    role = _shared("role", lambda: md.role_features(pg, seasons, set(pg.loc[pg["season"] >= 2016, "player"])))
    d0 = _shared("plays", lambda: md.plays(LINEUP_SEASONS))
    players = nfl.load_players().select("gsis_id", "position", "weight").drop_nulls("gsis_id").to_pandas() \
        .set_index("gsis_id")
    roster_pos = players["position"].to_dict()
    g16 = games[games["season"] >= 2016]
    charts = _cache("charts", lambda: ln.chart_lookup(depth_slots(seasons), g16))
    d = _cache("plays_dir", lambda: ln.add_direction(d0, pbp_direction(LINEUP_SEASONS), charts, pos, roster_pos))
    runs_with_dir = (d["kind"] == "run") & d["dir"].map(bool)
    print(f"designed runs with direction: {runs_with_dir.sum()} of {(d['kind'] == 'run').sum()}", flush=True)

    # ---------- E4 penalties ----------
    def choose():
        out = {}
        for m in MODELS:
            rows = f6.model_rows(d[d["season"].isin(CV_WINDOW)], m).reset_index(drop=True)
            dz = f13.design(rows, m, pos)
            lams, trace = f6.cv_penalties(dz, m6.target_of(m, rows), order=f13.class_order(m))
            out[m] = {"lambdas": lams, "trace": {c: {str(k): v for k, v in t.items()} for c, t in trace.items()}}
            print(f"penalties {m}: {lams}", flush=True)
        return out

    pens_cv = _cache("penalties", choose)
    if stage == "penalties":
        return

    # ---------- F charted protection, H routes, J6 coverage ----------
    b21, b22 = bdb_2021_blocking(), bdb_2022_player_play()
    rates = ch.split_rates(ch.blocking_labels(b21, b22, pos))
    rows = f6.model_rows(d[d["season"].isin(CV_WINDOW)], "PR").reset_index(drop=True)
    dz = f13.design(rows, "PR", pos)
    y = m6.target_of("PR", rows)
    resid = y - dz.X @ f6.fit(dz, y, pens_cv["PR"]["lambdas"])
    sigma2 = float(resid.var())
    pens = copy.deepcopy(pens_cv)
    eb = {}
    for g in ("OL", "TE"):
        r = rates[(rates["group"] == g) & (rates["n"] >= MIN_BLOCK_SNAPS)]
        if len(r) < MIN_EB_PLAYERS:
            eb[g] = {"players": len(r), "applied": False}
            continue
        rl, tau2, lam = f13.eb_penalty(r[["a", "b", "n"]], sigma2)
        applied = bool(np.isfinite(lam))
        eb[g] = {"players": len(r), "reliability": rl, "tau2": tau2, "lambda": lam, "cv_lambda":
                 pens_cv["PR"]["lambdas"].get(f"PR:off:{g}"), "applied": applied}
        if applied:
            pens["PR"]["lambdas"][f"PR:off:{g}"] = lam
    print("F2:", eb, flush=True)
    # F3's target: each rate shrunk by its group's F2 reliability (OL's for a group too small to measure).
    rel_ol = eb["OL"].get("reliability", 0.0)
    for g in ch.BLOCKER_GROUPS:
        sel = rates["group"] == g
        rel_g = eb.get(g, {}).get("reliability", rel_ol)
        rates.loc[sel, "shrunk"] = ch.shrink(rates.loc[sel, "rate"], rates.loc[sel, "n"], rel_g)

    unit = _cache("unit_pressure", lambda: unit_pressure(d, pos))
    tackle = _cache("tackle_share", lambda: slot_share(d, charts, pos, roster_pos))
    cf = charted_features(ss, role, penalty_counts(seasons), unit, tackle)
    heavy = _cache("heavy_share", lambda: heavy_share(LINEUP_SEASONS, pos))
    tf = te_route_features(ss, feat, role, heavy, players["weight"])
    dropbacks = d[d["kind"] == "db"][["game_id", "play_id", "target", "epa"]]
    rl_te = ch.route_labels(b22, dropbacks, pos)
    rl_te = rl_te[rl_te["snaps"] >= MIN_TE_PASS_SNAPS]
    te_y = rl_te["routes"] / rl_te["snaps"]
    Xte = tf.reindex(pd.MultiIndex.from_arrays([rl_te.index, np.full(len(rl_te), 2022)]))
    Xte.index = rl_te.index
    route_model = ch.ridge(Xte, te_y, rl_te["snaps"])
    route_loo = ch.loo_corr(Xte, te_y, rl_te["snaps"])
    te_rows = tf[ss["group"].reindex(tf.index) == "TE"]
    r_hat = ch.route_rate(route_model, te_rows)

    def charted_models(r: pd.DataFrame, with_edition: bool) -> dict:
        idx = pd.MultiIndex.from_arrays([r["player"], r["edition"]])
        X = cf.reindex(idx).reset_index(drop=True)
        if with_edition:
            X["edition_2022"] = (r["edition"].to_numpy() == 2022).astype(float)
        X.index = r.index
        return ch.ridge(X, r["shrunk"], r["n"])

    def apply(model: dict, group_rows: pd.Index, mean_rate: float, route=None) -> pd.Series:
        X = cf.reindex(group_rows)
        if "edition_2022" in model["cols"]:
            X = X.assign(edition_2022=0.5)
        return charted_deltas(model, X, mean_rate, route)

    ol_r = rates[(rates["group"] == "OL") & (rates["n"] >= MIN_BLOCK_SNAPS)]
    bk_r = rates[rates["group"].isin(["TE", "RB"]) & (rates["n"] >= MIN_BLOCK_SNAPS / 2)]
    mean_ol = float(np.average(ol_r["shrunk"], weights=ol_r["n"]))
    mean_bk = float(np.average(bk_r["shrunk"], weights=bk_r["n"])) if len(bk_r) else 0.0
    ol_rows = ss.index[ss["group"] == "OL"]
    te_idx, rb_idx = ss.index[ss["group"] == "TE"], ss.index[ss["group"] == "RB"]
    charted = merge_charted(by_season(apply(charted_models(ol_r, True), ol_rows, mean_ol)),
                            by_season(apply(charted_models(bk_r, True), te_idx, mean_bk, r_hat)) if len(bk_r) else {},
                            by_season(apply(charted_models(bk_r, True), rb_idx, mean_bk)) if len(bk_r) else {})
    # F4: each edition's season from the other edition's model.
    charted_x = {}
    for e in (2021, 2022):
        m_other = charted_models(ol_r[ol_r["edition"] != e], False)
        rows_e = ol_rows[ol_rows.get_level_values(1) == e]
        charted_x[e] = by_season(apply(m_other, rows_e, mean_ol)).get(e, {})
    cov = ch.coverage_labels(b22, dropbacks).assign(edition=2022)
    cov["group"] = cov["player"].map(pos)
    cov_r = ch.split_rates(cov[cov["group"].isin(["LB", "DB"])])
    cov_rel = f13.eb_penalty(cov_r[["a", "b", "n"]].dropna(), 1.0)[0] if len(cov_r) > 10 else 0.0
    if cov_rel > 0:
        shr = ch.shrink(cov_r["rate"], cov_r["n"], cov_rel)
        cc = pd.Series(shr.to_numpy(), index=pd.MultiIndex.from_arrays([cov_r["player"], cov_r["edition"]]))
        feat["charted_coverage"] = cc.reindex(feat.index)
        feat["has_charted_coverage"] = feat["charted_coverage"].notna().astype(float)
        for g in ("LB", "DB"):
            kept[g] = kept[g] + ["charted_coverage", "has_charted_coverage"]
    print(f"route model LOO r {route_loo:.3f}; coverage reliability {cov_rel:.3f}", flush=True)
    share_pr = ch.ol_pressure_share(b21, b22, pos)
    wsum = {"OL": 0.0, "all": 0.0}
    for w in d.loc[runs_with_dir, "dir"]:
        for p, x in w.items():
            wsum["all"] += x
            wsum["OL"] += x if pos.get(p) == "OL" else 0.0
    share_ru = wsum["OL"] / wsum["all"]
    print(f"G2 line shares: protection {share_pr:.3f}, run {share_ru:.3f}", flush=True)

    # ---------- stage 1 and the box-score model ----------
    def window(e):
        return d[(d["season"] > e - WINDOW) & (d["season"] <= e)]

    def stage1():
        out = []
        for e in range(SPM_FIT_FROM, LINEUP_SEASONS[-1] + 1):
            f = fit_set(window(e), pos, pens, None)
            out.append(players_only(f).assign(season=e))
            print(f"stage 1 window ending {e}: cost {f.attrs['cost']:.3f}", flush=True)
        return pd.concat(out, ignore_index=True)

    targets = _cache("stage1", stage1)
    spm = _cache("spm", lambda: {s: m6.fit_spm(targets, feat.drop(columns=["group"]), role, pos, kept,
                                               list(range(SPM_FIT_FROM, s)) if s > SPM_FIT_FROM
                                               else [SPM_FIT_FROM, SPM_FIT_FROM + 1])
                                 for s in seasons})

    def pen_pp(sums: pd.DataFrame) -> pd.Series:
        _, r = m6.penalty_rates(sums, rel)
        mm = m6.penalty_rates(sums, rel)[0]
        x = r - sums["group"].map(mm)
        return x.droplevel("season") if "season" in sums.index.names else x

    def season_fit(s: int, ds: pd.DataFrame, chart_s: dict | None, garbage=False, sd=False):
        prior = prior_dict(spm[s], feat, role, kept, s)
        f = fit_set(ds, pos, pens, prior, chart_s, garbage, sd)
        sums_s = ss.xs(s, level="season", drop_level=False)
        v = lineup_values(f, m6.plays_on_field(ds, pos), pos, pen_pp(sums_s))
        v["games"] = ss["games"].xs(s, level="season").reindex(v.index)
        return v, f

    def season_values():
        out, units, fits = {}, {}, {}
        for s in LINEUP_SEASONS:
            ds = d[d["season"] == s]
            v, f = season_fit(s, ds, charted.get(s), sd=True)
            out[s], units[s] = v, units_of(f, ds)
            fits[s] = players_only(f)[["model", "kind", "player", "value", "exposure"]]
            print(f"season values {s}: {len(v)} players", flush=True)
        return out, units, fits

    sv, units, sfits = _cache("season_values", season_values)

    def window_values(garbage=False):
        out = {}
        for e in range(SPM_FIT_FROM, LINEUP_SEASONS[-1] + 1):
            dw = window(e)
            prior = prior_dict(spm[e + 1], feat, role, kept, e)
            f = fit_set(dw, pos, pens, prior, charted.get(e), garbage)
            wsums = m6.season_sums(pg[(pg["season"] > e - WINDOW) & (pg["season"] <= e)], ["player"])
            out[e] = lineup_values(f, m6.plays_on_field(dw, pos), pos, pen_pp(wsums))
            print(f"window values ending {e}: {len(out[e])} players", flush=True)
        return out

    wv = _cache("window_values", window_values)

    def rest_values():  # J1: the season's games after KAPPA_WEEK
        out = {}
        for s in LINEUP_SEASONS:
            ds = d[(d["season"] == s) & (d["week"] > KAPPA_WEEK)]
            out[s] = season_fit(s, ds, charted.get(s))[0]
        return out

    sv_rest = _cache("rest_values", rest_values)

    def cross_fitted():  # F4 seasons for O2, MS-113 and MS-106 side by side
        with open(CACHE106 / "penalties.pkl", "rb") as fh:
            pens6 = pickle.load(fh)
        with open(CACHE106 / "spm.pkl", "rb") as fh:
            spm6 = pickle.load(fh)
        out = {}
        for e in (2021, 2022):
            ds = d[d["season"] == e]
            _, f = season_fit(e, ds, merge_charted(charted, {e: charted_x[e]}).get(e))
            f6v = m6.fit_set(d0[d0["season"] == e], pos, pens6, m6.prior_dict(spm6[e], feat, role, kept, e))
            pick = lambda x: x[(x["model"] == "PR") & (x["kind"] == "off")].set_index("player")["value"]  # noqa: E731
            out[e] = pd.DataFrame({"ms113": pick(f), "ms106": pick(f6v)})
        return out

    xfit = _cache("cross_fitted", cross_fitted)
    if stage == "fits":
        return

    # ---------- I special teams ----------
    ev = _cache("st_events", lambda: st_events(seasons))
    stv = st_values(ev)
    st_season = stv.reset_index()
    kp = st_season[st_season["role"].isin(["K", "P"])]
    rep_kp = {}
    for role_ in ("K", "P"):
        r = kp[(kp["role"] == role_) & (kp["games"] < ST_REGULAR_GAMES) & (kp["season"] < CURRENT)]
        rep_kp[role_] = float(r["points"].sum() / r["attempts"].sum()) if r["attempts"].sum() else 0.0
    ret_points = st_season[st_season["role"] == "RET"].set_index(["player", "season"])["points"]

    # ---------- replacement, line allocation, season table ----------
    pgp = player_game_plays(d, pos)
    rep_season = m6.pooled_replacement(pgp, {s: v["per_play"].to_dict() for s, v in sv.items()})
    team_snaps = pg[pg["snaps"] > 0].groupby(["player", "season", "team"])["snaps"].sum().reset_index()
    alloc_rows, lines = [], []
    for s, v in sv.items():
        ol = v[v["group"] == "OL"]
        ts = team_snaps[(team_snaps["season"] == s) & team_snaps["player"].isin(ol.index)].copy()
        ts["share"] = ts["snaps"] / ts.groupby("player")["snaps"].transform("sum")
        ts["points"] = ts["player"].map(ol["per_play"] * ol["plays"]) * ts["share"]
        u = units[s][["pr_points", "ru_points"]].fillna(0.0)
        o = f13.line_values(u, ts[["season", "team", "player", "points", "snaps"]], share_pr, share_ru)
        alloc_rows.append(o)
        lines.append(o.attrs["lines"].join(units[s], how="outer"))
    alloc = pd.concat(alloc_rows, ignore_index=True)
    lines = pd.concat(lines)
    allocated = alloc.groupby(["player", "season"])["allocated"].sum()

    def season_table(include_allocation: bool) -> pd.DataFrame:
        rows = []
        for s, v in sv.items():
            x = v.copy()
            x["season"] = s
            x["ST"] = ret_points.reindex(pd.MultiIndex.from_arrays([x.index, np.full(len(x), s)])).fillna(0.0) \
                .to_numpy() / x["plays"]
            x["per_play_ind"] = x["per_play"]
            if include_allocation:
                al = allocated.reindex(pd.MultiIndex.from_arrays([x.index, np.full(len(x), s)])).fillna(0.0)
                x["LINE"] = al.to_numpy() / x["plays"]
            else:
                x["LINE"] = 0.0
            x["per_play"] = x["per_play_ind"] + x["ST"] + x["LINE"]
            x["war"] = (x["per_play"] - x["group"].map(rep_season)) * x["plays"] / POINTS_PER_WIN
            rows.append(x.reset_index().rename(columns={"index": "player"}))
        t = pd.concat(rows, ignore_index=True)
        k = kp[kp["season"] < CURRENT].copy()
        k = pd.DataFrame({"player": k["player"], "season": k["season"], "group": k["role"], "plays": k["attempts"],
                          "games": k["games"], "per_play": k["points"] / k["attempts"], "ST": k["points"] / k["attempts"],
                          "war": (k["points"] - k["role"].map(rep_kp) * k["attempts"]) / POINTS_PER_WIN})
        return pd.concat([t, k], ignore_index=True)

    new_full, new_ind = season_table(True), season_table(False)
    print("season replacement:", {g: round(x, 4) for g, x in rep_season.items()}, rep_kp, flush=True)

    # ---------- 2026 season to date: box scores, E5 direction, units ----------
    s26 = ss.xs(CURRENT, level="season", drop_level=False)
    m26, r26 = m6.penalty_rates(s26, rel)
    b26 = m6.box_values(spm[CURRENT], s26, feat.drop(columns=["group"]), role, kept, (m26, r26)).droplevel("season")
    b26["plays"] = s26["snaps"].droplevel("season")
    b26["games"] = s26["games"].droplevel("season")
    b26["group"] = s26["group"].droplevel("season")
    import polars as pl

    pbp26 = load_season(CURRENT).filter(
        (pl.col("rush") == 1) & (pl.col("qb_dropback") == 0) & (pl.col("play_type") == "run")
        & pl.col("epa").is_not_null() & pl.col("down").is_not_null()).select(
        "game_id", "play_id", "posteam", "defteam", "home_team", "epa", "down", "ydstogo", "yardline_100",
        "wp").to_pandas()
    e5 = {}
    if pbp26 is not None and len(pbp26):
        from .player_data import _fr
        dirn = pbp_direction([CURRENT])
        r26 = pbp26.merge(dirn[["game_id", "play_id", "run_location", "run_gap"]], on=["game_id", "play_id"])
        r26["off_team"], r26["def_team"] = r26["posteam"].map(_fr), r26["defteam"].map(_fr)
        r26["home"] = (r26["posteam"] == r26["home_team"]).astype(float)
        sn = snap_counts([CURRENT])
        sn = sn.assign(share=sn["offense_snaps"] / sn.groupby(["game_id", "team"])["offense_snaps"].transform("max"))
        r26 = ln.game_level_runs(r26, charts, sn, pos, roster_pos)
        import scipy.sparse as sp
        idx, keys, cls, rr, cc, vv = {}, [], [], [], [], []
        for i, (w, ot, dt_) in enumerate(zip(r26["dir"], r26["off_team"], r26["def_team"])):
            for k_, x in list(w.items()) + [(f"uoff:{ot}", 1.0), (f"udef:{dt_}", 1.0)]:
                if k_ not in idx:
                    idx[k_] = len(keys)
                    keys.append(k_)
                    cls.append("RU:unit" if k_.startswith("u") else f"RU:dir:{pos.get(k_)}")
                rr.append(i)
                cc.append(idx[k_])
                vv.append(x)
        P = sp.csr_matrix((vv, (rr, cc)), shape=(len(r26), len(keys)))
        C = controls(r26.assign(shotgun=0))
        X = sp.hstack([P, sp.csr_matrix(C)]).tocsr()
        lam = np.array([pens["RU"]["lambdas"].get(c, 3000.0) for c in cls] + [1e-6] * C.shape[1])
        beta = f6.solve((X.T @ X).toarray(), X.T @ r26["epa"].to_numpy(float), lam)
        expo = np.asarray(P.sum(axis=0)).ravel()
        for j, k_ in enumerate(keys):
            e5[k_] = (float(beta[j]), float(expo[j]))
    dir26 = pd.Series({p: b * x for p, (b, x) in e5.items() if not p.startswith("u")})
    run_unit26 = pd.Series({p[5:]: b for p, (b, _) in e5.items() if p.startswith("uoff:")})
    b26["RU:dir"] = dir26.reindex(b26.index).fillna(0.0) / b26["plays"].where(b26["plays"] > 0)
    b26["per_play"] = b26["per_play"] + b26["RU:dir"].fillna(0.0)
    ret26 = ret_points.xs(CURRENT, level="season") if CURRENT in ret_points.index.get_level_values(1) else \
        pd.Series(dtype=float)
    b26["ST"] = ret26.reindex(b26.index).fillna(0.0) / b26["plays"].where(b26["plays"] > 0)
    b26["per_play"] = b26["per_play"] + b26["ST"].fillna(0.0)
    resid_sd = {}
    for g in G6:
        a = sv[2025][sv[2025]["group"] == g]
        a = a[a["plays"] >= MIN_RANK_PLAYS]
        s25 = ss.xs(2025, level="season", drop_level=False)
        bb = m6.box_values(spm[2025], s25, feat.drop(columns=["group"]), role, kept, m6.penalty_rates(s25, rel)) \
            .droplevel("season")["per_play"].reindex(a.index)
        resid_sd[g] = float((a["per_play"] - bb).std()) if len(a) > 5 else np.nan
    b26["sd"] = b26["group"].map(resid_sd) * np.sqrt(MIN_RANK_PLAYS / b26["plays"].clip(lower=MIN_RANK_PLAYS / 4))
    b26["war"] = (b26["per_play"] - b26["group"].map(rep_season)) * b26["plays"] / POINTS_PER_WIN
    k26 = kp[kp["season"] == CURRENT]
    k26 = pd.DataFrame({"group": k26["role"].to_numpy(), "plays": k26["attempts"].to_numpy(),
                        "games": k26["games"].to_numpy(), "per_play": (k26["points"] / k26["attempts"]).to_numpy(),
                        "war": ((k26["points"] - k26["role"].map(rep_kp) * k26["attempts"]) / POINTS_PER_WIN)
                        .to_numpy()}, index=k26["player"].to_numpy())
    b26_all = pd.concat([b26, k26])

    # ---------- C2 forecast quality (MS-106's procedure, J1 kappa) ----------
    pgc = pg[(pg["season"] >= 2019)].sort_values(["kickoff"]).copy()
    num = [c for c in pgc.columns if pgc[c].dtype.kind in "fi" and c not in ("season", "week")]
    cum = pgc.groupby(["player", "season"])[num].cumsum() - pgc[num]
    cum["group"] = pgc["group"]
    cum_feat = md.shrunk_features(cum, rel)
    if "charted_coverage" in feat:
        cc_rows = feat["charted_coverage"].reindex(pd.MultiIndex.from_arrays([pgc["player"], pgc["season"]]))
        cum_feat["charted_coverage"] = cc_rows.to_numpy()
        cum_feat["has_charted_coverage"] = cc_rows.notna().astype(float).to_numpy()
    role_rows = role.reindex(pd.MultiIndex.from_arrays([pgc["player"], pgc["season"]]))
    role_rows.index = pgc.index
    cur = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        rows_ = pgc["season"] == s
        mm, rr_ = m6.penalty_rates(cum.loc[rows_], rel)
        bv = m6.box_values(spm[s], cum.loc[rows_], cum_feat.loc[rows_], role_rows.loc[rows_], kept, (mm, rr_))
        cur.loc[rows_] = bv["per_play"]
    n_c = cum["snaps"]
    pen_m, _ = m6.penalty_rates(ss, rel)
    share = {}
    hist = ss[ss.index.get_level_values("season").isin(LINEUP_SEASONS)]
    for g in G6:
        h = hist[hist["group"] == g]
        tot = h["snaps"].sum()
        share[g] = {c: float(h[c].sum() / tot) for c in ("pass_snaps", "run_snaps", "targets", "carries")}
    prior = pd.Series(np.nan, index=pgc.index)
    n_w = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        rows_ = pgc.index[pgc["season"] == s]
        w = wv.get(s - 1)
        if w is not None:
            prior.loc[rows_] = pgc.loc[rows_, "player"].map(w["per_play"]).to_numpy()
            n_w.loc[rows_] = pgc.loc[rows_, "player"].map(w["plays"]).to_numpy()
        miss = rows_[prior.loc[rows_].isna().to_numpy()]
        if len(miss):
            pseudo = pd.DataFrame(index=miss)
            pseudo["group"] = pgc.loc[miss, "group"]
            pseudo["snaps"] = 1000.0
            for c in ("pass_snaps", "run_snaps", "targets", "carries"):
                pseudo[c] = [share[g][c] * 1000.0 for g in pseudo["group"]]
            pseudo["pen_epa"] = [pen_m.get(g, 0.0) * 1000.0 for g in pseudo["group"]]
            mm, rr_ = m6.penalty_rates(pseudo, rel)
            bv = m6.box_values(spm[s], pseudo, cum_feat.loc[miss], role_rows.loc[miss], kept, (mm, rr_),
                               only_role=True)
            prior.loc[miss] = bv["per_play"].to_numpy()
            n_w.loc[miss] = ROOKIE_PLAYS

    def q_of(kappa):
        a = kappa * n_w
        return (a * prior + n_c * cur.fillna(0.0)) / (a + n_c).where(lambda x: x > 0)

    first10 = pgc[pgc["week"] > KAPPA_WEEK].sort_values("kickoff").drop_duplicates(["player", "season"])
    kappa = {2019: dict.fromkeys(G6, 1.0)}
    errs = {k: q_of(k) for k in KAPPAS}
    for s in range(2020, CURRENT + 1):
        kappa[s] = {}
        for g in G6:
            best, best_e = 1.0, None
            for k in KAPPAS:
                e = 0.0
                for t in range(2019, s):
                    if t not in sv_rest:
                        continue
                    r = first10[(first10["season"] == t) & (first10["group"] == g)]
                    c1 = r["player"].map(sv_rest[t]["per_play"])
                    pl_ = r["player"].map(sv_rest[t]["plays"])
                    ok = c1.notna() & errs[k].loc[r.index].notna()
                    e += float((pl_[ok] * (errs[k].loc[r.index][ok] - c1[ok]) ** 2).sum())
                if best_e is None or e < best_e:
                    best, best_e = k, e
            kappa[s][g] = best
    q = pd.Series(np.nan, index=pgc.index)
    for s in sorted(pgc["season"].unique()):
        for g in G6:
            rows_ = (pgc["season"] == s) & (pgc["group"] == g)
            q[rows_] = errs[kappa[s][g]][rows_]
    pgc["q"] = q.fillna(prior)
    print("kappa:", kappa, flush=True)

    pgp2 = pgp[pgp["season"] >= 2019]
    qmap = {(gid, p): x for gid, p, x in zip(pgc["game_id"], pgc["player"], pgc["q"])}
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

    hl_rows = pg[(pg["season"].isin(HALF_LIFE_SEASONS)) & (pg["snaps"] > 0)]
    r5 = {}
    for h in HALF_LIVES:
        e = m6.ewma_plays(pg[pg["season"].isin([s - 1 for s in HALF_LIFE_SEASONS] + list(HALF_LIFE_SEASONS))], h)
        e = e.reindex(hl_rows.index)
        ok = e.notna()
        r5[h] = float((e[ok] - hl_rows.loc[ok[ok].index, "snaps"]).abs().mean())
    half_life = min(r5, key=r5.get)

    # ---------- R1 team reconstruction against MS-106 ----------
    old_q = pd.read_parquet(CACHE106 / "forecast_q.parquet").set_index(["game_id", "player"])["q"]
    pgc["q_old"] = old_q.reindex(pd.MultiIndex.from_arrays([pgc["game_id"], pgc["player"]])).to_numpy()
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
        r1_rows.append(row)
    r1 = pd.concat(r1_rows, ignore_index=True)
    r1["delta"] = r1["err_q"] - r1["err_q_old"]
    r1_delta, r1_ci = float(r1["delta"].mean()), m6.season_block_ci(r1, "delta")
    coefs = pd.DataFrame(coefs)
    calib = coefs[(coefs["values"] == "q") & (coefs["season"] == CURRENT)]
    calib = (float(calib["b"].iat[0]), float(-calib["c"].iat[0])) if len(calib) else (1.0, 1.0)

    # ---------- R3, R4, O1, O2 ----------
    old_season = pd.read_parquet(CACHE106 / "season_values.parquet")
    groups = G6 + ("K", "P")
    r3_new, r3_old = y2y(new_full, groups), y2y(old_season, G6)
    o1_new, o1_alloc = y2y(new_ind, ("OL",))["OL"], r3_new["OL"]
    o1_old = r3_old["OL"]
    pan = panel(pos)
    p_new, p_old, p_ind = percentile(new_full), percentile(old_season), percentile(new_ind)
    idx = pd.MultiIndex.from_arrays([pan["player"], pan["season"]])
    pair = pd.DataFrame({"new": p_new.reindex(idx).to_numpy(), "old": p_old.reindex(idx).to_numpy(),
                         "ind": p_ind.reindex(idx).to_numpy(), "all_pro": pan["all_pro"].to_numpy(),
                         "group": pan["group"].to_numpy()}, index=idx).dropna(subset=["new", "old"])
    pair["delta"] = pair["new"] - pair["old"]
    r4_delta, r4_ci = float(pair["delta"].mean()), boot_ci(pair["delta"].to_numpy())
    lab = rates[(rates["group"] == "OL") & (rates["n"] >= MIN_BLOCK_SNAPS)].set_index(["player", "edition"])["rate"]
    o2 = {}
    for col in ("ms113", "ms106"):
        a, b = [], []
        for e in (2021, 2022):
            x = xfit[e][col]
            lab_e = lab.xs(e, level="edition")
            j = pd.concat([x.rename("v"), (-lab_e).rename("lab")], axis=1).dropna()
            a.append(j["v"])
            b.append(j["lab"])
        o2[col] = spearman(pd.concat(a, ignore_index=True), pd.concat(b, ignore_index=True))
    o2_n = sum(len(pd.concat([xfit[e]["ms106"], lab.xs(e, level="edition")], axis=1).dropna()) for e in (2021, 2022))
    rules = {"R1": r1_delta <= 0, "R4": r4_delta >= 0, "O1": o1_new >= o1_old, "O2": o2["ms113"] > o2["ms106"]}
    line_ship = rules["O1"] and rules["O2"]
    print("rules:", rules, flush=True)

    # ---------- J5 garbage-time variant (reported) ----------
    def garbage_r1():
        wv_g = window_values(garbage=True)
        prior_g = prior.copy()
        for s in sorted(pgc["season"].unique()):
            rows_ = pgc.index[pgc["season"] == s]
            w = wv_g.get(s - 1)
            if w is not None:
                got = pgc.loc[rows_, "player"].map(w["per_play"])
                prior_g.loc[rows_] = got.where(got.notna(), prior.loc[rows_]).to_numpy()
        a = pd.Series([kappa.get(s, kappa[2019]).get(g, 1.0) for s, g in zip(pgc["season"], pgc["group"])],
                      index=pgc.index) * n_w
        qg = ((a * prior_g + n_c * cur.fillna(0.0)) / (a + n_c).where(lambda x: x > 0)).fillna(prior_g)
        v = qg[pgc["snaps"] > 0].fillna(0.0) * pl_["share"].fillna(0.0)
        x = v.groupby([pl_["game_id"], pl_["team"], pl_["side"]]).sum().unstack("side")
        mg = mix.copy()
        mg["g_off"] = [x["offense"].get((g, t), np.nan) for g, t in zip(mg["game_id"], mg["team"])]
        mg["g_def"] = [x["defense"].get((g, o), np.nan) for g, o in zip(mg["game_id"], mg["opp"])]
        mg = mg.dropna(subset=["g_off", "g_def"])
        errs_ = []
        for s in TEST_SEASONS:
            tr, te = mg[mg["season"] < s], mg[mg["season"] == s]
            if te.empty:
                continue
            A = np.column_stack([np.ones(len(tr)), tr["g_off"], tr["g_def"]])
            beta = np.linalg.lstsq(A, tr["epa_per_play"], rcond=None)[0]
            At = np.column_stack([np.ones(len(te)), te["g_off"], te["g_def"]])
            errs_.append(pd.DataFrame({"game_id": te["game_id"], "team": te["team"],
                                       "err_g": (te["epa_per_play"] - At @ beta) ** 2}))
        j = pd.concat(errs_).merge(r1[["game_id", "team", "err_q", "season"]], on=["game_id", "team"])
        j["delta"] = j["err_g"] - j["err_q"]
        return float(j["delta"].mean()), m6.season_block_ci(j, "delta")

    j5 = _cache("garbage_r1", garbage_r1)

    # ---------- current view as of the last game ----------
    last = pgc[pgc["season"] == CURRENT]
    tot_now = last.groupby("player")[num].sum()
    tot_now["group"] = last.groupby("player")["group"].first()
    feat_now = md.shrunk_features(tot_now, rel)
    role_now = role.xs(CURRENT, level="season").reindex(tot_now.index)
    mm, rr_ = m6.penalty_rates(tot_now, rel)
    cur_now = m6.box_values(spm[CURRENT], tot_now, feat_now, role_now, kept, (mm, rr_))["per_play"]
    cur_now = cur_now + b26["RU:dir"].reindex(cur_now.index).fillna(0.0)
    first_rows = last.sort_values("kickoff").drop_duplicates("player")
    pr_now = pd.Series(prior.loc[first_rows.index].to_numpy(), index=first_rows["player"]).reindex(tot_now.index)
    nw_now = pd.Series(n_w.loc[first_rows.index].to_numpy(), index=first_rows["player"]).reindex(tot_now.index)
    kap = tot_now["group"].map(kappa[CURRENT])
    nc_now = tot_now["snaps"]
    q_now = (kap * nw_now * pr_now + nc_now * cur_now.fillna(0)) / (kap * nw_now + nc_now)
    lam = 0.5 ** (1.0 / half_life)
    exp_next = {}
    for p, grp in last[last["snaps"] > 0].sort_values("kickoff").groupby("player"):
        num_e = den_e = 0.0
        for x in grp["snaps"]:
            num_e, den_e = lam * num_e + x, lam * den_e + 1
        exp_next[p] = num_e / den_e
    latest_team = last[last["snaps"] > 0].sort_values("kickoff").drop_duplicates("player", keep="last") \
        .set_index("player")["team"]
    team_recent = {t: set(sorted(g["game_id"].unique())[-m6.RECENT:]) for t, g in last.groupby("team")}
    played = last[last["snaps"] > 0].groupby("player")["game_id"].apply(set)
    recent_ok = {p: bool(played.get(p, set()) & team_recent.get(t, set())) for p, t in latest_team.items()}
    now = pd.DataFrame({"group": tot_now["group"], "team": latest_team, "q": q_now,
                        "expected_plays": pd.Series(exp_next), "recent": pd.Series(recent_ok)})
    side_scale = now["group"].map(lambda g: calib[0] if md.SIDE.get(g) == "offense" else calib[1])
    now["current_value"] = (now["q"] - now["group"].map(rep_fore)) * side_scale * now["expected_plays"]
    now["season_plays"] = nc_now
    now["season_games"] = last[last["snaps"] > 0].groupby("player")["game_id"].nunique()
    now["season_war"] = b26["war"].reindex(now.index)
    now["season_ppg"] = (b26["war"] * POINTS_PER_WIN / b26["games"].where(b26["games"] > 0)).reindex(now.index)
    now["season_sd"] = b26["sd"].reindex(now.index)
    if len(k26):
        kn = k26.assign(team=None, q=np.nan, expected_plays=np.nan, recent=True,
                        current_value=(k26["war"] * POINTS_PER_WIN / k26["games"].where(k26["games"] > 0)),
                        season_plays=k26["plays"], season_games=k26["games"], season_war=k26["war"],
                        season_ppg=k26["war"] * POINTS_PER_WIN / k26["games"].where(k26["games"] > 0))
        now = pd.concat([now, kn[now.columns.intersection(kn.columns)]])
    elig = now["season_plays"] >= MIN_RANK_PLAYS
    elig = elig | now["group"].isin(["K", "P"])
    now["season_rank"] = now[elig].groupby("group")["season_war"].rank(ascending=False, method="min")
    now["current_rank"] = now[now["recent"] == True].groupby("group")["current_value"].rank(  # noqa: E712
        ascending=False, method="min")
    lines26 = pd.DataFrame({"run_unit_per_play": run_unit26})

    # ---------- save ----------
    CACHE.mkdir(parents=True, exist_ok=True)
    final = new_full if line_ship else new_ind
    final.to_parquet(CACHE / "season_values.parquet")
    lines.reset_index().to_parquet(CACHE / "line_units.parquet")
    lines26.to_parquet(CACHE / "line_units_2026.parquet")
    now.assign(name=now.index.map(names)).to_parquet(CACHE / "current_2026.parquet")
    b26_all.to_parquet(CACHE / "season_2026.parquet")
    pgc[["game_id", "player", "season", "group", "q", "q_old", "snaps"]].to_parquet(CACHE / "forecast_q.parquet")
    run = {"code": code, "kappa": {str(k): v for k, v in kappa.items()}, "half_life": half_life,
           "replacement_season": rep_season, "replacement_forecast": rep_fore, "replacement_kp": rep_kp,
           "penalties": {m: pens[m]["lambdas"] for m in MODELS}, "eb": eb, "share_pr": share_pr,
           "share_ru": share_ru, "route_loo": route_loo, "coverage_reliability": cov_rel, "calibration": calib,
           "r1": [r1_delta, *r1_ci], "r4": [r4_delta, *r4_ci], "o1": [o1_new, o1_old, o1_alloc],
           "o2": [o2["ms113"], o2["ms106"], o2_n], "rules": rules, "line_ship": line_ship, "j5": [j5[0], *j5[1]],
           "st_k": stv.attrs["k"]}
    (CACHE / "run.json").write_text(json.dumps(run, indent=1, default=float))
    write_report(run=run, pens=pens, pens_cv=pens_cv, r1=r1, coefs=coefs, r3=(r3_new, r3_old), pair=pair,
                 now=now, final=final, lines=lines, names=names, pos=pos, rates=rates, d=d, sv=sv,
                 j2=pressure_table(d, pg), j7=edge_sides(seasons), named_lines=NAMED_LINES)


def pressure_table(d: pd.DataFrame, pg: pd.DataFrame) -> pd.DataFrame:
    """J2: per season, the lineup pressure flag's rate and its EPA cost, beside PFR's charted pressure rate."""
    rows = []
    qb = pg[pg["group"] == "QB"]
    for s in LINEUP_SEASONS:
        ds = d[d["season"] == s]
        db = ds[(ds["kind"] == "db") & ds["was_pressure"].notna()]
        q = qb[qb["season"] == s]
        pfr = float(q["pressured"].sum() / q["dropbacks"].sum()) if s >= 2018 and q["dropbacks"].sum() else np.nan
        rows.append({"season": s, "source": "NGS" if s <= 2022 else "FTN", "flag rate": f"{db['was_pressure'].mean():.3f}",
                     "cost per flag": f"{f6.pressure_cost(ds):.3f}",
                     "flag rate x cost": f"{db['was_pressure'].mean() * f6.pressure_cost(ds):.4f}",
                     "PFR pressure rate": "–" if not np.isfinite(pfr) else f"{pfr:.3f}"})
    return pd.DataFrame(rows)


def edge_sides(seasons: list[int]) -> pd.DataFrame:
    """J7 (exploratory): sacks and QB hits by defenders the chart lists at a side (LDE/RDE/LOLB/ROLB), 2025-26."""
    from .player_data import depth_slots, pbp_direction

    out = []
    for s in [x for x in seasons if x >= 2025]:
        dc = depth_slots([s])
        side = dc[dc["slot"].isin(["LDE", "RDE", "LOLB", "ROLB"])].groupby("player")["slot"].agg(
            lambda x: x.mode().iat[0])
        pb = pbp_direction([s])
        ids = pd.concat([pb[c] for c in ("sack_player_id", "half_sack_1_player_id", "half_sack_2_player_id",
                                         "qb_hit_1_player_id", "qb_hit_2_player_id") if c in pb]).dropna()
        lab = ids.map(side).fillna("not listed at a side")
        vc = lab.value_counts()
        out.append(pd.DataFrame({"season": s, "listed": vc.index, "sacks and hits": vc.to_numpy()}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


COMPONENT_LABEL = {**m6.COMPONENT_LABEL, "RU:dir": "aimed runs (blocking)", "ST": "returns", "LINE": "line share"}


def components_text(row: pd.Series, plays: float) -> str:
    parts = []
    for c, lab in COMPONENT_LABEL.items():
        v = row.get(c)
        if v is not None and np.isfinite(v) and abs(v * plays) >= 0.5:
            parts.append((abs(v * plays), f"{lab} {v * plays:+.1f}"))
    return "; ".join(p for _, p in sorted(parts, reverse=True)[:3]) or "–"


def write_report(*, run, pens, pens_cv, r1, coefs, r3, pair, now, final, lines, names, pos, rates, d, sv, j2, j7,
                 named_lines) -> None:
    fmt, table = m6.fmt, m6.table
    r1d, r1lo, r1hi = run["r1"]
    r4d, r4lo, r4hi = run["r4"]
    rules = run["rules"]
    switch = rules["R1"] and rules["R4"]
    out = ["# MS-113 player value 3.0: results\n",
           f"_Pre-registered in `ratings/design_ms113.py` (24343a3) before any value was computed; plan in "
           f"`docs/PLAYER_VALUE.md` §8. Code {run['code']}. Values are model estimates in EPA points. Derived from "
           f"FTN Data via nflverse (2023–25 lineups, CC-BY-SA 4.0) and from NFL Big Data Bowl data (NGS tracking, "
           f"PFF charting) via Kaggle (non-commercial, ADR-129)._\n",
           "## Decision\n",
           f"- **R1, team reconstruction (rule Δ ≤ 0):** Δ MSE {r1d:+.5f} (season blocks {r1lo:+.5f} to {r1hi:+.5f}), "
           f"{len(r1)} team-games 2020–2026. {'Passes' if rules['R1'] else 'Fails'}.",
           f"- **R4, All-Pro + Pro Bowl panel (rule Δ ≥ 0):** mean percentile {pair['new'].mean():.3f} vs MS-106 "
           f"{pair['old'].mean():.3f}, Δ {r4d:+.3f} ({r4lo:+.3f} to {r4hi:+.3f}), {len(pair)} player-seasons. "
           f"{'Passes' if rules['R4'] else 'Fails'}.",
           f"- **O1, OL stability (rule ≥ MS-106):** year-to-year r {run['o1'][0]:.2f} (individual values) vs "
           f"{run['o1'][1]:.2f}; with the line share {run['o1'][2]:.2f}. {'Passes' if rules['O1'] else 'Fails'}.",
           f"- **O2, held-out charted protection (rule > MS-106):** Spearman {run['o2'][0]:+.3f} vs {run['o2'][1]:+.3f} "
           f"({run['o2'][2]} lineman-seasons, 2021 and 2022, each scored by a prior fitted on the other). "
           f"{'Passes' if rules['O2'] else 'Fails'}.",
           f"- **Outcome:** " + ("the site switches to MS-113" if switch else "the site keeps MS-106; MS-113 is a "
                                 "published result") +
           ("; the line changes ship (directional blocking, charted protection, line allocation)." if switch and
            run["line_ship"] else "; the line changes don't ship: linemen stay as MS-106 treats them, and line "
            "units are published by team." if switch else "."), ""]
    t = r1.groupby("season").agg(games=("delta", "size"), mse_new=("err_q", "mean"), mse_old=("err_q_old", "mean"),
                                 delta=("delta", "mean"), fixed_new=("errfix_q", "mean"),
                                 fixed_old=("errfix_q_old", "mean")).reset_index()
    for c in t.columns[2:]:
        t[c] = t[c].map(lambda x: f"{x:.5f}")
    cf = coefs.copy()
    for c in ("a", "b", "c"):
        cf[c] = cf[c].map(lambda x: f"{x:+.3f}")
    out += ["## R1 by season (MS-113 forecast quality vs MS-106's)\n", table(t), "",
            "### Fitted coefficients (b = 1, c = −1 is the points scale; J3 calibrates 2026 by these)\n", table(cf), ""]
    r3n, r3o = r3
    groups = list(r3n)
    out += ["## R3 / O1: year-to-year correlation of season value per play\n",
            table(pd.DataFrame({"group": groups, "MS-113": [fmt(r3n[g], 2) for g in groups],
                                "MS-106": [fmt(r3o.get(g, np.nan), 2) for g in groups]})), ""]
    g4 = pair.groupby("group").agg(n=("delta", "size"), ms113=("new", "mean"), ms106=("old", "mean"),
                                   without_line_share=("ind", "mean")).reset_index()
    ap = pair[pair["all_pro"]]
    for c in ("ms113", "ms106", "without_line_share"):
        g4[c] = g4[c].map(lambda x: f"{x:.3f}")
    out += ["## R4 by group (mean percentile by season WAR)\n", table(g4), "",
            f"All-Pro only: {ap['new'].mean():.3f} vs {ap['old'].mean():.3f} ({len(ap)}).\n"]
    eb = run["eb"]
    out += ["## E/F: penalties\n",
            "Cross-validation on 2016–18 with the directional classes; then F2's empirical-Bayes penalty for "
            "OL and TE pass protection where charted data supports it.\n",
            table(pd.DataFrame([{"class": c, "cross-validated": f"{pens_cv[m]['lambdas'][c]:g}",
                                 "used": f"{pens[m]['lambdas'][c]:g}"} for m in MODELS
                                for c in pens[m]["lambdas"]])), "",
            "F2 (charted pass protection): " + "; ".join(
                f"{g}: {v.get('players')} players, split-half reliability {v.get('reliability', float('nan')):.2f}, "
                f"tau {np.sqrt(max(v.get('tau2', 0) or 0, 0)):.4f}, lambda {v.get('lambda', float('nan')):.0f} "
                f"(applied: {v.get('applied')})" for g, v in eb.items()) + ".\n",
            f"Designed runs with a direction: {int(((d['kind'] == 'run') & d['dir'].map(bool)).sum())} of "
            f"{int((d['kind'] == 'run').sum())}.\n"]
    out += ["## G: line units\n",
            f"Line shares (G2): protection {run['share_pr']:.3f} of charted pressures are charged to linemen; "
            f"run {run['share_ru']:.3f} of responsibility weight.\n"]
    ln25 = lines.reset_index()
    ln25 = ln25[ln25["season"] == LINEUP_SEASONS[-1]].sort_values("line_value", ascending=False)
    ln25["rank"] = range(1, len(ln25) + 1)
    show = ln25[ln25["team"].isin(named_lines) | (ln25["rank"] <= 8)]
    out += [f"### {LINEUP_SEASONS[-1]} line values (points over the season; top 8 and the named lines)\n",
            table(pd.DataFrame({"rank": show["rank"], "team": show["team"],
                                "line value": show["line_value"].map(lambda x: f"{x:+.1f}"),
                                "protection unit": show["pr_points"].map(lambda x: f"{x:+.1f}"),
                                "run unit": show["ru_points"].map(lambda x: f"{x:+.1f}"),
                                "individual linemen": show["individual"].map(lambda x: f"{x:+.1f}")})), ""]
    out += ["## H, I, J\n",
            f"- **H2, TE route rate:** leave-one-out r {run['route_loo']:.3f} on BDB 2022 tight ends.",
            "- **I, special teams:** half-reliability attempts k = " + ", ".join(
                f"{k} {v:.0f}" for k, v in run["st_k"].items()) + "; replacement per attempt " + ", ".join(
                f"{k} {v:+.3f}" for k, v in run["replacement_kp"].items()) + ".",
            "- **J1, kappa against the rest of the season (2026):** " + ", ".join(
                f"{g} {k:g}" for g, k in run["kappa"][str(CURRENT)].items()) + ".",
            f"- **J3, calibration for 2026:** offense × {run['calibration'][0]:.2f}, defense × "
            f"{run['calibration'][1]:.2f}.",
            f"- **J5, garbage-time weights:** R1 Δ {run['j5'][0]:+.5f} ({run['j5'][1]:+.5f} to {run['j5'][2]:+.5f}) "
            f"against MS-113 without them: {'adopted' if run['j5'][0] < 0 else 'not adopted'}.",
            f"- **J6, charted coverage:** split-half reliability {run['coverage_reliability']:.2f} "
            f"({'used' if run['coverage_reliability'] > 0 else 'not used'}).", ""]
    out += ["### J2: pressure flags by season (points = flag × cost, comparable across the seam)\n", table(j2), ""]
    if len(j7):
        out += ["### J7 (exploratory): sacks and QB hits by defenders listed at a side, 2025–26\n", table(j7), ""]
    inv = {}
    for k, v in names.items():
        inv.setdefault(v, []).append(k)
    s25 = final[final["season"] == LINEUP_SEASONS[-1]].set_index("player")
    rows = []
    for n in NAMED:
        for p in inv.get(n, []):
            if p not in now.index and p not in s25.index:
                continue
            r = now.loc[p] if p in now.index else None
            a = s25.loc[p] if p in s25.index else None
            rows.append({"player": n, "group": (r["group"] if r is not None else a["group"]),
                         "2025 WAR": fmt(a["war"], 2) if a is not None else "–",
                         "2025 parts": components_text(a, a["plays"]) if a is not None else "–",
                         "2026 season WAR": fmt(r["season_war"], 2) if r is not None else "–",
                         "2026 season rank": int(r["season_rank"]) if r is not None and pd.notna(r["season_rank"])
                         else "–",
                         "current pts/game": fmt(r["current_value"], 2) if r is not None else "–",
                         "current rank": int(r["current_rank"]) if r is not None and pd.notna(r["current_rank"])
                         else "–"})
    out += ["## Named players\n", table(pd.DataFrame(rows)), ""]
    out.append("## 2025 season WAR leaders (lineups)\n")
    for g in list(G6) + ["K", "P"]:
        top = s25[(s25["group"] == g) & ((s25["plays"] >= MIN_RANK_PLAYS) | s25["group"].isin(["K", "P"]))] \
            .sort_values("war", ascending=False).head(10)
        out.append(f"- **{g}:** " + ", ".join(f"{names.get(p, p)} {x['war']:.2f}" for p, x in top.iterrows()))
    out.append("\n## 2026 leaders (season to date, box-score estimate)\n")
    for g in list(G6) + ["K", "P"]:
        k = now[(now["group"] == g)].dropna(subset=["season_rank"]).sort_values("season_rank").head(10)
        out.append(f"- **{g}:** " + ", ".join(f"{names.get(p, p)} {x['season_war']:.2f}" for p, x in k.iterrows()))
    out += ["", "## Implementation notes\n",
            "- Field goals use MS-066's make-by-distance logistic (points over expected, 3 × (made − p)); extra points "
            "use made minus the season's rate. The design's wording was 'EPA minus expected EPA'; this is the same "
            "idea on the points scale MS-066 already validated.",
            "- K and P current value is the season's shrunk points per game above replacement (the design defines no "
            "forecast for them).",
            "- 2026 box-score value intervals use each group's 2025 SD of (lineup value − box-score value), scaled by "
            "plays.",
            "- R1 is unchanged by J3: R1 refits its own coefficients, so calibration only affects published current "
            "values.", ""]
    REPORT.write_text("\n".join(out) + "\n")
    print(f"wrote {REPORT}")


if __name__ == "__main__":
    main()
