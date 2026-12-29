"""MS-161: player value with corrected shrinkage (B), and with every public Next Gen Stats field and routes (C), beside
the published MS-106 (A). Pre-registered in design_ms161.py.

    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms161 --variant {A,B,C}
    cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms161 --score

The variants don't depend on each other, so they can run at the same time; --score needs all three. MS-106's saved
plays, penalties, stage-1 targets, role features and player-games are read from fixtures/model/local/ms106 (MS106_DIR).
"""

from __future__ import annotations

import json
import os
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import ms106 as m6
from . import ms106_data as md
from . import ms161_data as x
from .design_ms106 import (GROUPS, KAPPA_WEEK, KAPPAS, MIN_RANK_PLAYS, POINTS_PER_WIN, RELIABILITY_SEASONS,
                           ROOKIE_PLAYS, SPM_FIT_FROM, TEST_SEASONS, WINDOW)
from .design_ms161 import FEATURES_A, FEATURES_B, FEATURES_C, VARIANTS, WEEK_LATE

SHARED = Path(os.environ.get("MS106_DIR", m6.CACHE))
CACHE = SHARED.parent / "ms161"
CURRENT, LINEUP = m6.CURRENT, m6.LINEUP_SEASONS
FEATURES = {"A": FEATURES_A, "B": FEATURES_B, "C": FEATURES_C}
REPORT = Path(__file__).resolve().parents[3] / "reports" / "ms161-player-value.md"


def _shared(name: str):
    with open(SHARED / f"{name}.pkl", "rb") as fh:
        return pickle.load(fh)


def inputs(variant: str):
    """The player-game frame (with the new columns unless A), plays, games and positions."""
    from ..eval.run_benchmarks import prepare
    from .player_value import player_positions

    games, _, _ = prepare()
    pg, d = _shared("player_games"), _shared("plays")
    if variant != "A":
        pg = x.add_columns(pg, d, games)
    return pg, d, games, player_positions()


class Constants:
    """Per target season: the shrinkage constants, kept features and shrunk features."""

    def __init__(self, variant: str, pg: pd.DataFrame):
        self.variant, self.features = variant, FEATURES[variant]
        seasons = range(2016, CURRENT + 1)
        if variant == "A":
            rel = md.reliability(pg, RELIABILITY_SEASONS)
            self.by = dict.fromkeys(seasons, {k: (m, kk, 0) for k, (m, kk) in rel.items()})
        else:
            self.by = {s: x.constants(pg, self.features, s) for s in seasons}

    def rel(self, s: int) -> dict:
        return {k: v[:2] for k, v in self.by[s].items()}

    def kept(self, s: int) -> dict:
        return x.kept(self.by[s], self.features)

    def shrunk(self, sums: pd.DataFrame, season, s: int) -> pd.DataFrame:
        return x.shrunk(sums, season, self.features, self.by[s])


