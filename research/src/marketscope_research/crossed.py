"""MS-174: crossed prices, where one of Jack's books and Pinnacle's opposite price would lock in a profit (Addendum BM). Pure functions.

`q` holds one row per side, book and exact line, from `small_markets.quotes`: game_id, group, h (hours before kickoff), market,
who (player or team, '' for game markets), line, side1 (over, yes or home), book and price. `line` is the home spread for spreads.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import prop_gaps as pg
from . import small_markets as sm
from .props_v2 import HOURS, MARKETS

TOP, ZERO = 0.06, 1e-6
SHORTEST, LONGEST = 1.5, 5.0  # -200 to +400
LAST = HOURS[-1]
GROUPS = {**dict.fromkeys(MARKETS, "stats"), **sm.GROUPS}
PLAYERS = (*MARKETS, *sm.PLAYERS)
LOOKS = {"stats": HOURS, **sm.HOURS}
BET = ["game_id", "market", "who"]
DIVIDED = (*MARKETS, "player_reception_longest", "team_totals", "totals_h1", "alternate_totals")  # moved by result / line
SHIFTED = sm.SPREADS  # moved by result + line


def quotes(d: pd.DataFrame, kickoff: pd.Series, keep: tuple[str, ...] = ("updated",)) -> pd.DataFrame:
    return sm.quotes(d, kickoff, GROUPS, PLAYERS, LOOKS, keep)


# --- the rule -------------------------------------------------------------------------------------------------------------

def locked(price, opposite):
    """The profit, per unit staked in total, from backing both sides in the right proportion."""
    return 1 / (1 / price + 1 / opposite) - 1


def every_cross(q: pd.DataFrame, books: tuple[str, ...] = sm.MINE, shortest: float = SHORTEST, longest: float = LONGEST) -> pd.DataFrame:
    """Every crossed price at every look, with Pinnacle's price on the other side."""
    p = q[q["book"] == sm.SHARP]
    p = p.assign(side1=~p["side1"])[[*sm.ON, "side1", "price", *(["updated"] if "updated" in p else [])]].rename(columns={"price": "opposite", "updated": "sharp_updated"})
    s = q[q["book"].isin(books)].merge(p, on=[*sm.ON, "side1"])
    s["locked"] = locked(s["price"], s["opposite"])
    return s[(s["locked"] > ZERO) & (s["locked"] <= TOP) & s["price"].between(shortest - 1e-6, longest + 1e-6)].reset_index(drop=True)


def first_only(s: pd.DataFrame) -> pd.DataFrame:
    """Once per game, market, player or team, and side: the first look, then the largest locked profit, the book's name, the lower line."""
    s = s.sort_values(["h", "locked", "book", "line"], ascending=[False, False, True, True], kind="stable")
    return s.drop_duplicates(sm.ONCE).reset_index(drop=True)


def bets(q: pd.DataFrame, books: tuple[str, ...] = sm.MINE, shortest: float = SHORTEST, longest: float = LONGEST) -> pd.DataFrame:
    return first_only(every_cross(q, books, shortest, longest))


# --- Pinnacle's last price, on the bet's own line ----------------------------------------------------------------------------

