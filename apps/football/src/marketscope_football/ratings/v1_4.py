"""ratings-v1.4: fit, gate 1 and the reported comparisons, as pre-registered in design_v1_4.py (f24e417) ->
ratings/params_v1_4.json, simulation_v1_4.json, reports/ratings-v1.4.md and reports/model_runs/ratings-v1.4-*.json.
v1.2's procedure (v1_2.py) with the four memory-matched availability features replaced by one player-value term
(player_values_v1_4.py, MS-067b's C3), fitted on 2017-22, and gate 1 against ratings-v1.2. ratings-v1.2's files are
only read.

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v1_4
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..eval.metrics import score_table
from ..eval.run_benchmarks import prepare
from .design_v1_4 import FIT_SEASONS, RETROSPECTIVE_SEASON, SEEN_SEASON, VALIDATION_SEASONS, VERSION
from .engine import GameLayer
from .v1_2 import COLS, COLS_V1_4, compare, fit_params, fmt, lines, record, sim_params
from .version import V1_2, V1_4, params_sha256

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v1.4.md"
RECORDS = ROOT / "reports" / "model_runs"
REF = V1_2.version


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(REPORT))
    args = ap.parse_args()
    if V1_4.params_path.exists():
        raise SystemExit(f"{V1_4.params_path.name} exists: ratings-v1.4 has been fitted. It is never refitted.")
    t0 = time.time()
    games, sigma, _ = prepare()

    params, X, se = fit_params(games, sigma, spec=V1_4, seasons=FIT_SEASONS, design="design_v1_4.py (f24e417)")
    V1_4.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    w = params["model"]["game"]["w"]
    print(f"fitted ({time.time() - t0:.0f}s): {w}", flush=True)

    harness = compare(games, sigma, {VERSION: V1_4}, [max(FIT_SEASONS)])
    Xl = X[X["season"] == max(FIT_SEASONS)]
    layer = GameLayer(**params["model"]["game"])
    recon = Xl[COLS_V1_4].to_numpy(float) @ np.array([w[c] for c in COLS_V1_4]) + Xl["home"].to_numpy(float) * layer.c
    hm = harness.set_index("game_id").loc[Xl.index, "margin"].to_numpy()
    reproduces = bool(np.allclose(recon, hm, atol=1e-6))
    print(f"harness reproduces the fitted layer: {reproduces}", flush=True)
    sim = sim_params(games, sigma, spec=V1_4, seasons=FIT_SEASONS)
    V1_4.sim_path.write_text(json.dumps(sim, indent=2) + "\n")

    pair = {REF: V1_2, VERSION: V1_4}
    val = compare(games, sigma, pair, list(VALIDATION_SEASONS))
    gate = score_table(val, REF).set_index("model").loc[VERSION]
    passed = bool(reproduces and gate["d_margin_mae"] <= 0 and gate["d_log_loss"] <= 0)
    print(f"gate 1: Δ MAE {gate['d_margin_mae']:+.3f}, Δ LL {gate['d_log_loss']:+.4f}: {'pass' if passed else 'FAIL'}",
          flush=True)
    seen = compare(games, sigma, pair, [SEEN_SEASON], allow_test=True)
    retro = compare(games, sigma, pair, [RETROSPECTIVE_SEASON])

    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V1_4.params_path)
    w12 = json.loads(V1_2.params_path.read_text())["model"]["game"]
    L = ["# ratings-v1.4: fit and gate 1", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design pre-registered "
         "in `ratings/design_v1_4.py` (f24e417), merged before this fit; player values `ratings/player_values_v1_4.json` (CC-BY-SA 4.0, FTN Data via nflverse). Model estimates, not betting advice._", "",
         "## Result", "",
         f"**Gate 1 {'passed' if passed else 'failed'}.** 2023–24, walk-forward, paired against ratings-v1.2: Δ margin MAE "
         f"{fmt(gate, 'margin_mae', 3)}, Δ log loss {fmt(gate, 'log_loss', 4)} (rule: both ≤ 0; the harness reproduces "
         f"the fitted layer: {'yes' if reproduces else 'NO'}).", "",
         ("ratings-v1.4 runs live as a candidate from the next run; gate 2 at 40 forward games against the shown version."
          if passed else "ratings-v1.4 is not run live; its files are removed and this report is the record."), "",
         "Optimistic by construction (MS-067b's rolling origin 2019–26, which chose this term, includes 2023–24). Fitted "
         "on 2017–22, one season fewer than v1.2, because player values need a previous season's lineup window.", "",
         "## The fitted game layer", "",
         "| Feature | ratings-v1.2 (2016–22) | ratings-v1.4 (2017–22) | HC1 t |", "|---|---|---|---|",
         *[f"| {c} | {w12['w'][c]:+.3f} | – | – |" for c in COLS if c not in COLS_V1_4],
         *[f"| {c} | {w12['w'].get(c, float('nan')):+.3f} | {w[c]:+.3f} | {w[c] / se[i]:+.1f} |" for i, c in enumerate(COLS_V1_4)],
         f"| home | {w12['c']:+.3f} | {layer.c:+.3f} | {layer.c / se[-1]:+.1f} |", "",
         f"In-sample margin MAE {params['model']['meta']['selection']['in_sample_mae']:.3f}. Margin scale "
         f"{params['model']['margin_dist']['scale']:.3f}; season-simulation game scale {sim['game_scale']:.3f}.", "",
         "## 2023–24 (gate 1)", "", *lines(val, REF, "Walk-forward, paired by game"),
         f"## {SEEN_SEASON} (seen, labeled)", "", *lines(seen, REF, str(SEEN_SEASON)),
         f"## {RETROSPECTIVE_SEASON} to date (retrospective)", "", *lines(retro, REF, f"{RETROSPECTIVE_SEASON} to date")]
    Path(args.report).write_text("\n".join(L))
    if passed:
        RECORDS.mkdir(parents=True, exist_ok=True)
        for name, seasons, preds, notes in (
                ("validation-2023-24", "2023-2024", val, "gate 1 vs ratings-v1.2 (optimistic: the player-value term was chosen on seasons including these)"),
                ("seen-2025", "2025 (seen)", seen, "re-run on ratings-v1's one-time test season"),
                (f"retrospective-{RETROSPECTIVE_SEASON}", f"{RETROSPECTIVE_SEASON} (retrospective)", retro,
                 "rebuilt from final nflverse files after the games: not a forward test")):
            (RECORDS / f"{VERSION}-{name}.json").write_text(json.dumps(
                record("validation", seasons, preds, notes, code, ran, sha, version=VERSION, ref=REF), indent=2) + "\n")
    else:
        V1_4.params_path.unlink()
        V1_4.sim_path.unlink()
    print("\n".join(L[4:9]))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
