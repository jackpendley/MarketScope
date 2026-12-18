"""ratings-v1.1 (MS-060): fit, adoption check and the reruns the pre-registered design lists
(design_v1_1.py) -> ratings/params_v1_1.json, ratings/simulation_v1_1.json, reports/ratings-v1.1.md and
reports/model_runs/ratings-v1.1-*.json. ratings-v1's files are only read.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v1_1 [--sims 2000]
"""

from __future__ import annotations

import argparse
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
from ..eval.walkforward import run_models
from . import qb_fit
from .design import LIKELIHOOD_SEASONS
from .design_v1_1 import MAX_D_LOG_LOSS, MAX_D_MARGIN_MAE, RETROSPECTIVE_SEASON, SEEN_SEASON, VALIDATION_SEASONS, VERSION
from .engine import PARAMS_PATH, GameLayer
from .live import build_model
from .margin_dist import MarginDistribution, fit_scale
from .project import rating_error_variance, season_projections
from .run_sim_eval import SEASONS as SIM_SEASONS, TARGETS, outcomes, paired, score
from .selection import BASE
from .starter_audit import starter_tables
from .version import V1, V1_1, ModelSpec, params_sha256

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v1.1.md"
RECORDS = ROOT / "reports" / "model_runs"


def fit_params(spec: ModelSpec = V1_1) -> dict:
    """Design steps 1-4: v1's filters and luck; the QB settings and layers for `spec`'s inputs; v1's
    final feature set refitted; v1's key-number shape with the scale refitted. With spec=V1 it refits
    ratings-v1's own inputs on today's data (the attribution baseline, never saved as a version)."""
    v1 = json.loads(PARAMS_PATH.read_text())
    m, X = qb_fit.fit(spec, v1["model"])
    m["game_alternatives"][BASE] = m["game"]  # the full MS-031 layer, as selection.py records it
    cols = list(v1["model"]["game"]["w"])
    A = X[cols + ["home"]].to_numpy(float)
    beta, *_ = np.linalg.lstsq(A, X["margin"].to_numpy(float), rcond=None)
    fitted = A @ beta
    layer0 = GameLayer(**m["game"])
    final = GameLayer(layer0.n_pass, layer0.n_rush, layer0.n_drives, {c: float(b) for c, b in zip(cols, beta[:-1])},
                      float(beta[-1]), layer0.total_a, layer0.total_b)
    m["game"] = asdict(final)
    m["factors"] = list(v1["model"]["factors"])
    m["meta"]["selection"] = {"rerun": False, "final_features": cols,
                              "in_sample_mae": float(np.mean(np.abs(X["margin"].to_numpy(float) - fitted))),
                              "note": "design_v1_1.py step 3: ratings-v1's final feature set, refitted"}
    md1 = v1["model"]["margin_dist"]
    dist = fit_scale(MarginDistribution(md1["shape_scale_close"], md1["weights"]), fitted, X["margin"].to_numpy(float))
    m["margin_dist"] = {"scale": dist.scale, "weights": dist.weights, "shape_scale_close": md1["shape_scale_close"],
                        "adopted": md1["adopted"],
                        "fit": {"games": int(len(X)), "scale_refit": "2016-22 in-sample margins",
                                "shape": "ratings-v1 (1999-2015 closes)"}}
    return {"model": m, "luck": v1["luck"]}


def sim_params(games: pd.DataFrame, sigma: float) -> dict:
    """Design step 5: game-noise scale = fitted scale with the average rating-error variance taken out."""
    model, _, obs = build_model(games, sigma, spec=V1_1)
    v, n = rating_error_variance(model, games, obs, LIKELIHOOD_SEASONS)
    scale = model.dist.scale
    return {"model_version": VERSION, "fitted_scale": scale, "rating_error_variance": v, "rating_error_games": n,
            "game_scale": float(np.sqrt(scale ** 2 - v)),
            "seasons": f"{min(LIKELIHOOD_SEASONS)}-{max(LIKELIHOOD_SEASONS)}"}


def compare(games: pd.DataFrame, sigma: float, seasons: list[int], allow_test: bool = False) -> pd.DataFrame:
    return run_models(games, {V1.version: lambda: build_model(games, sigma)[0],
                              VERSION: lambda: build_model(games, sigma, spec=V1_1)[0]}, seasons, allow_test)