def last_lines(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's evenest two-sided line in each market at the last look, and P(side 1) there."""
    p = sm.sharp(q[q["h"] == LAST])
    p = p.assign(off=(p["p"] - 0.5).abs()).sort_values(["off", "line"], kind="stable").drop_duplicates(BET)
    return p[[*BET, "line", "p"]].rename(columns={"line": "close_line", "p": "close_p"})


def spread_out(q: pd.DataFrame, actual: pd.DataFrame) -> dict[str, np.ndarray]:
    """How results fall around Pinnacle's last line in each market, sorted: result / line, or result + line for spreads."""
    m = actual.merge(last_lines(q), on=BET).dropna(subset=["result"])
    out = {}
    for market, g in m.groupby("market"):
        if market in SHIFTED:
            out[market] = np.sort((g["result"] + g["close_line"]).to_numpy(float))
        elif market in DIVIDED:
            g = g[g["close_line"] > 0]
            out[market] = np.sort((g["result"] / g["close_line"]).to_numpy(float))
    return out


def shifted(p: float, at: float, to: float, r: np.ndarray) -> float:
    """P(margin + to > 0) when P(margin + at > 0) = p, with margins spread around the line like `r`."""
    return float(1 - np.interp(np.quantile(r, 1 - p) + at - to, r, np.linspace(0, 1, len(r))))


def closing(b: pd.DataFrame, q: pd.DataFrame, r: dict[str, np.ndarray]) -> pd.DataFrame:
    """P(the bet's side wins) at Pinnacle's last look: `exact` on the same line, `chance` also on a moved line. Bets made at the last look have neither."""
    same = sm.sharp(q[q["h"] == LAST]).drop(columns="h").rename(columns={"p": "same"})
    x = b[[*BET, "line", "side1", "h"]].merge(same, on=[*BET, "line"], how="left").merge(last_lines(q), on=BET, how="left")
    todo = x["same"].isna() & x["close_p"].notna() & x["market"].isin(list(r)) & (x["market"].isin(SHIFTED) | (x["close_line"] > 0))
    chance = x["same"].copy()
    for i, m in x[todo].iterrows():
        chance[i] = (shifted if m["market"] in SHIFTED else pg.moved)(m["close_p"], m["close_line"], m["line"], r[m["market"]])
    side = lambda p: np.where(x["h"] > LAST, np.where(x["side1"], p, 1 - p), np.nan)  # noqa: E731
    return pd.DataFrame({"exact": side(x["same"]), "chance": side(chance), "listed": x["close_p"].notna().to_numpy()}, index=b.index)


def settle(b: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, r: dict[str, np.ndarray]) -> pd.DataFrame:
    """Adds `real` (actual profit), `value` at Pinnacle's last price, `exact` (the same where the line still stood) and `listed`."""
    c = closing(b, q, r)
    out = sm.settle(b, q, actual).drop(columns=["value", "close"])
    return out.assign(value=c["chance"].to_numpy() * out["price"] - 1, exact=c["exact"].to_numpy() * out["price"] - 1, listed=c["listed"].to_numpy())


# --- checks ----------------------------------------------------------------------------------------------------------------

def still_there(b: pd.DataFrame, q: pd.DataFrame) -> np.ndarray:
    """Whether the same book still shows the bet's line at its price or better at the next look. A price that can't be seen isn't there."""
    after = {(g, h): nxt for g, hs in LOOKS.items() for h, nxt in zip(hs, hs[1:])}
    on = [*sm.ON, "side1", "book"]
    x = b[[*on, "price", "group"]].assign(h=[after.get(k, np.nan) for k in zip(b["group"], b["h"])])
    x = x.merge(q[[*on, "price"]].rename(columns={"price": "now"}), on=on, how="left")
    return (x["now"] >= x["price"] - 1e-6).to_numpy(bool)


def american(price: np.ndarray) -> np.ndarray:
    """The whole American price behind a decimal price kept at two decimals, as a decimal: 1.91 is -110, so 1.9091.

    Several can fit at short odds; the one that ends in 0 or 5 is likeliest, then the nearest."""
    out = []
    for p in np.round(np.asarray(price, float), 2):
        if p >= 2:
            out.append(p)
            continue
        guess = 100 / (p - 1)
        fits = [1 + 100 / a for a in range(int(guess * 0.95) - 1, int(guess * 1.05) + 3) if a >= 100 and abs(1 + 100 / a - p) <= 0.005 + 1e-9]
        out.append(min(fits, key=lambda d: (round(100 / (d - 1)) % 5 != 0, abs(d - p)), default=p))
    return np.array(out)

