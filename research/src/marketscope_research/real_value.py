"""MS-168: what a sportsbook price is really worth in the last 3 days, not just its gap to Pinnacle (Addendum BJ).

A price's gap to Pinnacle overstates it: the biggest gaps are partly Pinnacle's own error, or a move about to come. Two linear steps correct it.
1. `fair_price`: where Pinnacle will close, from its price now, BetOnline and LowVig, the other sportsbooks, the book itself, and who just moved.
2. `predict`: what prices this good at that corrected fair price were worth at Pinnacle's close.
Everything is linear so the live checker can compute the same number. Pure functions, except `rows_for`, which reads files. A value is the expected profit
per unit staked. Probabilities are side 1's (home or over), without a push, at Pinnacle's line at that moment.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import good_prices as gp
from .lake import theoddsapi as api
from .run_good_prices import READ
from .small_markets import MINE

SECOND = ("betonlineag", "lowvig")
DAYS = 3
BUCKETS = (1.0, 3.0)                    # under a day, and 1 to 3 days, before kickoff
FIRST = ("own", "others", "second", "pin15", "pin60", "pin24", "own15")
CLIP1, CLIP_TARGET, SHRINK1 = 0.05, 0.10, 5e-6
CLIP2, CLIP_VALUE, SHRINK2 = 0.06, 0.15, 2000.0
POOL = 0.005                            # step 2 learns from prices at least this good after step 1
MOST_VALUE = gp.MAX_VALUE               # more is probably an error, and books void those
ALERT = 0.01
ON = ["game_id", "at"]


def chance(conv: gp.Converter, market: str, source, p, line) -> np.ndarray:
    win, push = conv.side1(market, source, p, line)
    return win / np.maximum(1 - push, 1e-9)


# --- what was known at each snapshot --------------------------------------------------------------------------------------

def pinnacle_rows(q: pd.DataFrame, market: str, conv: gp.Converter, kickoff: pd.Series | None) -> pd.DataFrame:
    """Pinnacle at each snapshot, its earlier prices moved to its line now, and (with `kickoff`) the same for its last price: `target`."""
    pin = q[(q["book"] == "pinnacle") & (q["market"] == market)].drop_duplicates(ON).sort_values("at", kind="stable")[[*ON, "commence", "point", "p", "updated"]]
    then = pin[[*ON, "point", "p"]].rename(columns={"at": "at0", "point": "point0", "p": "p0"})
    for name, hours in (("pin15", 0.24), ("pin60", 1.0), ("pin24", 24.0)):
        ask = pin[[*ON, "point"]].assign(ask=(pin["at"] - pd.Timedelta(hours=hours)).astype(pin["at"].dtype)).sort_values("ask")
        old = pd.merge_asof(ask, then, left_on="ask", right_on="at0", by="game_id", tolerance=pd.Timedelta(hours=max(0.35, hours / 4)))
        ok, old[name] = old["p0"].notna(), np.nan
        if ok.any():
            old.loc[ok, name] = chance(conv, market, old["point0"][ok], old["p0"][ok], old["point"][ok])
        pin = pin.merge(old[[*ON, name]], on=ON, how="left")
    pin["target"] = np.nan
    if kickoff is not None:
        start = pin["game_id"].map(kickoff)
        last = pin[(pin["at"] < start) & (start - pin["at"] <= pd.Timedelta(hours=2))].drop_duplicates("game_id", keep="last").set_index("game_id")
        ok = pin["game_id"].isin(last.index)
        g = pin.loc[ok, "game_id"]
        if ok.any():
            pin.loc[ok, "target"] = chance(conv, market, g.map(last["point"]), g.map(last["p"]), pin.loc[ok, "point"])
    return pin


def known(q: pd.DataFrame, conv: gp.Converter, kickoff: pd.Series | None = None, days: float = DAYS, books: tuple[str, ...] = MINE,
          feeds: tuple[str, ...] | None = None) -> pd.DataFrame:
    """One row per snapshot, game, market and bettable book: everybody's opinion at Pinnacle's line. Nothing later than the snapshot, except `target`.

    `books` can be bet. Only `feeds` count as other opinions; None means every book in `q`."""
    q = q.assign(p=gp.fair(q["d1"], q["d2"])).dropna(subset=["p"])
    out = []
    for market in gp.FIRST_SIDE:
        pin = pinnacle_rows(q, market, conv, kickoff)
        o = q[(q["market"] == market) & (q["book"] != "pinnacle")].merge(pin.drop(columns="commence"), on=ON, suffixes=("", "_pin"))
        lead = o["commence"] - o["at"]
        o = o[((o["point"] - o["point_pin"]).abs() <= gp.MAX_FROM_PINNACLE) & (o["at"] - o["updated"] <= gp.FRESH) & (o["at"] - o["updated_pin"] <= gp.FRESH)
              & (lead <= pd.Timedelta(days=days)) & (lead >= gp.TO)].reset_index(drop=True)
        if o.empty:
            continue
        o["own"] = chance(conv, market, o["point"], o["p"], o["point_pin"])
        o = o.sort_values(["game_id", "book", "at"], kind="stable")
        by = o.groupby(["game_id", "book"], sort=False)
        o["own15"] = np.where(by["at"].diff() <= gp.NEXT, by["own"].diff(), np.nan)
        after = by[["at", "point", "d1", "d2"]].shift(-1)
        near = (after["at"] - o["at"] <= gp.NEXT) & (after["point"] == o["point"])
        o["stays1"], o["stays2"] = near & (after["d1"] == o["d1"]), near & (after["d2"] == o["d2"])  # used only to describe results
        voice = o["book"].isin(feeds) if feeds is not None else pd.Series(True, o.index)
        soft = o[voice & ~o["book"].isin(SECOND)].groupby(ON)["own"].agg(["sum", "size"])
        second = o[voice & o["book"].isin(SECOND)].groupby(ON)["own"].mean().rename("second")
        o = o[o["book"].isin(books)].merge(second, on=ON, how="left").merge(soft, on=ON, how="left")
        itself = o["book"].isin(feeds).to_numpy() if feeds is not None else np.full(len(o), True)  # a book is never one of its own "others"
        rest = o["size"] - itself
        o["others"] = np.where(rest > 0, (o["sum"] - np.where(itself, o["own"], 0.0)) / np.maximum(rest, 1), np.nan)
        out.append(o.drop(columns=["sum", "size", "updated", "updated_pin", "p"]))
    if not out:
        return pd.DataFrame()
    d = pd.concat(out, ignore_index=True)
    return d.assign(days=(d["commence"] - d["at"]) / pd.Timedelta(days=1))


def signals(d: pd.DataFrame) -> pd.DataFrame:
    """How far each opinion is from Pinnacle's price now, or how far a price has moved. Unknown counts as no difference."""
    p = d["p_pin"]
    return pd.DataFrame({"own": d["own"] - p, "others": d["others"] - p, "second": d["second"] - p, "pin15": p - d["pin15"], "pin60": p - d["pin60"],
                         "pin24": p - d["pin24"], "own15": d["own15"]}, index=d.index)[list(FIRST)].fillna(0.0)


