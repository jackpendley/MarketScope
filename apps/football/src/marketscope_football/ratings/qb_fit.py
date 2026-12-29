"""Fit the QB layer on 2016-22 (MS-031a): replacement level from QB debuts, a small grid over the
rating and baseline memories and the prior weight (in-sample game-layer MAE with the expected
starter). Then the final game layer with the QB feature and the non-QB availability features
(MS-031b), plus the layers the ablations need. Frozen into params.json["model"]. Run after
`ratings.fit` (which writes the unit-ratings-only layer).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.qb_fit
"""

from __future__ import annotations

import itertools
import json
from dataclasses import asdict

import numpy as np
import pandas as pd

from .design import BURN_IN_FROM, LIKELIHOOD_SEASONS, QB_BASELINE_HALF_LIFE_GRID, QB_HALF_LIFE_GRID, QB_PRIOR_GRID
from .engine import FEATURES, PARAMS_PATH, UNIT_CHANNELS, Engine, GameLayer
from .kalman import PaceParams, STParams, UnitParams
from .availability_adj import FEATURES as AVAIL_FEATURES, SNAPS_FROM, AvailabilityAdjuster, absences, load_reserve, \
    load_snaps
from .fit import load_inputs
from .qb import QBAdjuster, QBParams, expected_starters, load_depth, load_injury_status, load_pbp_starters, \
    load_qb_games, replacement_level, team_games
from .rosters import load_roster_status
from .version import V1, ModelSpec


UNIT_ONLY = "unit ratings only"
NO_QB = "no QB adjustment"
NO_AVAIL = "no availability adjustment"
ORACLE = "oracle starter (actual QB, hindsight)"


def availability_inputs(games: pd.DataFrame, last_season: int, refresh: bool | set[int] = False,
                        spec: ModelSpec = V1) -> pd.DataFrame:
    """Point-in-time expected absences per team-game (availability_adj.py)."""
    seasons = list(range(SNAPS_FROM, last_season + 1))
    g = games[games["season"] >= SNAPS_FROM]
    rosters = load_roster_status(seasons, refresh) if spec.count_departed else None
    return absences(g, load_snaps(seasons, refresh), load_injury_status(list(range(BURN_IN_FROM, last_season + 1)), refresh),
                    load_reserve(seasons, refresh), rosters=rosters, inactives=spec.inactives)


def qb_inputs(games: pd.DataFrame, last_season: int, refresh: bool | set[int] = False, spec: ModelSpec = V1,
              injuries: pd.DataFrame | None = None, depth: pd.DataFrame | None = None, now=None, asof=None):
    """Expected starters for every team-game since BURN_IN_FROM (the version's starter rule), and QB
    dropbacks per game. `refresh` re-reads the nflverse depth charts, injury reports, rosters and
    play-by-play aggregates. `injuries`, `depth` and `now` (ratings-v1.2's live news, v1_2_inputs.py):
    the report and charts with the news applied, and the estimate time. `asof` (ratings-v1.5): the estimate time for
    rule R7, which keeps v1.1's chart lead."""
    seasons = list(range(BURN_IN_FROM, last_season + 1))
    g = games[games["season"] >= BURN_IN_FROM]
    if spec.starter_rule in ("R6", "R7"):  # play-by-play starters and roster statuses (ratings-v1.1)
        tg, rosters = team_games(g, load_pbp_starters(seasons, refresh)), load_roster_status(seasons, refresh)
    else:
        tg, rosters = team_games(g), None
    depth = depth if depth is not None else load_depth(seasons, refresh)
    injuries = injuries if injuries is not None else load_injury_status(seasons, refresh)
    if spec.starter_rule == "R7":
        from .starter_rule import frozen_chance, load_left_hurt, r7

        starters = r7(tg, depth, injuries, rosters, load_left_hurt(seasons, refresh), frozen_chance(),
                      lead=pd.Timedelta(minutes=spec.depth_lead_minutes), now=asof)
        return starters, load_qb_games(seasons, refresh)
    starters = expected_starters(tg, depth, injuries, rule=spec.starter_rule, rosters=rosters,
                                 lead=pd.Timedelta(minutes=spec.depth_lead_minutes), now=now, inactives=spec.inactives)
    return starters, load_qb_games(seasons, refresh)


