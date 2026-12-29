"""ratings-v5 (MS-162): fit, gate 1 and the reported comparisons, as pre-registered in design_v5.py -> ratings/params_v5.json,
simulation_v5.json, reports/ratings-v5.md and reports/model_runs/ratings-v5-*.json. ratings-v3's game layer with its
qb feature split into an expected change of starter and the same starter's drift, plus first starts (qb_v5.py),
refitted jointly by OLS on 2016-22 on top of v3's fitted filters, special teams, luck and QB layer; gate 1 against
ratings-v3 on 2023-24 and 2026. The close-taught research variant ratings-v5m is scored beside it and never saved.
ratings-v3's files are only read.

    MARKETSCOPE_PBP_BUILD=7 PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v5
"""

from __future__ import annotations

import argparse
import copy
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..eval.metrics import score_table
from ..eval.run_benchmarks import prepare
from ..eval.walkforward import run_models, walk_forward
from .design_v5 import (FIT_SEASONS, P_EXPECTED, QB_FEATURES, RESEARCH_VARIANT, RETROSPECTIVE_SEASON, SEEN_SEASON,
                        VALIDATION_SEASONS, VERSION)
from .engine import GameLayer
from .factors import RecordingKalman
from .live import build_model
from .margin_dist import MarginDistribution, fit_scale
from .qb_v5 import debut_sides, early_starters
from .v1_2 import COLS_V5, fit_params, fmt, lines, record, sim_params
from .version import V3, V5, params_sha256

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v5.md"
RECORDS = ROOT / "reports" / "model_runs"
REF = V3.version
DESIGN = "design_v5.py"
GATED = (*VALIDATION_SEASONS, RETROSPECTIVE_SEASON)
BOOTSTRAP, SEED = 2000, 2026


def passes(preds: pd.DataFrame) -> tuple[bool, pd.Series]:
    r = score_table(preds[preds["model"].isin([REF, VERSION])], REF).set_index("model").loc[VERSION]
    return bool(r["d_margin_mae"] <= 0 and r["d_log_loss"] <= 0), r


def ols(A: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """OLS coefficients and HC1 standard errors."""
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    e = y - A @ beta
    bread = np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(bread @ (A.T @ (A * (e ** 2)[:, None])) @ bread) * len(y) / (len(y) - A.shape[1]))
    return beta, se


def taught(params: dict, X: pd.DataFrame, close: pd.Series) -> tuple[dict, dict]:
    """ratings-v5m (research only): the QB weights from an OLS of the close on v5's features (2016-22), the rest
    refitted on actual margins less the taught terms; the margin scale refitted on those in-sample margins."""
    X = X.join(close.rename("close_margin"), how="inner").dropna(subset=["close_margin"])
    A = X[COLS_V5 + ["home"]].to_numpy(float)
    b_close, se_close = ols(A, X["close_margin"].to_numpy(float))
    w_t = {c: float(b) for c, b in zip(COLS_V5, b_close) if c in QB_FEATURES}
    rest = [c for c in COLS_V5 if c not in QB_FEATURES]
    offset = sum(X[c].to_numpy(float) * w for c, w in w_t.items())
    y = X["actual_margin"].to_numpy(float)
    b_rest, _ = ols(X[rest + ["home"]].to_numpy(float), y - offset)
    p = copy.deepcopy(params)
    g = p["model"]["game"]
    g["w"] = {c: (w_t[c] if c in w_t else float(b_rest[rest.index(c)])) for c in COLS_V5}
    g["c"] = float(b_rest[-1])
    pred = X[COLS_V5].to_numpy(float) @ np.array([g["w"][c] for c in COLS_V5]) + X["home"].to_numpy(float) * g["c"]
    md = p["model"]["margin_dist"]
    md["scale"] = fit_scale(MarginDistribution(md["shape_scale_close"], md["weights"]), pred, y).scale
    return p, {"teacher": {c: (float(b), float(s)) for c, b, s in zip(COLS_V5, b_close, se_close) if c in QB_FEATURES},
               "games": int(len(X))}


