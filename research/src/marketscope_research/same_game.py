"""MS-177: how bets in one game move together (Addendum BP-2). Pure functions.

A leg is one side of one line, with its own chance. `z` is how far a result beat what was expected, as a normal score, so two legs' dependence is one
correlation (a normal copula). The site computes the same thing in packages/shared/src/same-game.ts; both must reproduce fixtures/same-game-cases.json.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import norm

FIT, CHECK = (2018, 2019, 2020, 2021), (2022, 2023, 2024)
YARDS = {"passing_yards": "pass", "receiving_yards": "rec", "rushing_yards": "rush"}
MAIN_RECEIVER = 50.0  # projected yards
MULTIPLES = (0.6, 0.9, 1.25)
LEAST_TD, LEAST_PAIRS, WINDOW, SHRINK = 0.10, 300, 17, 50
GAME = ("margin", "total", "points")
KINDS = (*GAME, "pass", "rec1", "rec2", "rush", "td_run", "td_catch", "td_qb")
FAMILIES = {1: "Result, total and team points", 2: "Quarterback and his receivers", 3: "Scorer and the result, points or total",
            4: "Runner and the result, points or total", 5: "Quarterback or receiver and the result, points or total",
            6: "Scorer and yards on his team", 7: "Two scorers", 8: "Other yards, and opponents"}
NODES, WEIGHTS = np.polynomial.legendre.leggauss(24)
POINTS = 512
STEPS = np.sqrt(np.array([2.0, 3.0, 5.0, 7.0])) % 1


# --- normal chances ------------------------------------------------------------------------------------------------

def both(p, q, rho) -> np.ndarray:
    """The chance that two legs with chances p and q both win."""
    h, k = norm.ppf(np.asarray(p, float)), norm.ppf(np.asarray(q, float))
    rho = np.broadcast_to(np.asarray(rho, float), h.shape)
    r = 0.5 * rho[..., None] * (NODES + 1)
    s = 1 - r**2
    f = np.exp(-(h[..., None] ** 2 - 2 * r * h[..., None] * k[..., None] + k[..., None] ** 2) / (2 * s)) / np.sqrt(s)
    return np.clip(np.asarray(p) * np.asarray(q) + 0.5 * rho * (f @ WEIGHTS) / (2 * np.pi), 1e-6, 1)


def factor(corr: np.ndarray) -> np.ndarray:
    """Cholesky factors of a stack of correlation tables. One that contradicts itself is pulled toward independence until it doesn't."""
    eye = np.eye(corr.shape[-1])
    out = np.empty_like(corr)
    for i, c in enumerate(corr):
        a = 1.0
        while np.linalg.eigvalsh(eye + a * (c - eye))[0] < 1e-4:
            a -= 0.02
        out[i] = np.linalg.cholesky(eye + a * (c - eye))
    return out


def together(p: np.ndarray, corr: np.ndarray, points: int = POINTS) -> np.ndarray:
    """The chance that every leg wins. p: slips x legs; corr: slips x legs x legs. A fixed set of points (Genz's method), so it is repeatable."""
    n, k = p.shape
    b, low = norm.ppf(p), factor(corr)
    u = np.abs(2 * ((np.arange(1, points + 1)[:, None] * STEPS[None, : max(k - 1, 1)]) % 1) - 1)
    e = np.broadcast_to(norm.cdf(b[:, 0] / low[:, 0, 0])[:, None], (n, points)).copy()
    total, y = e.copy(), np.zeros((n, points, k))
    for j in range(1, k):
        y[:, :, j - 1] = norm.ppf(np.clip(u[None, :, j - 1] * e, 1e-12, 1 - 1e-12))
        e = norm.cdf((b[:, None, j] - np.einsum("npi,ni->np", y[:, :, :j], low[:, j, :j])) / low[:, None, j, j])
        total *= e
    return np.clip(total.mean(axis=1), 1e-6, 1)


# --- pairs -----------------------------------------------------------------------------------------------------------

