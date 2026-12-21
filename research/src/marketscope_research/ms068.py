"""MS-068: model edge, line movement and systems (research/PREREGISTRATION.md Addendum X, committed before this
code). Pure functions; the runner is run_ms068.py.

Conventions: every line is a home margin (positive = home favoured by that many points). Edge = model margin -
market margin; a positive edge means the model likes the home side more than the market, so the bet side is
the edge's sign. A home bet at market margin L wins if the actual margin > L, pushes if equal. CLV in points for
a home bet placed at the opener = close - open (the market moved toward it); for an away bet, open - close.
Returns are at -110 unless a price is given: win +0.9091, loss -1, push 0.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

WIN = 100 / 110
SEASON_RESAMPLES = 2000  # the evaluation protocol's
SEED = 2026
TEST_SEASONS = tuple(range(2019, 2027))


def result(actual: np.ndarray, line: np.ndarray, side: np.ndarray) -> np.ndarray:
    """Return per bet at -110: side +1 bets home at `line`, -1 bets away."""
    diff = side * (actual - line)
    return np.where(diff > 0, WIN, np.where(diff < 0, -1.0, 0.0))


def clv(open_line: np.ndarray, close_line: np.ndarray, side: np.ndarray) -> np.ndarray:
    return side * (close_line - open_line)


def logistic_slope(x: np.ndarray, y: np.ndarray) -> float:
    """Slope of a logistic regression of y (0/1) on x with an intercept (Newton-Raphson)."""
    X = np.column_stack([np.ones_like(x), x])
    b = np.zeros(2)
    for _ in range(50):
        p = 1 / (1 + np.exp(-(X @ b)))
        H = X.T @ (X * (p * (1 - p))[:, None]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, X.T @ (y - p))
        b += step
        if np.abs(step).max() < 1e-10:
            break
    return float(b[1])


def ols_slope(x: np.ndarray, y: np.ndarray) -> float:
    xc = x - x.mean()
    return float((xc * (y - y.mean())).sum() / (xc ** 2).sum()) if (xc ** 2).sum() > 0 else math.nan


def season_block(df: pd.DataFrame, stat, resamples: int = SEASON_RESAMPLES, seed: int = SEED) -> dict:
    """stat(df) with a 95% interval from resampling whole seasons (the protocol's season-block bootstrap) and
    a two-sided bootstrap p-value against 0."""
    point = stat(df)
    groups = [g for _, g in df.groupby("season")]
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(resamples):
        pick = rng.integers(0, len(groups), len(groups))
        d = pd.concat([groups[i] for i in pick])
        v = stat(d)
        if np.isfinite(v):
            draws.append(v)
    draws = np.array(draws)
    lo, hi = np.percentile(draws, [2.5, 97.5]) if len(draws) else (math.nan, math.nan)
    p = min(1.0, 2 * min((draws <= 0).mean(), (draws >= 0).mean())) if len(draws) else math.nan
    return {"value": point, "lo": float(lo), "hi": float(hi), "p": float(p), "n": len(df),
            "seasons": int(df["season"].nunique())}


def game_boot(df: pd.DataFrame, stat, resamples: int = SEASON_RESAMPLES, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    n = len(df)
    draws = [stat(df.iloc[rng.integers(0, n, n)]) for _ in range(resamples)]
    return tuple(np.percentile(draws, [2.5, 97.5]))


def holm(pvals: dict) -> dict:
    order = sorted(pvals, key=lambda k: pvals[k])
    m, run, out = len(order), 0.0, {}
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * pvals[k]))
        out[k] = run
    return out


def bets(df: pd.DataFrame, edge_col: str, line_col: str, k: float, close_col: str | None = None) -> pd.DataFrame:
    """Bet the edge's side at `line_col` when |edge| >= k: adds side, ret and (with `close_col`) clv."""
    b = df[df[edge_col].abs() >= k].copy()
    b["side"] = np.sign(b[edge_col])
    b = b[b["side"] != 0]
    b["ret"] = result(b["actual_margin"].to_numpy(), b[line_col].to_numpy(), b["side"].to_numpy())
    if close_col is not None:
        b["clv"] = clv(b[line_col].to_numpy(), b[close_col].to_numpy(), b["side"].to_numpy())
    return b


def kelly_fraction(p: np.ndarray, b: float = WIN, quarter: float = 0.25, cap: float = 0.02) -> np.ndarray:
    """Quarter-Kelly stake as a share of the bankroll at net odds b, never negative, capped."""
    f = (p * (1 + b) - 1) / b
    return np.clip(quarter * f, 0.0, cap)


def bankroll(rets: np.ndarray, stakes_frac: np.ndarray | None = None, units: np.ndarray | None = None,
             start: float = 100.0) -> dict:
    """Chronological bankroll: stakes as a share of the current bankroll (Kelly) or fixed units. Returns
    return per unit staked, final bankroll, log growth and maximum drawdown (share of the peak)."""
    bank, peak, mdd, staked, won = start, start, 0.0, 0.0, 0.0
    for i, r in enumerate(rets):
        stake = bank * stakes_frac[i] if stakes_frac is not None else float(units[i])
        bank += stake * r
        staked += stake
        won += stake * r
        peak = max(peak, bank)
        mdd = max(mdd, (peak - bank) / peak if peak > 0 else 0.0)
    return {"return_per_unit": won / staked if staked else math.nan, "final": bank,
            "log_growth": math.log(bank / start) if bank > 0 else -math.inf, "max_drawdown": mdd, "staked": staked}


def last_result_vs_close(m: pd.DataFrame) -> dict:
    """(game_id, team) -> the team's previous game's margin minus its closing margin, from its side."""
    sides = pd.concat([
        m[["game_id", "kickoff_utc", "home", "actual_margin", "close_line"]].rename(columns={"home": "team"}).assign(s=1.0),
        m[["game_id", "kickoff_utc", "away", "actual_margin", "close_line"]].rename(columns={"away": "team"}).assign(s=-1.0)])
    sides["surprise"] = sides["s"] * (sides["actual_margin"] - sides["close_line"])
    out, last = {}, {}
    for r in sides.sort_values("kickoff_utc").itertuples(index=False):
        out[(r.game_id, r.team)] = last.get(r.team, 0.0)
        if np.isfinite(r.surprise):
            last[r.team] = r.surprise
    return out


def key_distance(x: np.ndarray, key: float) -> np.ndarray:
    return np.abs(np.abs(x) - key)


def crosses_key(a: np.ndarray, b: np.ndarray, keys=(3.0, 7.0)) -> np.ndarray:
    """True where the interval between two home margins strictly contains +-3 or +-7."""
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    hit = np.zeros(len(a), bool)
    for k in keys:
        for v in (k, -k):
            hit |= (lo < v) & (v < hi)
    return hit