# --- step 1: the corrected fair price --------------------------------------------------------------------------------------

def cell(d: pd.DataFrame) -> pd.Series:
    return d["market"] + np.where(d["days"] <= BUCKETS[0], "|0", "|1")


def fit_first(d: pd.DataFrame) -> dict[str, list[float]]:
    d = d[d["target"].notna() & (d["at"].dt.minute < 15)]
    out = {}
    for k, g in d.groupby(cell(d)):
        x, y = signals(g).clip(-CLIP1, CLIP1).to_numpy(), (g["target"] - g["p_pin"]).clip(-CLIP_TARGET, CLIP_TARGET).to_numpy()
        out[str(k)] = np.linalg.solve(x.T @ x + SHRINK1 * len(x) * np.eye(x.shape[1]), x.T @ y).tolist()
    return out


def fair_price(d: pd.DataFrame, first: dict[str, list[float]]) -> np.ndarray:
    w = np.array([first[k] for k in cell(d)]).reshape(-1, len(FIRST))
    return np.clip(d["p_pin"].to_numpy(float) + (signals(d).clip(-CLIP1, CLIP1).to_numpy() * w).sum(axis=1), 0.01, 0.99)


def sides(d: pd.DataFrame, first: dict[str, list[float]], conv: gp.Converter, odds: tuple[float, float] = (gp.LEAST, gp.MOST)) -> pd.DataFrame:
    """Both sides of every quote: `raw`, its value at Pinnacle's price, and `corrected`, at step 1's."""
    p, parts = fair_price(d, first), []
    for market, m in d.assign(corrected_p=p).groupby("market"):
        for side1 in (True, False):
            dec, v = m["d1"] if side1 else m["d2"], {}
            for name, col in (("raw", "p_pin"), ("corrected", "corrected_p")):
                win, push = conv.side1(market, m["point_pin"], m[col], m["point"])
                v[name] = gp.value(win, push, np.full(len(m), side1), dec)
            parts.append(m.assign(side1=side1, decimal=dec, stays=m["stays1"] if side1 else m["stays2"], **v))
    s = pd.concat(parts, ignore_index=True).drop(columns=["stays1", "stays2", "d1", "d2"])
    return s[s["decimal"].between(odds[0] - 1e-6, odds[1] + 1e-6) & s["corrected"].between(POOL, MOST_VALUE) & (s["raw"] <= MOST_VALUE)].reset_index(drop=True)


