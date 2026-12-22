"""ratings-v3 (design_v3.py, ADR-122): ratings-v1.2's design re-fitted on nflfastR 7.0 play-by-play.

The two play-by-play builds never share a process, so this runs in three steps:

    MARKETSCOPE_PBP_BUILD=7 PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v3 fit
    MARKETSCOPE_PBP_BUILD=7 PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v3 predict   # ratings-v3
    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v3 predict                          # v1.1, v1.2
    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v3 score

fit re-estimates every fitted value by the procedure that fitted it (2016-22): the unit filters and special teams by
maximum likelihood (ratings.fit), the luck models (ratings.luck), the QB layer under v1.1's starter rule (qb_fit), and
v1.2's game layer, margin scale and season simulation (v1_2). Design choices that don't depend on play-by-play are
carried over unchanged: v1's feature set and factor names, and the margin distribution's key-number shape (fitted on
1999-2015 closing lines). predict writes walk-forward estimates for 2016-26 to fixtures/model/local; score applies
the pre-registered decision and writes reports/ratings-v3.md.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.metrics import score_table
from ..eval.run_benchmarks import prepare
from .design_v3 import (FIT_SEASONS, MAX_D_LOG_LOSS, MAX_D_MARGIN_MAE, RETROSPECTIVE_SEASON, VALIDATION_SEASONS,
                        VERSION)
from .engine import PARAMS_PATH, GameLayer

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v3.md"
RECORDS = ROOT / "reports" / "model_runs"
PREDS = ROOT.parents[1] / "fixtures" / "model" / "local"
SEASONS = tuple(range(2016, RETROSPECTIVE_SEASON + 1))
REFS = ("ratings-v1.2", "ratings-v1.1")


def fit() -> None:
    from ..pbp import PBP_BUILD
    from . import qb_fit
    from .fit import fit_variant, load_inputs
    from .luck import fit_expected_wins, fit_pythag_exponent, game_net_epa
    from .v1_2 import COLS, fit_params, sim_params
    from .version import V1_1, V3, params_sha256

    if PBP_BUILD != V3.pbp_build:
        raise SystemExit("ratings-v3 is fitted in the nflfastR 7.0 build: set MARKETSCOPE_PBP_BUILD=7")
    if V3.params_path.exists():
        raise SystemExit(f"{V3.params_path.name} exists: ratings-v3 has been fitted. It is never refitted.")
    t0 = time.time()
    v1 = json.loads(PARAMS_PATH.read_text())  # carried over: v1's feature set, factor names, margin-dist shape
    print("1. unit filters and special teams (maximum likelihood, 2016-22)", flush=True)
    base = fit_variant("model")
    refined = 0
    while not all(base["meta"][c]["converged"] for c in ("pass", "rush", "succ", "ppd", "st", "pace")) and refined < 3:
        # ratings.fit --refine (v1's procedure): channels that stopped at the iteration limit are refitted,
        # warm-started from where they stopped with a higher limit; converged channels are kept.
        refined += 1
        print(f"1b. refine {refined}: " + ", ".join(c for c in ("pass", "rush", "succ", "ppd")
                                                    if not base["meta"][c]["converged"]), flush=True)
        base = fit_variant("model", previous=base)
    games, obs, *_ = load_inputs("model")
    luck = {"expected_wins": fit_expected_wins(games, game_net_epa(games, obs)), "pythag": fit_pythag_exponent(games),
            "fit_seasons": [min(FIT_SEASONS), max(FIT_SEASONS)]}
    print(f"2. luck: {luck['expected_wins']} ({time.time() - t0:.0f}s)", flush=True)
    model0 = {**base, "factors": list(v1["model"]["factors"]), "margin_dist": v1["model"]["margin_dist"],
              "qb": v1["model"]["qb"]}
    model0["meta"] = {**base["meta"], "selection": v1["model"]["meta"]["selection"]}
    print("3. QB layer (v1.1's starter rule)", flush=True)
    m11, _ = qb_fit.fit(V1_1, model0)
    m11["margin_dist"] = v1["model"]["margin_dist"]
    chain = {"model": m11, "luck": luck}
    print(f"4. v1.2's game layer ({time.time() - t0:.0f}s)", flush=True)
    games_p, sigma, _ = prepare()
    params, X, se = fit_params(games_p, sigma, spec=V3, seasons=FIT_SEASONS, design="design_v3.py", base=chain)
    params["model"]["meta"]["v3"] = {"design": "design_v3.py", "pbp_build": "nflfastR 7.0",
                                     "carried_over": ["v1 feature set and factor names", "margin-dist shape"]}
    V3.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    sim = sim_params(games_p, sigma, spec=V3, seasons=FIT_SEASONS)
    V3.sim_path.write_text(json.dumps(sim, indent=2) + "\n")
    # The full harness reproduces the fitted layer on the last fit season.
    from .v1_2 import compare

    harness = compare(games_p, sigma, {VERSION: V3}, [max(FIT_SEASONS)])
    w = params["model"]["game"]["w"]
    Xl = X[X["season"] == max(FIT_SEASONS)]
    layer = GameLayer(**params["model"]["game"])
    recon = Xl[COLS].to_numpy(float) @ np.array([w[c] for c in COLS]) + Xl["home"].to_numpy(float) * layer.c
    hm = harness.set_index("game_id").loc[Xl.index, "margin"].to_numpy()
    reproduces = bool(np.allclose(recon, hm, atol=1e-6))
    summary = {"reproduces": reproduces, "refine_rounds": refined,
               "converged": {c: bool(base["meta"][c]["converged"]) for c in ("pass", "rush", "succ", "ppd", "st", "pace")}, "se": {c: float(s) for c, s in zip(COLS + ["home"], se)},
               "params_sha256": params_sha256(V3.params_path), "seconds": round(time.time() - t0)}
    (PREDS / "v3_fit.json").write_text(json.dumps(summary, indent=2))
    print(f"fitted in {time.time() - t0:.0f}s; harness reproduces the layer: {reproduces}", flush=True)


def predict() -> None:
    from ..eval.walkforward import run_models
    from ..pbp import PBP_BUILD
    from .live import build_model
    from .version import V1_1, V1_2, V3

    specs = [V3] if PBP_BUILD == "7" else [V1_2, V1_1]
    games, sigma, _ = prepare()
    preds = run_models(games, {s.version: (lambda s=s: build_model(games, sigma, spec=s)[0]) for s in specs},
                       list(SEASONS), allow_test=True)
    PREDS.mkdir(parents=True, exist_ok=True)
    preds.to_parquet(PREDS / f"v3_preds_{PBP_BUILD}.parquet")
    print(f"{len(preds)} predictions for {[s.version for s in specs]}")


def _pair(preds: pd.DataFrame, ref: str, seasons) -> pd.DataFrame:
    p = preds[preds["model"].isin([ref, VERSION]) & preds["season"].isin(seasons)]
    both = p.groupby("game_id")["model"].nunique()
    return p[p["game_id"].isin(both[both == 2].index)]


def score() -> None:
    from .version import V3, params_sha256

    preds = pd.concat([pd.read_parquet(PREDS / "v3_preds_7.parquet"), pd.read_parquet(PREDS / "v3_preds_pre7.parquet")],
                      ignore_index=True)
    fitinfo = json.loads((PREDS / "v3_fit.json").read_text())
    periods = {"validation 2023–25": VALIDATION_SEASONS, "retrospective 2026": (RETROSPECTIVE_SEASON,)}
    results = {}
    for label, seasons in periods.items():
        for ref in REFS:
            t = score_table(_pair(preds, ref, seasons).drop(columns=["season"]), ref).set_index("model")
            results[(label, ref)] = t
    ok = {k: bool(t.loc[VERSION, "d_margin_mae"] <= MAX_D_MARGIN_MAE and t.loc[VERSION, "d_log_loss"] <= MAX_D_LOG_LOSS)
          for k, t in results.items()}
    passed = bool(fitinfo["reproduces"] and all(ok.values()))
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V3.params_path)

    def fmt(r, k, d):
        return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"
    L = ["# ratings-v3: v1.2's design on nflfastR 7.0 play-by-play", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design "
         "pre-registered in `ratings/design_v3.py`, merged before this fit (ADR-122). Model estimates, not betting "
         "advice._", "", "## Result", "",
         f"**{'Non-inferior: ratings-v3 becomes the shown version.' if passed else 'Not non-inferior everywhere: ratings-v3 runs live as a candidate with gate 2.'}** "
         f"Rule: in both periods and against both references, Δ margin MAE ≤ +{MAX_D_MARGIN_MAE:.2f} and Δ log loss "
         f"≤ +{MAX_D_LOG_LOSS:.3f}; the harness reproduces the fitted layer: {'yes' if fitinfo['reproduces'] else 'NO'}.", "",
         "| Period | Against | Games | Δ margin MAE | Δ log loss | Within the bounds |", "| --- | --- | --- | --- | --- | --- |"]
    for (label, ref), t in results.items():
        r = t.loc[VERSION]
        L.append(f"| {label} | {ref} | {int(r['games'])} | {fmt(r, 'margin_mae', 3)} | {fmt(r, 'log_loss', 4)} | "
                 f"{'yes' if ok[(label, ref)] else 'no'} |")
    L += ["", "Each version is scored in its own data world on the same games and actual results: ratings-v3 on "
          "nflfastR 7.0 throughout; v1.1 and v1.2 on the pinned pre-7.0 files for 2012–25 and the current files for "
          "2026, as production runs them. The 2026 rows are rebuilt from final files after the games (retrospective).",
          "", "## Every season (walk-forward; 2016–22 are in-sample for both)", "",
          "| Season | v3 margin MAE | v1.2 | v1.1 | v3 log loss | v1.2 | v1.1 |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for s in SEASONS:
        row = [s]
        for metric in ("margin_mae", "log_loss"):
            for m in (VERSION, *REFS):
                p = preds[(preds["model"] == m) & (preds["season"] == s)]
                st = score_table(p.drop(columns=["season"]).assign(model=m), m).set_index("model").loc[m]
                row.append(f"{st[metric]:.3f}" if metric == "margin_mae" else f"{st[metric]:.4f}")
        L.append("| " + " | ".join(str(x) for x in row) + " |")
    w3 = json.loads(V3.params_path.read_text())["model"]["game"]
    from .version import V1_2
    w12 = json.loads(V1_2.params_path.read_text())["model"]["game"]
    L += ["", "## The fitted game layer", "", "| Feature | ratings-v1.2 (pre-7.0) | ratings-v3 (7.0) | HC1 t |",
          "| --- | --- | --- | --- |"]
    for c, v in w3["w"].items():
        L.append(f"| {c} | {w12['w'].get(c, float('nan')):+.3f} | {v:+.3f} | {v / fitinfo['se'][c]:+.1f} |")
    L.append(f"| home | {w12['c']:+.3f} | {w3['c']:+.3f} | {w3['c'] / fitinfo['se']['home']:+.1f} |")
    REPORT.write_text("\n".join(L) + "\n")
    from .v1_2 import record

    RECORDS.mkdir(parents=True, exist_ok=True)
    for label, seasons, kind, notes in (
            ("validation-2023-25", VALIDATION_SEASONS, "validation", "non-inferiority vs ratings-v1.2 (design_v3.py)"),
            (f"retrospective-{RETROSPECTIVE_SEASON}", (RETROSPECTIVE_SEASON,), "validation",
             "rebuilt from final nflverse files after the games: not a forward test")):
        p = _pair(preds, "ratings-v1.2", seasons)
        (RECORDS / f"{VERSION}-{label}.json").write_text(json.dumps(
            record(kind, f"{min(seasons)}-{max(seasons)}", p.drop(columns=["season"]), notes, code, ran, sha,
                   version=VERSION, ref="ratings-v1.2"), indent=2) + "\n")
    print("\n".join(L[4:14]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["fit", "predict", "score"])
    {"fit": fit, "predict": predict, "score": score}[ap.parse_args().command]()
