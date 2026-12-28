"""MS-157 export (design_ms157.py): per game, each version's walk-forward margin and QB contribution, with its
expected-starter table. Run once per play-by-play build (a process reads one build, ADR-122):

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms157                          # ratings-v1.1
    MARKETSCOPE_PBP_BUILD=7 PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.ms157  # ratings-v3

Writes fixtures/model/local/ms157_<version>_{games,starters}.parquet (local; the research runner
marketscope_research.run_ms157 scores them). No parameter is fitted here: both versions' files are only read.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..eval.run_benchmarks import prepare
from ..eval.walkforward import walk_forward
from .design_ms157 import SEASONS
from .factors import RecordingKalman
from .version import V1_1, V3

LOCAL = Path(__file__).resolve().parents[5] / "fixtures" / "model" / "local"
STARTER_COLUMNS = ["game_id", "team", "season", "week", "exp_qb", "alt_qb", "p_exp", "prev_qb", "actual_qb"]


def frames(X: pd.DataFrame, preds: pd.DataFrame, w_qb: float, games: pd.DataFrame) -> pd.DataFrame:
    g = games.set_index("game_id")
    out = preds.set_index("game_id")[["season", "week", "margin", "actual_margin"]].join(X[["qb"]], how="inner")
    out["qb_contrib"] = w_qb * out["qb"]
    out["home"], out["away"] = g["home"].reindex(out.index), g["away"].reindex(out.index)
    out["close_margin"] = g["close_margin"].reindex(out.index)
    return out.reset_index().rename(columns={"qb": "qb_feature"})


def export(version: str) -> None:
    from .live import build_model

    games, sigma, _ = prepare()
    spec = V3 if version == V3.version else V1_1
    params = json.loads(spec.params_path.read_text())
    model, starters, _ = build_model(games, sigma, spec=spec, params=params, cls=RecordingKalman)
    preds = walk_forward(games, model, list(SEASONS), allow_test=True)  # 2025 labeled seen by the runner
    X = pd.DataFrame(model.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    out = frames(X, preds, float(params["model"]["game"]["w"]["qb"]), games)
    from .qb import player_names

    st = starters[[c for c in STARTER_COLUMNS if c in starters.columns]].copy()
    names = player_names()
    for c in ("exp_qb", "actual_qb", "prev_qb"):
        st[f"{c}_name"] = st[c].map(names)
    tag = version.removeprefix("ratings-").replace(".", "_")
    out.to_parquet(LOCAL / f"ms157_{tag}_games.parquet")
    st.to_parquet(LOCAL / f"ms157_{tag}_starters.parquet")
    print(f"{version}: {len(out)} games, {len(st)} team-games of starters, qb weight "
          f"{params['model']['game']['w']['qb']:+.3f}", flush=True)


def main() -> None:
    from ..pbp import PBP_BUILD

    export(V3.version if PBP_BUILD == V3.pbp_build else V1_1.version)


if __name__ == "__main__":
    main()