def disagreement_games(games: pd.DataFrame) -> set[str]:
    """Games where v1 and v1.1 expect a different starting QB for either team."""
    last = int(games["season"].max())
    a, _ = qb_fit.qb_inputs(games, last)
    b, _ = qb_fit.qb_inputs(games, last, spec=V1_1)
    k = ["game_id", "team"]
    j = a[k + ["exp_qb"]].merge(b[k + ["exp_qb"]], on=k, suffixes=("_v1", "_v11"))
    return set(j.loc[j["exp_qb_v1"].fillna("") != j["exp_qb_v11"].fillna(""), "game_id"])


def attribution_lines(games: pd.DataFrame, sigma: float, disagree: set[str]) -> list[str]:
    """v1.1 against ratings-v1's own inputs refitted on today's data by the same procedure, so the
    difference is the corrected inputs alone (frozen v1 also predates data corrections such as ADR-045's
    coaching fixes, which change the rating filters' continuity flags)."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "params_v1_refit.json"
        path.write_text(json.dumps(fit_params(V1), default=lambda o: o.item()))
        refit = ModelSpec("ratings-v1 refitted today", path, V1.sim_path, V1.starter_rule, V1.count_departed)
        preds = run_models(games, {refit.version: lambda: build_model(games, sigma, spec=refit)[0],
                                   VERSION: lambda: build_model(games, sigma, spec=V1_1)[0]}, list(VALIDATION_SEASONS))
        w = json.loads(path.read_text())["model"]["game"]["w"]
    sc = score_table(preds, refit.version).set_index("model")
    r = sc.loc[VERSION]
    out = ["## Attribution: the corrected inputs alone (2023–24)", "",
           "Frozen ratings-v1 was fitted in October, before later data corrections (ADR-045's coaching fixes change "
           "the rating filters' continuity flags). Refitting ratings-v1's own inputs on today's data by the same "
           "procedure separates the two: the pass and rush weights move the same way there "
           f"(pass {w['pass']:+.3f}, rush {w['rush']:+.3f}), so that shift is the data, not the starters. Against that "
           "refit, the only difference is who plays:", "",
           f"| Model | Margin MAE | Log loss |", "|---|---|---|",
           *[f"| {m} | {sc.loc[m, 'margin_mae']:.3f} | {sc.loc[m, 'log_loss']:.4f} |" for m in (refit.version, VERSION)], "",
           f"v1.1 minus the refit: Δ margin MAE {fmt(r, 'margin_mae', 3)}; Δ log loss {fmt(r, 'log_loss', 4)}; "
           f"QB weight {w['qb']:+.3f} → v1.1's."]
    sub = preds[preds["game_id"].isin(disagree)]
    if sub["game_id"].nunique() >= 5:
        d = score_table(sub, refit.version).set_index("model").loc[VERSION]
        out += ["", f"Games where the two expect a different QB ({int(d['games'])}): Δ margin MAE {fmt(d, 'margin_mae', 3)}; "
                    f"Δ log loss {fmt(d, 'log_loss', 4)}."]
    return out + [""]


def fmt(r: pd.Series, k: str, dg: int) -> str:
    return f"{r['d_' + k]:+.{dg}f} ({r['d_' + k + '_lo']:+.{dg}f} to {r['d_' + k + '_hi']:+.{dg}f})"


def paired_row(preds: pd.DataFrame, games_subset: set[str] | None = None) -> pd.Series:
    if games_subset is not None:
        preds = preds[preds["game_id"].isin(games_subset)]
    return score_table(preds, V1.version).set_index("model").loc[VERSION]


def metric_lines(preds: pd.DataFrame, label: str, disagree: set[str]) -> list[str]:
    sc = score_table(preds, V1.version).set_index("model")
    r = sc.loc[VERSION]
    out = [f"| Model | Margin MAE | Brier | Log loss |", "|---|---|---|---|",
           *[f"| {m} | {sc.loc[m, 'margin_mae']:.3f} | {sc.loc[m, 'brier']:.4f} | {sc.loc[m, 'log_loss']:.4f} |"
             for m in (V1.version, VERSION)], "",
           f"{label}: {int(r['games'])} games. v1.1 minus v1 (negative = better): Δ margin MAE {fmt(r, 'margin_mae', 3)}; "
           f"Δ Brier {fmt(r, 'brier', 4)}; Δ log loss {fmt(r, 'log_loss', 4)}."]
    sub = preds[preds["game_id"].isin(disagree)]
    if sub["game_id"].nunique() >= 5:
        d = paired_row(preds, disagree)
        out += ["", f"Games where the two versions expect a different QB ({int(d['games'])}): Δ margin MAE "
                    f"{fmt(d, 'margin_mae', 3)}; Δ log loss {fmt(d, 'log_loss', 4)}."]
    return out


def record(run_kind: str, seasons: str, preds: pd.DataFrame, notes: str, code: str, ran: str, sha: str) -> dict:
    sc = score_table(preds, V1.version)
    metrics = {r["model"]: {k: (None if pd.isna(r[k]) else float(r[k])) for k in r.index if k != "model"}
               for _, r in sc.iterrows()}
    return {"model_version": VERSION, "run_kind": run_kind, "seasons": seasons,
            "games": int(sc["games"].iloc[0]), "metrics": metrics, "params_sha256": sha, "code_sha": code,
            "notes": notes, "ran_at": ran}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sims", type=int, default=2000)
    ap.add_argument("--report", default=str(REPORT))
    ap.add_argument("--attribution-only", action="store_true",
                    help="add the attribution section to an existing report (no refit of v1.1)")
    args = ap.parse_args()
    t0 = time.time()
    if args.attribution_only:
        games, sigma, _ = prepare()
        text = Path(args.report).read_text()
        head, sep, tail = text.partition("## Validation, 2023–24")
        if "## Attribution" in head:
            raise SystemExit("the report already has an attribution section")
        section = "\n".join(attribution_lines(games, sigma, disagreement_games(games)))
        Path(args.report).write_text(head + section + "\n" + sep + tail)
        print(section)
        return
    if V1_1.params_path.exists():
        raise SystemExit(f"{V1_1.params_path.name} exists: ratings-v1.1 has been fitted. It is never refitted.")
    games, sigma, _ = prepare()

    # Steps 1-5: fit.
    params = fit_params()
    V1_1.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    sim = sim_params(games, sigma)
    V1_1.sim_path.write_text(json.dumps(sim, indent=2) + "\n")
    print(f"fitted ({time.time() - t0:.0f}s): weights {params['model']['game']['w']}, qb {params['model']['qb']}")

    # Step 6: adoption.
    t, _ = starter_tables(games, False)
    tune = t[t["season"].between(2016, 2022)]
    acc = {r: float((tune[f"exp_{r}"] == tune["actual_qb"]).mean()) for r in ("R5", "R6")}
    disagree = disagreement_games(games)
    val = compare(games, sigma, list(VALIDATION_SEASONS))
    pv = paired_row(val)
    checks = [("R6 names the actual starter at least as often as R5 on 2016–22 "
               f"({acc['R6']:.1%} vs {acc['R5']:.1%})", acc["R6"] >= acc["R5"]),
              (f"2023–24 Δ margin MAE ≤ +{MAX_D_MARGIN_MAE} ({pv['d_margin_mae']:+.3f})", pv["d_margin_mae"] <= MAX_D_MARGIN_MAE),
              (f"2023–24 Δ log loss ≤ +{MAX_D_LOG_LOSS} ({pv['d_log_loss']:+.4f})", pv["d_log_loss"] <= MAX_D_LOG_LOSS)]
    adopted = all(ok for _, ok in checks)
    print(f"adoption ({time.time() - t0:.0f}s):", checks)

    # Step 7: reported, not part of the rule.
    seen = compare(games, sigma, [SEEN_SEASON], allow_test=True)
    retro = compare(games, sigma, [RETROSPECTIVE_SEASON])
    truth = outcomes(games)
    sims = {}
    for spec, scale in ((V1, json.loads(V1.sim_path.read_text())["game_scale"]), (V1_1, sim["game_scale"])):
        model, _, obs = build_model(games, sigma, spec=spec)
        sims[spec.version] = season_projections(model, games, obs, set(SIM_SEASONS), args.sims, scale)
        print(f"season sim {spec.version} ({time.time() - t0:.0f}s)")
    sim_diff = paired(sims[VERSION], sims[V1.version], truth)

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V1_1.params_path)
    m, m1 = params["model"], json.loads(PARAMS_PATH.read_text())["model"]
    w_rows = [f"| {k} | {m1['game']['w'].get(k, 0):+.3f} | {m['game']['w'][k]:+.3f} |" for k in m["game"]["w"]]
    retro_label = f"{RETROSPECTIVE_SEASON} to date"
    L = ["# ratings-v1.1: who plays, corrected (MS-060)", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design pre-registered in "
         "`ratings/design_v1_1.py` (merged before any fit). Model estimates, not betting advice._", "",
         "## Result", "",
         f"**{'Adopted' if adopted else 'Not adopted: ratings-v1 stays the shown version'}.** Rule (all must hold):", "",
         *[f"- {'✓' if ok else '✗'} {c}" for c, ok in checks], "",
         "## What changed in the fit (2016–22)", "",
         f"QB settings: half-life {m['qb']['half_life_days']:.0f} days (v1 {m1['qb']['half_life_days']:.0f}), prior "
         f"{m['qb']['prior_dropbacks']:.0f} dropbacks (v1 {m1['qb']['prior_dropbacks']:.0f}), baseline half-life "
         f"{m['qb']['baseline_half_life_days']:.0f} days (v1 {m1['qb']['baseline_half_life_days']:.0f}). Margin scale "
         f"{m['margin_dist']['scale']:.3f} (v1 {m1['margin_dist']['scale']:.3f}); season-simulation game scale "
         f"{sim['game_scale']:.3f} (v1 {json.loads(V1.sim_path.read_text())['game_scale']:.3f}).", "",
         "| Game-layer weight | ratings-v1 | ratings-v1.1 |", "|---|---|---|", *w_rows, "",
         f"In-sample margin MAE: v1.1 {m['meta']['selection']['in_sample_mae']:.3f}; with the actual starter in hindsight "
         f"{m['meta']['qb']['in_sample_mae']['oracle starter (actual QB, hindsight)']:.3f}.", "",
         *attribution_lines(games, sigma, disagree),
         "## Validation, 2023–24 (walk-forward, paired by game; the adoption rule)", "",
         *metric_lines(val, "2023–24", disagree), "",
         f"## {SEEN_SEASON} (seen: ratings-v1's one-time test season, so a labelled re-run, never a test for v1.1)", "",
         *metric_lines(seen, str(SEEN_SEASON), disagree), "",
         f"## {retro_label} (retrospective: rebuilt from today's nflverse files, not a forward test)", "",
         *metric_lines(retro, retro_label, disagree), "",
         "## Season simulation, 2016–24 (weeks 1+, v1.1 minus v1; 95% interval resampling seasons)", "",
         "| Metric | Difference | Low | High |", "|---|---|---|---|",
         *[f"| {r.metric} | {r.difference:+.4f} | {r.low:+.4f} | {r.high:+.4f} |" for r in sim_diff.itertuples()], "",
         "Brier scores for v1.1 by bucket:", "",
         "| Bucket | Projections | " + " | ".join(n for *_, n in TARGETS) + " | Wins MAE |",
         "|---|---|" + "---|" * (len(TARGETS) + 1),
         *[f"| {r['bucket']} | {r['projections']} | " + " | ".join(f"{r[n]:.4f}" for *_, n in TARGETS) + f" | {r['Wins MAE']:.2f} |"
           for _, r in score(sims[VERSION], truth).iterrows()], "",
         "Starter accuracy by era and the miss analysis: `reports/starter-audit.md`.", ""]
    Path(args.report).write_text("\n".join(L))
    if adopted:
        RECORDS.mkdir(parents=True, exist_ok=True)
        for name, kind, seasons, preds, notes in (
                ("validation-2023-24", "validation", "2023-2024", val, "pre-registered adoption check vs frozen ratings-v1"),
                ("seen-2025", "validation", "2025 (seen)", seen,
                 "re-run on ratings-v1's one-time test season: seen, so not a test of ratings-v1.1"),
                (f"retrospective-{RETROSPECTIVE_SEASON}", "validation", f"{RETROSPECTIVE_SEASON} (retrospective)", retro,
                 "rebuilt from final nflverse files after the games: not a forward test")):
            (RECORDS / f"{VERSION}-{name}.json").write_text(json.dumps(record(kind, seasons, preds, notes, code, ran, sha),
                                                                       indent=2) + "\n")
    else:
        V1_1.params_path.unlink()
        V1_1.sim_path.unlink()
    print("\n".join(L[4:12]))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