def fit(spec: ModelSpec, model: dict) -> tuple[dict, pd.DataFrame]:
    """The QB layer and game layers for `spec`'s inputs on 2016-22, starting from `model` (a version's
    params["model"]: unit filters, special teams, game layer). Returns the updated params (a copy)
    and the in-sample design frame (unit features, qb, avail_*, home, margin) by game_id."""
    import copy

    m = copy.deepcopy(model)
    games, obs, teams, sf, wf = load_inputs("model")
    units = {ch: UnitParams(**m[ch]) for ch in UNIT_CHANNELS if ch in m}
    if "pace" in m:
        units["pace"] = PaceParams(**m["pace"])
    st, layer0 = STParams(**m["st"]), GameLayer(**m["game"])
    if UNIT_ONLY in m["game_alternatives"]:  # a re-run: start from the unit-ratings-only layer written by ratings.fit
        layer0 = GameLayer(**m["game_alternatives"][UNIT_ONLY])
    last = int(games["season"].max())
    starters, qbg = qb_inputs(games, last, spec=spec)
    r = replacement_level(qbg, games, range(BURN_IN_FROM + 1, max(LIKELIHOOD_SEASONS) + 1))

    done = games[games["margin"].notna() & games["season"].between(BURN_IN_FROM, max(LIKELIHOOD_SEASONS))]
    slots = [(k, s) for k, s in done.groupby(["season", "week"], sort=True)]

    # Base features once (the filters do not depend on the QB layer).
    eng = Engine(teams, units, st, obs, sf, wf)
    base = []
    for (season, week), slot in slots:
        eng.begin(season, week)
        if season in LIKELIHOOD_SEASONS:
            for g in slot.itertuples(index=False):
                base.append({**eng.features(g.home, g.away, bool(g.neutral), layer0), "home": 0.0 if g.neutral else 1.0,
                             "margin": g.margin, "game_id": g.game_id})
        for g in slot.itertuples(index=False):
            eng.observe(g)
    X = pd.DataFrame(base).set_index("game_id")
    feats = [f for f in FEATURES if f in X]

    def ols(cols, frame):
        A = frame[cols + ["home"]].to_numpy(float)
        beta, *_ = np.linalg.lstsq(A, frame["margin"].to_numpy(float), rcond=None)
        resid = frame["margin"].to_numpy(float) - A @ beta
        return beta, float(np.mean(np.abs(resid)))

    def qb_features(p: QBParams, mode: str) -> pd.Series:
        adj = QBAdjuster(p, starters, qbg, layer0.n_pass, mode)
        out = {}
        for (season, _), slot in slots:
            if season in LIKELIHOOD_SEASONS:
                for g in slot.itertuples(index=False):
                    out[g.game_id] = adj.feature(g)
            adj.update(slot)
        return pd.Series(out)

    _, mae_none = ols(feats, X)
    grid = []
    for h, k, b in itertools.product(QB_HALF_LIFE_GRID, QB_PRIOR_GRID, QB_BASELINE_HALF_LIFE_GRID):
        p = QBParams(h, k, b, r)
        Xq = X.assign(qb=qb_features(p, "expected"))
        beta, mae = ols(feats + ["qb"], Xq)
        grid.append({"half_life_days": h, "prior_dropbacks": k, "baseline_half_life_days": b, "mae": mae,
                     "w_qb": float(beta[len(feats)])})
        print(grid[-1])
    grid = pd.DataFrame(grid)
    best = grid.loc[grid["mae"].idxmin()]
    p = QBParams(float(best["half_life_days"]), float(best["prior_dropbacks"]), float(best["baseline_half_life_days"]), r)

    def layer(cols, frame):
        beta, mae = ols(cols, frame)
        return GameLayer(layer0.n_pass, layer0.n_rush, layer0.n_drives, {c: float(v) for c, v in zip(cols, beta[:-1])},
                         float(beta[-1]), layer0.total_a, layer0.total_b), mae

    av = AvailabilityAdjuster(availability_inputs(games, last, spec=spec))
    av_rows = pd.DataFrame({gid: av.features(g) for (season, _), slot in slots if season in LIKELIHOOD_SEASONS
                            for gid, g in zip(slot["game_id"], slot.itertuples(index=False))}).T
    Xe = X.assign(qb=qb_features(p, "expected")).join(av_rows)
    Xo = X.assign(qb=qb_features(p, "oracle")).join(av_rows)
    avf = list(AVAIL_FEATURES)
    lay_m, mae_m = layer(feats + ["qb"] + avf, Xe)
    lay_q, mae_q = layer(feats + ["qb"], Xe)
    lay_a, mae_a = layer(feats + avf, Xe)
    lay_o, mae_o = layer(feats + ["qb"] + avf, Xo)

    m["game_alternatives"].update({UNIT_ONLY: asdict(layer0), NO_QB: asdict(lay_a), NO_AVAIL: asdict(lay_q),
                                   ORACLE: asdict(lay_o)})
    m["game"] = asdict(lay_m)
    m["qb"] = asdict(p)
    m["meta"]["qb"] = {"replacement": r, "in_sample_mae": {UNIT_ONLY: mae_none, NO_QB: mae_a, NO_AVAIL: mae_q,
                                                          "model": mae_m, ORACLE: mae_o},
                       "grid": grid.to_dict(orient="records")}
    print(f"replacement {r:+.3f}; best {asdict(p)}")
    print(f"in-sample MAE: unit only {mae_none:.3f}, +QB {mae_q:.3f}, +avail {mae_a:.3f}, model {mae_m:.3f}, oracle {mae_o:.3f}")
    print("weights:", {k: round(v, 3) for k, v in lay_m.w.items()})
    return m, Xe


def main() -> None:
    params = json.loads(PARAMS_PATH.read_text())
    params["model"], _ = fit(V1, params["model"])
    PARAMS_PATH.write_text(json.dumps(params, indent=2))


if __name__ == "__main__":
    main()
