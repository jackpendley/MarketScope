"""Model totals from ratings one, two and three completed weeks behind each game (research/PREREGISTRATION.md
Addendum AI), written to fixtures/model/local/ms106_lagged_totals.parquet (gitignored).

DraftKings, FanDuel and Caesars post a game's total before the previous week is played, so a test of early totals
needs the ratings as they stood then. raw1 uses every week before the game's, raw2 all but the last of those, raw3
all but the last two. The total uses only the pace and points-per-drive filters: `check` is the largest difference
from the full ratings-v1.2 total, which also carries quarterback and availability inputs (they reach the margin only).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_lagged_totals
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_football.eval.run_benchmarks import prepare
from marketscope_football.eval.walkforward import slots
from marketscope_football.ratings.live import build_model
from marketscope_football.ratings.version import V1_2

OUT = Path(__file__).resolve().parents[5] / "fixtures" / "model" / "local" / "ms106_lagged_totals.parquet"
FIRST_SEASON, LAGS = 2016, (1, 2, 3)


def snapshot(engine):
    """A copy of the engine's state; the shared observation table isn't copied."""
    obs, engine.obs = engine.obs, None
    try:
        return copy.deepcopy(engine)
    finally:
        engine.obs = obs


def raw_totals(engine, slot: pd.DataFrame, season: int, week: int) -> list[float]:
    engine.begin(season, week)
    return [engine.raw_total(g.home, g.away, bool(g.neutral)) for g in slot.itertuples(index=False)]


def lagged(games: pd.DataFrame, bare, full=None) -> tuple[pd.DataFrame, float]:
    done = games[games["margin"].notna() & (games["season"] >= 2012)]
    states, out, worst = [], [], 0.0
    for season, week in slots(done):
        slot = done[(done["season"] == season) & (done["week"] == week)]
        if season >= FIRST_SEASON:
            r = pd.DataFrame({"game_id": slot["game_id"].to_numpy(), "season": season, "week": week,
                              "actual_total": slot["total"].to_numpy()})
            for k in LAGS:
                r[f"raw{k}"] = raw_totals(copy.deepcopy(states[-k]), slot, season, week) if len(states) >= k else np.nan
            if full is not None:
                total = full.predict(slot.drop(columns=["margin", "total", "home_win"], errors="ignore"))["total"]
                raw = (total.to_numpy() - full.layer.total_a) / full.layer.total_b
                worst = max(worst, float(np.nanmax(np.abs(raw - r["raw1"].to_numpy(float)))))
            out.append(r)
        if full is not None:
            full.update(slot)
        bare.update(slot)
        states = [*states, snapshot(bare.engine)][-max(LAGS):]
    return pd.concat(out, ignore_index=True), worst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    games, sigma, _ = prepare()
    full, _, _ = build_model(games, sigma, spec=V1_2)
    bare, _, _ = build_model(games, sigma, spec=V1_2)
    bare.qb, bare.avail, bare.extras = None, None, ()
    d, worst = lagged(games, bare, full)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(args.out)
    print(f"wrote {len(d)} games to {args.out}; check: largest difference from the full model's total {worst:.1e}")


if __name__ == "__main__":
    main()
