"""ratings-v4: fit, gate 1 and the reported comparisons, as pre-registered in design_v4.py -> ratings/params_v4.json,
simulation_v4.json, reports/ratings-v4.md and reports/model_runs/ratings-v4-*.json. ratings-v3's game layer with
one added feature, AVAIL_V4 = (p - a) x MS-106 player value (value_history.team_terms), refitted jointly by OLS on
2016-22 on top of v3's fitted filters, special teams, luck and QB layer; gate 1 against ratings-v3 on 2023-24 and
2026. ratings-v3's files are only read. Needs fixtures/model/local/value_history.parquet (ratings.value_history).

    MARKETSCOPE_PBP_BUILD=7 PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.v4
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
from .design_v4 import (BIG_ABSENCE, FIT_SEASONS, RETROSPECTIVE_SEASON, SEEN_SEASON, VALIDATION_SEASONS, VALUE_FROM,
                        VERSION)
from .engine import GameLayer
from .v1_2 import COLS_V4, compare, fit_params, fmt, lines, record, recorded_matrix, sim_params
from .v1_2_inputs import AVAIL_V4
from .version import V3, V4, params_sha256

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports" / "ratings-v4.md"
RECORDS = ROOT / "reports" / "model_runs"
REF = V3.version
DESIGN = "design_v4.py"


def passes(preds: pd.DataFrame) -> tuple[bool, pd.Series]:
    r = score_table(preds, REF).set_index("model").loc[VERSION]
    return bool(r["d_margin_mae"] <= 0 and r["d_log_loss"] <= 0), r


def big_subset(preds: pd.DataFrame, term: pd.Series) -> pd.DataFrame:
    """The paired predictions of games with |AVAIL_V4| >= BIG_ABSENCE (reported only)."""
    big = set(term[term.abs() >= BIG_ABSENCE].index)
    return preds[preds["game_id"].isin(big)]


def main() -> None:
    from ..pbp import PBP_BUILD

    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(REPORT))
    args = ap.parse_args()
    if PBP_BUILD != V4.pbp_build:
        raise SystemExit("ratings-v4 is fitted in the nflfastR 7.0 build: set MARKETSCOPE_PBP_BUILD=7")
    if V4.params_path.exists():
        raise SystemExit(f"{V4.params_path.name} exists: ratings-v4 has been fitted. It is never refitted.")
    t0 = time.time()
    games, sigma, _ = prepare()
    base = json.loads(V3.params_path.read_text())
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()

    params, X, se = fit_params(games, sigma, spec=V4, seasons=FIT_SEASONS, design=f"{DESIGN} ({code})", base=base)
    V4.params_path.write_text(json.dumps(params, indent=2, default=lambda o: o.item()) + "\n")
    w = params["model"]["game"]["w"]
    print(f"fitted ({time.time() - t0:.0f}s): {AVAIL_V4} {w[AVAIL_V4]:+.3f}", flush=True)

    harness = compare(games, sigma, {VERSION: V4}, [max(FIT_SEASONS)])
    Xl = X[X["season"] == max(FIT_SEASONS)]
    layer = GameLayer(**params["model"]["game"])
    recon = Xl[COLS_V4].to_numpy(float) @ np.array([w[c] for c in COLS_V4]) + Xl["home"].to_numpy(float) * layer.c
    hm = harness.set_index("game_id").loc[Xl.index, "margin"].to_numpy()
    reproduces = bool(np.allclose(recon, hm, atol=1e-6))
    print(f"harness reproduces the fitted layer: {reproduces}", flush=True)
    sim = sim_params(games, sigma, spec=V4, seasons=FIT_SEASONS)
    V4.sim_path.write_text(json.dumps(sim, indent=2) + "\n")

    pair = {REF: V3, VERSION: V4}
    val = compare(games, sigma, pair, list(VALIDATION_SEASONS))
    retro = compare(games, sigma, pair, [RETROSPECTIVE_SEASON])
    seen = compare(games, sigma, pair, [SEEN_SEASON], allow_test=True)
    ok_val, g_val = passes(val)
    ok_retro, g_retro = passes(retro)
    passed = reproduces and ok_val and ok_retro
    print(f"gate 1: 2023-24 Δ MAE {g_val['d_margin_mae']:+.3f}, Δ LL {g_val['d_log_loss']:+.4f}; 2026 Δ MAE "
          f"{g_retro['d_margin_mae']:+.3f}, Δ LL {g_retro['d_log_loss']:+.4f}: {'pass' if passed else 'FAIL'}", flush=True)

    # Reported: the term in every gated game (walk-forward features; the recorder refuses the held-out 2025) and the
    # big-absence subset of 2023-24 and 2026.
    later = recorded_matrix(games, sigma, params, [*VALIDATION_SEASONS, RETROSPECTIVE_SEASON], V4)
    term = pd.concat([X[AVAIL_V4], later[AVAIL_V4]])
    term = term[~term.index.duplicated(keep="last")]
    every = compare(games, sigma, pair, [s for s in range(min(FIT_SEASONS), RETROSPECTIVE_SEASON + 1)
                                         if s != SEEN_SEASON]).pipe(lambda p: pd.concat([p, seen]))
    big = big_subset(every[every["season"].isin([*VALIDATION_SEASONS, RETROSPECTIVE_SEASON])], term)

    ran = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sha = params_sha256(V4.params_path)
    w3 = base["model"]["game"]
    se_of = dict(zip(COLS_V4 + ["home"], se))
    by_season = []
    for s, p in every.groupby("season"):
        r = score_table(p, REF).set_index("model").loc[VERSION]
        label = " (in-sample)" if s in FIT_SEASONS else " (seen)" if s == SEEN_SEASON else ""
        by_season.append(f"| {s}{label} | {int(r['games'])} | {fmt(r, 'margin_mae', 3)} | {fmt(r, 'log_loss', 4)} |")
    L = ["# ratings-v4: fit and gate 1", "",
         f"_Generated {ran[:16].replace('T', ' ')} UTC · code `{code}` · params sha256 `{sha[:12]}`. Design "
         f"pre-registered in `ratings/{DESIGN}`, merged before this fit. Player values: MS-106 (MS-114's value history; "
         "derived from FTN Data via nflverse, CC-BY-SA 4.0). Model estimates, not betting advice._", "",
         "## Result", "",
         f"**Gate 1 {'passed' if passed else 'failed'}.** Paired against ratings-v3, walk-forward (rule: Δ margin MAE ≤ 0 "
         f"and Δ log loss ≤ 0 in both periods; the harness reproduces the fitted layer: "
         f"{'yes' if reproduces else 'NO'}).", "",
         f"- 2023–24 (optimistic: MS-114 saw these seasons): Δ margin MAE {fmt(g_val, 'margin_mae', 3)}, Δ log loss "
         f"{fmt(g_val, 'log_loss', 4)}: {'passes' if ok_val else 'fails'}.",
         f"- {RETROSPECTIVE_SEASON} to date (never seen by MS-114): Δ margin MAE {fmt(g_retro, 'margin_mae', 3)}, "
         f"Δ log loss {fmt(g_retro, 'log_loss', 4)}: {'passes' if ok_retro else 'fails'}.", "",
         ("ratings-v4 is a live candidate once its live values agree with the history (design_v4.py); gate 2 at 40 "
          "forward games against the shown version." if passed else
          "ratings-v4 is not run live; its files are removed and this report is the record."), "",
         "## The fitted game layer", "",
         f"The value term's weight is {w[AVAIL_V4]:+.3f} (HC1 SE {se_of[AVAIL_V4]:.3f}) points of margin per point of "
         f"(p − a) × value; MS-114's C5b slope was −0.38. The term is 0 before {VALUE_FROM}.", "",
         "| Feature | ratings-v3 (2016–22) | ratings-v4 (2016–22) | HC1 t |", "|---|---|---|---|",
         *[f"| {c} | {w3['w'][c]:+.3f} | {w[c]:+.3f} | {w[c] / se_of[c]:+.1f} |" if c in w3["w"] else
           f"| {c} | – | {w[c]:+.3f} | {w[c] / se_of[c]:+.1f} |" for c in COLS_V4],
         f"| home | {w3['c']:+.3f} | {layer.c:+.3f} | {layer.c / se_of['home']:+.1f} |", "",
         f"In-sample margin MAE {params['model']['meta']['selection']['in_sample_mae']:.3f}. Margin scale "
         f"{params['model']['margin_dist']['scale']:.3f}; season-simulation game scale {sim['game_scale']:.3f}.", "",
         "## 2023–24 (gate 1)", "", *lines(val, REF, "Walk-forward, paired by game"),
         f"## {RETROSPECTIVE_SEASON} to date (gate 1, retrospective)", "", *lines(retro, REF, f"{RETROSPECTIVE_SEASON} to date"),
         f"## {SEEN_SEASON} (seen, labeled)", "", *lines(seen, REF, str(SEEN_SEASON)),
         f"## Big absences (|AVAIL_V4| ≥ {BIG_ABSENCE:g} points), 2023–24 and {RETROSPECTIVE_SEASON} (reported)", "",
         *(lines(big, REF, f"{big['game_id'].nunique()} games") if len(big) else ["_none_", ""]),
         "## Every season", "", "| Season | Games | Δ margin MAE vs v3 | Δ log loss |", "|---|---|---|---|", *by_season, ""]
    Path(args.report).write_text("\n".join(L))
    if passed:
        RECORDS.mkdir(parents=True, exist_ok=True)
        for name, seasons, preds, notes in (
                ("validation-2023-24", "2023-2024", val, "gate 1 vs ratings-v3 (optimistic: MS-114 saw these seasons)"),
                (f"retrospective-{RETROSPECTIVE_SEASON}", f"{RETROSPECTIVE_SEASON} (retrospective)", retro,
                 "gate 1 vs ratings-v3, rebuilt from final nflverse files after the games: not a forward test"),
                ("seen-2025", "2025 (seen)", seen, "re-run on ratings-v1's one-time test season")):
            (RECORDS / f"{VERSION}-{name}.json").write_text(json.dumps(
                record("validation", seasons, preds, notes, code, ran, sha, version=VERSION, ref=REF), indent=2) + "\n")
    else:
        V4.params_path.unlink()
        V4.sim_path.unlink()
    print("\n".join(L[4:10]))
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
