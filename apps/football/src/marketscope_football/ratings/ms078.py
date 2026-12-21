"""MS-078: backup-QB games in the rating filters. Runs the design pre-registered in design_ms078.py (merged in #156
before any quantity under it was computed) -> reports/ms078-backup-qb.md.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms078
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict, deque
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.metrics import score_table
from ..eval.run_benchmarks import prepare
from ..eval.walkforward import walk_forward
from .availability_adj import AvailabilityAdjuster
from .design import BURN_IN_FROM
from .design_ms078 import KAPPAS, RECENT_STARTS, REST_WEEKS, VARIANTS
from .engine import UNIT_CHANNELS, Engine, game_observations, load_params
from .evaluation_protocol import FIRST_FIT_SEASON, SEASON_RESAMPLES, SEED, TEST_SEASONS, season_block_ci
from .factors import RecordingKalman
from .fit import load_inputs
from .margin_dist import MarginDistribution
from .qb import QBAdjuster, QBParams, load_pbp_starters
from .qb_fit import availability_inputs, qb_inputs
from .version import V1_1

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ms078-backup-qb.md"
REF = "ratings-v1.1"


# ---- exposure ---------------------------------------------------------------------------------------------

def established(prev: deque) -> str | None:
    """The QB who started the most of `prev` (oldest first); ties go to the most recent starter."""
    if not prev:
        return None
    counts = Counter(prev)
    top = max(counts.values())
    return next(q for q in reversed(prev) if counts[q] == top)


def exposure(games: pd.DataFrame, starters: pd.DataFrame) -> pd.DataFrame:
    """game_id, team, k1, k2 for every team-game with a play-by-play starter: k1 when the starter is not the
    team's established starter (most starts in its previous RECENT_STARTS games, across seasons), k2 when k1
    falls in the last REST_WEEKS weeks of the regular season. A team's first game is not exposed."""
    g = games[games["margin"].notna()]
    sides = pd.concat([g[["game_id", "season", "week", "game_type", "kickoff_utc", "home"]].rename(columns={"home": "team"}),
                       g[["game_id", "season", "week", "game_type", "kickoff_utc", "away"]].rename(columns={"away": "team"})])
    tg = sides.merge(starters, on=["game_id", "team"], how="inner").sort_values(["kickoff_utc", "game_id"])
    last_reg = g[g["game_type"] == "REG"].groupby("season")["week"].max()
    prev: dict[str, deque] = defaultdict(lambda: deque(maxlen=RECENT_STARTS))
    rows = []
    for r in tg.itertuples(index=False):
        est = established(prev[r.team])
        k1 = est is not None and r.starter_id != est
        late = r.game_type == "REG" and r.week > last_reg.get(r.season, 99) - REST_WEEKS
        rows.append({"game_id": r.game_id, "team": r.team, "season": r.season, "k1": bool(k1), "k2": bool(k1 and late)})
        prev[r.team].append(r.starter_id)
    return pd.DataFrame(rows)


def weight_engine(engine: Engine, exposed: set, kappa: float, ll_by_season: dict) -> None:
    """Replace `engine.observe`: exposed team-games' unit observations enter with n / kappa; the unit filters'
    log predictive density is added to `ll_by_season` (the nested choice of kappa)."""
    def observe(game) -> dict[str, float]:
        ll = dict.fromkeys(engine.filters, 0.0)
        for ch, *args in game_observations(game, engine.obs):
            if ch not in engine.filters or (ch == "st" and not engine.use_st):
                continue
            if ch in UNIT_CHANNELS and kappa != 1.0 and (game.game_id, args[0]) in exposed:
                args[-1] = args[-1] / kappa
            ll[ch] += engine.filters[ch].observe(*args)
        ll_by_season[int(game.season)] += sum(ll[c] for c in UNIT_CHANNELS if c in ll)
        return ll
    engine.observe = observe


# ---- recording ----------------------------------------------------------------------------------------------