# --- step 2: what such prices turned out to be worth ------------------------------------------------------------------------

def inputs(s: pd.DataFrame) -> np.ndarray:
    sign = np.where(s["side1"], 1.0, -1.0)
    x = signals(s).clip(-CLIP2, CLIP2).mul(sign, axis=0) * 100
    x.insert(0, "corrected", s["corrected"] * 100)
    x.insert(1, "raw", s["raw"] * 100)
    return x.assign(h2h=(s["market"] == "h2h").astype(float), spreads=(s["market"] == "spreads").astype(float)).to_numpy(float)


def fit_second(s: pd.DataFrame) -> dict[str, list[float] | float]:
    """Ridge regression of the value at Pinnacle's last price. Each game, market and side counts as the square root of its snapshots."""
    s = s[s["converted"].notna()]
    w = 1 / np.sqrt(s.groupby(gp.KEYS)["at"].transform("size").to_numpy(float))
    x, y = inputs(s), s["converted"].clip(-CLIP_VALUE, CLIP_VALUE).to_numpy() * 100
    middle, scale = x.mean(axis=0), x.std(axis=0) + 1e-9
    z = (x - middle) / scale
    zm, ym = (w[:, None] * z).sum(axis=0) / w.sum(), float((w * y).sum() / w.sum())
    b = np.linalg.solve(((z - zm) * w[:, None]).T @ (z - zm) + SHRINK2 * np.eye(z.shape[1]), ((z - zm) * w[:, None]).T @ (y - ym)) / scale
    return {"weights": b.tolist(), "base": ym - float(((middle + zm * scale) * b).sum())}


def predict(s: pd.DataFrame, second: dict) -> np.ndarray:
    return (inputs(s) @ np.array(second["weights"]) + second["base"]) / 100


def alerts(s: pd.DataFrame, least: float = ALERT) -> pd.DataFrame:
    """The first moment each game, market and side is predicted to be worth `least`, at the best such book. Nothing waits."""
    return s[s["value"] >= least].sort_values(["at", "value", "book"], ascending=[True, False, True], kind="stable").drop_duplicates(gp.KEYS).reset_index(drop=True)


# --- one season of files ------------------------------------------------------------------------------------------------------

def rows_for(year: int, ids: list[str], kickoff: pd.Series, history: pd.DataFrame, final: bool, days: float = DAYS, books: tuple[str, ...] = MINE,
             feeds: tuple[str, ...] | None = None, pulls: tuple[str, ...] = ("main",)) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """`known` rows, all two-sided Pinnacle quotes of the last 3 hours, and its quotes 15 minutes before kickoff, for some of a season's games."""
    d = pd.concat([api.load(p, [year], final_test=final, columns=READ) for p in pulls], ignore_index=True)
    d = d[d["game_id"].astype(str).isin(ids) & (d["commence"] - d["at"] <= pd.Timedelta(days=days + 1.5))]
    x = api.load("extra", [year], final_test=final, columns=READ)
    if len(x):
        lead = x["game_id"].astype(str).map(kickoff) - x["at"]
        x = x[x["game_id"].astype(str).isin(ids) & (x["book"].astype(str) == "pinnacle") & x["market"].isin(list(gp.ALTERNATE)) & (lead <= pd.Timedelta(hours=1))]
    conv = gp.Converter(history)
    q = gp.quotes(d)
    e = gp.quotes(x) if len(x) else q.iloc[:0]
    pin = q[q["book"] == "pinnacle"]
    main = pin[(pin["game_id"].map(kickoff) - pin["at"]).between(pd.Timedelta(minutes=15), pd.Timedelta(minutes=35))]
    e = pd.concat([e, main.sort_values("at").drop_duplicates(["game_id", "market"], keep="last")], ignore_index=True)
    return known(q, conv, kickoff, days, books, feeds), pin[pin["game_id"].map(kickoff) - pin["at"] <= pd.Timedelta(hours=3)], e