def run(variant: str) -> dict:  # noqa: C901 (MS-106's pipeline in its order)
    pg, d, _, pos = inputs(variant)
    pens, targets, role = _shared("penalties"), _shared("stage1"), _shared("role")
    c = Constants(variant, pg)
    ss = m6.season_sums(pg, ["player", "season"])
    truth = None
    if variant != "A":
        t = ss.reset_index()
        truth = t[t["season"].isin(LINEUP)]
        now = t["season"] == CURRENT
        ss.loc[now.to_numpy(), "routes"] = x.estimated_routes(t[now], truth).to_numpy()
    yr = ss.index.get_level_values("season")

    feat = {s: c.shrunk(ss, yr, s) for s in range(2016, CURRENT + 1)}
    spm = {s: m6.fit_spm(targets, feat[s], role, pos, c.kept(s),
                         list(range(SPM_FIT_FROM, s)) if s > SPM_FIT_FROM else [SPM_FIT_FROM, SPM_FIT_FROM + 1])
           for s in feat}

    def pen_pp(sums, s):
        m, r = m6.penalty_rates(sums, c.rel(s))
        v = r - sums["group"].map(m)
        return v.droplevel("season") if "season" in sums.index.names else v

    sv, wv = {}, {}
    for s in LINEUP:
        ds = d[d["season"] == s]
        f = m6.fit_set(ds, pos, pens, m6.prior_dict(spm[s], feat[s].join(ss[["group"]]), role, c.kept(s), s))
        v = m6.lineup_values(f, m6.plays_on_field(ds, pos), pos, pen_pp(ss.xs(s, level="season", drop_level=False), s))
        v["games"] = ss["games"].xs(s, level="season").reindex(v.index)
        sv[s] = v
    for e in range(SPM_FIT_FROM, LINEUP[-1] + 1):
        dw = d[(d["season"] > e - WINDOW) & (d["season"] <= e)]
        t = e + 1
        f = m6.fit_set(dw, pos, pens, m6.prior_dict(spm[t], feat[t].join(ss[["group"]]), role, c.kept(t), e))
        w = m6.season_sums(pg[(pg["season"] > e - WINDOW) & (pg["season"] <= e)], ["player"])
        wv[e] = m6.lineup_values(f, m6.plays_on_field(dw, pos), pos, pen_pp(w, t))
        print(f"{variant}: windows to {e}", flush=True)

    q = forecast(variant, pg, ss, truth, role, spm, sv, wv, c)

    s26 = ss.xs(CURRENT, level="season", drop_level=False)
    b26 = m6.box_values(spm[CURRENT], s26, feat[CURRENT], role, c.kept(CURRENT),
                        m6.penalty_rates(s26, c.rel(CURRENT))).droplevel("season")
    b26[["plays", "games", "group"]] = s26[["snaps", "games", "group"]].droplevel("season")

    # The box-score prediction beside the stage-1 target, by class, for seasons the model hasn't seen.
    fit = []
    t = targets[targets["exposure"] >= m6.MIN_EXPOSURE].copy()
    t["group"] = t["player"].map(pos)
    for (s, m, k, g), sub in t[t["season"] >= 2020].groupby(["season", "model", "kind", "group"]):
        if (m, k, g) not in spm[s]:
            continue
        idx = pd.MultiIndex.from_arrays([sub["player"], sub["season"]])
        X = m6.spm_matrix(feat[s], role, g, c.kept(s)).reindex(idx)
        fit.append(pd.DataFrame({"season": s, "class": f"{m}:{k}", "group": g, "target": sub["value"].to_numpy(),
                                 "pred": m6.predict_spm(spm[s], X, (m, k, g)), "w": sub["exposure"].to_numpy()}))
    return {"sv": sv, "wv": wv, "spm": spm, "q": q, "b26": b26, "constants": c.by, "fit": pd.concat(fit),
            "code": subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                                   text=True).stdout.strip()}


def forecast(variant, pg, ss, truth, role, spm, sv, wv, c) -> pd.DataFrame:
    """MS-106 C2 at every kickoff since 2019: `q` (prior and season to date) and `box` (season to date alone)."""
    p = pg[pg["season"] >= 2019].sort_values("kickoff").copy()
    num = [col for col in p.columns if p[col].dtype.kind in "fi" and col not in ("season", "week")]
    cum = p.groupby(["player", "season"])[num].cumsum() - p[num]
    cum["group"] = p["group"]
    if variant != "A":
        rows = cum.assign(player=p["player"], season=p["season"])
        cum["routes"] = x.estimated_routes(rows, truth)
    role_rows = role.reindex(pd.MultiIndex.from_arrays([p["player"], p["season"]]))
    role_rows.index = p.index
    hist = ss[ss.index.get_level_values("season").isin(LINEUP)]
    cols = ("pass_snaps", "run_snaps", "targets", "carries")
    share = {g: {k: float(h[k].sum() / h["snaps"].sum()) for k in cols} for g, h in hist.groupby("group")}
    cur, prior, n_w = (pd.Series(np.nan, index=p.index) for _ in range(3))
    for s in sorted(p["season"].unique()):
        s = int(s)
        rows = p.index[p["season"] == s]
        cs, rel = cum.loc[rows], c.rel(s)
        f = c.shrunk(cs, np.full(len(rows), s), s)
        kept = c.kept(s)
        cur[rows] = m6.box_values(spm[s], cs, f, role_rows.loc[rows], kept, m6.penalty_rates(cs, rel))["per_play"]
        w = wv.get(s - 1)
        if w is not None:
            prior[rows] = p.loc[rows, "player"].map(w["per_play"]).to_numpy()
            n_w[rows] = p.loc[rows, "player"].map(w["plays"]).to_numpy()
        miss = rows[prior[rows].isna().to_numpy()]
        if len(miss):
            ps = pd.DataFrame({"group": p.loc[miss, "group"]}, index=miss)
            ps["snaps"] = 1000.0
            for k in cols:
                ps[k] = [share[g][k] * 1000.0 for g in ps["group"]]
            pen_m = m6.penalty_rates(ps.assign(pen_epa=0.0), rel)[0]
            ps["pen_epa"] = [pen_m.get(g, 0.0) * 1000.0 for g in ps["group"]]
            prior[miss] = m6.box_values(spm[s], ps, f.loc[miss], role_rows.loc[miss], kept,
                                        m6.penalty_rates(ps, rel), only_role=True)["per_play"].to_numpy()
            n_w[miss] = ROOKIE_PLAYS
    n_c = cum["snaps"]
    by_k = {k: (k * n_w * prior + n_c * cur.fillna(0.0)) / (k * n_w + n_c).where(lambda v: v > 0) for k in KAPPAS}
    first9 = p[p["week"] >= KAPPA_WEEK].sort_values("kickoff").drop_duplicates(["player", "season"])
    q = pd.Series(np.nan, index=p.index)
    for s in range(2019, CURRENT + 1):
        for g in GROUPS:
            best, best_e = 1.0, None
            for k in KAPPAS if s > 2019 else ():
                e = 0.0
                for t in range(2019, s):
                    if t not in sv:
                        continue
                    r = first9[(first9["season"] == t) & (first9["group"] == g)]
                    c1, n = r["player"].map(sv[t]["per_play"]), r["player"].map(sv[t]["plays"])
                    guess = by_k[k].loc[r.index]
                    ok = c1.notna() & guess.notna()
                    e += float((n[ok] * (guess[ok] - c1[ok]) ** 2).sum())
                if best_e is None or e < best_e:
                    best, best_e = k, e
            rows = (p["season"] == s) & (p["group"] == g)
            q[rows] = by_k[best][rows]
    p["q"], p["box"] = q.fillna(prior), cur.fillna(0.0)
    p["share"] = p["snaps"] / p["side_plays"].where(p["side_plays"] > 0)
    return p[["game_id", "player", "team", "season", "week", "group", "side", "snaps", "share", "q", "box"]]