class Inputs:
    """ratings-v1.1's inputs, built once and shared by every run (each run gets fresh stateful adjusters)."""

    def __init__(self, games: pd.DataFrame, sigma: float):
        self.games, self.sigma = games, sigma
        _, self.obs, self.teams, self.sf, self.wf = load_inputs("model")
        self.params = load_params("model", V1_1.params_path)
        self.p = json.loads(V1_1.params_path.read_text())["model"]
        last = int(games["season"].max())
        self.starters, self.qbg = qb_inputs(games, last, spec=V1_1)
        self.avail = availability_inputs(games, last, spec=V1_1)
        md = self.p["margin_dist"]
        self.dist = MarginDistribution(md["scale"], md["weights"])

    def record(self, exposed: set, kappa: float) -> tuple[pd.DataFrame, dict]:
        layer = self.params[2]
        m = RecordingKalman(V1_1.version, self.teams, self.params, self.obs, self.sf, self.wf, self.sigma,
                            qb=QBAdjuster(QBParams(**self.p["qb"]), self.starters, self.qbg, layer.n_pass),
                            avail=AvailabilityAdjuster(self.avail), dist=self.dist)
        ll = defaultdict(float)
        weight_engine(m.engine, exposed, kappa, ll)
        last = int(self.games["season"].max())
        preds = walk_forward(self.games, m, range(FIRST_FIT_SEASON, last + 1), allow_test=True)
        X = pd.DataFrame(m.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
        X = X.join(preds.set_index("game_id")[["season", "actual_margin", "home_win", "actual_total"]])
        return X, dict(ll)


def choose_kappa(ll: dict[float, dict], s: int) -> float:
    """The KAPPA with the highest unit-filter log density on FIRST_FIT_SEASON .. s-1 (ties: the smaller)."""
    score = {k: sum(v.get(t, 0.0) for t in range(FIRST_FIT_SEASON, s)) for k, v in ll.items()}
    best = max(score.values())
    return min(k for k, v in score.items() if v >= best - 1e-9)


def rolling_predictions(X: dict[float, pd.DataFrame], ll: dict[float, dict], cols: list[str], name: str, dist
                        ) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample predictions for TEST_SEASONS: kappa chosen on earlier seasons, game layer refitted by OLS
    on FIRST_FIT_SEASON .. s-1 with that kappa's features."""
    out, chosen = [], {}
    for s in TEST_SEASONS:
        k = choose_kappa(ll, s)
        chosen[s] = k
        x = X[k]
        tr, te = x[(x["season"] >= FIRST_FIT_SEASON) & (x["season"] < s)], x[x["season"] == s]
        if te.empty:
            continue
        beta, *_ = np.linalg.lstsq(tr[cols].to_numpy(float), tr["actual_margin"].to_numpy(float), rcond=None)
        m = te[cols].to_numpy(float) @ beta
        out.append(pd.DataFrame({"model": name, "game_id": te.index, "season": s, "margin": m, "p_home": dist.p_home(m),
                                 "actual_margin": te["actual_margin"].to_numpy(), "home_win": te["home_win"].to_numpy(),
                                 "actual_total": te["actual_total"].to_numpy()}))
    return pd.concat(out, ignore_index=True), chosen


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


def boot_p(values: pd.Series, seasons: pd.Series) -> float:
    """Two-sided p from the season-block bootstrap (MS-067b's)."""
    v, s = np.asarray(values, float), np.asarray(seasons)
    groups = [v[s == k] for k in np.unique(s)]
    rng = np.random.default_rng(SEED)
    draws = np.array([np.concatenate([groups[i] for i in rng.choice(len(groups), len(groups))]).mean()
                      for _ in range(SEASON_RESAMPLES)])
    return float(min(1.0, 2 * min((draws >= 0).mean(), (draws <= 0).mean())))


def holm(ps: dict[str, float]) -> dict[str, float]:
    order = sorted(ps, key=ps.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, ps[k] * (len(order) - i)))
        out[k] = run
    return out


# ---- the champion lens under each variant (reported) ---------------------------------------------------------

