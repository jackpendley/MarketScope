"""MS-176: is a sportsbook's in-play price ever better than Pinnacle's for long enough to use? (Addendum BO, ADR-184)

Pure functions over one game's in-play prices (lake/in_play.py). The runner is run_in_play.py. Times are whole milliseconds, UTC.
Analysis, not betting advice.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .exchange_orders import net
from .good_prices import fair

SECOND = 1000
MINE = ("draftkings", "fanduel", "betmgm", "caesars", "hardrockbet")
EXCHANGES = ("novig.us", "prophetx", "kalshi")
SIDES = {"spreads": ("1", "2"), "totals": ("Over", "Under"), "moneyline": ("1", "2")}
LOW, HIGH = 0.02, 0.10
ODDS = (1.5, 3.0)                     # -200 to +200
WAIT, WAITS = 30, (10, 30, 60, 120)   # seconds
SILENCE = 60                          # a feed quiet this long is treated as closed
JUDGE, JUDGE_LATEST = 300, 600        # seconds after the bet
SETTLE = 60                           # in play starts this long after the opening kickoff
AFTER_HALF = 30
BREAK = 100                           # a pause between plays this long is a break
REFRESH, REACT, HOLD = 40, 15, 8      # what a person has to live with


@dataclass(frozen=True)
class Clock:
    """When things happened in one game."""

    kickoff: int
    end: int
    half: tuple[int, int]
    plays: np.ndarray

    @property
    def start(self) -> int:
        return self.kickoff + SETTLE * SECOND

    def when(self, t: int) -> str:
        if self.half[0] <= t < self.half[1]:
            return "halftime"
        i = int(np.searchsorted(self.plays, t, side="right"))
        if 0 < i < len(self.plays) and self.plays[i] - self.plays[i - 1] >= BREAK * SECOND and t >= self.plays[i - 1] + AFTER_HALF * SECOND:
            return "other break"
        return "during play"


def clock(plays: pd.DataFrame) -> Clock:
    """From nflverse play-by-play: qtr and t (ms) of every timed play, in game order."""
    p = plays.dropna(subset=["t"])
    t = np.sort(p["t"].to_numpy(np.int64))
    return Clock(int(t[0]), int(t[-1]), (int(p.loc[p["qtr"] == 2, "t"].max()) + AFTER_HALF * SECOND, int(p.loc[p["qtr"] == 3, "t"].min())), t)


# --- one line at one book -------------------------------------------------------------------------------------------------

class Line:
    """Both sides of one line at one book over time. Blank whenever either side is off, not yet posted since kickoff, or the feed is silent."""

    def __init__(self, one: tuple, two: tuple, heard: np.ndarray, kickoff: int, silence: int = SILENCE):
        """one, two: (t, price, active) arrays in time order. heard: every moment the book's feed spoke about the game."""
        spoke = np.asarray(heard, np.int64)
        quiet = silence * SECOND
        after = np.append(np.diff(spoke) > quiet, True) if len(spoke) else np.zeros(0, bool)
        stops = spoke[after] + quiet + 1
        self.t = np.unique(np.concatenate([one[0], two[0], stops, spoke[1:][after[:-1]] if len(spoke) else spoke])).astype(np.int64)
        self.p1, self.p2 = (self._state(s) for s in (one, two))
        fresh = min(s[0][s[0] >= kickoff].min(initial=np.iinfo(np.int64).max) for s in (one, two))
        i = np.searchsorted(spoke, self.t, side="right") - 1
        alive = (i >= 0) & (self.t - spoke[np.maximum(i, 0)] <= quiet) if len(spoke) else np.zeros(len(self.t), bool)
        ok = ~np.isnan(self.p1) & ~np.isnan(self.p2) & alive & (self.t >= fresh)
        self.p1, self.p2 = np.where(ok, self.p1, np.nan), np.where(ok, self.p2, np.nan)
        self.updated = np.unique(np.concatenate([one[0], two[0]])).astype(np.int64)

    def _state(self, side: tuple) -> np.ndarray:
        t, price, active = side
        i = np.searchsorted(t, self.t, side="right") - 1
        v = np.where(np.asarray(active, bool) & (np.asarray(price, float) > 1), price, np.nan)
        return np.where(i >= 0, v[np.maximum(i, 0)], np.nan) if len(t) else np.full(len(self.t), np.nan)

    def at(self, when) -> tuple[np.ndarray, np.ndarray]:
        i = np.searchsorted(self.t, when, side="right") - 1
        j = np.maximum(i, 0)
        return (np.where(i >= 0, self.p1[j], np.nan), np.where(i >= 0, self.p2[j], np.nan)) if len(self.t) else (np.full(np.shape(when), np.nan),) * 2

    def shifted(self, ms: int) -> "Line":
        """The same line if everything had really happened `ms` earlier than its stamp."""
        other = object.__new__(Line)
        other.t, other.p1, other.p2, other.updated = self.t - ms, self.p1, self.p2, self.updated - ms
        return other


