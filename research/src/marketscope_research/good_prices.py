"""MS-116: retail prices better than Pinnacle's, and whether they held (Addendum AK, merged before this code).

Pure functions over one season of price history (lake/theoddsapi.py). Lines are kept in the home or over frame: `point`
is the home spread or the total, side 1 is home or over. A value is the expected profit per unit staked.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from . import market_ml as ml
from . import openers_totals as ot

RETAIL = ("draftkings", "fanduel", "williamhill_us", "betmgm", "betrivers", "hardrockbet", "espnbet", "pointsbetus", "barstool")
REFERENCE = ("pinnacle", "circasports", "betonlineag", "lowvig")
FIRST_SIDE = {"spreads": ("HOME", "AWAY"), "h2h": ("HOME", "AWAY"), "totals": ("OVER", "UNDER")}
ALTERNATE = {"alternate_spreads": "spreads", "alternate_totals": "totals"}
MIN_VALUE, MAX_VALUE = 0.01, 0.10
LEAST, MOST = 1.5, 3.0  # -200 and +200 as decimal odds
MAX_FROM_PINNACLE = 3.0
FRESH = pd.Timedelta(minutes=20)
NEXT = pd.Timedelta(minutes=20)
FROM, TO = pd.Timedelta(days=7), pd.Timedelta(hours=1)
KEEP_SHARE = 1 / 3
LEAVES = (3, 7, 15)
SEED = 2026
KEYS = ["game_id", "market", "side1"]  # one position each


# --- fair prices --------------------------------------------------------------------------------------------

def fair(d1: np.ndarray, d2: np.ndarray) -> np.ndarray:
    """P(side 1) by Shin's method. With two outcomes it has this closed form; without a margin there is no answer."""
    q1, q2 = 1 / np.asarray(d1, float), 1 / np.asarray(d2, float)
    return np.where(q1 + q2 > 1, 0.5 + (q1 - q2) / 2, np.nan)


