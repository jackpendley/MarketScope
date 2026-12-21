"""ratings-v1.4's player values (design_v1_4.py): MS-067b's forecast value, frozen per season, and the availability
term it feeds.

build() runs once, before v1.4 is fitted, with MS-067b's code: for every season s in VALUE_SEASONS it fits the lineup
plus-minus window (seasons s-3 to s-1, MS-067b's chosen decay and lambda), the replacement levels from fill-ins and
the box-score model fitted on earlier seasons, and writes ratings/player_values_v1_4.json. Lineups 2023-25 are FTN
Data via nflverse (CC-BY-SA 4.0), so the file is published under CC-BY-SA 4.0 (ADR-088).

team_terms() is what the model reads at estimate time: for each (game, team), the sum over its non-QB players of
(p - a) x v(t), v(t) the frozen window value blended with the box-score model's rates over the 365 days before kickoff
(w = n / (n + 400)), minus his group's replacement, times his plays per game in that window (MS-067b's C3).

    PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.player_values_v1_4 build
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .design_ms067 import PRIOR_PLAYS, SEASONS
from .design_v1_2 import MEMORY_HALF_LIFE
from .design_v1_4 import VALUE_SEASONS
from .ms064 import learned
from .ms067 import SIDE, feature_frame, predict_spm, window_sums

VALUES_PATH = Path(__file__).resolve().parent / "player_values_v1_4.json"
# MS-067b's forecast choices (reports/ms067b-player-value.md, section B): (decay, lambda) per season, chosen from
# earlier seasons only; 2017-18 have no selection data and use MS-067's window.
CHOICE = {2017: (1.0, 3000.0), 2018: (1.0, 3000.0), 2019: (1.0, 3000.0), 2020: (1.0, 10000.0), 2021: (1.0, 3000.0),
          2022: (1.0, 3000.0), 2023: (0.75, 3000.0), 2024: (0.75, 3000.0), 2025: (1.0, 10000.0), 2026: (1.0, 10000.0)}
NOTICE = ("Player values derived from nflverse participation (2016-22 NGS-sourced; 2023-25 FTN Data via nflverse, "
          "CC-BY-SA 4.0) and nflverse/PFR/NGS player statistics. Published under CC-BY-SA 4.0 "
          "(https://creativecommons.org/licenses/by-sa/4.0/). MarketScope MS-067b / ratings-v1.4. Model estimates.")


def _models_json(models: dict) -> dict:
    return {g: {"names": names, "mu": [float(x) for x in mu.to_numpy()], "sd": [float(x) for x in sd.to_numpy()],
                "coef": [float(x) for x in coef]} for g, (names, mu, sd, coef) in models.items()}


def _models_from(js: dict) -> dict:
    return {g: (m["names"], pd.Series(m["mu"], index=m["names"]), pd.Series(m["sd"], index=m["names"]),
                np.array(m["coef"])) for g, m in js.items()}


def build(path: Path = VALUES_PATH) -> dict:
    """MS-067b's window values, replacements and box-score models for every value season (about 10 minutes)."""
    from ..eval.run_benchmarks import prepare
    from .ms067 import fit_spm, game_stats, priors, season_frame, targets_for
    from .ms067b import MS067_LAMBDA, fill_in_replacement, player_game_plays, window_fit
    from .player_value import design, plays, player_positions, ridge, values

    games, _, _ = prepare()
    pos = player_positions()
    d = plays(list(SEASONS))
    s1 = {}
    for e in SEASONS:
        win = d[(d["season"] > e - 3) & (d["season"] <= e)].reset_index(drop=True)
        dz = design(win)
        v = values(dz, ridge(dz.X, win["epa"].to_numpy(float), dz.n_players, MS067_LAMBDA))
        s1[e] = {(p, sd): val for p, sd, val in zip(v["player"], v["side"], v["value"])}
    gs = game_stats(list(range(2013, int(games["season"].max()) + 1)), games)
    sframe = season_frame(gs, pos)
    pgp = player_game_plays(d, pos)
    out = {}
    for s in VALUE_SEASONS:
        dec, lam = CHOICE[s]
        tg = targets_for(s1, sframe[sframe.index.get_level_values("season") < s])
        models = fit_spm(sframe.loc[tg.index], tg)
        dz, b = window_fit(d, s, dec, lam, priors(models, sframe, s - 1))
        v = values(dz, b)
        v["group"] = v["player"].map(pos)
        v = v[v["group"].map(SIDE) == v["side"]]
        c1 = dict(zip(v["player"], v["value"]))
        reps, _ = fill_in_replacement(pgp[pgp["season"] == s - 1], c1)
        out[str(s)] = {"decay": dec, "lambda": lam, "replacement": {g: round(float(r), 6) for g, r in reps.items()},
                       "spm": _models_json(models), "c1": {p: round(float(x), 6) for p, x in sorted(c1.items())}}
        print(f"values {s}: {len(c1)} players (decay {dec:g}, lambda {lam:g})", flush=True)
    code = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    doc = {"license": "CC-BY-SA-4.0", "notice": NOTICE, "design": "ratings/design_v1_4.py", "code": code,
           "seasons": out}
    path.write_text(json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n")
    return doc


def load(path: Path = VALUES_PATH) -> dict:
    return json.loads(path.read_text())


def point_values(doc: dict, season: int, queries: pd.DataFrame, gs: pd.DataFrame, pos: dict) -> pd.Series:
    """Points per game above replacement for each (player, kickoff) query in `season` (MS-067b's forecast value)."""
    entry = doc["seasons"].get(str(season))
    out = pd.Series(0.0, index=queries.index)
    if entry is None or queries.empty:
        return out
    c1, reps, models = entry["c1"], entry["replacement"], _models_from(entry["spm"])
    ws = window_sums(gs, queries)
    q = queries.assign(group=queries["player"].map(pos)).join(ws)
    c2 = predict_spm(models, feature_frame(q, pos).assign(season=season)).reindex(q.index)
    for i, p, grp, n, games, c2v in zip(q.index, q["player"], q["group"], q["plays"], q["games"], c2):
        if grp not in SIDE:
            continue
        c1v = c1.get(p)
        w = n / (n + PRIOR_PLAYS) if n == n else 0.0
        if c1v is None and not np.isfinite(c2v):
            v = reps.get(grp, 0.0)
        elif c1v is None:
            v = c2v
        elif not np.isfinite(c2v):
            v = c1v
        else:
            v = w * c2v + (1 - w) * c1v
        per_game = n / games if games else 0.0
        out[i] = (v - reps.get(grp, 0.0)) * per_game
    return out.fillna(0.0)


def team_terms(pg: pd.DataFrame, games: pd.DataFrame, gs: pd.DataFrame, pos: dict, doc: dict) -> dict:
    """(game_id, team) -> sum over non-QB players of (p - a) x value: v1.2's absence probability p minus MS-064's
    learned share a (half-life 2), times the point-in-time value (MS-067b's C3, v1.4's avail term)."""
    pg = pg.copy()
    pg["kickoff"] = pg["game_id"].map(games.set_index("game_id")["kickoff_utc"])
    a = np.array([learned(m, i, MEMORY_HALF_LIFE) for m, i in zip(pg["missed_idx"], pg["idx"])])
    pg["w"] = pg["p"].to_numpy() - a
    pg["value"] = 0.0
    for s in sorted(pg["season"].unique()):
        need = pg[(pg["season"] == s) & (pg["w"].abs() > 1e-9)]
        if len(need):
            pg.loc[need.index, "value"] = point_values(doc, int(s), need[["player", "kickoff"]], gs, pos).to_numpy()
    return (pg["w"] * pg["value"]).groupby([pg["game_id"], pg["team"]]).sum().to_dict()


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
