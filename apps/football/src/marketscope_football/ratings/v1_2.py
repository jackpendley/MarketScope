"""ratings-v1.2: fit, gate 1 and the reported comparisons, as pre-registered in design_v1_2.py (02a6963) and
its timing addendum design_v1_2_timing.py (1b7a780) -> ratings/params_v1_2.json, simulation_v1_2.json,
reports/ratings-v1.2.md and reports/model_runs/ratings-v1.2-*.json. ratings-v1.1's files are only read.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v1_2

Fit (2016-22 only): v1.1's filters, special teams, luck and QB settings; the game layer refitted by OLS on
the recorded walk-forward features of v1.2's inputs (inactive lists, 75-minute chart lead, memory-matched
availability with receivers by target share, the QB-head coach pairing); the margin distribution's scale
and the simulation's game scale refitted as in v1.1. Gate 1 (2023-24, paired against v1.1): Δ margin MAE
<= 0 and Δ log loss <= 0. If it fails, the files are removed and the report records a null.
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.metrics import score_table
from ..eval.run_benchmarks import prepare
from ..eval.walkforward import run_models, walk_forward
from .design import LIKELIHOOD_SEASONS
from .design_v1_2 import RETROSPECTIVE_SEASON, SEEN_SEASON, VALIDATION_SEASONS, VERSION
from .design_v5 import QB_FEATURES
from .engine import FEATURES, GameLayer
from .factors import RecordingKalman
from .live import build_model
from .margin_dist import MarginDistribution, fit_scale
from .project import rating_error_variance
from .v1_2_inputs import AVAIL_V4, AVAIL_VALUE, MEM_FEATURES, PAIRING
from .version import V1_1, V1_2, params_sha256, variant

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v1.2.md"
RECORDS = ROOT / "reports" / "model_runs"
COLS = [*FEATURES, "qb", *MEM_FEATURES, PAIRING]
COLS_V1_4 = [*FEATURES, "qb", AVAIL_VALUE, PAIRING]  # ratings-v1.4: one player-value availability term
COLS_V4 = [*FEATURES, "qb", *MEM_FEATURES, AVAIL_V4, PAIRING]  # ratings-v4: the value term beside the memory terms
COLS_V5 = [*FEATURES, *QB_FEATURES, *MEM_FEATURES, PAIRING]  # ratings-v5: expected change, same starter, first start


def cols_for(spec) -> list[str]:
    return COLS_V1_4 if spec.player_value else COLS_V4 if spec.value_v4 else COLS_V5 if spec.qb_v5 else COLS


def base_params(cols: list[str] = COLS, base: dict | None = None) -> dict:
    """v1.1's parameters (or `base`, the same shape: ratings-v3's re-fitted chain) with a zero placeholder layer over
    a version's features (v1.2's by default; for recording them)."""
    p = copy.deepcopy(base if base is not None else json.loads(V1_1.params_path.read_text()))
    p["model"]["game"]["w"] = dict.fromkeys(cols, 0.0)
    return p


def recorded_matrix(games: pd.DataFrame, sigma: float, params: dict, seasons, spec=V1_2) -> pd.DataFrame:
    """A version's pre-game features (v1.2's by default) for every completed game in `seasons`
    (walk-forward), with the results."""
    model, _, _ = build_model(games, sigma, spec=spec, params=params, cls=RecordingKalman)
    preds = walk_forward(games, model, seasons)
    X = pd.DataFrame(model.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    return X.join(preds.set_index("game_id")[["season", "actual_margin"]])


def fit_params(games: pd.DataFrame, sigma: float, spec=V1_2, seasons=LIKELIHOOD_SEASONS,
               design: str = "design_v1_2.py (02a6963) + design_v1_2_timing.py (1b7a780)", base: dict | None = None
               ) -> tuple[dict, pd.DataFrame, np.ndarray]:
    """The game layer refitted by OLS on `seasons` over the version's recorded features (v1.2's design
    step 7; ratings-v1.3 reuses it on 2018-22, design_v1_3.py)."""
    cols = cols_for(spec)
    params = base_params(cols, base)
    X = recorded_matrix(games, sigma, params, list(seasons), spec)
    A = X[cols + ["home"]].to_numpy(float)
    y = X["actual_margin"].to_numpy(float)
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    e = y - A @ beta
    bread = np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(bread @ (A.T @ (A * (e ** 2)[:, None])) @ bread) * len(y) / (len(y) - A.shape[1]))
    v11 = (base if base is not None else json.loads(V1_1.params_path.read_text()))["model"]
    l11 = GameLayer(**v11["game"])
    layer = GameLayer(l11.n_pass, l11.n_rush, l11.n_drives, {c: float(b) for c, b in zip(cols, beta[:-1])},
                      float(beta[-1]), l11.total_a, l11.total_b)
    m = params["model"]
    m["game"] = asdict(layer)
    md = v11["margin_dist"]
    dist = fit_scale(MarginDistribution(md["shape_scale_close"], md["weights"]), A @ beta, y)
    span = f"{min(seasons)}-{str(max(seasons))[2:]}"
    m["margin_dist"] = {"scale": dist.scale, "weights": dist.weights, "shape_scale_close": md["shape_scale_close"],
                        "adopted": md["adopted"], "fit": {"games": int(len(X)), "scale_refit": f"{span} in-sample margins",
                                                          "shape": "ratings-v1 (1999-2015 closes)"}}
    m["meta"]["selection"] = {"final_features": cols, "in_sample_mae": float(np.mean(np.abs(e))),
                              "hc1_se": {c: float(s) for c, s in zip(cols + ["home"], se)},
                              "note": f"{design.split(' ')[0]}: {spec.version}'s features, refitted by OLS on {span}"}
    m["meta"]["v1_2" if spec is V1_2 else spec.version.removeprefix("ratings-").replace(".", "_")] = {"design": design}
    return params, X, se


def sim_params(games: pd.DataFrame, sigma: float, spec=V1_2, seasons=LIKELIHOOD_SEASONS) -> dict:
    model, _, obs = build_model(games, sigma, spec=spec)
    v, n = rating_error_variance(model, games, obs, seasons)
    scale = model.dist.scale
    return {"model_version": spec.version, "fitted_scale": scale, "rating_error_variance": v, "rating_error_games": n,
            "game_scale": float(np.sqrt(scale ** 2 - v)), "seasons": f"{min(seasons)}-{max(seasons)}"}


def compare(games, sigma, specs: dict, seasons, allow_test=False) -> pd.DataFrame:
    return run_models(games, {name: (lambda s=s: build_model(games, sigma, spec=s)[0]) for name, s in specs.items()},
                      seasons, allow_test)


def fmt(r: pd.Series, k: str, d: int) -> str:
    return f"{r['d_' + k]:+.{d}f} ({r['d_' + k + '_lo']:+.{d}f} to {r['d_' + k + '_hi']:+.{d}f})"


def lines(preds: pd.DataFrame, ref: str, label: str) -> list[str]:
    sc = score_table(preds, ref).set_index("model")
    out = ["| Model | Games | Margin MAE | Log loss | Δ margin MAE vs " + ref + " | Δ log loss |", "|---|---|---|---|---|---|"]
    for m, r in sc.iterrows():
        d = "–" if m == ref else fmt(r, "margin_mae", 3)
        dl = "–" if m == ref else fmt(r, "log_loss", 4)
        out.append(f"| {m} | {int(r['games'])} | {r['margin_mae']:.3f} | {r['log_loss']:.4f} | {d} | {dl} |")
    return [f"**{label}**", "", *out, ""]


def record(kind: str, seasons: str, preds: pd.DataFrame, notes: str, code: str, ran: str, sha: str,
           version: str = VERSION, ref: str = V1_1.version) -> dict:
    sc = score_table(preds, ref)
    metrics = {r["model"]: {k: (None if pd.isna(r[k]) else float(r[k])) for k in r.index if k != "model"}
               for _, r in sc.iterrows()}
    return {"model_version": version, "run_kind": kind, "seasons": seasons, "games": int(sc["games"].iloc[0]),
            "metrics": metrics, "params_sha256": sha, "code_sha": code, "notes": notes, "ran_at": ran}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(REPORT))
    args = ap.parse_args()
    if V1_2.params_path.exists():
        raise SystemExit(f"{V1_2.params_path.name} exists: ratings-v1.2 has been fitted. It is never refitted.")
    t0 = time.time()
    games, sigma, _ = prepare()

    params, X, se = fit_params(games, sigma)
    V1_2.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    w = params["model"]["game"]["w"]
    print(f"fitted ({time.time() - t0:.0f}s): {w}", flush=True)

    # The full harness reproduces the fitted layer (same features, same weights) on the last fit season.
    harness = compare(games, sigma, {VERSION: V1_2}, [max(LIKELIHOOD_SEASONS)])
    Xl = X[X["season"] == max(LIKELIHOOD_SEASONS)]
    layer = GameLayer(**params["model"]["game"])
    recon = Xl[COLS].to_numpy(float) @ np.array([w[c] for c in COLS]) + Xl["home"].to_numpy(float) * layer.c
    hm = harness.set_index("game_id").loc[Xl.index, "margin"].to_numpy()
    reproduces = bool(np.allclose(recon, hm, atol=1e-6))
    print(f"harness reproduces the fitted layer: {reproduces}", flush=True)

    sim = sim_params(games, sigma)
    V1_2.sim_path.write_text(json.dumps(sim, indent=2) + "\n")

    # Gate 1 and the reported comparisons.
    no_ina = variant(V1_2, "v1.2 without inactives", inactives=False)
    v11_ina = variant(V1_1, "v1.1 + inactives", inactives=True)
    val = compare(games, sigma, {V1_1.version: V1_1, VERSION: V1_2, no_ina.version: no_ina, v11_ina.version: v11_ina},
                  list(VALIDATION_SEASONS))
    gate = score_table(val[val["model"].isin([V1_1.version, VERSION])], V1_1.version).set_index("model").loc[VERSION]
    passed = bool(reproduces and gate["d_margin_mae"] <= 0 and gate["d_log_loss"] <= 0)
    print(f"gate 1 ({time.time() - t0:.0f}s): Δ MAE {gate['d_margin_mae']:+.3f}, Δ LL {gate['d_log_loss']:+.4f}: "
          f"{'pass' if passed else 'FAIL'}", flush=True)
    seen = compare(games, sigma, {V1_1.version: V1_1, VERSION: V1_2}, [SEEN_SEASON], allow_test=True)
    retro = compare(games, sigma, {V1_1.version: V1_1, VERSION: V1_2}, [RETROSPECTIVE_SEASON])

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V1_2.params_path)
    w11 = json.loads(V1_1.params_path.read_text())["model"]["game"]["w"]
    L = ["# ratings-v1.2: fit and gate 1", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design pre-registered "
         "in `ratings/design_v1_2.py` (02a6963) and `ratings/design_v1_2_timing.py` (1b7a780), merged before this fit. "
         "Model estimates, not betting advice._", "",
         "## Result", "",
         f"**Gate 1 {'passed' if passed else 'failed'}.** 2023–24, walk-forward, paired against ratings-v1.1: Δ margin MAE "
         f"{fmt(gate, 'margin_mae', 3)}, Δ log loss {fmt(gate, 'log_loss', 4)} (rule: both ≤ 0; the full harness "
         f"reproduces the fitted layer: {'yes' if reproduces else 'NO'}).", "",
         ("ratings-v1.2 runs live beside v1.1 from the next run; the site keeps showing v1.1 until gate 2 (40 forward games "
          "estimated by both before kickoff; Δ margin MAE ≤ +0.10 and Δ log loss ≤ +0.005)." if passed else
          "ratings-v1.2 is not run live; its files are removed and this report is the record."), "",
         "Gate 1 is optimistic by construction: the pieces were chosen on 2023–24 (MS-063/064/065). It can stop v1.2, "
         "not prove it; the live forward test is the honest test.", "",
         "## The fitted game layer (2016–22)", "",
         "| Feature | ratings-v1.1 | ratings-v1.2 | HC1 t |", "|---|---|---|---|",
         *[f"| {c} | {w11[c]:+.3f} | {w[c]:+.3f} | {w[c] / se[i]:+.1f} |" if c in w11 else
           f"| {c} | – | {w[c]:+.3f} | {w[c] / se[i]:+.1f} |" for i, c in enumerate(COLS)],
         f"| home | {json.loads(V1_1.params_path.read_text())['model']['game']['c']:+.3f} | {layer.c:+.3f} | "
         f"{layer.c / se[-1]:+.1f} |", "",
         f"In-sample margin MAE {params['model']['meta']['selection']['in_sample_mae']:.3f} (v1.1 9.967). Margin scale "
         f"{params['model']['margin_dist']['scale']:.3f}; season-simulation game scale {sim['game_scale']:.3f}.", "",
         "## 2023–24 (gate 1 and what each piece adds)", "",
         *lines(val, V1_1.version, "Walk-forward, paired by game"),
         "\"v1.2 without inactives\" is the form of v1.2's estimates made before the inactive lists are out (the daily "
         "runs); \"v1.1 + inactives\" is what the inactive list adds to v1.1 by itself. Reported, not part of the gate.", "",
         f"## {SEEN_SEASON} (seen: ratings-v1's one-time test season, a labeled re-run)", "",
         *lines(seen, V1_1.version, str(SEEN_SEASON)),
         f"## {RETROSPECTIVE_SEASON} to date (retrospective, rebuilt from today's files)", "",
         *lines(retro, V1_1.version, f"{RETROSPECTIVE_SEASON} to date"),
         "News inputs (ESPN, Sleeper) start 2026-12-20 and change no replayed game; they act only on live estimates.", ""]
    Path(args.report).write_text("\n".join(L))
    if passed:
        RECORDS.mkdir(parents=True, exist_ok=True)
        for name, kind, seasons, preds, notes in (
                ("validation-2023-24", "validation", "2023-2024", val[val["model"].isin([V1_1.version, VERSION])],
                 "gate 1 vs ratings-v1.1 (optimistic: the pieces were chosen on these seasons)"),
                ("seen-2025", "validation", "2025 (seen)", seen, "re-run on ratings-v1's one-time test season"),
                (f"retrospective-{RETROSPECTIVE_SEASON}", "validation", f"{RETROSPECTIVE_SEASON} (retrospective)", retro,
                 "rebuilt from final nflverse files after the games: not a forward test")):
            (RECORDS / f"{VERSION}-{name}.json").write_text(json.dumps(record(kind, seasons, preds, notes, code, ran, sha),
                                                                       indent=2) + "\n")
    else:
        V1_2.params_path.unlink()
        V1_2.sim_path.unlink()
    print("\n".join(L[4:9]))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
