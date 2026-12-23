"""MS-134: first-touchdown and 2+ touchdown prices (Addendum AQ, merged before results were read). Pure functions.

A player's touchdowns are treated as arriving at a steady rate: the chance of at least one gives the rate, and the rate gives
the chance of two or more, and of being the game's first scorer.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from .evaluation import Boot
from .football_studies import RESAMPLES, SEED
from .props import name_key
from .props_v2 import ALIASES, FRESH, MAX_MARGIN
from .small_markets import MINE, SHARP

HOURS = (24.0, 6.0, 1.5, 0.25)
LAST = 0.25
LEAST, MOST, MAX_PRICE = 0.05, 0.30, 26.0
USABLE = (0.85, 1.15)
MARKETS = {"player_anytime_td": "any", "player_1st_td": "first", "player_tds_over": "two"}
KEY = ["game_id", "h", "who"]


def quotes(d: pd.DataFrame, kickoff: pd.Series, hours: tuple[float, ...] = HOURS) -> pd.DataFrame:
    """One price per game, look, market, player, side and book. `yes` is the player scoring."""
    d = d[d["market"].isin(list(MARKETS)) & d["player"].notna() & (d["at"] - d["updated"] <= FRESH)]
    d = d[(d["market"] != "player_tds_over") | (d["point"] == 1.5)]
    d = d.astype({c: "str" for c in ("game_id", "book", "market", "side", "player")})
    lead = ((d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)).to_numpy(float)
    asked = np.array(hours)
    near = np.abs(lead[:, None] - asked[None, :]).argmin(axis=1)
    ok = (np.abs(lead - asked[near]) <= 0.5) & (lead > 0)
    d = d.assign(h=asked[near])[ok]
    keys = {n: ALIASES.get(name_key(n), name_key(n)) for n in d["player"].unique()}
    d = d.assign(who=d["player"].map(keys), market=d["market"].map(MARKETS), yes=d["side"].isin(["YES", "OVER"]), price=d["price"].astype(float))
    once = [*KEY, "market", "yes", "book"]
    # Two players of one name in a game can't be told apart, so neither is used.
    several = d.groupby([*once, "at"])["player"].transform("size") > 1
    return d[~several].sort_values("at")[[*once, "price"]].drop_duplicates(once, keep="last")


def sharp(q: pd.DataFrame, market: str) -> pd.DataFrame:
    """Pinnacle's raw 1/price for yes (`raw`) and its margin, where it posts both sides."""
    p = q[(q["book"] == SHARP) & (q["market"] == market)]
    w = p[p["yes"]].set_index(KEY)["price"].rename("one").to_frame().join(p[~p["yes"]].set_index(KEY)["price"].rename("two"), how="inner")
    w = w.assign(raw=1 / w["one"], margin=1 / w["one"] + 1 / w["two"] - 1)
    return w[(w["margin"] > 0) & (w["margin"] <= MAX_MARGIN)][["raw", "margin"]].reset_index()


def _chance(p) -> np.ndarray:
    return np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)


def loss(p, hit) -> np.ndarray:
    p, hit = _chance(p), np.asarray(hit, float)
    return -(hit * np.log(p) + (1 - hit) * np.log(1 - p))


def _best(f, low: float, high: float) -> float:
    return float(minimize_scalar(f, bounds=(low, high), method="bounded", options={"xatol": 1e-4}).x)


def fit_share(raw, margin, hit) -> float:
    """The share of the margin sitting on the yes side."""
    raw, margin = np.asarray(raw, float), np.asarray(margin, float)
    return _best(lambda w: loss(raw - w * margin, hit).mean(), 0.0, 1.0)


def fit_scale(p, hit) -> float:
    p = np.asarray(p, float)
    return _best(lambda c: loss(c * p, hit).mean(), 0.3, 2.0)


def rate(p_any) -> np.ndarray:
    return -np.log(1 - _chance(p_any))


