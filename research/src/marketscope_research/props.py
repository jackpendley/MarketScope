"""MS-096: player props on free history (research/PREREGISTRATION.md Addendum AE, merged before this code
read any price). Pure functions over one fixture's prop changes (lake/props.py)."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache

import numpy as np
import pandas as pd

from . import fair_value as fv
from .lake import mainline

SHARP = ("pinnacle", "circasports", "bookmaker.eu")
RETAIL = ("draftkings", "fanduel", "betmgm", "caesars", "hardrockbet", "bet365", "fanatics", "thescore", "betrivers")
SIDES = ("over", "under")
HORIZONS = (24, 6, 1)
MIN_EDGE, MAX_EDGE = 0.02, 0.10
MAX_MARGIN = 0.15
BAND = (-200, 200)
STANDS = pd.Timedelta(minutes=5)
MIN_BOOKS = 3
EPS = pd.Timedelta(microseconds=1)


@lru_cache(maxsize=200_000)
def p_over(over: float, under: float) -> float:
    return fv.devig(1 / over, 1 / under, "shin")


def in_band(decimal: float) -> bool:
    return BAND[0] <= mainline.to_american(decimal) <= BAND[1]


class Side:
    def __init__(self, g: pd.DataFrame):
        self.at = g["at"].to_numpy(dtype="datetime64[ns]")
        self.price = g["price"].to_numpy()
        self.active = g["active"].to_numpy()

    def index(self, t: pd.Timestamp) -> int:
        return int(np.searchsorted(self.at, np.datetime64(t.tz_convert(None)), side="right")) - 1

    def live(self, t: pd.Timestamp) -> float | None:
        i = self.index(t)
        return float(self.price[i]) if i >= 0 and self.active[i] else None


class Props:
    """One game's prop prices: quotes[(player, stat)][line][book][side]."""

    def __init__(self, changes: pd.DataFrame):
        self.quotes: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
        d = changes.assign(at=pd.to_datetime(changes["at"], utc=True).dt.tz_convert(None))
        for (book, player, stat, line, side), g in d.groupby(["book", "player_id", "stat", "line", "side"]):
            self.quotes[(player, stat)][line][book][side] = Side(g.sort_values("at", kind="stable"))

    def pair(self, key, line: float, book: str, t: pd.Timestamp) -> tuple[float, float] | None:
        """Both prices when both sides are active, else None."""
        q = self.quotes[key][line].get(book)
        if q is None or len(q) < 2:
            return None
        o, u = q["over"].live(t), q["under"].live(t)
        return None if o is None or u is None else (o, u)

    def fair(self, key, line: float, t: pd.Timestamp) -> float | None:
        """P(over): the mean Shin no-vig probability of the sharp books quoting both sides."""
        ps = [p_over(*x) for b in SHARP if (x := self.pair(key, line, b, t))]
        return float(np.mean(ps)) if ps else None

    def retail_fair(self, key, line: float, t: pd.Timestamp, without: str) -> tuple[float | None, int]:
        """Post hoc yardstick: P(over) from the other retail books at this line, and how many there were."""
        ps = [p_over(*x) for b in RETAIL if b != without and (x := self.quoted(key, line, b, t))]
        return (float(np.mean(ps)) if ps else None), len(ps)

    def quoted(self, key, line: float, book: str, t: pd.Timestamp) -> tuple[float, float] | None:
        """Rule 1: both sides active, and the book's own margin is 0% to 15%."""
        x = self.pair(key, line, book, t)
        return x if x and 0 <= 1 / x[0] + 1 / x[1] - 1 <= MAX_MARGIN else None

    def stands(self, key, line: float, book: str, side: str, t: pd.Timestamp, price: float) -> bool:
        return self.quotes[key][line][book][side].live(t + STANDS) == price

    def standing(self, key, line, book, side, t, kickoff) -> tuple[float, float]:
        """Hours the price had stood at t, and went on standing after it (up to kickoff)."""
        s = self.quotes[key][line][book][side]
        i = s.index(t)
        since = pd.Timestamp(s.at[i], tz="UTC")
        until = pd.Timestamp(s.at[i + 1], tz="UTC") if i + 1 < len(s.at) else kickoff
        return (t - since).total_seconds() / 3600, (min(until, kickoff) - t).total_seconds() / 3600


