"""MS-128: which prop price gaps are real (Addendum AP, merged before hourly prices were read). Pure functions.

`q` holds two-sided quotes from props_v2.quotes: game_id, h (hours before kickoff), key (player), stat, book, line, over,
under and p, the no-vig P(over). Everything about a look uses quotes from that look or earlier ones.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import props_v2 as pv
from .small_markets import MINE, US

SIX = pv.HOURS
LOOKS = tuple(sorted({*SIX, *(float(h) for h in range(1, 24))}, reverse=True))
PROP = ["game_id", "key", "stat"]
ONCE = [*PROP, "side"]
KEY = ["game_id", "h", "key", "stat"]
LEAST = 0.02
FOLDS, SEED = 5, 2026
PRIOR = 0.1  # a stat's shift is expected to be within about this many logits of zero
RIDGES = (3.0, 10.0, 30.0, 100.0, 300.0)
NUMBERS = ("claimed", "p_side", "h", "stood", "pin_move", "mates_move", "next_best", "us_gap", "spread_move", "total_move", "expected_snaps",
           "absent_targets", "absent_carries", "our_gap")
KINDS = {"stat": tuple(pv.MARKETS.values()), "book": MINE, "side": ("over", "under")}


def logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def expit(x):
    return 1 / (1 + np.exp(-np.asarray(x, float)))


# --- one row per price that could be bet -------------------------------------------------------------------------------

def stood(q: pd.DataFrame) -> pd.Series:
    """Hours since this book's price at this line last changed or appeared, as far as our looks can tell."""
    s = q.sort_values([*PROP, "book", "line", "h"], ascending=[True] * 5 + [False], kind="stable")
    g = s.groupby([*PROP, "book", "line"], sort=False, observed=True)
    new = (g["over"].shift() != s["over"]) | (g["under"].shift() != s["under"])
    since = s["h"].where(new).groupby([s[c] for c in (*PROP, "book", "line")], sort=False, observed=True).ffill()
    return (since - s["h"]).reindex(q.index)


