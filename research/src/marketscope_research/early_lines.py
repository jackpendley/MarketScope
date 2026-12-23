"""MS-119: our ratings and the best price together, early in the week (Addendum AM, merged before this code). Pure functions.

Lines are in the home or over frame: `point` is the home spread or the total; side 1 is home or over.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import good_prices as gp

MARKETS = ("spreads", "totals")
MAX_AGE = pd.Timedelta(minutes=30)
MIN_BOOKS = 3
DENSITY = 0.3989  # the normal curve's height at its middle
ON = ["game_id", "market"]


def at_moment(q: pd.DataFrame, moment: pd.Series) -> pd.DataFrame:
    """Each game's quotes in the last snapshot at or before its moment (gp.quotes rows; moment by game_id)."""
    t = q["game_id"].map(moment)
    q = q[(q["at"] <= t) & (t - q["at"] <= MAX_AGE) & q["market"].isin(MARKETS)]
    q = q[q["at"] == q.groupby("game_id")["at"].transform("max")]
    return q[q["at"] - q["updated"] <= gp.FRESH].reset_index(drop=True)


def market_line(now: pd.DataFrame) -> pd.DataFrame:
    """The line and P(side 1) at the moment: Pinnacle's, else the median US line and its books' mean."""
    now = now.assign(p=gp.fair(now["d1"], now["d2"])).dropna(subset=["p"])
    pin = now[now["book"] == "pinnacle"].drop_duplicates(ON)[[*ON, "point", "p"]].assign(source="pinnacle")
    us = now[now["book"].isin(gp.RETAIL)].drop_duplicates([*ON, "book"])
    n, mid = us.groupby(ON)["book"].size(), us.groupby(ON)["point"].quantile(0.5, interpolation="nearest").rename("mid")
    us = us.merge(mid[n >= MIN_BOOKS].reset_index(), on=ON)
    us = us[us["point"] == us["mid"]].groupby(ON, as_index=False).agg(point=("point", "first"), p=("p", "mean")).assign(source="consensus")
    return pd.concat([pin, us], ignore_index=True).drop_duplicates(ON, keep="first")


def closing(q: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """Pinnacle's last main line before kickoff, no older than two hours."""
    c = q[(q["book"] == "pinnacle") & q["market"].isin(MARKETS)]
    lead = c["game_id"].map(kickoff) - c["at"]
    c = c[(lead > pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=2))].sort_values("at", kind="stable").drop_duplicates(ON, keep="last")
    return c.assign(p_close=gp.fair(c["d1"], c["d2"])).dropna(subset=["p_close"])[[*ON, "point", "p_close"]].rename(columns={"point": "close"})


def fit_blend(d: pd.DataFrame) -> tuple[float, float]:
    """(intercept, slope) of the line's move on our disagreement with it."""
    d = d.dropna(subset=["ours", "point", "close"])
    slope, intercept = np.polyfit(d["ours"] - d["point"], d["close"] - d["point"], 1)
    return float(intercept), float(slope)


def spread_of_results(history: pd.DataFrame) -> dict[str, float]:
    return {"spreads": float((history["margin"] + history["home_line"]).std()), "totals": float((history["points"] - history["total"]).std())}


def shifted(p: np.ndarray, market: np.ndarray, move: np.ndarray, sd: dict[str, float]) -> np.ndarray:
    """P(side 1) at the same line after a predicted move. A falling home spread or a rising total helps side 1."""
    toward = np.where(market == "spreads", -1.0, 1.0) * move
    return np.clip(p + toward * DENSITY / pd.Series(market).map(sd).to_numpy(float), 0.02, 0.98)


def offers(now: pd.DataFrame, lines: pd.DataFrame, conv: gp.Converter) -> pd.DataFrame:
    """Every US price, two rows each, with its expected value at `lines.fair` (P(side 1) at `lines.point`)."""
    r = now[now["book"].isin(gp.RETAIL)].merge(lines[[*ON, "point", "fair"]], on=ON, suffixes=("", "_ref"))
    r = r[(r["point"] - r["point_ref"]).abs() <= gp.MAX_FROM_PINNACLE]
    parts = []
    for market, m in r.groupby("market"):
        win, push = conv.side1(market, m["point_ref"], m["fair"], m["point"])
        for first in (True, False):
            dec = m["d1"] if first else m["d2"]
            parts.append(m.assign(side1=first, decimal=dec, claimed=gp.value(win, push, np.full(len(m), first), dec)))
    if not parts:
        return r.assign(side1=pd.Series(dtype=bool), decimal=0.0, claimed=0.0)
    out = pd.concat(parts, ignore_index=True)
    return out[out["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6)]


def best(o: pd.DataFrame, least: float, by: tuple[str, ...] = tuple(ON)) -> pd.DataFrame:
    """The best-valued price per group, if worth `least` and at most 10%."""
    o = o[o["claimed"].between(least, gp.MAX_VALUE)]
    return o.sort_values(["claimed", "book"], ascending=[False, True], kind="stable").drop_duplicates(list(by)).reset_index(drop=True)


def settle(b: pd.DataFrame, close: pd.DataFrame, scores: pd.DataFrame, conv: gp.Converter) -> pd.DataFrame:
    """Adds `value` at Pinnacle's close and the actual profit `real`."""
    b = b.merge(close, on=ON, how="left").reset_index(drop=True)
    b["value"] = np.nan
    for market, m in b.dropna(subset=["p_close"]).groupby("market"):
        win, push = conv.side1(market, m["close"], m["p_close"], m["point"])
        b.loc[m.index, "value"] = gp.value(win, push, m["side1"].to_numpy(bool), m["decimal"])
    b["real"] = gp.result(b, scores)
    return b