def champion_ranks(games: pd.DataFrame, inputs: Inputs, exposed: set, kappa: float) -> pd.DataFrame:
    from .champion_study import checkpoint_weeks, season_result
    from .engine import continuity
    from .observations import playcallers
    from .outputs import snapshots

    teams = sorted(set(games.loc[games["season"] >= BURN_IN_FROM, "home"]))
    sf, wf = continuity(games[games["season"] >= BURN_IN_FROM], playcallers())
    units, st, layer = inputs.params
    eng = Engine(teams, units, st, inputs.obs, sf, wf)
    weight_engine(eng, exposed, kappa, defaultdict(float))
    luck = json.loads(V1_1.params_path.read_text())["luck"]
    snaps = snapshots(games, inputs.obs, eng, layer, luck, 2016, BURN_IN_FROM, V1_1.version)
    rank = snaps.set_index(["season", "week", "team"])["adj_em_rank"]
    rows = []
    for s in range(2016, 2026):
        champ, cp = season_result(games, s)["champion"], checkpoint_weeks(games, s)
        rows.append({"season": s, "champion": champ, "end_reg": int(rank[(s, cp["end of regular season"], champ)]),
                     "final": int(rank[(s, cp["final (hindsight)"], champ)])})
    return pd.DataFrame(rows)


# ---- main ---------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPORT))
    args = ap.parse_args(argv)

    games, sigma, _ = prepare()
    last = int(games["season"].max())
    inputs = Inputs(games, sigma)
    ex = exposure(games, load_pbp_starters(list(range(BURN_IN_FROM, last + 1))))
    sets = {"K1": set(zip(ex.loc[ex["k1"], "game_id"], ex.loc[ex["k1"], "team"])),
            "K2": set(zip(ex.loc[ex["k2"], "game_id"], ex.loc[ex["k2"], "team"]))}
    print(f"exposed team-games: K1 {len(sets['K1'])}, K2 {len(sets['K2'])} of {len(ex)}", flush=True)

    X_ref, ll_ref = inputs.record(set(), 1.0)
    X, LL = {}, {}
    for v in VARIANTS:
        X[v], LL[v] = {1.0: X_ref}, {1.0: ll_ref}
        for k in KAPPAS:
            if k == 1.0:
                continue
            X[v][k], LL[v][k] = inputs.record(sets[v], k)
            print(f"{v} kappa {k:g}: recorded", flush=True)

    cols = list(inputs.params[2].w) + ["home"]
    ref_pred, _ = rolling_predictions({1.0: X_ref}, {1.0: ll_ref}, cols, REF, inputs.dist)
    preds, chosen = [ref_pred], {}
    for v in VARIANTS:
        p, chosen[v] = rolling_predictions(X[v], LL[v], cols, v, inputs.dist)
        preds.append(p)
    P = pd.concat(preds, ignore_index=True)

    def evaluate(P: pd.DataFrame) -> dict:
        table = score_table(P.drop(columns=["season"]), REF).set_index("model")
        wide = P.pivot(index="game_id", columns="model")
        seasons_of, y = wide[("season", REF)], wide[("home_win", REF)].to_numpy(float)
        res = {}
        for v in VARIANTS:
            dm = (wide[("margin", v)] - wide[("actual_margin", REF)]).abs() - (wide[("margin", REF)] - wide[("actual_margin", REF)]).abs()
            dl = log_loss(wide[("p_home", v)].to_numpy(float), y) - log_loss(wide[("p_home", REF)].to_numpy(float), y)
            sc = table.loc[v]
            res[v] = {"sc": sc, "mae": season_block_ci(dm, seasons_of), "ll": season_block_ci(pd.Series(dl), seasons_of),
                      "p": boot_p(dm, seasons_of), "kept": bool(sc["d_margin_mae"] <= 0 and sc["d_log_loss"] <= 0),
                      "games": int(len(dm))}
        adj = holm({v: res[v]["p"] for v in VARIANTS})
        for v in VARIANTS:
            res[v]["p_holm"] = adj[v]
            res[v]["significant"] = bool(adj[v] < 0.05 and res[v]["sc"]["d_margin_mae"] < 0)
        return res

    res = evaluate(P)
    res_wo = evaluate(P[~P["season"].isin([2025, 2026])])
    champ = {"ratings-v1.1": champion_ranks(games, inputs, set(), 1.0)}
    for v in VARIANTS:
        champ[v] = champion_ranks(games, inputs, sets[v], chosen[v][max(chosen[v])])
    write_report(args.out, ex, chosen, res, res_wo, champ)
    print(f"wrote {args.out}")


