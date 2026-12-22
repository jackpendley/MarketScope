"""MS-094: crossed prices and Pinnacle leans at every Arizona book (research/PREREGISTRATION.md Addendum
AC, merged before this code). Pure functions over one fixture's ladder (core books plus the `arizona`
add-on); the runner is run_arizona_value.py.

Fair prices come only from sharp books quoting both sides of the exact line: no engine conversion.
Values are per unit decided (on whole numbers, given no push).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import cross_market as cm
from .exchanges import KALSHI_RATE, PROPHETX_FEE
from .lake import mainline

SHARP = cm.DIRECT  # Pinnacle, Circa, Bookmaker
OLD_BOOKS = ("draftkings", "fanduel", "caesars", "hardrockbet")
ADDED_BOOKS = ("betmgm", "bet365", "fanatics", "thescore", "betrivers", "ballybet", "desertdiamond", "betfred")
BOOKS = OLD_BOOKS + ADDED_BOOKS
EXCHANGES = ("kalshi", "prophetx")  # reported beside the primaries only: the lake has no order sizes
SUPPLIER = {"betrivers": "kambi", "ballybet": "kambi", "desertdiamond": "kambi"}  # one opinion, not three
HORIZONS = (48, 24, 6, 1)
MIN_EDGE, MAX_EDGE = 0.01, 0.10
MAX_FROM_PINNACLE = 3.0
MAX_BEHIND = pd.Timedelta(hours=24)
STANDS = pd.Timedelta(minutes=5)
LEAN_MOVE, LEAN_WINDOW = 0.015, pd.Timedelta(minutes=60)
LEAN_FROM, LEAN_TO = pd.Timedelta(hours=48), pd.Timedelta(minutes=10)
SIDES = {"spreads": ("home", "away"), "totals": ("over", "under"), "moneyline": ("home", "away")}
EPS = pd.Timedelta(microseconds=1)


@dataclass(frozen=True)
class Offer:
    book: str
    line: float       # home spread or total; 0 for moneylines
    decimal: float    # as posted
    net: float        # after exchange fees
    value: float      # at the decision time, against the sharp fair price


def net_decimal(book: str, decimal: float) -> float:
    if book == "prophetx":
        return 1 + (decimal - 1) * (1 - PROPHETX_FEE)
    if book == "kalshi":
        p = 1 / decimal
        return 1 / (p + KALSHI_RATE * p * (1 - p))
    return decimal


def live(c: mainline.Candidate, t: pd.Timestamp) -> tuple[int, int] | None:
    i, j = c.side1.at(t), c.side2.at(t)
    return (i, j) if i >= 0 and j >= 0 and c.side1.active[i] and c.side2.active[j] else None


def fair(cands: dict, market: str, line: float, t: pd.Timestamp) -> float | None:
    """P(side 1) at exactly this line: mean Shin no-vig probability of the sharp books quoting it."""
    ps = []
    for b in SHARP:
        for c in cands.get((b, market), []):
            if (market == "moneyline" or c.handicap == line) and (ij := live(c, t)):
                ps.append(cm.shin(cm.Line(line, c.side1.prices[ij[0]], c.side2.prices[ij[1]])))
    return float(np.mean(ps)) if ps else None


class Board(dict):
    """book_candidates with a memory: the variants of a rule ask for the same main lines many times."""

    def __init__(self, cands: dict):
        super().__init__(cands)
        self.main: dict = {}
        self.latest: dict = {}


def main_market(cands: dict, book: str, market: str, t: pd.Timestamp) -> tuple[mainline.Candidate, int, int] | None:
    if not isinstance(cands, Board):
        return _main_market(cands, book, market, t)
    key = (book, market, t)
    if key not in cands.main:
        cands.main[key] = _main_market(cands, book, market, t)
    return cands.main[key]


def _main_market(cands: dict, book: str, market: str, t: pd.Timestamp) -> tuple[mainline.Candidate, int, int] | None:
    cs = cands.get((book, market), [])
    best = mainline.pick_main(cs if market == "moneyline" else mainline.without_ghosts(cs, t), t)
    return None if best is None else best[1:]


def _last_change(c: mainline.Candidate, t: pd.Timestamp) -> pd.Timestamp | None:
    times = [s.times[k] for s in (c.side1, c.side2) if (k := s.at(t)) >= 0]
    return max(times) if times else None


def fresh(cands: dict, book: str, c: mainline.Candidate, t: pd.Timestamp) -> bool:
    """Rule 2: changed within 24 hours of the book's latest change in any market of the game."""
    memory = cands.latest if isinstance(cands, Board) else {}
    if (book, t) not in memory:
        memory[(book, t)] = max(x for m in cm.MARKETS for k in cands.get((book, m), [])
                                if (x := _last_change(k, t)) is not None)
    return memory[(book, t)] - _last_change(c, t) <= MAX_BEHIND