# ---------- scores ----------

def team_errors(p: pd.DataFrame, col: str, games: pd.DataFrame, min_week: int = 1) -> pd.DataFrame:
    """R1's squared error per team-game: offensive EPA per play from the snap-weighted sums of `col`, fitted on
    earlier seasons."""
    use = p[p["snaps"] > 0]
    v = use[col].fillna(0.0) * use["share"].fillna(0.0)
    xs = v.groupby([use["game_id"], use["team"], use["side"]]).sum().unstack("side")
    mix = md.team_play_mix(list(range(2019, CURRENT + 1)))
    g = games.set_index("game_id")
    home, away = mix["game_id"].map(g["home"]), mix["game_id"].map(g["away"])
    mix["opp"] = np.where(mix["team"] == home, away, home)
    mix["season"], mix["week"] = mix["game_id"].str[:4].astype(int), mix["game_id"].map(g["week"])
    mix["off"] = xs["offense"].reindex(pd.MultiIndex.from_frame(mix[["game_id", "team"]])).to_numpy()
    mix["def"] = xs["defense"].reindex(pd.MultiIndex.from_frame(mix[["game_id", "opp"]])).to_numpy()
    mix = mix[mix["week"] >= min_week].dropna(subset=["off", "def", "epa_per_play"])
    out = []
    for s in TEST_SEASONS:
        tr, te = mix[(mix["season"] < s)], mix[mix["season"] == s]
        if te.empty:
            continue
        A = lambda t: np.column_stack([np.ones(len(t)), t["off"], t["def"]])  # noqa: E731
        beta = np.linalg.lstsq(A(tr), tr["epa_per_play"], rcond=None)[0]
        out.append(te[["game_id", "team", "season"]].assign(err=(te["epa_per_play"] - A(te) @ beta) ** 2,
                                                            null=(te["epa_per_play"] - tr["epa_per_play"].mean()) ** 2))
    return pd.concat(out).set_index(["game_id", "team"])


def season_table(sv: dict, replacement: dict) -> pd.DataFrame:
    rows = []
    for s, v in sv.items():
        t = v[["per_play", "plays", "group", "games"]].copy()
        t["season"] = s
        t["war"] = (t["per_play"] - t["group"].map(replacement)) * t["plays"] / POINTS_PER_WIN
        t.index.name = "player"
        rows.append(t.reset_index())
    return pd.concat(rows, ignore_index=True)


def wcorr(a, b, w) -> float:
    a, b, w = (np.asarray(v, float) for v in (a, b, w))
    a, b = a - np.average(a, weights=w), b - np.average(b, weights=w)
    den = np.sqrt((w * a * a).sum() * (w * b * b).sum())
    return float((w * a * b).sum() / den) if den > 0 else np.nan