def pinnacle(q: pd.DataFrame, team: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's P(over) at each look and line, its change since the look before, and the same for teammates' props.

    team: game_id, key, team."""
    p = q[q["book"] == pv.SHARP].drop_duplicates([*KEY, "line"])[[*KEY, "line", "p"]]
    p = p.sort_values([*PROP, "line", "h"], ascending=[True] * 4 + [False], kind="stable")
    p["pin_move"] = p["p"] - p.groupby([*PROP, "line"], sort=False)["p"].shift()
    p = p.merge(team, on=["game_id", "key"], how="left")
    own = p.groupby(["game_id", "h", "team", "key"])["pin_move"].agg(["sum", "count"])
    every = own.groupby(["game_id", "h", "team"]).transform("sum")
    mates = ((every["sum"] - own["sum"]) / (every["count"] - own["count"]).replace(0, np.nan)).rename("mates_move")
    return p.join(mates, on=["game_id", "h", "team", "key"])


def prices(q: pd.DataFrame, team: pd.DataFrame) -> pd.DataFrame:
    """Every price on Jack's books at a line Pinnacle also posts: the best book per look, player, stat, side and line."""
    q = q.assign(stood=stood(q))
    r = q[q["book"].isin(US)]
    s = pd.concat([r.assign(side=k, price=r[k], own=r["p"] if k == "over" else 1 - r["p"]) for k in ("over", "under")], ignore_index=True)
    s = s.merge(pinnacle(q, team), on=[*KEY, "line"], suffixes=("_book", ""))
    sign = np.where(s["side"] == "over", 1.0, -1.0)
    s["p_side"] = np.where(s["side"] == "over", s["p"], 1 - s["p"])
    s["claimed"] = s["p_side"] * s["price"] - 1
    s["pin_move"], s["mates_move"] = s["pin_move"] * sign, s["mates_move"] * sign
    on = [*KEY, "side", "line"]
    s = s.sort_values([*on, "price", "book"], ascending=[True] * 6 + [False, True], kind="stable")
    g = s.groupby(on, sort=False)
    s["us_gap"] = (g["own"].transform("sum") - s["own"]) / (g["own"].transform("size") - 1).replace(0, np.nan) - s["p_side"]
    s["next_best"] = s["price"] / g["price"].shift(-1) - 1  # best first, so the next row is the runner-up
    s = s[s["book"].isin(MINE) & s["price"].between(pv.LEAST - 1e-6, pv.MOST + 1e-6)].drop_duplicates(on)
    return s[(s["claimed"] <= pv.MAX_EDGE) & (s["claimed"] >= -0.03)][[*on, "book", "price", "claimed", "p", "p_side", "stood", "pin_move", "mates_move", "next_best", "us_gap", "team"]].reset_index(drop=True)


def choose(d: pd.DataFrame, score: np.ndarray, least: float) -> pd.DataFrame:
    """The first look at which a price scores at least `least`; the best one then."""
    s = d.assign(score=score)
    s = s[s["score"] >= least].sort_values(["h", "score", "book", "line"], ascending=[False, False, True, True], kind="stable")
    return s.drop_duplicates(ONCE).reset_index(drop=True)


def at_most(b: pd.DataFrame, per_game: int) -> pd.DataFrame:
    """The first `per_game` bets of each game: earliest first, then the best score."""
    b = b.sort_values(["h", "score", "key", "stat"], ascending=[False, False, True, True], kind="stable")
    return b[b.groupby("game_id").cumcount() < per_game].reset_index(drop=True)


# --- the last price, on the bet's own line -------------------------------------------------------------------------------

def ratios(actual: pd.DataFrame, close: pd.DataFrame) -> dict[str, np.ndarray]:
    """Result / Pinnacle's last line for each stat, sorted."""
    m = actual.merge(close, on=PROP)
    m = m[m["close_line"] > 0]
    return {s: np.sort((g["actual"] / g["close_line"]).to_numpy(float)) for s, g in m.groupby("stat")}


def last_prices(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's evenest line and P(over) at the last look."""
    c = q[(q["book"] == pv.SHARP) & (q["h"] == SIX[-1])]
    c = c.assign(off=(c["p"] - 0.5).abs()).sort_values(["off", "line"], kind="stable").drop_duplicates(PROP)
    return c[[*PROP, "line", "p"]].rename(columns={"line": "close_line", "p": "close_p"})


def moved(p: float, at: float, to: float, r: np.ndarray) -> float:
    """P(result > to) when P(result > at) = p, with the result spread around the line like the ratios `r`."""
    here = np.quantile(r, 1 - p)
    if here <= 0:
        return np.nan
    grid = np.linspace(0, 1, len(r))  # interpolating between results keeps small counts from jumping
    return float(1 - np.interp(here * to / at, r, grid))


def closing(b: pd.DataFrame, q: pd.DataFrame, r: dict[str, np.ndarray]) -> np.ndarray:
    """Pinnacle's last P(this side wins) for each row, on the row's own line. Rows at the last look have none."""
    same = pv.last_sharp(q)
    x = b[[*PROP, "line", "side", "h"]].merge(same, on=[*PROP, "line"], how="left").merge(last_prices(q), on=PROP, how="left")
    todo = x["close"].isna() & x["close_p"].notna() & x["stat"].isin(list(r)) & (x["close_line"] > 0)
    u = x[todo].drop_duplicates(["stat", "close_p", "close_line", "line"])
    found = {(s, p, a, t): moved(p, a, t, r[s]) for s, p, a, t in zip(u["stat"], u["close_p"], u["close_line"], u["line"])}
    x.loc[todo, "close"] = [found[k] for k in zip(x.loc[todo, "stat"], x.loc[todo, "close_p"], x.loc[todo, "close_line"], x.loc[todo, "line"])]
    p = x["close"].to_numpy(float)
    return np.where(x["h"] > SIX[-1], np.where(x["side"] == "over", p, 1 - p), np.nan)


# --- C1: a shift per stat ------------------------------------------------------------------------------------------------

def _shift(p: np.ndarray, won: np.ndarray, w: np.ndarray) -> float:
    a, base = 0.0, logit(p)
    for _ in range(25):
        e = expit(base + a)
        a -= ((w * (e - won)).sum() + a / PRIOR**2) / ((w * e * (1 - e)).sum() + 1 / PRIOR**2)
    return float(a)


def shifts(q: pd.DataFrame, actual: pd.DataFrame) -> dict[str, float]:
    """Logits to add to Pinnacle's P(over), by stat; 0 where odd and even weeks disagree. Each prop counts once in total."""
    d = q[(q["book"] == pv.SHARP) & q["h"].isin(SIX)].merge(actual, on=PROP)
    d = d[d["actual"].notna() & (d["actual"] != d["line"])]
    d["w"] = 1 / d.groupby(PROP)["p"].transform("size")
    d["odd"], out = d["game_id"].str[5:7].astype(int) % 2 == 1, {}
    for s, g in d.groupby("stat"):
        fit = lambda x: _shift(x["p"].to_numpy(), (x["actual"] > x["line"]).to_numpy(float), x["w"].to_numpy())  # noqa: E731
        halves = [fit(g[g["odd"]]), fit(g[~g["odd"]])]
        out[s] = fit(g) if halves[0] * halves[1] > 0 else 0.0
    return out


def corrected(d: pd.DataFrame, shift: dict[str, float]) -> np.ndarray:
    """P(side) after the shift."""
    return expit(logit(d["p_side"]) + d["stat"].map(shift).fillna(0).to_numpy(float) * np.where(d["side"] == "over", 1.0, -1.0))


# --- C2 and C3 -----------------------------------------------------------------------------------------------------------

def table(d: pd.DataFrame) -> np.ndarray:
    kinds = [np.where(d[c] == v, 1.0, 0.0) for c, vs in KINDS.items() for v in vs]
    return np.column_stack([d[list(NUMBERS)].to_numpy(float), *kinds])


def weights(d: pd.DataFrame) -> np.ndarray:
    """Every player, stat and side counts once, however many looks and lines it has."""
    return (1 / d.groupby(ONCE)["h"].transform("size")).to_numpy(float)


def folds(d: pd.DataFrame) -> np.ndarray:
    games = np.sort(d["game_id"].unique())
    at = dict(zip(games, np.random.default_rng(SEED).permutation(len(games)) % FOLDS))
    return d["game_id"].map(at).to_numpy()


class Ridge:
    """Logistic regression on results that starts from a given probability."""

    def __init__(self, strength: float):
        self.strength = strength

    def _x(self, d: pd.DataFrame) -> np.ndarray:
        return np.nan_to_num((table(d) - self.mean) / self.sd)

    def fit(self, d: pd.DataFrame, base: np.ndarray, won: np.ndarray, w: np.ndarray) -> Ridge:
        x = table(d)
        n = np.maximum((~np.isnan(x)).sum(axis=0), 1)  # an input can be missing everywhere
        self.mean = np.nansum(x, axis=0) / n
        sd = np.sqrt(np.nansum((x - self.mean) ** 2, axis=0) / n)
        self.sd = np.where(sd > 1e-9, sd, 1.0)
        x, self.b, start = self._x(d), np.zeros(x.shape[1]), logit(base)
        for _ in range(12):
            e = expit(start + x @ self.b)
            h = (x * (w * e * (1 - e))[:, None]).T @ x + self.strength * np.eye(x.shape[1])
            self.b -= np.linalg.solve(h, x.T @ (w * (e - won)) + self.strength * self.b)
        return self

    def chance(self, d: pd.DataFrame, base: np.ndarray) -> np.ndarray:
        return expit(logit(base) + self._x(d) @ self.b)


def fit_ridge(d: pd.DataFrame, base: np.ndarray, won: np.ndarray) -> Ridge:
    """Strength by log loss over folds of games."""
    w, f = weights(d), folds(d)

    def loss(k: float) -> float:
        total = 0.0
        for i in range(FOLDS):
            a, b = f != i, f == i
            p = np.clip(Ridge(k).fit(d[a], base[a], won[a], w[a]).chance(d[b], base[b]), 1e-6, 1 - 1e-6)
            total -= (w[b] * (won[b] * np.log(p) + (1 - won[b]) * np.log(1 - p))).sum()
        return total

    return Ridge(min(RIDGES, key=loss)).fit(d, base, won, w)


class Trees:
    """Boosted trees on how far Pinnacle's price will move toward the side by its last look."""

    def fit(self, d: pd.DataFrame, move: np.ndarray) -> Trees:
        ok = ~np.isnan(move)
        self.m = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=500, l2_regularization=10.0, random_state=SEED)
        self.m.fit(table(d)[ok], move[ok], sample_weight=weights(d)[ok])
        return self

    def chance(self, d: pd.DataFrame, base: np.ndarray) -> np.ndarray:
        return np.clip(base + self.m.predict(table(d)), 0.01, 0.99)


def held_out(d: pd.DataFrame, fit: Callable[[np.ndarray], Ridge | Trees], base: np.ndarray) -> np.ndarray:
    """Chances for the training season itself, each game scored by a model that never saw it."""
    out, f = np.empty(len(d)), folds(d)
    for i in range(FOLDS):
        out[f == i] = fit(f != i).chance(d[f == i], base[f == i])
    return out


def cutoff(d: pd.DataFrame, score: np.ndarray, count: int) -> float:
    """The score that gives `count` bets."""
    lo, hi = -0.05, 0.5
    for _ in range(22):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if len(choose(d, score, mid)) > count else (lo, mid)
    return hi


def compare(a: pd.DataFrame, b: pd.DataFrame, draws: int = 5000) -> float:
    """Share of game resamples in which rule `a` makes more per bet than rule `b`."""
    games = sorted(set(a["game_id"]) | set(b["game_id"]))
    t = [x.groupby("game_id")["real"].agg(["sum", "count"]).reindex(games).fillna(0).to_numpy() for x in (a, b)]
    pick = np.random.default_rng(SEED).integers(0, len(games), (draws, len(games)))
    mean = [x[pick, 0].sum(axis=1) / np.maximum(x[pick, 1].sum(axis=1), 1) for x in t]
    return float((mean[0] > mean[1]).mean())