def write_report(path: str, ex: pd.DataFrame, chosen: dict, res: dict, res_wo: dict, champ: dict) -> None:
    L = [
        "# MS-078: backup-QB games in the rating filters",
        "",
        f"_Generated by `marketscope_football.ratings.ms078` on {date.today().isoformat()}. Pre-registered in "
        "`ratings/design_ms078.py` (#156) before any quantity below was computed. Scored under the evaluation protocol: "
        "rolling origin, test seasons 2019–26, the game layer refitted on 2016 .. s−1, season-block intervals, Holm "
        "across K1 and K2. 2025 (ratings-v1's test season) and 2026 (retrospective) are in the pool, labeled; every "
        "result is also given without them._",
        "",
        "**The question:** should the unit filters learn less from a game the team's established QB didn't start (K1), "
        "or only from such games in the last two regular-season weeks (K2)? Those observations enter with KAPPA times "
        "their variance; KAPPA is chosen for each test season by the filters' likelihood on earlier seasons.",
        "",
        "## Exposure",
        "",
        "| Seasons | Team-games | K1 exposed | K2 exposed |",
        "| --- | --- | --- | --- |",
    ]
    for label, part in [("2012–15 (burn-in)", ex[ex["season"] < 2016]), ("2016–26", ex[ex["season"] >= 2016])]:
        L.append(f"| {label} | {len(part):,} | {int(part['k1'].sum())} ({100 * part['k1'].mean():.1f}%) | "
                 f"{int(part['k2'].sum())} ({100 * part['k2'].mean():.1f}%) |")
    L += ["", "## Chosen KAPPA by test season", "", "| Variant | " + " | ".join(str(s) for s in TEST_SEASONS) + " |",
          "| --- | " + " | ".join("---" for _ in TEST_SEASONS) + " |"]
    for v in VARIANTS:
        L.append(f"| {v} | " + " | ".join(f"{chosen[v][s]:g}" for s in TEST_SEASONS) + " |")
    L += ["", "KAPPA 1 is ratings-v1.1 itself: where it is chosen, the variant's estimates equal the reference's.", ""]

    for title, r in [("All test seasons 2019–26", res), ("Without 2025 and 2026 (2019–24)", res_wo)]:
        L += [f"## Result: {title}", "",
              "| Variant | Games | Δ margin MAE (season blocks) | Δ log loss (season blocks) | Rule (both ≤ 0) | Holm p | Significant |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for v in VARIANTS:
            x = r[v]
            m, ll = x["mae"], x["ll"]
            L.append(f"| {v} | {x['games']:,} | {m[0]:+.4f} ({m[1]:+.4f} to {m[2]:+.4f}) | "
                     f"{ll[0]:+.5f} ({ll[1]:+.5f} to {ll[2]:+.5f}) | {'kept' if x['kept'] else 'not kept'} | "
                     f"{x['p_holm']:.3f} | {'yes' if x['significant'] else 'no'} |")
        L.append("")
    L += ["The registered rule is the first table. A variant is kept for a new pre-registered ratings version if both "
          "deltas are at most 0; it is significant if its Holm-adjusted season-block p is below 0.05 with a lower MAE. "
          "The power statement put the smallest detectable Δ MAE at about 0.035 points.", "",
          "## The champion lens under each variant (reported, no rule)", "",
          "The champion's AdjEM rank at the end of the regular season and after the Super Bowl, 2016–25 (MS-077's D1), "
          "with each variant's 2026 KAPPA.", "",
          "| Season | Champion | " + " | ".join(f"{k}: end reg. / final" for k in champ) + " |",
          "| --- | --- | " + " | ".join("---" for _ in champ) + " |"]
    base = champ["ratings-v1.1"]
    for i, r in base.iterrows():
        L.append(f"| {r.season} | {r.champion} | " +
                 " | ".join(f"{c.loc[i, 'end_reg']} / {c.loc[i, 'final']}" for c in champ.values()) + " |")
    L.append("| Top 3 / #1 | | " + " | ".join(
        f"{int((c['end_reg'] <= 3).sum())}, {int((c['end_reg'] == 1).sum())} / {int((c['final'] <= 3).sum())}, "
        f"{int((c['final'] == 1).sum())}" for c in champ.values()) + " |")
    Path(path).write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