def first_shape(p_any, game_rate) -> np.ndarray:
    """The chance of being the game's first scorer, before the fitted scale."""
    g = np.asarray(game_rate, float)
    return rate(p_any) / g * (1 - np.exp(-g))


def two_shape(p_any) -> np.ndarray:
    lam = rate(p_any)
    return 1 - np.exp(-lam) * (1 + lam)


def ratio(d: pd.DataFrame, p: str, hit: str) -> Boot | None:
    """Touchdowns over expected touchdowns, with a game bootstrap."""
    g = d.dropna(subset=[p, hit]).groupby("game_id")[[hit, p]].sum().to_numpy(float)
    if len(g) < 10:
        return None
    draws = np.random.default_rng(SEED).integers(0, len(g), (RESAMPLES, len(g)))
    s = g[draws].sum(axis=1)
    r = s[:, 0] / s[:, 1]
    low, high = np.quantile(r, [0.025, 0.975])
    return Boot(float(g[:, 0].sum() / g[:, 1].sum()), float(low), float(high), int(d[[p, hit]].dropna().shape[0]), len(g),
                float(min(1.0, 2 * min((r <= 1).mean(), (r >= 1).mean()))))


def usable(b: Boot | None) -> bool:
    return b is not None and b.low <= 1 <= b.high and b.low >= USABLE[0] and b.high <= USABLE[1]


def bets(q: pd.DataFrame, market: str, fair: pd.DataFrame, least: float = LEAST, most: float = MOST, books: tuple[str, ...] = MINE,
         max_price: float = MAX_PRICE, min_price: float = 1.0) -> pd.DataFrame:
    """fair: game_id, h, who, p. The first look at which the best price is worth `least` to `most`. Adds `close`, the last look's chance."""
    s = q[(q["market"] == market) & q["yes"] & q["book"].isin(books) & q["price"].between(min_price, max_price)].merge(fair[[*KEY, "p"]], on=KEY)
    s["claimed"] = s["p"] * s["price"] - 1
    s = s.sort_values(["price", "book"], ascending=[False, True], kind="stable").drop_duplicates(KEY)
    s = s[s["claimed"].between(least, most)].sort_values("h", ascending=False, kind="stable").drop_duplicates(["game_id", "who"])
    last = fair[fair["h"] == LAST][["game_id", "who", "p"]].rename(columns={"p": "close"})
    s = s.merge(last, on=["game_id", "who"], how="left")
    s["value"] = np.where(s["h"] > LAST, s["close"] * s["price"] - 1, np.nan)
    return s.reset_index(drop=True)


def settle(b: pd.DataFrame, actual: pd.DataFrame, hit: str) -> pd.DataFrame:
    """Players without an offensive snap have no row in `actual`; their bets are void."""
    b = b.merge(actual[["game_id", "who", hit]], on=["game_id", "who"], how="left")
    b["real"] = np.where(b[hit].isna(), np.nan, np.where(b[hit] == 1, b["price"] - 1, -1.0))
    return b


def outcomes(pbp: pd.DataFrame, played: pd.DataFrame) -> pd.DataFrame:
    """any, first and two for everyone with an offensive snap. pbp rows are in game order. played: game_id, player_id, key."""
    td = pbp[(pbp["touchdown"] == 1) & pbp["td_player_id"].notna()]
    first = td.drop_duplicates("game_id").set_index("game_id")["td_player_id"]
    n = td.groupby(["game_id", "td_player_id"]).size()
    count = n.reindex(pd.MultiIndex.from_frame(played[["game_id", "player_id"]])).fillna(0).to_numpy(float)
    return pd.DataFrame({"game_id": played["game_id"].to_numpy(), "who": played["key"].to_numpy(), "any": (count >= 1).astype(float), "two": (count >= 2).astype(float),
                         "first": (played["game_id"].map(first).to_numpy() == played["player_id"].to_numpy()).astype(float)})