def family(a: str, b: str, rel: str) -> int:
    game = (a in GAME) + (b in GAME)
    td = a.startswith("td") + b.startswith("td")
    if game == 2:
        return 1
    if game == 1:
        return 3 if td else 4 if b == "rush" else 5
    if td == 2:
        return 7
    if td == 1:
        return 6 if rel in ("self", "team") else 8
    return 2 if a == "pass" and b.startswith("rec") and rel == "team" else 8


def ordered(legs: pd.DataFrame) -> pd.DataFrame:
    return legs.assign(order=legs["kind"].map(KINDS.index)).sort_values(["game_id", "order", "leg", "who"], ignore_index=True)


def pairs(d: pd.DataFrame) -> pd.DataFrame:
    """Every two legs of a game. d: `ordered` legs with game_id, season, kind, leg, who, team, home (is his team at home), favorite (the home team's sign), p, y, z.

    `sign` is -1 where the margin, kept from the home side, must be turned to the other leg's team, or to the favorite."""
    rows = []
    for ix in d.groupby("game_id", sort=False).indices.values():
        i, j = np.triu_indices(len(ix), 1)
        rows.append(np.c_[ix[i], ix[j]])
    i, j = np.concatenate(rows).T
    a, b = d.iloc[i].reset_index(drop=True), d.iloc[j].reset_index(drop=True)
    margin, total = a["kind"] == "margin", a["kind"] == "total"
    rel = np.select([margin & (b["kind"] == "total"), margin, total, a["who"] == b["who"], a["team"] == b["team"]], ["favorite", "own", "game", "self", "team"], "opponent")
    sign = np.where(margin, np.where(b["kind"] == "total", a["favorite"], np.where(b["home"], 1, -1)), 1)
    out = pd.DataFrame({"game_id": a["game_id"], "season": a["season"], "a": a["kind"], "b": b["kind"], "rel": rel, "sign": sign, "i": i, "j": j, "p1": a["p"], "p2": b["p"],
                        "y1": a["y"], "y2": b["y"], "z1": a["z"], "z2": b["z"], "first1": a["first"], "first2": b["first"]})
    same = (out["a"] == out["b"]) & (rel == "self")
    out = out[~(margin & (b["kind"] == "margin")) & ~same].reset_index(drop=True)
    out["key"] = out["a"] + "|" + out["b"] + "|" + out["rel"]
    kinds = out[["a", "b", "rel", "key"]].drop_duplicates()
    out["family"] = out["key"].map({k.key: family(k.a, k.b, k.rel) for k in kinds.itertuples()})
    return out


def correlation(g: pd.DataFrame) -> float:
    """One pair of kinds: a plain correlation of two normal scores, or the likeliest one where a touchdown is only yes or no."""
    td1, td2 = g["a"].iloc[0].startswith("td"), g["b"].iloc[0].startswith("td")
    if not td1 and not td2:
        return float(np.corrcoef(g["sign"] * g["z1"], g["z2"])[0, 1])
    if td1 and td2:
        p, q, y1, y2 = (g[c].to_numpy(float) for c in ("p1", "p2", "y1", "y2"))

        def loss(r: float) -> float:
            j = both(p, q, r)
            return -np.log(np.clip(np.select([(y1 == 1) & (y2 == 1), y1 == 1, y2 == 1], [j, p - j, q - j], 1 - p - q + j), 1e-9, 1)).sum()
    else:
        z, p, y = (g["z2"], g["p1"], g["y1"]) if td1 else (g["sign"] * g["z1"], g["p2"], g["y2"])
        z, y, h = z.to_numpy(float), y.to_numpy(float), norm.ppf(p.to_numpy(float))

        def loss(r: float) -> float:
            c = np.clip(norm.cdf((h + r * z) / np.sqrt(1 - r * r)), 1e-9, 1 - 1e-9)
            return -(y * np.log(c) + (1 - y) * np.log(1 - c)).sum()
    return float(minimize_scalar(loss, bounds=(-0.9, 0.9), method="bounded").x)


