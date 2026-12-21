"""Shared inputs for the MS-063 and MS-064 studies: ratings-v1.1's recorded walk-forward feature matrix
(MS-032's speed-up: a candidate is tested by refitting only the linear game layer on the features the
running model saw before each game), and the per-player, per-team-game availability history the
candidates are built from. Point in time throughout: a team-game sees only earlier games' snaps and
this week's pre-game report and rosters, exactly the inputs of ratings-v1.1's availability layer.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..eval.metrics import score_table
from ..eval.walkforward import walk_forward
from .availability_adj import P_MISS, RESERVE, SNAPS_FROM, AvailabilityAdjuster, load_reserve, load_snaps
from .design import BURN_IN_FROM
from .engine import load_params
from .factors import RecordingKalman
from .fit import load_inputs
from .margin_dist import MarginDistribution
from .qb import QBAdjuster, QBParams, load_injury_status
from .qb_fit import availability_inputs, qb_inputs
from .rosters import RosterStatus, load_roster_status
from .version import V1_1

OUT_P = 0.99  # Out, Doubtful (0.991), a reserve list or a departure: "out" for the counts


def v11_matrix(games: pd.DataFrame, sigma: float, seasons: list[int]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """(X, starters, params): one row per completed game in `seasons` with ratings-v1.1's pre-game
    features, its margin and win probability, and the result. `starters` is v1.1's expected-starter
    table (rule R6). 2025 is ratings-v1's seen test season; callers label it."""
    _, obs, teams, sf, wf = load_inputs("model")
    units, st, layer = load_params("model", V1_1.params_path)
    p = json.loads(V1_1.params_path.read_text())["model"]
    last = int(games["season"].max())
    starters, qbg = qb_inputs(games, last, spec=V1_1)
    md = p["margin_dist"]
    dist = MarginDistribution(md["scale"], md["weights"]) if md["adopted"] else None
    m = RecordingKalman(V1_1.version, teams, (units, st, layer), obs, sf, wf, sigma,
                        qb=QBAdjuster(QBParams(**p["qb"]), starters, qbg, layer.n_pass),
                        avail=AvailabilityAdjuster(availability_inputs(games, last, spec=V1_1)), dist=dist)
    preds = walk_forward(games, m, seasons, allow_test=True)
    X = pd.DataFrame(m.rows).drop_duplicates("game_id", keep="last").set_index("game_id")
    X = X.join(preds.set_index("game_id")[["season", "week", "margin", "p_home", "actual_margin", "home_win",
                                           "actual_total"]])
    return X, starters, p


def ols(X: pd.DataFrame, cols: list[str], y: str = "actual_margin") -> tuple[np.ndarray, np.ndarray]:
    """Coefficients (cols + home) and HC1 robust standard errors (selection.py's estimator)."""
    A = X[cols + ["home"]].to_numpy(float)
    yy = X[y].to_numpy(float)
    beta, *_ = np.linalg.lstsq(A, yy, rcond=None)
    e = yy - A @ beta
    n, k = A.shape
    bread = np.linalg.inv(A.T @ A)
    meat = A.T @ (A * (e ** 2)[:, None])
    return beta, np.sqrt(np.diag(bread @ meat @ bread) * n / (n - k))


def predict(X: pd.DataFrame, cols: list[str], beta: np.ndarray, name: str, dist, sigma: float) -> pd.DataFrame:
    from ..eval.metrics import win_probability

    m = X[cols + ["home"]].to_numpy(float) @ beta
    p = dist.p_home(m) if dist is not None else win_probability(m, sigma)
    return pd.DataFrame({"model": name, "game_id": X.index, "margin": m, "p_home": p,
                         "actual_margin": X["actual_margin"].to_numpy(), "home_win": X["home_win"].to_numpy(),
                         "actual_total": X["actual_total"].to_numpy()})


def paired(base: pd.DataFrame, cand: pd.DataFrame, ref: str) -> pd.Series:
    """score_table's paired row for `cand` against `base` (same games; negative = better)."""
    return score_table(pd.concat([base, cand]), ref).set_index("model").loc[cand["model"].iloc[0]]


def bootstrap_mean(x: np.ndarray, w: np.ndarray | None = None, resamples: int = 2000, seed: int = 2026
                   ) -> tuple[float, float, float]:
    """(Weighted) mean with a 95% percentile bootstrap over the rows."""
    x = np.asarray(x, float)
    w = np.ones_like(x) if w is None else np.asarray(w, float)
    if len(x) == 0:
        return math.nan, math.nan, math.nan
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), (resamples, len(x)))
    draws = (x[idx] * w[idx]).sum(1) / w[idx].sum(1)
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return float((x * w).sum() / w.sum()), float(lo), float(hi)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