def chance(line: Line, when=None) -> np.ndarray:
    """The no-vig chance of side 1. Blank while the line is closed."""
    a, b = (line.p1, line.p2) if when is None else line.at(when)
    ok = ~np.isnan(a) & ~np.isnan(b)
    out = np.full(np.shape(a), np.nan)
    if np.any(ok):
        out[ok] = fair(np.where(ok, a, 2.0), np.where(ok, b, 2.0))[ok]
    return out


@dataclass
class Game:
    fixture: str
    clock: Clock
    lines: dict[tuple[str, str], dict[float, Line]]   # (book, market) -> handicap -> line
    heard: dict[str, np.ndarray]
    margin: float
    total: float

    def books(self) -> list[str]:
        return sorted({b for b, _ in self.lines})


def game(fixture: str, ladder: pd.DataFrame, heard: pd.DataFrame, clk: Clock, margin: float, total: float, silence: int = SILENCE) -> Game:
    """ladder: book, market_type, handicap, outcome_name, t (ms), price, active, in time order within a side."""
    spoke = {b: np.unique(g.to_numpy(np.int64)) for b, g in heard.groupby("book")["t"]}
    sides: dict = {}
    for key, g in ladder.groupby(["book", "market_type", "handicap", "outcome_name"], sort=False):
        sides[key] = (g["t"].to_numpy(np.int64), g["price"].to_numpy(float), g["active"].to_numpy(bool))
    lines: dict = {}
    for (book, market, handicap, name), one in sides.items():
        first, second = SIDES[market]
        if name == first and (two := sides.get((book, market, handicap, second))) is not None:
            if one[0][-1] >= clk.kickoff or two[0][-1] >= clk.kickoff:
                lines.setdefault((book, market), {})[handicap] = Line(one, two, spoke.get(book, np.zeros(0, np.int64)), clk.kickoff, silence)
    return Game(fixture, clk, lines, spoke, margin, total)


def settle(market: str, side: int, handicap: float, price: float, margin: float, total: float) -> float:
    """Profit per unit from the final score. side 0 is home or over."""
    beat = margin + handicap if market == "spreads" else total - handicap if market == "totals" else margin
    beat = beat if side == 0 else -beat
    return price - 1 if beat > 0 else 0.0 if beat == 0 else -1.0


# --- gaps -----------------------------------------------------------------------------------------------------------------

def runs(good: np.ndarray, t: np.ndarray, start: int, end: int) -> list[tuple[int, int]]:
    """Unbroken stretches of `good` on a step function, cut to the window. A stretch already good at `start` begins there."""
    if not good.any():
        return []
    g = np.concatenate([[False], good, [False]]).astype(np.int8)
    on, off = np.flatnonzero(np.diff(g) == 1), np.flatnonzero(np.diff(g) == -1)
    out = []
    for a, b in zip(on, off):
        x, y = max(int(t[a]), start), min(int(t[b]) if b < len(t) else end, end)
        if y > x:
            out.append((x, y))
    return out


def values(book: str, x: Line, p: Line, side: int, t: np.ndarray, odds=ODDS) -> tuple[np.ndarray, np.ndarray]:
    """(posted price, what it is worth at Pinnacle's chance) for one side at each time. Blank when it isn't a real offer inside `odds`."""
    a, b = x.at(t)
    q = chance(p, t)
    price, q = (a, q) if side == 0 else (b, 1 - q)
    with np.errstate(invalid="ignore", divide="ignore"):
        ok = (price >= odds[0] - 1e-9) & (price <= odds[1] + 1e-9)
        if book not in EXCHANGES:
            ok &= 1 / a + 1 / b >= 1 - 1e-9
        v = np.where(ok, q * net(book, np.where(np.isnan(price), 2.0, price)) - 1, np.nan)
    return price, v


def gaps(g: Game, books=None, low: float = LOW, high: float = HIGH, odds=ODDS, shift: int = 0) -> list[dict]:
    """Every unbroken stretch in which a book's price is worth low to high at Pinnacle's chance. `shift`: seconds the books' feeds are taken to run late."""
    out = []
    for (book, market), lines in g.lines.items():
        if book == "pinnacle" or (books is not None and book not in books):
            continue
        for handicap, x in lines.items():
            p = g.lines.get(("pinnacle", market), {}).get(handicap)
            if p is None:
                continue
            x = x.shifted(shift * SECOND) if shift else x
            t = np.union1d(x.t, p.t)
            for side in (0, 1):
                _, v = values(book, x, p, side, t, odds)
                with np.errstate(invalid="ignore"):
                    good = (v >= low - 1e-12) & (v <= high + 1e-12)
                for a, b in runs(good, t, g.clock.start, g.clock.end):
                    out.append({"game": g.fixture, "book": book, "market": market, "handicap": handicap, "side": side, "opened": a, "closed": b})
    return out


