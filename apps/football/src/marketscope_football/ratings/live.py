"""ratings-v1 as a running model (MS-032b): replay every completed game through the full model
(unit filters, QB layer, availability, key-number win probabilities) and estimate upcoming games.
Used by `ingest predictions` (the live forward test) and by the one-time 2025 test."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .availability_adj import AvailabilityAdjuster
from .design import BURN_IN_FROM
from .engine import UNIT_CHANNELS, KalmanRatings, load_params
from .fit import load_inputs
from .margin_dist import MarginDistribution
from .outputs import complete_slots
from .qb import QBAdjuster, QBParams
from .qb_fit import availability_inputs, qb_inputs
from .version import V1, ModelSpec

RATING_FEATURES = (*UNIT_CHANNELS, "st")
QB_TERMS = ("qb", "qb_change", "qb_same", "qb_debut")  # ratings-v5 splits v3's qb feature (design_v5.py)


def build_model(games: pd.DataFrame, sigma: float, refresh: bool | set[int] = False, name: str | None = None,
                spec: ModelSpec = V1, news: pd.DataFrame | None = None, now: pd.Timestamp | None = None,
                params: dict | None = None, cls=KalmanRatings) -> tuple:
    """A fresh KalmanRatings for a frozen version (ratings-v1 by default) plus its expected-starter
    table. `refresh` re-reads the nflverse depth charts, injury reports, snaps and rosters for those
    seasons. ratings-v1.2 (spec.memory): `news` and `now` are the live news and the estimate time
    (v1_2_inputs.py); `params` overrides the params file (its fit, before the file exists); `cls` lets
    the fit record features (factors.RecordingKalman)."""
    from .version import require_build

    require_build(spec)
    _, obs, teams, sf, wf = load_inputs("model", refresh=bool(refresh))
    p = params["model"] if params is not None else json.loads(spec.params_path.read_text())["model"]
    if params is not None:
        units, st, layer = params_from(p)
    else:
        units, st, layer = load_params("model", spec.params_path)
    last = int(games["season"].max())
    injuries = depth = None
    live_now = now if spec.news else None
    if spec.news and news is not None and now is not None:
        from .qb import load_depth, load_injury_status
        from .v1_2_inputs import apply_news

        seasons = list(range(BURN_IN_FROM, last + 1))
        injuries, depth = apply_news(load_injury_status(seasons, refresh), load_depth(seasons, refresh), news, games, now)
    if spec.starter_rule == "R7" and now is not None:  # ESPN's Out and IR quarterbacks (design_v1_5.py): starters only
        from .qb import load_injury_status
        from .starter_rule import espn_reports

        injuries = espn_reports(load_injury_status(list(range(BURN_IN_FROM, last + 1)), refresh), news, games, now)
    starters, qbg = qb_inputs(games, last, refresh, spec, injuries=injuries, depth=depth, now=live_now, asof=now)
    md = p["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    if spec.memory:
        from .factors import FactorTable
        from .v1_2_inputs import AVAIL_V4, AVAIL_VALUE, MEM_FEATURES, PAIRING, v12_table

        names = ([AVAIL_VALUE, PAIRING] if spec.player_value else [*MEM_FEATURES, AVAIL_V4, PAIRING] if spec.value_v4
                 else [*MEM_FEATURES, PAIRING])
        avail = FactorTable(v12_table(games, last, starters, spec.inactives, injuries, refresh, ol_pm=spec.ol_pm,
                                      player_value=spec.player_value, value_v4=spec.value_v4), names)
    else:
        avail = AvailabilityAdjuster(availability_inputs(games, last, refresh, spec))
    qb = QBAdjuster(QBParams(**p["qb"]), starters, qbg, layer.n_pass)
    extras = []
    if spec.qb_v5:  # ratings-v5: the QB term split by expected change, and first starts (design_v5.py)
        from .factors import FactorTable
        from .qb_v5 import DEBUT, QBSplit, debut_table, early_starters

        extras = [QBSplit(qb, starters), FactorTable(debut_table(starters, games, early_starters()), [DEBUT])]
    model = cls(name or spec.version, teams, (units, st, layer), obs, sf, wf, sigma, qb=qb, avail=avail, extras=extras,
                dist=dist)
    return model, starters, obs


def params_from(p: dict) -> tuple:
    """(unit filters, special teams, game layer) from a params["model"] dict (engine.load_params' shapes)."""
    from .engine import GameLayer
    from .kalman import PaceParams, STParams, UnitParams

    units = {ch: UnitParams(**p[ch]) for ch in UNIT_CHANNELS if ch in p}
    if "pace" in p:
        units["pace"] = PaceParams(**p["pace"])
    return units, STParams(**p["st"]), GameLayer(**p["game"])


def replay(model: KalmanRatings, games: pd.DataFrame, obs: pd.DataFrame) -> tuple[int, int]:
    """Update the model with every completed game whose week has play-by-play; returns the last slot."""
    done = complete_slots(games[games["margin"].notna() & (games["season"] >= BURN_IN_FROM)], obs)
    last = (0, 0)
    for (season, week), slot in done.groupby(["season", "week"], sort=True):
        model.update(slot)
        last = (season, week)
    return last


def estimates(model: KalmanRatings, upcoming: pd.DataFrame, starters: pd.DataFrame) -> pd.DataFrame:
    """Model estimates for upcoming games (already-observed state), with the additive contributions."""
    layer = model.layer
    st = starters.set_index(["game_id", "team"])
    rows = []
    for (season, week), slot in upcoming.groupby(["season", "week"], sort=True):
        pred = model.predict(slot)
        for g, (_, pr) in zip(slot.itertuples(index=False), pred.iterrows()):
            f = model._features(g)
            # The ratings features include each unit's home edge, so the teams alone are the neutral-field features.
            # (Until 2026-12-23 only the intercept, about 0.2 points, was shown as home field; ADR-146.)
            level = model.engine.features(g.home, g.away, True, layer)
            units = [k for k in RATING_FEATURES if k in layer.w]
            contrib = {
                "ratings": float(sum(layer.w[k] * level[k] for k in units)),
                "home": 0.0 if g.neutral else float(layer.c + sum(layer.w[k] * (f[k] - level[k]) for k in units)),
                "qb": float(sum(layer.w[k] * f[k] for k in QB_TERMS if k in layer.w)),
                "absences": float(sum(layer.w[k] * f[k] for k in layer.w if k.startswith("avail_"))),
            }
            other = [k for k in layer.w if k not in RATING_FEATURES and k not in QB_TERMS and not k.startswith("avail_")]
            if other:  # ratings-v1.2's QB-head coach pairing
                contrib["context"] = float(sum(layer.w[k] * f[k] for k in other))
            assert abs(sum(contrib.values()) - pr["margin"]) < 1e-6
            total = pr.get("total")
            hq, aq = st.loc[(g.game_id, g.home)], st.loc[(g.game_id, g.away)]
            rows.append({
                "game_id": g.game_id, "kickoff_utc": g.kickoff_utc, "home_team": g.home, "away_team": g.away,
                "expected_margin": float(pr["margin"]), "p_home": float(pr["p_home"]),
                "expected_total": None if total is None or pd.isna(total) else float(total),
                "home_score": None if total is None or pd.isna(total) else float((total + pr["margin"]) / 2),
                "away_score": None if total is None or pd.isna(total) else float((total - pr["margin"]) / 2),
                "home_qb": hq["exp_qb"], "away_qb": aq["exp_qb"], "home_qb_p": float(hq["p_exp"]),
                "away_qb_p": float(aq["p_exp"]), "contributions": {k: round(v, 4) for k, v in contrib.items()},
            })
    return pd.DataFrame(rows)