@dataclass
class PlayerState:
    group: str
    shares: list[float] = field(default_factory=list)  # snap share in each game he played, oldest first
    first: int = 0  # index (team's games this season) of his first appearance
    missed: list[int] = field(default_factory=list)  # indices of the team's games he missed since then
    run: int = 0  # consecutive team games missed before the next one


def player_games(games: pd.DataFrame, last_season: int, refresh: bool | set[int] = False, inactives: bool = False,
                 role_shares: pd.DataFrame | None = None, injuries: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per (team-game, non-QB player who has played for the team earlier this season), point in
    time: game_id, season, week, team, player, group, b (mean share over his last three games played),
    p (P(miss) exactly as ratings-v1.1's availability layer computes it), source, run (consecutive team
    games missed before this one), idx (the team's game number this season, 0-based) and missed_idx (the
    earlier team games he missed after his first appearance). Snap counts start in 2013.
    ratings-v1.2 options: `inactives` (the game week's inactive list misses with probability 1),
    `role_shares` (game_id, player, share: a role measure replacing the snap share, e.g. WR/TE target
    share; whether he played still comes from snaps) and `injuries` (the report with the live news
    applied)."""
    seasons = list(range(SNAPS_FROM, last_season + 1))
    snaps = load_snaps(seasons, refresh)
    if injuries is None:
        injuries = load_injury_status(list(range(BURN_IN_FROM, last_season + 1)), refresh)
    reserve = load_reserve(seasons, refresh)
    roster = RosterStatus(load_roster_status(seasons, refresh), use_inactives=inactives)
    role = (role_shares.set_index(["game_id", "player"])["share"].to_dict() if role_shares is not None else {})
    role_groups = set(role_shares["group"]) if role_shares is not None else set()
    status = injuries.set_index(["season", "week", "team", "gsis_id"])["report_status"].to_dict()
    res = set(map(tuple, reserve[["season", "week", "team", "gsis_id"]].to_numpy()))
    played = snaps[snaps["share"] > 0]
    by_game = {k: dict(zip(g["player"], zip(g["group"], g["share"]))) for k, g in played.groupby(["game_id", "team"])}
    g = games[games["season"] >= SNAPS_FROM]
    order = pd.concat([g[["game_id", "season", "week", "kickoff_utc", "home"]].rename(columns={"home": "team"}),
                       g[["game_id", "season", "week", "kickoff_utc", "away"]].rename(columns={"away": "team"})])
    state: dict[tuple[str, int], dict[str, PlayerState]] = defaultdict(dict)
    count: dict[tuple[str, int], int] = defaultdict(int)
    rows = []
    for r in order.sort_values(["kickoff_utc", "game_id"]).itertuples(index=False):
        key = (r.team, r.season)
        idx = count[key]
        for player, ps in state[key].items():
            if (r.season, r.week, r.team, player) in res:
                p, source = 1.0, "reserve"
            elif roster.departed(r.season, r.week, r.team, player):
                p, source = 1.0, "departed"
            elif roster.inactive(r.season, r.week, r.team, player):
                p, source = 1.0, "inactive"
            elif roster.lookup(r.season, r.week, r.team, player) in RESERVE:
                p, source = 1.0, "reserve"
            else:
                p, source = P_MISS.get(status.get((r.season, r.week, r.team, player)), 0.0), "report"
            last3 = ps.shares[-3:]
            rows.append((r.game_id, r.season, r.week, r.team, player, ps.group, float(np.mean(last3)), p, source,
                         ps.run, idx, tuple(ps.missed)))
        # The game's own snaps enter the state only after its row is written (point in time).
        done = by_game.get((r.game_id, r.team))
        if done is not None:  # a game without snap rows (not yet played) leaves the state unchanged
            for player, ps in state[key].items():
                if player not in done:
                    ps.missed.append(idx)
                    ps.run += 1
            for player, (group, share) in done.items():
                ps = state[key].get(player)
                if ps is None:
                    ps = state[key][player] = PlayerState(group, first=idx)
                # A played game with no role (e.g. no targets) counts as 0, not as missed.
                ps.shares.append(float(role.get((r.game_id, player), 0.0)) if group in role_groups else float(share))
                ps.group, ps.run = group, 0
        count[key] += 1
    return pd.DataFrame(rows, columns=["game_id", "season", "week", "team", "player", "group", "b", "p", "source",
                                       "run", "idx", "missed_idx"])