def recorded(games: pd.DataFrame, sigma: float, spec, params: dict | None, seasons) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A version's pre-game features and predictions for `seasons` (2025 allowed: it is reported, labeled seen), and
    its expected-starter table."""
    if params is None:
        params = json.loads(spec.params_path.read_text())
    model, starters, _ = build_model(games, sigma, spec=spec, params=params, cls=RecordingKalman)
    preds = walk_forward(games, model, list(seasons), allow_test=True)
    X = pd.DataFrame(model.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    return X.join(preds.set_index("game_id")[["season", "margin", "actual_margin"]], how="inner"), starters


def subsets(starters: pd.DataFrame, games: pd.DataFrame) -> dict[str, set[str]]:
    """Game ids with an expected change (either team), with a first start (either team's P > 0), and MS-157's
    anticipated changes (the actual starter differs from the previous one and was expected, p_exp >= P_EXPECTED)."""
    st = starters
    prev = st["prev_qb"].map(lambda q: isinstance(q, str))
    expected = st[prev & (st["exp_qb"] != st["prev_qb"])]
    deb = debut_sides(starters, games, early_starters())
    first = {gid for (gid, _), v in deb.items() if v > 0}
    has = st["actual_qb"].notna() & prev
    ant = st[has & (st["actual_qb"] != st["prev_qb"]) & (st["exp_qb"] == st["actual_qb"]) & (st["p_exp"] >= P_EXPECTED)]
    return {"expected change": set(expected["game_id"]), "first start": first, "anticipated": set(ant["game_id"])}


def slope(X: pd.DataFrame, contrib: pd.Series, ids: set[str]) -> dict:
    """MS-157's Q1 on a version: OLS slope of the residual on its QB contribution, game bootstrap."""
    d = pd.DataFrame({"r": X["actual_margin"] - X["margin"], "x": contrib}).loc[lambda f: f.index.isin(ids)].dropna()

    def b(f):
        v = np.var(f["x"].to_numpy())
        return float(np.cov(f["x"], f["r"], bias=True)[0, 1] / v) if v > 0 else np.nan
    rng = np.random.default_rng(SEED)
    draws = np.array([b(d.iloc[rng.integers(0, len(d), len(d))]) for _ in range(BOOTSTRAP)])
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return {"value": b(d), "lo": float(lo), "hi": float(hi), "n": len(d)}


def main() -> None:
    from ..pbp import PBP_BUILD

    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(REPORT))
    args = ap.parse_args()
    if PBP_BUILD != V5.pbp_build:
        raise SystemExit("ratings-v5 is fitted in the nflfastR 7.0 build: set MARKETSCOPE_PBP_BUILD=7")
    if V5.params_path.exists():
        raise SystemExit(f"{V5.params_path.name} exists: ratings-v5 has been fitted. It is never refitted.")
    t0 = time.time()
    games, sigma, _ = prepare()
    base = json.loads(V3.params_path.read_text())
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()

    params, X, se = fit_params(games, sigma, spec=V5, seasons=FIT_SEASONS, design=f"{DESIGN} ({code})", base=base)
    V5.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    w = params["model"]["game"]["w"]
    print(f"fitted ({time.time() - t0:.0f}s): " + ", ".join(f"{c} {w[c]:+.3f}" for c in QB_FEATURES), flush=True)

    harness = run_models(games, {VERSION: lambda: build_model(games, sigma, spec=V5)[0]}, [max(FIT_SEASONS)])
    Xl = X[X["season"] == max(FIT_SEASONS)]
    layer = GameLayer(**params["model"]["game"])
    recon = Xl[COLS_V5].to_numpy(float) @ np.array([w[c] for c in COLS_V5]) + Xl["home"].to_numpy(float) * layer.c
    hm = harness.set_index("game_id").loc[Xl.index, "margin"].to_numpy()
    reproduces = bool(np.allclose(recon, hm, atol=1e-6))
    print(f"harness reproduces the fitted layer: {reproduces}", flush=True)
    sim = sim_params(games, sigma, spec=V5, seasons=FIT_SEASONS)
    V5.sim_path.write_text(json.dumps(sim, indent=2) + "\n")
    p_m, meta_m = taught(params, X, games.set_index("game_id")["close_margin"])
    print("v5m (research): " + ", ".join(f"{c} {p_m['model']['game']['w'][c]:+.3f}" for c in QB_FEATURES), flush=True)

    factories = {REF: lambda: build_model(games, sigma, spec=V3)[0], VERSION: lambda: build_model(games, sigma, spec=V5)[0],
                 RESEARCH_VARIANT: lambda: build_model(games, sigma, spec=V5, params=p_m)[0]}
    val = run_models(games, factories, list(VALIDATION_SEASONS))
    retro = run_models(games, factories, [RETROSPECTIVE_SEASON])
    seen = run_models(games, factories, [SEEN_SEASON], allow_test=True)
    ok_val, g_val = passes(val)
    ok_retro, g_retro = passes(retro)
    passed = reproduces and ok_val and ok_retro
    print(f"gate 1: 2023-24 Δ MAE {g_val['d_margin_mae']:+.3f}, Δ LL {g_val['d_log_loss']:+.4f}; 2026 Δ MAE "
          f"{g_retro['d_margin_mae']:+.3f}, Δ LL {g_retro['d_log_loss']:+.4f}: {'pass' if passed else 'FAIL'}", flush=True)

    # Reported: subsets of the gated periods, MS-157's Q1 on v3 and v5 (2023-26), every season.
    later = (*GATED[:2], SEEN_SEASON, RETROSPECTIVE_SEASON)
    X5, st5 = recorded(games, sigma, V5, None, later)
    X3, _ = recorded(games, sigma, V3, None, later)
    sub = subsets(st5, games)
    c5 = sum(X5[c] * w[c] for c in QB_FEATURES)
    c3 = X3["qb"] * base["model"]["game"]["w"]["qb"]
    q1 = {REF: slope(X3, c3, sub["anticipated"]), VERSION: slope(X5, c5, sub["anticipated"])}
    every = run_models(games, {k: factories[k] for k in (REF, VERSION)},
                       [s for s in range(min(FIT_SEASONS), RETROSPECTIVE_SEASON + 1) if s != SEEN_SEASON])
    every = pd.concat([every, seen[seen["model"].isin([REF, VERSION])]])

    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V5.params_path)
    w3 = base["model"]["game"]
    se_of = dict(zip(COLS_V5 + ["home"], se))
    wm = p_m["model"]["game"]["w"]
    by_season = []
    for s, p in every.groupby("season"):
        r = score_table(p, REF).set_index("model").loc[VERSION]
        label = " (in-sample)" if s in FIT_SEASONS else " (seen)" if s == SEEN_SEASON else ""
        by_season.append(f"| {s}{label} | {int(r['games'])} | {fmt(r, 'margin_mae', 3)} | {fmt(r, 'log_loss', 4)} |")
    gated = pd.concat([val, retro])
    sub_lines = []
    for name in ("expected change", "first start"):
        part = gated[gated["game_id"].isin(sub[name])]
        sub_lines += lines(part, REF, f"{name.capitalize()}, 2023–24 and {RETROSPECTIVE_SEASON} "
                                      f"({part['game_id'].nunique()} games)") if len(part) else [f"_{name}: none_", ""]

    def q1_line(k):
        q = q1[k]
        return f"| {k} | {q['value']:+.2f} ({q['lo']:+.2f} to {q['hi']:+.2f}) | {q['n']} |"
    L = ["# ratings-v5: fit and gate 1", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design "
         f"pre-registered in `ratings/{DESIGN}` (MS-162), merged before this fit. Model estimates, not betting advice._", "",
         "## Result", "",
         f"**Gate 1 {'passed' if passed else 'failed'}.** Paired against ratings-v3, walk-forward (rule: Δ margin MAE ≤ 0 "
         f"and Δ log loss ≤ 0 in both periods; the harness reproduces the fitted layer: "
         f"{'yes' if reproduces else 'NO'}).", "",
         f"- 2023–24 (optimistic: MS-157 saw these seasons): Δ margin MAE {fmt(g_val, 'margin_mae', 3)}, Δ log loss "
         f"{fmt(g_val, 'log_loss', 4)}: {'passes' if ok_val else 'fails'}.",
         f"- {RETROSPECTIVE_SEASON} to date (MS-157 saw it through week 16): Δ margin MAE "
         f"{fmt(g_retro, 'margin_mae', 3)}, Δ log loss {fmt(g_retro, 'log_loss', 4)}: "
         f"{'passes' if ok_retro else 'fails'}.", "",
         ("ratings-v5 is a live candidate beside v1.1, v1.2 and v3; gate 2 at 40 forward games against the shown "
          "version." if passed else "ratings-v5 is not run live; its files are removed and this report is the record."),
         "",
         "## The fitted game layer", "",
         "Points of margin per unit of each feature (home minus away). The QB terms are in points per point of "
         "v3's QB term (league dropbacks × rating gap); qb_debut is points per first start, beyond the replacement-level "
         f"rating. ratings-v3's single qb weight is {w3['w']['qb']:+.3f}.", "",
         "| Feature | ratings-v3 (2016–22) | ratings-v5 (2016–22) | HC1 t | ratings-v5m (research, close-taught) |",
         "|---|---|---|---|---|",
         *[f"| {c} | {w3['w'][c]:+.3f} | {w[c]:+.3f} | {w[c] / se_of[c]:+.1f} | {wm[c]:+.3f} |" if c in w3["w"] else
           f"| {c} | – | {w[c]:+.3f} | {w[c] / se_of[c]:+.1f} | {wm[c]:+.3f} |" for c in COLS_V5],
         f"| home | {w3['c']:+.3f} | {layer.c:+.3f} | {layer.c / se_of['home']:+.1f} | "
         f"{p_m['model']['game']['c']:+.3f} |", "",
         "The close-taught weights' own HC1 standard errors (OLS of the close, " f"{meta_m['games']} games): " +
         "; ".join(f"{c} {b:+.3f} (SE {s:.3f})" for c, (b, s) in meta_m["teacher"].items()) + ". ratings-v5m is "
         "research only (football rule 7): it is scored below and never run live.", "",
         f"In-sample margin MAE {params['model']['meta']['selection']['in_sample_mae']:.3f}. Margin scale "
         f"{params['model']['margin_dist']['scale']:.3f}; season-simulation game scale {sim['game_scale']:.3f}.", "",
         "## 2023–24 (gate 1)", "", *lines(val, REF, "Walk-forward, paired by game"),
         f"## {RETROSPECTIVE_SEASON} to date (gate 1, retrospective)", "", *lines(retro, REF, f"{RETROSPECTIVE_SEASON} to date"),
         f"## {SEEN_SEASON} (seen, labeled)", "", *lines(seen, REF, str(SEEN_SEASON)),
         "## Quarterback games (reported)", "", *sub_lines,
         "MS-157's Q1 on each version: in anticipated changes 2023–26 (2025 seen), the slope of the residual on the "
         "version's own QB contribution (0 = the term is the right size; game bootstrap).", "",
         "| Version | Slope | Games |", "|---|---|---|", q1_line(REF), q1_line(VERSION), "",
         "## Every season", "", "| Season | Games | Δ margin MAE vs v3 | Δ log loss |", "|---|---|---|---|", *by_season, ""]
    Path(args.report).write_text("\n".join(L))
    if passed:
        RECORDS.mkdir(parents=True, exist_ok=True)
        pair = [REF, VERSION]
        for name, seasons, preds, notes in (
                ("validation-2023-24", "2023-2024", val, "gate 1 vs ratings-v3 (optimistic: MS-157 saw these seasons)"),
                (f"retrospective-{RETROSPECTIVE_SEASON}", f"{RETROSPECTIVE_SEASON} (retrospective)", retro,
                 "gate 1 vs ratings-v3, rebuilt from final nflverse files after the games: not a forward test"),
                ("seen-2025", "2025 (seen)", seen, "re-run on ratings-v1's one-time test season")):
            (RECORDS / f"{VERSION}-{name}.json").write_text(json.dumps(
                record("validation", seasons, preds[preds["model"].isin(pair)], notes, code, ran, sha, version=VERSION,
                       ref=REF), indent=2) + "\n")
    else:
        V5.params_path.unlink()
        V5.sim_path.unlink()
    print("\n".join(L[4:10]))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
