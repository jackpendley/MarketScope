"""MS-120: player props on paid history (research/PREREGISTRATION.md Addendum AL). Pure functions: prices in, bets out.

One row per quote pair: a game, a time before kickoff (`h`), a player, a stat, a book, a line and both prices.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import mean_poisson_deviance

from . import player_features as pf
from . import player_model as pm
from .good_prices import fair
from .props import name_key

HOURS = (48.0, 24.0, 12.0, 6.0, 1.5, 0.25)
AT, DAY = 1.5, 24.0
RETAIL = ("draftkings", "fanduel", "betmgm", "betrivers", "williamhill_us", "hardrockbet", "espnbet")
SHARP = "pinnacle"
# The provider's market -> our stat. AL-1 and AL-2 use the four with a projection; AL-3 uses all of them.
MARKETS = {"player_receptions": "receptions", "player_reception_yds": "receiving_yards", "player_rush_yds": "rushing_yards",
           "player_pass_yds": "passing_yards", "player_rush_attempts": "carries", "player_pass_attempts": "attempts",
           "player_pass_completions": "completions", "player_pass_tds": "passing_tds"}
FRESH = pd.Timedelta(minutes=20)
MAX_MARGIN, MAX_EDGE = 0.15, 0.10
LEAST, MOST = 1.5, 3.0  # -200 to +200
MIN_BOOKS = 3
SNAPS = ("expected_snaps",)
SELECT = (2020, 2021, 2022)
KEY = ["game_id", "h", "key", "stat"]
# Names the sportsbooks or the snap counts spell differently from the stats, 2023-24 (found before any result was joined).
ALIASES = {"kenneth gainwell": "kenny gainwell", "chigoziem okonkwo": "chig okonkwo", "joshua palmer": "josh palmer",
           "gabriel davis": "gabe davis", "josh dobbs": "joshua dobbs", "michael woods": "mike woods",
           "drew ogletree": "andrew ogletree", "mitch trubisky": "mitchell trubisky"}


def player_key(name: str) -> str:
    k = name_key(name)
    return ALIASES.get(k, k)


# --- prices ----------------------------------------------------------------------------------------------------------

def quotes(d: pd.DataFrame, kickoff: pd.Series, hours: tuple[float, ...] = HOURS) -> pd.DataFrame:
    """Usable two-sided quotes. `kickoff` is indexed by game_id; `hours` are the times that were asked for."""
    d = d[d["market"].isin(list(MARKETS)) & d["side"].isin(["OVER", "UNDER"]) & (d["at"] - d["updated"] <= FRESH)]
    d = d.astype({c: str for c in ("game_id", "book", "market", "side", "player")})
    lead = (d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)
    asked = np.array(hours)
    # A request is answered by the last snapshot at or before it, minutes earlier.
    near = np.abs(lead.to_numpy(float)[:, None] - asked[None, :]).argmin(axis=1)
    d = d.assign(h=asked[near], off=np.abs(lead.to_numpy(float) - asked[near]))
    d = d[(d["off"] <= 0.5) & (lead > 0)]
    d["stat"] = d["market"].map(MARKETS)
    names = {n: player_key(n) for n in d["player"].unique()}
    d["key"] = d["player"].map(names)
    on = [*KEY, "book", "point"]
    side = {s: d[d["side"] == s].drop_duplicates(on, keep="last").set_index(on)["price"] for s in ("OVER", "UNDER")}
    q = pd.concat({"over": side["OVER"], "under": side["UNDER"]}, axis=1).dropna().reset_index().rename(columns={"point": "line"})
    q["over"], q["under"], q["line"] = q["over"].astype(float), q["under"].astype(float), q["line"].astype(float)
    margin = 1 / q["over"] + 1 / q["under"] - 1
    q = q[(margin > 0) & (margin <= MAX_MARGIN)].reset_index(drop=True)
    q["p"] = fair(q["over"].to_numpy(), q["under"].to_numpy())
    return q


def test_lines(q: pd.DataFrame) -> pd.DataFrame:
    """The line most retail books share (each book's own evenest line); ties go to the smaller price gap."""
    r = q[q["book"].isin(RETAIL)].assign(gap=lambda x: (x["over"] - x["under"]).abs())
    main = r.sort_values(["gap", "line"], kind="stable").drop_duplicates([*KEY, "book"])
    votes = main.groupby([*KEY, "line"], as_index=False).agg(votes=("book", "size"), gap=("gap", "min"))
    votes = votes.sort_values([*KEY, "votes", "gap", "line"], ascending=[True] * len(KEY) + [False, True, True])
    return votes.drop_duplicates(KEY)[[*KEY, "line"]]


def market(q: pd.DataFrame) -> pd.DataFrame:
    """P(over) at every quoted line: Pinnacle's no-vig price, or the mean of at least three retail books'."""
    on = [*KEY, "line"]
    sharp = q[q["book"] == SHARP].drop_duplicates(on).set_index(on)["p"].rename("sharp")
    r = q[q["book"].isin(RETAIL)].groupby(on)["p"].agg(["mean", "size"])
    out = pd.concat([sharp, r["mean"].where(r["size"] >= MIN_BOOKS).rename("retail")], axis=1)
    out["market"] = out["sharp"].fillna(out["retail"])
    return out.dropna(subset=["market"]).reset_index()


def sides(q: pd.DataFrame) -> pd.DataFrame:
    """Retail prices, one row per side, from -200 to +200."""
    r = q[q["book"].isin(RETAIL)]
    s = pd.concat([r.assign(side=k, price=r[k]) for k in ("over", "under")], ignore_index=True)
    return s[s["price"].between(LEAST - 1e-6, MOST + 1e-6)][[*KEY, "line", "book", "side", "price"]]


def props(q: pd.DataFrame, h: float) -> pd.DataFrame:
    """Each prop at its test line at time `h`: the market's probability and the best counted price on each side."""
    now = q[q["h"] == h]
    d = test_lines(now).merge(market(now), on=[*KEY, "line"])
    s = sides(now).merge(d[[*KEY, "line", "market"]], on=[*KEY, "line"])
    p = np.where(s["side"] == "over", s["market"], 1 - s["market"])
    s = s[p * s["price"] - 1 <= MAX_EDGE].sort_values(["price", "book"], ascending=[False, True], kind="stable").drop_duplicates([*KEY, "side"])
    for k in ("over", "under"):
        x = s[s["side"] == k].set_index(KEY)
        d = d.join(x["price"].rename(k), on=KEY).join(x["book"].rename(f"{k}_book"), on=KEY)
    return d


def last_sharp(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's no-vig P(over) at each line in the last snapshot before kickoff."""
    c = q[(q["book"] == SHARP) & (q["h"] == HOURS[-1])]
    return c.drop_duplicates(["game_id", "key", "stat", "line"])[["game_id", "key", "stat", "line", "p"]].rename(columns={"p": "close"})


def better_than_sharp(q: pd.DataFrame, least: float) -> pd.DataFrame:
    """AL-3: the first time a retail price is worth `least` at Pinnacle's price, once per player, stat and side."""
    pin = q[q["book"] == SHARP].drop_duplicates([*KEY, "line"])[[*KEY, "line", "p"]]
    s = sides(q).merge(pin, on=[*KEY, "line"])
    s["prob"] = np.where(s["side"] == "over", s["p"], 1 - s["p"])
    s["claimed"] = s["prob"] * s["price"] - 1
    s = s[s["claimed"].between(least, MAX_EDGE)]
    s = s.sort_values(["h", "claimed", "book"], ascending=[False, False, True], kind="stable")
    return s.drop_duplicates(["game_id", "key", "stat", "side"]).drop(columns=["p"]).reset_index(drop=True)


# --- results ---------------------------------------------------------------------------------------------------------

def profit(side: pd.Series, line: pd.Series, price: pd.Series, actual: pd.Series) -> np.ndarray:
    """Per unit staked. A total that lands on the line is a push; a player who didn't play is void (blank)."""
    beat = np.where(side == "over", actual - line, line - actual)
    return np.select([np.isnan(beat), beat > 0, beat < 0], [np.nan, price - 1, -1.0], 0.0)


def settle(b: pd.DataFrame, actual: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """Adds actual profit (`real`) and value at Pinnacle's last price (`value`)."""
    b = b.merge(actual, on=["game_id", "key", "stat"], how="left").merge(close, on=["game_id", "key", "stat", "line"], how="left")
    b["real"] = profit(b["side"], b["line"], b["price"], b["actual"])
    b["value"] = np.where(b["side"] == "over", b["close"], 1 - b["close"]) * b["price"] - 1
    return b


def bets(d: pd.DataFrame, prob: str, least: float) -> pd.DataFrame:
    """Every side of `props` rows worth at least `least` at the probability in column `prob`."""
    out = []
    for k in ("over", "under"):
        x = d.dropna(subset=[k])
        p = x[prob] if k == "over" else 1 - x[prob]
        x = x.assign(side=k, price=x[k], book=x[f"{k}_book"], claimed=p * x[k] - 1)
        out.append(x[x["claimed"] >= least][["game_id", "h", "key", "stat", "line", "side", "price", "book", "claimed"]])
    return pd.concat(out, ignore_index=True)


# --- the projection --------------------------------------------------------------------------------------------------

def add_expected_snaps(f: pd.DataFrame, snaps: pd.DataFrame) -> pd.DataFrame:
    """The weighted average of a player's offensive snaps in his earlier games that season."""
    n = snaps[snaps["offense_snaps"] > 0].assign(key=lambda x: x["player"].map(player_key), team=lambda x: x["team"].replace(pf.MOVED))
    n = n.drop_duplicates(["game_id", "team", "key"], keep=False)[["game_id", "team", "key", "offense_snaps"]]
    f = f.merge(n, on=["game_id", "team", "key"], how="left").sort_values(["season", "week", "game_id", "player_id"], ignore_index=True)
    f["expected_snaps"] = f.groupby(["player_id", "season"])["offense_snaps"].transform(lambda x: x.ewm(halflife=2).mean().shift(1))
    return f


def choose(e: pd.DataFrame, stat: str, extra: tuple[str, ...]) -> tuple[dict, float]:
    """Trees by Poisson deviance and kernel width by log loss, on 2020-22 only."""
    e = e[e["season"] <= SELECT[-1]]
    scores = []
    for params in pm.GRID:
        r = pm.rolling(e, stat, params, SELECT, extra)
        scores.append((float(mean_poisson_deviance(r[stat].clip(lower=0), r["mean"])), params))
    params = min(scores, key=lambda x: x[0])[1]
    past = pm.rolling(e, stat, params, range(pm.FIRST_OUT_OF_SEASON, SELECT[-1] + 1), extra)
    widths = []
    for w in pm.WIDTHS:
        losses = []
        for y in SELECT:
            t = past[past["season"] == y]
            lines = pm.near_line(t["mean"].to_numpy())
            losses.append(pm.log_loss(pm.p_over(past[past["season"] < y], stat, t["mean"].to_numpy(), lines, w), t[stat].to_numpy() > lines))
        widths.append((float(np.mean(losses)), w))
    return params, min(widths)[1]


def project(f: pd.DataFrame, stat: str, lines: pd.DataFrame, seasons: tuple[int, ...], extra: tuple[str, ...]) -> dict:
    """Each test season's projections from a model fitted on earlier seasons, with the library to price them.

    `lines`: home spread and total known a day ahead, for the test seasons, indexed by game_id."""
    e = pf.eligible(f[f["season"] <= max(seasons)], stat)
    params, width = choose(e, stat, extra)
    out, library = [], {}
    for y in seasons:
        test = e[e["season"] == y].copy()
        at_home = test["team"] == test["home_team"]
        spread = test["game_id"].map(lines["spread"])
        test["team_spread"] = np.where(at_home, spread, -spread)
        test["total"] = test["game_id"].map(lines["total"])
        out.append(test.assign(mean=pm.predict(pm.fit(e[e["season"] < y], stat, params, extra), test, stat, extra)))
        library[y] = pm.rolling(e[e["season"] < y], stat, params, range(pm.FIRST_OUT_OF_SEASON, y), extra)[["mean", stat]]
    t = pd.concat(out, ignore_index=True)
    return {"rows": t.assign(stat=stat, actual=t[stat])[["season", "game_id", "key", "stat", "mean", "actual"]]
            .drop_duplicates(["game_id", "key"], keep=False), "library": library, "params": params, "width": width}


def chances(d: pd.DataFrame, models: dict[str, dict]) -> pd.DataFrame:
    """Joins projections to props and prices each at its line."""
    parts = []
    for stat, m in models.items():
        x = d[d["stat"] == stat].merge(m["rows"], on=["game_id", "key", "stat"])
        for y, g in x.groupby("season"):
            parts.append(g.assign(model=pm.p_over(m["library"][y], stat, g["mean"].to_numpy(), g["line"].to_numpy(), m["width"])))
    return pd.concat(parts, ignore_index=True)