def fit(pr: pd.DataFrame) -> dict[str, dict]:
    """One correlation per pair of kinds with enough pairs. The same result counted under two lines (win and spread) is used once."""
    d = pr[pr["season"].isin(FIT) & pr["first1"] & pr["first2"]]
    return {k: {"r": round(correlation(g), 3), "n": len(g)} for k, g in d.groupby("key") if len(g) >= LEAST_PAIRS}


# --- the check ---------------------------------------------------------------------------------------------------------

def sides(pr: pd.DataFrame, table: dict[str, dict]) -> pd.DataFrame:
    """Every combination of sides: `est` (moving together), `flat` (multiplied) and `hit`."""
    d = pr[pr["key"].isin(table)]
    r = d["key"].map({k: v["r"] for k, v in table.items()}).to_numpy() * d["sign"].to_numpy()
    out = []
    for s1, s2 in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        ok = ((s1 > 0) | ~d["a"].str.startswith("td")).to_numpy() & ((s2 > 0) | ~d["b"].str.startswith("td")).to_numpy()
        x = d[ok]
        p, q = (x["p1"] if s1 > 0 else 1 - x["p1"]).to_numpy(), (x["p2"] if s2 > 0 else 1 - x["p2"]).to_numpy()
        out.append(pd.DataFrame({"game_id": x["game_id"], "season": x["season"], "key": x["key"], "family": x["family"], "est": both(p, q, r[ok] * s1 * s2), "flat": p * q,
                                 "hit": ((x["y1"] == (s1 > 0)) & (x["y2"] == (s2 > 0))).astype(float)}))
    return pd.concat(out, ignore_index=True)


def loss(p, hit) -> np.ndarray:
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    return -np.where(np.asarray(hit) > 0, np.log(p), np.log(1 - p))


def ratio(d: pd.DataFrame, top: str, bottom: str | None, draws: int, seed: int) -> tuple[float, float, float]:
    """sum(top) / sum(bottom), or the mean of `top`, with a 95% interval from resampling games."""
    g = d.assign(one=1.0).groupby("game_id")[[top, bottom or "one"]].sum().to_numpy(float)
    ix = np.random.default_rng(seed).integers(0, len(g), (draws, len(g)))
    t = g[ix].sum(axis=1)
    low, high = np.quantile(t[:, 0] / t[:, 1], [0.025, 0.975])
    return float(g[:, 0].sum() / g[:, 1].sum()), float(low), float(high)


def judge(s: pd.DataFrame, draws: int = 5000, seed: int = 2026) -> dict:
    """The three rules of BP-2 for one family or one size of slip."""
    s = s.assign(gain=loss(s["est"], s["hit"]) - loss(s["flat"], s["hit"]))
    helps, hurts = s[s["est"] > s["flat"]], s[s["est"] < s["flat"]]
    out = {"n": len(s), "gain": ratio(s, "gain", None, draws, seed), "helps": ratio(helps, "hit", "est", draws, seed), "hurts": ratio(hurts, "hit", "est", draws, seed),
           "helps_flat": ratio(helps, "hit", "flat", draws, seed)[0], "hurts_flat": ratio(hurts, "hit", "flat", draws, seed)[0]}
    good = lambda r: bool(0.95 <= r[0] <= 1.05 and r[1] >= 0.90 and r[2] <= 1.10)  # noqa: E731
    return {**out, "passes": bool(out["gain"][2] < 0) and good(out["helps"]) and good(out["hurts"])}


def elsewhere(pr: pd.DataFrame, seed: int = 2026) -> pd.DataFrame:
    """The proof: each pair's second leg, chance and result, is taken from the same kind of pair in another game."""
    rng, parts = np.random.default_rng(seed), []
    for _, g in pr.groupby("key"):
        code = pd.factorize(g["game_id"])[0]
        step = rng.integers(1, max(code.max(), 1) + 1)
        first = np.r_[0, np.flatnonzero(np.diff(np.sort(code, kind="stable"))) + 1]
        order = np.argsort(code, kind="stable")
        size = np.bincount(code)
        to = (code + step) % (code.max() + 1)
        take = order[first[to] + rng.integers(0, size[to])]
        parts.append(g.assign(p2=g["p2"].to_numpy()[take], y2=g["y2"].to_numpy()[take], z2=g["z2"].to_numpy()[take]))
    return pd.concat(parts, ignore_index=True)