def offers(cands: dict, market: str, side: str, t: pd.Timestamp, books=BOOKS,
           max_edge: float = MAX_EDGE) -> tuple[list[Offer], int]:
    """Prices that count for one side at t (rules 1-5), and how many were set aside as errors (rule 4)."""
    out, errors = [], 0
    first = side == SIDES[market][0]
    pin = main_market(cands, "pinnacle", market, t)
    for book in books:
        m = main_market(cands, book, market, t)
        if m is None or pin is None:
            continue
        c, i, j = m
        if market != "moneyline" and abs(c.handicap - pin[0].handicap) > MAX_FROM_PINNACLE:
            continue
        if not fresh(cands, book, c, t):
            continue
        s, k = (c.side1, i) if first else (c.side2, j)
        dec = s.prices[k]
        if not cm.in_band(dec):
            continue
        line = 0.0 if market == "moneyline" else c.handicap
        p1 = fair(cands, market, line, t)
        if p1 is None:
            continue
        net = net_decimal(book, dec)
        v = (p1 if first else 1 - p1) * net - 1
        if v > max_edge:
            errors += 1
            continue
        k2 = s.at(t + STANDS)
        if not s.active[k2] or s.prices[k2] != dec:
            continue
        out.append(Offer(book, line, dec, net, v))
    return out, errors


def close_value(cands: dict, market: str, side: str, o: Offer, kickoff: pd.Timestamp) -> float | None:
    p1 = fair(cands, market, o.line, kickoff - EPS)
    return None if p1 is None else (p1 if side == SIDES[market][0] else 1 - p1) * o.net - 1


def _row(cands, kickoff, market, side, at, o: Offer, n: int) -> dict:
    c, i, j = main_market(cands, o.book, market, at)
    s, k = (c.side1, i) if side == SIDES[market][0] else (c.side2, j)
    until = min(s.times[k + 1] if k + 1 < len(s.times) else kickoff, kickoff)
    return {"since": s.times[k], "until": until,
            "p_fair": (o.value + 1) / o.net,
            "market": market, "side": side, "decided_at": at, "book": o.book, "line": o.line,
            "price": cm.american(o.decimal), "net": o.net, "value_d": o.value,
            "value": close_value(cands, market, side, o, kickoff), "books": n}


def crossed(cands: dict, kickoff: pd.Timestamp, min_edge: float = MIN_EDGE, books=BOOKS) -> tuple[list[dict], int]:
    """AC-1: the best-valued price per game, market and side, at the earliest horizon it reaches min_edge."""
    rows, errors = [], 0
    for market, sides in SIDES.items():
        for side in sides:
            for h in HORIZONS:
                t = kickoff - pd.Timedelta(hours=h)
                os_, e = offers(cands, market, side, t, books)
                errors += e
                best = max(os_, key=lambda o: o.value, default=None)
                if best is not None and best.value >= min_edge:
                    rows.append({**_row(cands, kickoff, market, side, t, best, len(os_)), "h": h})
                    break
    return rows, errors