def score() -> dict:
    from ..eval.run_benchmarks import prepare
    from .ms067b import player_game_plays
    from .ms113 import boot_ci, panel, percentile, y2y
    from .player_value import player_positions
    from .qb import player_names

    games, _, _ = prepare()
    pos, names = player_positions(), player_names()
    runs = {}
    for v in VARIANTS:
        with open(CACHE / f"{v}.pkl", "rb") as fh:
            runs[v] = pickle.load(fh)
    saved = _shared("season_values")
    gap = max(float((runs["A"]["sv"][s]["per_play"] - saved[s]["per_play"]).abs().max()) for s in saved)
    pgp = player_game_plays(_shared("plays"), pos)
    res = {"reproduces": gap, "code": runs["B"]["code"], "runs": runs, "names": names}
    tab, pct, e1, e1b = {}, {}, {}, {}
    pan = panel(pos)
    idx = pd.MultiIndex.from_frame(pan[["player", "season"]])
    for v, r in runs.items():
        rep = m6.pooled_replacement(pgp, {s: t["per_play"].to_dict() for s, t in r["sv"].items()})
        tab[v] = season_table(r["sv"], rep)
        pct[v] = percentile(tab[v]).reindex(idx)
        e1[v], e1b[v] = team_errors(r["q"], "q", games), team_errors(r["q"], "box", games, WEEK_LATE)
        b = r["b26"]
        b["war"] = (b["per_play"] - b["group"].map(rep)) * b["plays"] / POINTS_PER_WIN
    res["mse"] = pd.DataFrame({v: {"R1": e1[v]["err"].mean(), "R1b": e1b[v]["err"].mean(),
                                   "R4": pct[v].mean()} for v in VARIANTS})
    res["null"] = {"R1": e1["A"]["null"].mean(), "R1b": e1b["A"]["null"].mean()}
    res["pairs"] = {}
    for new, old in (("B", "A"), ("C", "B"), ("C", "A")):
        out = {}
        for name, e in (("R1", e1), ("R1b", e1b)):
            j = pd.DataFrame({"season": e[new]["season"], "d": e[new]["err"] - e[old]["err"]}).dropna()
            out[name] = (float(j["d"].mean()), *m6.season_block_ci(j, "d"), len(j))
            out[name + "_seasons"] = j.groupby("season")["d"].mean().round(5).to_dict()
        dp = (pct[new] - pct[old]).dropna()
        out["R4"] = (float(dp.mean()), *boot_ci(dp.to_numpy()), len(dp))
        g = dp.index.get_level_values(0).map(pos)
        out["R4_groups"] = dp.groupby(np.asarray(g)).mean().round(4).to_dict()
        res["pairs"][(new, old)] = out
    ba = res["pairs"][("B", "A")]
    res["b_stands"] = not (ba["R1"][1] > 0 or ba["R4"][2] < 0)
    base = "B" if res["b_stands"] else "A"
    cb = res["pairs"][("C", base)]
    res["c_stands"] = bool(cb["R1"][0] <= 0 and cb["R1b"][0] <= 0 and cb["R4"][0] >= 0)
    res["winner"] = "C" if res["c_stands"] else base
    res["r3"] = pd.DataFrame({v: y2y(tab[v], GROUPS) for v in VARIANTS})
    fit = {v: r["fit"].groupby(["group", "class"]).apply(lambda t: wcorr(t["pred"], t["target"], t["w"]),
                                                         include_groups=False) for v, r in runs.items()}
    res["fit"] = pd.DataFrame(fit)
    return res


def main() -> None:
    if "--variant" in sys.argv:
        v = sys.argv[sys.argv.index("--variant") + 1]
        out = run(v)
        CACHE.mkdir(parents=True, exist_ok=True)
        with open(CACHE / f"{v}.pkl", "wb") as fh:
            pickle.dump(out, fh)
        return
    if "--score" not in sys.argv:
        raise SystemExit("--variant {A,B,C} or --score")
    res = score()
    with open(CACHE / "scores.pkl", "wb") as fh:
        pickle.dump({k: v for k, v in res.items() if k not in ("runs", "names")}, fh)
    print("A reproduces MS-106 to", res["reproduces"])
    print(res["mse"].round(5).to_string(), "\nnull", res["null"])
    print(json.dumps({f"{a} against {b}": v for (a, b), v in res["pairs"].items()}, indent=1, default=str))
    print(res["r3"].round(3).to_string(), "\n", res["fit"].round(3).to_string())
    print("B stands:", res["b_stands"], "| C stands:", res["c_stands"], "| winner:", res["winner"])


if __name__ == "__main__":
    main()
