"""MS-139: a touchdown model from play-by-play (Addendum AT, merged before any price was compared). Pure functions.

Team touchdowns come from the market's implied points; each player's share of them from where his past chances came. Every
estimate uses earlier games for features and earlier seasons for weights.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar
from scipy.special import betaln, gammaln
from scipy.stats import binom
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression

from .player_features import MOVED

FIRST_TEST, RATES_TO, TUNE = 2020, 2019, (2020, 2021)
TRIES = 10  # a team's touchdowns are binomial with this many tries
LISTED = 0.985  # the part of a team's offensive touchdowns scored by the players in the table
MIN_GAMES, HALF_LIVES = 3, (3, 8)
RUN_ZONES, PASS_ZONES = [0, 1, 3, 5, 10, 20, 50, 100], [0, 5, 10, 20, 50, 100]
PAST = ("xtd", "tds", "s_xtd", "s_targets", "s_carries", "inside5", "endzone")
FEATURES = [f"{c}_{h}" for h in HALF_LIVES for c in PAST] + ["n", "position_code", "mu"]
PLAY_COLS = ["game_id", "play_id", "season", "posteam", "rush_attempt", "pass_attempt", "sack", "qb_kneel", "two_point_attempt", "yardline_100", "air_yards",
             "rusher_player_id", "receiver_player_id", "touchdown", "td_team", "td_player_id", "pass_touchdown", "rush_touchdown"]


# --- from plays to player-games ---------------------------------------------------------------------------------------

def chances(plays: pd.DataFrame) -> pd.DataFrame:
    """Every carry and target: game_id, season, player_id, kind, zone, endzone, inside5, td."""
    p = plays[plays["two_point_attempt"] != 1]
    run = p[(p["rush_attempt"] == 1) & (p["qb_kneel"] != 1) & p["rusher_player_id"].notna()]
    run = run.assign(player_id=run["rusher_player_id"], kind="run", zone=pd.cut(run["yardline_100"], RUN_ZONES, labels=False), endzone=0)
    tgt = p[(p["pass_attempt"] == 1) & (p["sack"] != 1) & p["receiver_player_id"].notna()]
    tgt = tgt.assign(player_id=tgt["receiver_player_id"], kind="pass", zone=pd.cut(tgt["yardline_100"], PASS_ZONES, labels=False),
                     endzone=(tgt["air_yards"] >= tgt["yardline_100"]).astype(int))
    d = pd.concat([run, tgt], ignore_index=True)
    d["inside5"] = ((d["kind"] == "run") & (d["yardline_100"] <= 5)).astype(int)
    d["td"] = ((d["touchdown"] == 1) & (d["td_player_id"] == d["player_id"])).astype(int)
    return d[["game_id", "season", "player_id", "kind", "zone", "endzone", "inside5", "td"]]


def player_games(played: pd.DataFrame, plays: pd.DataFrame) -> pd.DataFrame:
    """`played` (one row per player and game he took a snap in) with expected touchdowns, touchdowns and team shares."""
    c = chances(plays)
    rate = c[c["season"] <= RATES_TO].groupby(["kind", "zone", "endzone"])["td"].mean().rename("xtd").reset_index()
    c = c.merge(rate, on=["kind", "zone", "endzone"], how="left").fillna({"xtd": 0.0})
    each = c.groupby(["game_id", "player_id"], as_index=False)[["xtd", "inside5", "endzone"]].sum()
    td = plays[(plays["touchdown"] == 1) & plays["td_player_id"].notna()]
    n = td.groupby(["game_id", "td_player_id"]).size().rename("tds").reset_index().rename(columns={"td_player_id": "player_id"})
    d = played.merge(each, on=["game_id", "player_id"], how="left").merge(n, on=["game_id", "player_id"], how="left")
    d[["xtd", "inside5", "endzone", "tds"]] = d[["xtd", "inside5", "endzone", "tds"]].fillna(0.0)
    team = d.groupby(["game_id", "team"])[["xtd", "targets", "carries"]].transform("sum")
    for c_, least in (("xtd", 1e-6), ("targets", 1.0), ("carries", 1.0)):
        d[f"s_{c_}"] = d[c_] / team[c_].clip(lower=least)
    return d.sort_values(["season", "week", "game_id", "player_id"], ignore_index=True)


def past(d: pd.DataFrame) -> pd.DataFrame:
    """Averages over each player's earlier games only."""
    d = d.copy()
    by = d.groupby("player_id", sort=False)
    for h in HALF_LIVES:
        for c in PAST:
            d[f"{c}_{h}"] = by[c].transform(lambda x, h=h: x.ewm(halflife=h).mean().shift(1))
    d["n"] = by.cumcount()
    d["position_code"] = d["position"].map({"QB": 0, "RB": 1, "WR": 2, "TE": 3})
    return d


def team_games(games: pd.DataFrame, plays: pd.DataFrame) -> pd.DataFrame:
    """Two rows a game: team, opponent, implied points, offensive and all touchdowns. games: home spread and total at the close."""
    side = lambda a, b, sign: games.assign(team=games[a].replace(MOVED), opponent=games[b].replace(MOVED), implied=(games["total"] + sign * games["spread"]) / 2)  # noqa: E731
    t = pd.concat([side("home_team", "away_team", -1), side("away_team", "home_team", 1)], ignore_index=True)[["game_id", "season", "team", "opponent", "implied"]]
    td = plays[(plays["touchdown"] == 1) & plays["td_team"].notna()].copy()
    td["td_team"], own = td["td_team"].replace(MOVED), td["posteam"].replace(MOVED)
    td["offense"] = ((td["td_team"] == own) & ((td["pass_touchdown"] == 1) | (td["rush_touchdown"] == 1))).astype(int)
    n = td.groupby(["game_id", "td_team"]).agg(every=("touchdown", "size"), offense=("offense", "sum")).reset_index().rename(columns={"td_team": "team"})
    return t.merge(n, on=["game_id", "team"], how="left").fillna({"every": 0, "offense": 0})