def first_lean(cands: dict, market: str, kickoff: pd.Timestamp) -> tuple[pd.Timestamp, str, float] | None:
    """The first time Pinnacle's no-vig probability at its main line has risen 1.5 points within an hour,
    with a limit no lower than before. Returns (time, side, rise)."""
    cs = cands.get(("pinnacle", market), [])
    times = sorted({x for c in cs for s in (c.side1, c.side2) for x in s.times
                    if kickoff - LEAN_FROM <= x <= kickoff - LEAN_TO})
    for t in times:
        m = main_market(cands, "pinnacle", market, t)
        if m is None:
            continue
        c, i, j = m
        before = live(c, t - LEAN_WINDOW)
        if before is None:
            continue
        now_p = cm.shin(cm.Line(0, c.side1.prices[i], c.side2.prices[j]))
        # The lowest and highest probability in the hour: a rise "within 60 minutes" may start mid-window.
        marks = [t - LEAN_WINDOW] + [x for s in (c.side1, c.side2) for x in s.times if t - LEAN_WINDOW < x < t]
        ps = [cm.shin(cm.Line(0, c.side1.prices[a], c.side2.prices[b]))
              for x in marks if (ab := live(c, x)) for a, b in [ab]]
        up, down = now_p - min(ps), max(ps) - now_p
        side, rise = (0, up) if up >= down else (1, down)
        s, k, k0 = (c.side1, i, before[0]) if side == 0 else (c.side2, j, before[1])
        if rise < LEAN_MOVE - 1e-12:
            continue
        l1, l0 = s.limits[k], s.limits[k0]
        if l1 is None or l0 is None or pd.isna(l1) or pd.isna(l0) or l1 < l0:
            continue
        return t, SIDES[market][side], float(rise)
    return None


def leans(cands: dict, kickoff: pd.Timestamp, books=BOOKS) -> list[dict]:
    """AC-2: after the first lean per market, the best-valued price on that side 5 minutes later."""
    rows = []
    for market in SIDES:
        lean = first_lean(cands, market, kickoff)
        if lean is None:
            continue
        t, side, rise = lean
        at = t + STANDS
        os_, _ = offers(cands, market, side, at, books)
        best = max(os_, key=lambda o: o.value, default=None)
        if best is not None:
            rows.append({**_row(cands, kickoff, market, side, at, best, len(os_)), "rise": rise,
                         "h": (kickoff - t).total_seconds() / 3600})
    return rows


KAUNITZ_ALPHA, KAUNITZ_BOOKS = 0.05, 4


def kaunitz(cands: dict, kickoff: pd.Timestamp, books=BOOKS) -> tuple[list[dict], int]:
    """AC-D1: the published rule on moneylines at 6 and 1 hours. Returns (bets, sides checked)."""
    rows, checked = [], 0
    for h in (6, 1):
        t = kickoff - pd.Timedelta(hours=h)
        for side in SIDES["moneyline"]:
            by_supplier: dict[str, tuple[float, str]] = {}
            for o in offers(cands, "moneyline", side, t, books, max_edge=float("inf"))[0]:
                key = SUPPLIER.get(o.book, o.book)
                by_supplier[key] = max(by_supplier.get(key, (0, "")), (o.net, o.book))
            if len(by_supplier) < KAUNITZ_BOOKS:
                continue
            checked += 1
            odds = [d for d, _ in by_supplier.values()]
            p = 1 / float(np.mean(odds)) - KAUNITZ_ALPHA
            best, book = max(by_supplier.values())
            if p > 0 and best > 1 / p:
                rows.append({"h": h, "side": side, "book": book, "net": best})
    return rows, checked


def holds(cands: dict, kickoff: pd.Timestamp, books=BOOKS) -> list[dict]:
    """AC-D3: margin left after the best counted price on each side of every exact line."""
    rows = []
    for market, (a, b) in SIDES.items():
        for h in HORIZONS:
            t = kickoff - pd.Timedelta(hours=h)
            one, two = offers(cands, market, a, t, books)[0], offers(cands, market, b, t, books)[0]
            for line in {o.line for o in one} & {o.line for o in two}:
                x = [o for o in one if o.line == line]
                y = [o for o in two if o.line == line]
                if len({o.book for o in x + y}) < 2:
                    continue
                bx, by = max(x, key=lambda o: o.net), max(y, key=lambda o: o.net)
                rows.append({"market": market, "h": h, "hold": 1 / bx.net + 1 / by.net - 1,
                             "same_book": bx.book == by.book})
    return rows