class Converter:
    """Moves a fair probability from one line to another using how often games land on each number.

    `history` holds final games of earlier seasons only: home_line, margin, total, points."""

    def __init__(self, history: pd.DataFrame):
        self.tables = {"spreads": ml.margin_tables(history), "totals": ot.total_tables(history)}
        self.memory: dict[tuple, tuple[float, float]] = {}

    def _raw(self, market: str, source: float, line: float) -> tuple[float, float]:
        """(win, push) of side 1 at `line`, before calibration, for a game whose line is `source`."""
        key = (market, source, line)
        if key not in self.memory:
            if market == "spreads":
                t = self.tables[market][ml.bucket_of(source)]
                margin = t.index.to_numpy(float) * (1 if source <= 0 else -1)
                beat = margin + line
            else:
                t = self.tables[market][ot.total_bucket(source)]
                beat = t.index.to_numpy(float) - line
            p = t.to_numpy(float)
            self.memory[key] = float(p[beat > 0].sum()), float(p[beat == 0].sum())
        return self.memory[key]

    def side1(self, market: str, source: np.ndarray, p: np.ndarray, line: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(win, push) of side 1 at `line`, given its no-push probability `p` at `source`."""
        if market == "h2h":
            return np.asarray(p, float), np.zeros(len(p))
        pairs = pd.DataFrame({"s": np.asarray(source, float), "l": np.asarray(line, float)})
        codes, unique = pd.factorize(pd.MultiIndex.from_frame(pairs))
        at = np.array([(*self._raw(market, s, s), *self._raw(market, s, x)) for s, x in unique]).reshape(-1, 4)[codes]
        win0, push0, win, push = at.T
        shift = np.asarray(p, float) - np.where(push0 < 1, win0 / np.maximum(1 - push0, 1e-9), 0.5)
        return np.clip(win + shift * (1 - push), 0, 1 - push), push


def value(win1: np.ndarray, push: np.ndarray, first: np.ndarray, decimal: np.ndarray) -> np.ndarray:
    win = np.where(first, win1, 1 - win1 - push)
    return win * (np.asarray(decimal, float) - 1) - (1 - win - push)


# --- from long rows to two-sided quotes ------------------------------------------------------------------------

def quotes(d: pd.DataFrame) -> pd.DataFrame:
    """One row per snapshot, game, book, market and line, with both sides' prices."""
    d = d.assign(market=d["market"].astype(str).replace(ALTERNATE), book=d["book"].astype(str), game_id=d["game_id"].astype(str),
                 side=d["side"].astype(str))
    out = []
    for market, (one, two) in FIRST_SIDE.items():
        m = d[d["market"] == market]
        flip = -1 if market == "spreads" else 1
        a = m[m["side"] == one].assign(point=lambda x: x["point"].fillna(0).astype(float))
        b = m[m["side"] == two].assign(point=lambda x: x["point"].fillna(0).astype(float) * flip)
        on = ["game_id", "at", "book", "point"]
        w = a[[*on, "commence", "price", "updated"]].merge(b[[*on, "price"]], on=on, suffixes=("1", "2"))
        out.append(w.assign(market=market))
    q = pd.concat(out, ignore_index=True).rename(columns={"price1": "d1", "price2": "d2"})
    return q.astype({"d1": float, "d2": float}).drop_duplicates(["game_id", "at", "book", "market", "point"])


def with_pinnacle(q: pd.DataFrame, conv: Converter, reference: str = "pinnacle") -> pd.DataFrame:
    """Retail quotes, two rows each (one per side), valued at Pinnacle's fair price in the same snapshot.

    `reference` swaps in another sharp book for the registered side tables."""
    on = ["game_id", "at", "market"]
    pin = q[q["book"] == reference].drop_duplicates(on)  # featured markets carry one line per book
    pin = pin.assign(p=fair(pin["d1"], pin["d2"]))[[*on, "point", "p", "updated"]].dropna(subset=["p"])
    r = q[q["book"].isin(RETAIL)].merge(pin, on=on, suffixes=("", "_pin"))
    parts = []
    for market, m in r.groupby("market"):
        win, push = conv.side1(market, m["point_pin"], m["p"], m["point"])
        for first in (True, False):
            dec = m["d1"] if first else m["d2"]
            parts.append(m.assign(side1=first, decimal=dec, value=value(win, push, np.full(len(m), first), dec)))
    if not parts:
        return r.assign(side1=pd.Series(dtype=bool), decimal=0.0, value=0.0, gap=0.0).drop(columns=["d1", "d2"])
    out = pd.concat(parts, ignore_index=True)
    ours = np.where(out["side1"] == (out["market"] != "totals"), 1, -1)
    out["gap"] = np.where(out["market"] == "h2h", 0.0, (out["point"] - out["point_pin"]) * ours)  # above 0: a better number
    return out.drop(columns=["d1", "d2"])


# --- positions ------------------------------------------------------------------------------------------------------

def usable(r: pd.DataFrame) -> pd.Series:
    """Rules 3 to 5 of a good price; the value has its own bounds."""
    lead = r["commence"] - r["at"]
    return (r["decimal"].between(LEAST - 1e-6, MOST + 1e-6) & ((r["point"] - r["point_pin"]).abs() <= MAX_FROM_PINNACLE)
            & (r["at"] - r["updated"] <= FRESH) & (r["at"] - r["updated_pin"] <= FRESH) & (lead <= FROM) & (lead >= TO))


def confirmed(r: pd.DataFrame, least: float = MIN_VALUE) -> tuple[pd.DataFrame, int]:
    """Prices good at one snapshot and unchanged and still good at the next. Returns them, and the errors left out."""
    ok = usable(r)
    errors = int((ok & (r["value"] > MAX_VALUE)).sum())
    r = r.assign(good=ok & r["value"].between(least, MAX_VALUE)).sort_values([*KEYS, "book", "at"], kind="stable")
    by = r.groupby([*KEYS, "book"], sort=False, observed=True)
    same = (by["at"].diff() <= NEXT) & by["good"].shift(fill_value=False)
    for c in ("point", "decimal"):
        same &= by[c].shift() == r[c]
    return r[r["good"] & same], errors


def positions(r: pd.DataFrame, least: float = MIN_VALUE) -> tuple[pd.DataFrame, int]:
    """The first confirmed price per game, market and side; the best-valued book if several qualify at once."""
    c, errors = confirmed(r, least)
    first = c.sort_values(["at", "value", "book"], ascending=[True, False, True], kind="stable").drop_duplicates(KEYS)
    return first.sort_values(["at", *KEYS]).reset_index(drop=True), errors


def settle(p: pd.DataFrame, q: pd.DataFrame, exact: pd.DataFrame, kickoff: pd.Series, conv: Converter) -> pd.DataFrame:
    """Adds `converted` (Pinnacle's last main line before kickoff) and `exact` (its own price at the position's line).

    `exact` holds two-sided Pinnacle quotes 15 minutes before kickoff: main and alternate lines."""
    on = ["game_id", "market"]
    pin = q[(q["book"] == "pinnacle") & (q["at"] < q["game_id"].map(kickoff))].sort_values("at", kind="stable")
    pin = pin.assign(p=fair(pin["d1"], pin["d2"])).dropna(subset=["p"]).drop_duplicates(on, keep="last")
    p = p.merge(pin[[*on, "at", "point", "p"]], on=on, how="left", suffixes=("", "_close"))
    # A last quote long before kickoff isn't a close.
    late = p["game_id"].map(kickoff) - p["at_close"] <= pd.Timedelta(hours=2)
    p["converted"] = np.nan
    for market, m in p[late].groupby("market"):
        win, push = conv.side1(market, m["point_close"], m["p_close"], m["point"])
        p.loc[m.index, "converted"] = value(win, push, m["side1"].to_numpy(bool), m["decimal"])
    e = exact[exact["book"] == "pinnacle"]
    e = e.assign(p_exact=fair(e["d1"], e["d2"])).drop_duplicates([*on, "point"])[[*on, "point", "p_exact"]]
    p = p.merge(e, on=[*on, "point"], how="left")
    p["exact"] = np.nan
    for market, m in p.dropna(subset=["p_exact"]).groupby("market"):
        # The posted price already excludes a push; its chance only scales the value to a unit staked.
        push = np.zeros(len(m)) if market == "h2h" else conv.side1(market, m["point"], m["p_exact"], m["point"])[1]
        p.loc[m.index, "exact"] = value(m["p_exact"].to_numpy(float) * (1 - push), push, m["side1"].to_numpy(bool), m["decimal"])
    return p


def result(p: pd.DataFrame, scores: pd.DataFrame) -> pd.Series:
    """Actual profit per unit. `scores`: margin and points, indexed by game_id."""
    margin, points = p["game_id"].map(scores["margin"]), p["game_id"].map(scores["points"])
    beat = np.select([p["market"] == "spreads", p["market"] == "h2h"], [margin + p["point"], margin], points - p["point"])
    beat = np.where(p["side1"], beat, -beat)
    return pd.Series(np.select([beat > 0, beat < 0], [p["decimal"] - 1, -1.0], np.where(np.isnan(beat), np.nan, 0.0)), p.index)


# --- AK-2: which of them to keep ----------------------------------------------------------------------------------------

FEATURES = ["value", "gap", "spread", "total", "first", "book_code", "days", "stood", "age", "age_pin", "pin_1h", "pin_6h",
            "pin_24h", "sharing", "gap_ref"]


def features(p: pd.DataFrame, r: pd.DataFrame, q: pd.DataFrame) -> pd.DataFrame:
    """What was known at each position's own snapshot. Rows of `r` and `q` after it are never used."""
    by_game_q = {k: v for k, v in q[q["book"].isin(REFERENCE)].groupby(["game_id", "market"])}
    by_game_r = {k: v for k, v in r.groupby(KEYS)}
    rows = []
    for x in p.itertuples():
        sign = 1 if x.side1 == (x.market != "totals") else -1
        ref = by_game_q[(x.game_id, x.market)]
        ref = ref[ref["at"] <= x.at]
        pin = ref[ref["book"] == "pinnacle"].sort_values("at")
        mine = by_game_r[(x.game_id, x.market, x.side1)]
        mine = mine[mine["at"] <= x.at]
        own = mine[mine["book"] == x.book].sort_values("at")
        changed = own[(own["point"] != x.point) | (own["decimal"] != x.decimal)]
        since = own["at"].iloc[0] if changed.empty else own.loc[own["at"] > changed["at"].iloc[-1], "at"].iloc[0]

        def level(hours: float) -> float:
            """Pinnacle's view of our side `hours` ago: its line, or its probability for moneylines."""
            old = pin[pin["at"] <= x.at - pd.Timedelta(hours=hours)]
            if old.empty:
                return np.nan
            o = old.iloc[-1]
            if x.market == "h2h":
                return float(fair(o.d1, o.d2)) * (1 if x.side1 else -1)
            return -float(o.point) * sign

        now = level(0)
        others = ref[(ref["at"] == x.at) & (ref["book"] != "pinnacle")]
        here = mine[(mine["at"] == x.at) & (mine["book"] != x.book)]
        rows.append({
            "value": x.value, "gap": x.gap, "spread": x.market == "spreads", "total": x.market == "totals", "first": x.side1,
            "book_code": RETAIL.index(x.book), "days": (x.commence - x.at) / pd.Timedelta(days=1),
            "stood": (x.at - since) / pd.Timedelta(hours=1), "age": (x.at - x.updated) / pd.Timedelta(minutes=1),
            "age_pin": (x.at - x.updated_pin) / pd.Timedelta(minutes=1),
            **{f"pin_{h}h": now - level(h) for h in (1, 6, 24)},
            "sharing": int(((here["point"] == x.point) & (here["decimal"] >= x.decimal)).sum()),
            "gap_ref": np.nan if x.market == "h2h" or others.empty else float((x.point - others["point"].mean()) * sign)})
    return pd.DataFrame(rows, index=p.index, columns=FEATURES).astype(float)


def _model(leaves: int) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(max_leaf_nodes=leaves, max_iter=150, learning_rate=0.05, min_samples_leaf=50,
                                         categorical_features=[FEATURES.index("book_code")], random_state=SEED)


def fit(x: pd.DataFrame, y: pd.Series, season: pd.Series) -> tuple[HistGradientBoostingRegressor, int]:
    """The tree size with the lowest error when each training season is left out in turn, refitted on all of them."""
    def error(leaves: int) -> float:
        miss = [(_model(leaves).fit(x[season != s], y[season != s]).predict(x[season == s]) - y[season == s]) ** 2
                for s in sorted(season.unique())]
        return float(np.concatenate(miss).mean())

    best = min(LEAVES, key=error)
    return _model(best).fit(x, y), best


@dataclass(frozen=True)
class Difference:
    value: float
    low: float
    high: float
    p: float


def kept_minus_all(d: pd.DataFrame, col: str, draws: int = 5000) -> Difference:
    """Mean of `col` over kept positions minus over all, resampling games."""
    g = d.assign(k=np.where(d["kept"], d[col], 0.0), n=d["kept"].astype(int)).groupby("game_id").agg(
        k=("k", "sum"), n=("n", "sum"), s=(col, "sum"), c=(col, "count")).to_numpy(float)
    i = np.random.default_rng(SEED).integers(0, len(g), (draws, len(g)))
    with np.errstate(invalid="ignore", divide="ignore"):
        k, n, s, c = g[i].sum(axis=1).T
        b = k / n - s / c
    t = g.sum(axis=0)
    b = b[~np.isnan(b)]
    return Difference(t[0] / t[1] - t[2] / t[3], *map(float, np.quantile(b, [0.025, 0.975])),
                      float(min(1.0, 2 * min((b <= 0).mean(), (b >= 0).mean()))))