def in_order(g: Game, book: str, market: str, handicap: float, t: int, shift: int = 0) -> bool:
    """The lake's coherence rule at one moment: newest first, a line is kept only if its no-vig chance moves the right way against every line kept."""
    if market == "moneyline" or book in EXCHANGES:
        return True
    sign = 1 if market == "spreads" else -1
    live = []
    for h, x in g.lines[(book, market)].items():
        a, b = (float(v) for v in x.at(t + shift * SECOND))
        if np.isnan(a) or np.isnan(b):
            continue
        k = np.searchsorted(x.updated, t + shift * SECOND, side="right") - 1
        live.append((int(x.updated[k]), (1 / a) / (1 / a + 1 / b), h))
    live.sort(key=lambda r: r[0], reverse=True)
    kept: list[tuple[float, float]] = []
    for _, q, h in live:
        if all(sign * (h - hh) * (q - qq) >= 0 for qq, hh in kept):
            kept.append((q, h))
        if h == handicap:
            return (q, h) in kept
    return False


def spoke_between(heard: np.ndarray, a: int, b: int) -> bool:
    return bool(np.searchsorted(heard, b, side="right") > np.searchsorted(heard, a, side="right"))


def waited(g: Game, found: list[dict], wait: int = WAIT, shift: int = 0) -> list[dict]:
    """The gaps that were still there after the wait, with the bet's moment, price and claimed value. Nothing after that moment is read."""
    out = []
    for x in found:
        t = x["opened"] + wait * SECOND
        if t >= x["closed"]:
            continue
        s = shift * SECOND
        if not spoke_between(g.heard[x["book"]], x["opened"] + s, t + s):
            continue
        if not in_order(g, x["book"], x["market"], x["handicap"], t, shift):
            continue
        out.append(x | {"t": t})
    return out


def quote(g: Game, x: dict, t: int, shift: int = 0) -> tuple[float, float]:
    """(posted price, claimed value) of a gap's bet at t."""
    line = g.lines[(x["book"], x["market"])][x["handicap"]]
    line = line.shifted(shift * SECOND) if shift else line
    price, v = values(x["book"], line, g.lines[("pinnacle", x["market"])][x["handicap"]], x["side"], np.array([t]), (1.0, 1e9))
    return float(price[0]), float(v[0])


def once(g: Game, ready: list[dict], shift: int = 0) -> list[dict]:
    """Per market and side: the first moment a gap qualifies, at the best-valued gap that qualifies then; the next no sooner than JUDGE later."""
    out = []
    groups: dict = {}
    for x in ready:
        groups.setdefault((x["market"], x["side"]), []).append(x)
    for group in groups.values():
        group.sort(key=lambda x: x["t"])
        free, used = 0, set()
        for x in group:
            if x["t"] < free or id(x) in used:
                continue
            t = x["t"]
            up = [y for y in group if y["t"] <= t < y["closed"] and id(y) not in used]
            priced = [(quote(g, y, t, shift), y) for y in up]
            (price, claimed), y = max(priced, key=lambda r: (r[0][1], r[1]["book"], -r[1]["handicap"]))
            used.add(id(y))
            out.append(y | {"t": t, "price": price, "claimed": claimed, "when": g.clock.when(t)})
            free = t + JUDGE * SECOND
    return sorted(out, key=lambda x: x["t"])


# --- what a bet was worth -----------------------------------------------------------------------------------------------

def later(p: Line, t: int) -> tuple[float, int | None]:
    """Pinnacle's no-vig chance of side 1 five minutes after t, or at the first moment it is open in the next five."""
    a, b = t + JUDGE * SECOND, t + JUDGE_LATEST * SECOND
    when = np.concatenate([[a], p.t[(p.t > a) & (p.t <= b)]])
    q = chance(p, when)
    ok = np.flatnonzero(~np.isnan(q))
    return (float(q[ok[0]]), int(when[ok[0]])) if len(ok) else (np.nan, None)


def judged(g: Game, bets: list[dict]) -> pd.DataFrame:
    rows = []
    for x in bets:
        worth = float(net(x["book"], x["price"]))
        profit = settle(x["market"], x["side"], x["handicap"], worth, g.margin, g.total)
        q, at = later(g.lines[("pinnacle", x["market"])][x["handicap"]], x["t"])
        q = q if x["side"] == 0 else 1 - q
        rows.append(x | {"worth": worth, "profit": profit, "by": "result" if at is None else "on time" if at == x["t"] + JUDGE * SECOND else "late",
                         "value": profit if at is None else q * worth - 1, "stood": (x["closed"] - x["opened"]) / SECOND})
    return pd.DataFrame(rows)