# --- the model --------------------------------------------------------------------------------------------------------

def poisson_fit(implied, count) -> np.ndarray:
    x, y = np.log(np.clip(np.asarray(implied, float), 8, None)), np.asarray(count, float)
    return minimize(lambda b: (np.exp(b[0] + b[1] * x) - y * (b[0] + b[1] * x)).mean(), [-2.0, 1.0]).x


def expected_team(t: pd.DataFrame, since: int = 2018) -> pd.DataFrame:
    """Adds mu (offensive touchdowns) and mu_all, each season fitted on the ones before it."""
    t = t.assign(mu=np.nan, mu_all=np.nan)
    x = np.log(t["implied"].clip(lower=8))
    for y in sorted(s for s in t["season"].unique() if s >= since):
        for col, out in (("offense", "mu"), ("every", "mu_all")):
            tr, now = t["season"] < y, t["season"] == y
            b = poisson_fit(t.loc[tr, "implied"], t.loc[tr, col])
            t.loc[now, out] = np.exp(b[0] + b[1] * x[now])
    return t


def shares(d: pd.DataFrame, first: int = FIRST_TEST) -> pd.DataFrame:
    """Each player's part of his team's touchdowns, each season fitted on 2018 to the one before it."""
    d = d.assign(raw=np.nan)
    for y in sorted(s for s in d["season"].unique() if s >= first):
        tr, now = d["season"].between(2018, y - 1), d["season"] == y
        m = HistGradientBoostingRegressor(loss="poisson", learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=300, max_iter=150, l2_regularization=1.0, random_state=1)
        d.loc[now, "raw"] = np.maximum(m.fit(d.loc[tr, FEATURES], d.loc[tr, "tds"]).predict(d.loc[now, FEATURES]), 0.003)
    d["share"] = LISTED * d["raw"] / d.groupby(["game_id", "team"])["raw"].transform("sum")
    return d[d["season"] >= first]


def none_scored(share, mu, spread: float) -> np.ndarray:
    """P(no touchdown) for a share that varies by game (beta, concentration `spread`) of a binomial team count."""
    n = np.arange(TRIES + 1)
    p = binom.pmf(n[None, :], TRIES, np.clip(np.asarray(mu, float)[:, None] / TRIES, 0, 0.95))
    a, b = spread * np.asarray(share, float)[:, None], spread * (1 - np.asarray(share, float)[:, None])
    return (p * np.exp(betaln(a, n[None, :] + b) - betaln(a, b))).sum(axis=1)


def _chance(p) -> np.ndarray:
    return np.clip(np.asarray(p, float), 1e-5, 1 - 1e-5)


def loss(p, hit) -> np.ndarray:
    p, hit = _chance(p), np.asarray(hit, float)
    return -(hit * np.log(p) + (1 - hit) * np.log(1 - p))


def fit_spread(d: pd.DataFrame) -> float:
    hit = d["tds"] >= 1
    return float(np.exp(minimize_scalar(lambda a: loss(1 - none_scored(d["share"], d["mu"], np.exp(a)), hit).mean(), bounds=(0, 7), method="bounded").x))


def sharpen(d: pd.DataFrame, power: float) -> pd.Series:
    w = d["share"] ** power
    return LISTED * w / w.groupby([d["game_id"], d["team"]]).transform("sum")


def fit_power(d: pd.DataFrame) -> float:
    """How much more the main scorers lead among first touchdowns than among all of them."""
    hit = d["first"] == 1
    return float(minimize_scalar(lambda g: -np.log(sharpen(d, g)[hit]).mean(), bounds=(0.7, 1.6), method="bounded").x)


def first_chance(share, mu, mu_all, other_all) -> np.ndarray:
    every = np.asarray(mu_all, float) + np.asarray(other_all, float)
    return np.asarray(share, float) * np.asarray(mu, float) / every * (1 - np.exp(-every))


def predict(d: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, float]]:
    """Adds p_any and p_first. d: shares() with mu, mu_all, other_all, first."""
    t = d[d["season"].isin(TUNE) & (d["n"] >= MIN_GAMES)]
    fits = {"spread": fit_spread(t), "power": fit_power(d[d["season"].isin(TUNE)])}
    d = d.assign(p_any=1 - none_scored(d["share"], d["mu"], fits["spread"]), p_first=first_chance(sharpen(d, fits["power"]), d["mu"], d["mu_all"], d["other_all"]))
    return d[d["n"] >= MIN_GAMES], fits


# --- does it add to a price? --------------------------------------------------------------------------------------------

def logit(p) -> np.ndarray:
    p = _chance(p)
    return np.log(p / (1 - p))


def blend(train: pd.DataFrame, test: pd.DataFrame, hit: str) -> tuple[np.ndarray, np.ndarray, float]:
    """(price alone, price and model, c) on `test`, fitted on `train`. Columns: pin, model."""
    x = lambda d: np.c_[logit(d["pin"]), logit(d["model"]) - logit(d["pin"])]  # noqa: E731
    fit = lambda k: LogisticRegression(C=1e6, max_iter=1000).fit(x(train)[:, :k], train[hit])  # noqa: E731
    alone, both = fit(1), fit(2)
    return alone.predict_proba(x(test)[:, :1])[:, 1], both.predict_proba(x(test))[:, 1], float(both.coef_[0, 1])