def slips(legs: pd.DataFrame, pr: pd.DataFrame, table: dict[str, dict], allowed: set[int], size: int, per_game: int = 30, seed: int = 2026) -> pd.DataFrame:
    """Random slips of `size` legs from one game whose pairs are all in families that passed. `legs` as given to `pairs`."""
    use = pr[pr["key"].isin(table) & pr["family"].isin(allowed)]
    r = use["key"].map({k: v["r"] for k, v in table.items()}).to_numpy() * use["sign"].to_numpy()
    link = {(i, j): x for i, j, x in zip(use["i"], use["j"], r)}
    rng, chosen, tables = np.random.default_rng(seed), [], []
    td = legs["kind"].str.startswith("td").to_numpy()
    games = set(use["game_id"])
    for game, ix in legs.groupby("game_id", sort=False).indices.items():
        if game not in games:
            continue
        got: set[tuple[int, ...]] = set()
        for _ in range(per_game * 12):
            if len(got) == per_game or len(ix) < size:
                break
            c = tuple(sorted(rng.choice(ix, size, replace=False)))
            if c in got or any(x not in link for x in combinations(c, 2)):
                continue
            got.add(c)
            s = np.where(td[list(c)], 1, rng.choice([-1, 1], size))
            m = np.eye(size)
            for a, b in combinations(range(size), 2):
                m[a, b] = m[b, a] = link[c[a], c[b]] * s[a] * s[b]
            chosen.append((c, s))
            tables.append(m)
    if not chosen:
        return pd.DataFrame(columns=["game_id", "season", "est", "flat", "hit"])
    c, s = np.array([x[0] for x in chosen]), np.array([x[1] for x in chosen])
    p, y = legs["p"].to_numpy()[c], legs["y"].to_numpy()[c]
    p = np.where(s > 0, p, 1 - p)
    first = legs.iloc[c[:, 0]]
    return pd.DataFrame({"game_id": first["game_id"].to_numpy(), "season": first["season"].to_numpy(), "est": together(p, np.array(tables)), "flat": p.prod(axis=1),
                         "hit": ((y == 1) == (s > 0)).all(axis=1).astype(float)})


# --- each leg's own chance ------------------------------------------------------------------------------------------------

def logit(p):
    return np.log(p / (1 - p))


def shifted(legs: pd.DataFrame, window: int = WINDOW) -> pd.Series:
    """Each kind of leg moved so that its last `window` weeks were right on average. Uses earlier weeks only."""
    out = pd.Series(np.nan, legs.index)
    for _, g in legs.groupby("leg"):
        weeks = np.sort(g["t"].unique())
        by = g.groupby("t").agg(p=("raw", "sum"), y=("y", "sum"), n=("y", "size")).reindex(weeks)
        for k, t in enumerate(weeks):
            past = by.iloc[max(0, k - window):k].sum()
            now = g.index[g["t"] == t]
            move = 0.0
            if past["n"] > 0 and 0 < past["y"] < past["n"]:
                move = (logit(past["y"] / past["n"]) - logit(past["p"] / past["n"])) * past["n"] / (past["n"] + SHRINK)
            out[now] = 1 / (1 + np.exp(-(logit(legs.loc[now, "raw"]) + move)))
    return out.clip(0.01, 0.99)


def season_right(legs: pd.DataFrame) -> pd.Series:
    """Beside the test only: one shift per kind and season from that season's own results."""
    g = legs.groupby(["leg", "season"])
    move = logit(g["y"].transform("mean").clip(0.01, 0.99)) - logit(g["raw"].transform("mean"))
    return (1 / (1 + np.exp(-(logit(legs["raw"]) + move)))).clip(0.01, 0.99)


def normal_score(x: pd.Series) -> pd.Series:
    return pd.Series(norm.ppf((x.rank() - 0.5) / x.notna().sum()), x.index)