def moved(g: Game, bets: list[dict], late: dict[str, float] | float) -> list[dict]:
    """The same bets if the book's feed ran late: the price is what the feed shows that many seconds on. Refused if closed or worse by then."""
    out = []
    for x in bets:
        s = late[x["book"]] if isinstance(late, dict) else late
        a = g.lines[(x["book"], x["market"])][x["handicap"]].at(x["t"] + int(s * SECOND))[x["side"]]
        if not np.isnan(a) and float(a) >= x["price"] - 1e-9:
            out.append(x)
    return out


def bets(g: Game, books=MINE, wait: int = WAIT, shift: int = 0, half: bool = False, **kw) -> list[dict]:
    ready = waited(g, gaps(g, books, shift=shift, **kw), wait, shift)
    if half:
        ready = [x for x in ready if g.clock.when(x["t"]) == "halftime"]
    return once(g, ready, shift)


def person(g: Game, books=MINE, phase: int = 0, half: bool = False) -> list[dict]:
    """What someone with a feed that refreshes every REFRESH seconds gets: they see a gap, need REACT seconds, and the book holds the bet HOLD more."""
    found = gaps(g, books)
    ready = []
    for x in found:
        k = -(-(x["opened"] - g.clock.start - phase * SECOND) // (REFRESH * SECOND))
        seen = g.clock.start + phase * SECOND + max(k, 0) * REFRESH * SECOND
        if seen < x["closed"] and in_order(g, x["book"], x["market"], x["handicap"], seen) and (not half or g.clock.when(seen) == "halftime"):
            ready.append(x | {"t": seen})
    out = []
    for x in once(g, ready):
        line = g.lines[(x["book"], x["market"])][x["handicap"]]
        after = [float(line.at(x["t"] + s * SECOND)[x["side"]]) for s in (REACT, REACT + HOLD)]
        if all(a >= x["price"] - 1e-9 for a in after):
            out.append(x | {"t": x["t"] + (REACT + HOLD) * SECOND})
    return out


# --- how the feeds run --------------------------------------------------------------------------------------------------

def closed_share(g: Game, book: str, step: int = 1) -> dict[str, float]:
    """Share of the time in play when the book has no open line, by market."""
    t = np.arange(g.clock.start, g.clock.end, step * SECOND)
    out = {}
    for market in SIDES:
        up = np.zeros(len(t), bool)
        for x in g.lines.get((book, market), {}).values():
            up |= ~np.isnan(x.at(t)[0])
        out[market] = 1 - float(up.mean())
    return out


def reaction(g: Game, book: str, moments: np.ndarray, most: int = 180, move: float = 0.015) -> np.ndarray:
    """Seconds from each scoring play to the first time the book's moneyline closes or its chance moves by `move`. Blank if it was closed or never moved."""
    x = g.lines.get((book, "moneyline"), {}).get(0.0)
    out = np.full(len(moments), np.nan)
    if x is None:
        return out
    q = _middle(x)
    for n, m in enumerate(moments):
        i = np.searchsorted(x.t, m, side="right") - 1
        if i < 0 or np.isnan(q[i]):
            continue
        j = np.flatnonzero((x.t > m) & (x.t <= m + most * SECOND))
        hit = j[np.isnan(q[j]) | (np.abs(q[j] - q[i]) >= move)]
        if len(hit):
            out[n] = (x.t[hit[0]] - m) / SECOND
    return out


def _middle(x: Line) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        return 0.5 + (1 / x.p1 - 1 / x.p2) / 2


def alignment(g: Game, book: str, other: str, shifts: np.ndarray, span: int = 10) -> np.ndarray:
    """For each shift s: (sum xy, sum xx, sum yy) of `span`-second changes in the home side's moneyline chance, `other` at t and `book` at t + s.
    Added up over games, the best shift is how many seconds `book` runs behind `other`."""
    a, b = (g.lines.get((n, "moneyline"), {}).get(0.0) for n in (book, other))
    out = np.zeros((len(shifts), 3))
    if a is None or b is None:
        return out
    t = np.arange(g.clock.start, g.clock.end, SECOND)

    def change(x: Line, s: int) -> np.ndarray:
        q = _middle(x)
        v = [np.where((i := np.searchsorted(x.t, t + (s - d) * SECOND, side="right") - 1) >= 0, q[np.maximum(i, 0)], np.nan) for d in (0, span)]
        return v[0] - v[1]

    y = change(b, 0)
    for n, s in enumerate(shifts):
        z = change(a, int(s))
        ok = ~np.isnan(z) & ~np.isnan(y)
        out[n] = (z[ok] @ y[ok], z[ok] @ z[ok], y[ok] @ y[ok])
    return out