def crossed(p: Props, kickoff: pd.Timestamp, min_edge: float = MIN_EDGE) -> tuple[list[dict], int]:
    """AE-1. Returns (positions, prices set aside as errors)."""
    out, errors = [], 0
    for key in sorted(p.quotes):
        done: set[str] = set()
        for h in HORIZONS:
            t = kickoff - pd.Timedelta(hours=h)
            best: dict[str, dict] = {}
            for line in p.quotes[key]:
                over = p.fair(key, line, t)
                if over is None:
                    continue
                for book in RETAIL:
                    prices = p.quoted(key, line, book, t)
                    if prices is None:
                        continue
                    for side, price, prob in zip(SIDES, prices, (over, 1 - over), strict=True):
                        if side in done or not in_band(price):
                            continue
                        value = prob * price - 1
                        if value > MAX_EDGE:
                            errors += 1
                            continue
                        if value > best.get(side, {"value_d": -1})["value_d"] and p.stands(key, line, book, side, t, price):
                            best[side] = {"player_id": key[0], "stat": key[1], "side": side, "line": line,
                                          "book": book, "price": price, "value_d": value, "h": h}
            for side, r in best.items():
                if r["value_d"] < min_edge:
                    continue
                done.add(side)
                close = p.fair(key, r["line"], kickoff - EPS)
                prob = None if close is None else close if side == "over" else 1 - close
                retail, n = p.retail_fair(key, r["line"], kickoff - EPS, r["book"])
                rp = None if retail is None else retail if side == "over" else 1 - retail
                before, after = p.standing(key, r["line"], r["book"], side, t, kickoff)
                out.append({**r, "value": None if prob is None else prob * r["price"] - 1,
                            "retail": None if rp is None else rp * r["price"] - 1, "retail_books": n,
                            "moved": close is not None and close != p.fair(key, r["line"], t),
                            "stood": before, "stands": after})
    return out, errors


def test_line(p: Props, key, t: pd.Timestamp) -> float | None:
    """AE-2's line: the main line most retail books share; ties go to the smaller price gap."""
    votes: Counter = Counter()
    gaps: dict[float, float] = {}
    for book in RETAIL:
        quotes = [(abs(x[0] - x[1]), line) for line in p.quotes[key] if (x := p.quoted(key, line, book, t))]
        if quotes:
            gap, line = min(quotes)
            votes[line] += 1
            gaps[line] = min(gap, gaps.get(line, gap))
    return min(votes, key=lambda x: (-votes[x], gaps[x])) if votes else None


def unders(p: Props, kickoff: pd.Timestamp) -> list[dict]:
    """AE-2: the best counted under one hour out, and the best counted over beside it."""
    t = kickoff - pd.Timedelta(hours=1)
    out = []
    for key in sorted(p.quotes):
        line = test_line(p, key, t)
        if line is None:
            continue
        books = {b: x for b in RETAIL if (x := p.quoted(key, line, b, t))}
        if len(books) < MIN_BOOKS:
            continue
        over = p.fair(key, line, t)
        row: dict = {"player_id": key[0], "stat": key[1], "line": line, "books": len(books)}
        for i, side in enumerate(SIDES):
            prob = None if over is None else (over, 1 - over)[i]
            ok = [(x[i], b) for b, x in books.items() if in_band(x[i]) and p.stands(key, line, b, side, t, x[i])
                  and (prob is None or prob * x[i] - 1 <= MAX_EDGE)]
            row[side], row[f"{side}_book"] = max(ok) if ok else (None, None)
        out.append(row)
    return out


SUFFIX = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b")


def name_key(name: str) -> str:
    """'Robinson, Brian' and 'Brian Robinson Jr.' both become 'brian robinson'."""
    if "," in name:
        last, first = name.split(",", 1)
        name = f"{first} {last}"
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(SUFFIX.sub("", re.sub(r"[^a-z ]", "", plain.replace("-", " "))).split())


def profit(side: str, line: float, price: float, actual: float) -> float:
    return price - 1 if (actual > line) == (side == "over") else -1.0


def results(stats: pd.DataFrame, snaps: pd.DataFrame) -> dict[tuple[str, str], dict]:
    """(game_id, name key) -> the player's stats; zeros for a player with snaps and no stat line. A name two
    players in one game share is dropped rather than guessed."""
    seen: dict[tuple[str, str], dict | None] = {}
    ids: dict[tuple[str, str], str] = {}
    cols = ["receptions", "receiving_yards", "rushing_yards", "passing_yards"]
    for r in stats[["game_id", "player_id", "player_display_name", *cols]].fillna({c: 0 for c in cols}).to_dict("records"):
        k = (r["game_id"], name_key(r["player_display_name"]))
        seen[k] = None if k in ids and ids[k] != r["player_id"] else {c: float(r[c]) for c in cols}
        ids[k] = r["player_id"]
    for r in snaps.to_dict("records"):
        k = (r["game_id"], name_key(r["player_name"]))
        if k not in seen and r["snaps"] > 0:
            seen[k] = {c: 0.0 for c in cols}
    return {k: v for k, v in seen.items() if v is not None}
