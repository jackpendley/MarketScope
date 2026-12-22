"""MS-108: early totals on 2026 with exact quote and rating times (research/PREREGISTRATION.md Addendum AI,
committed before this code). Pure functions; the runner is run_early_totals.py.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import openers_totals as ot
from . import sharp_market as sm

RETAIL = ("draftkings", "fanduel", "williamhill_us", "hardrockbet")
FIRST_POSTERS = ("draftkings", "fanduel")
MIN_MOVE, WINDOW = 0.5, pd.Timedelta(days=14)
PENALTY = 10.0
GAME_LENGTH = pd.Timedelta(hours=4)


def fit_move(gap: np.ndarray, move: np.ndarray, penalty: float = PENALTY) -> tuple[float, float]:
    """(intercept, slope) of a ridge regression on the standardized gap; the intercept isn't penalized."""
    mu, sd = gap.mean(), gap.std()
    z = (gap - mu) / sd
    b = float(z @ (move - move.mean()) / (z @ z + penalty))
    return float(move.mean() - b * mu / sd), b / sd


def opener_time(books: dict[str, sm.Book], kickoff: pd.Timestamp) -> pd.Timestamp | None:
    """The first moment DraftKings or FanDuel has a two-sided total within 14 days of kickoff."""
    start, best = kickoff - WINDOW, None
    for k in FIRST_POSTERS:
        b = books.get(k)
        if b is None:
            continue
        if b.at(start) is not None:
            return start
        t = next((t for t, q in zip(b.stamps, b.quotes) if q is not None and start < t < kickoff), None)
        if t is not None and (best is None or t < best):
            best = t
    return best


def tuesday_time(kickoff: pd.Timestamp) -> pd.Timestamp:
    """15:00 UTC on the last Tuesday before kickoff."""
    t = kickoff.tz_convert("UTC").normalize() + pd.Timedelta(hours=15)
    t -= pd.Timedelta(days=(t.weekday() - 1) % 7)
    return t if t < kickoff else t - pd.Timedelta(days=7)


def weeks_behind(t: pd.Timestamp, week: int, week_ends: pd.Series) -> int:
    """How many of the weeks before `week` weren't complete at t, plus one: which lagged rating (raw1, raw2, ...)
    was the newest. week_ends: week -> the end of its last game."""
    earlier = week_ends[week_ends.index < week]
    return 1 + int((earlier > t).sum())


def consensus(books: dict[str, sm.Book], t: pd.Timestamp) -> float | None:
    """The line the prediction is made against: the median of the retail books' totals at t."""
    q = [books[k].at(t).point for k in RETAIL if k in books and books[k].at(t) is not None]
    return float(np.median(q)) if q else None


def best_offer(books: dict[str, sm.Book], side: str, t: pd.Timestamp) -> tuple[str, float, int] | None:
    """(book, line, price): the best number for the side, ties by price, at -125 or better."""
    out = []
    for k in RETAIL:
        q = books[k].at(t) if k in books else None
        if q is None:
            continue
        price = q.price1 if side == "over" else q.price2
        if sm.price_ok(price):
            better = -q.point if side == "over" else q.point
            out.append((better, ot.ml.profit(price), k, q.point, price))
    if not out:
        return None
    _, _, k, line, price = max(out)
    return k, line, price


def positions(frame: pd.DataFrame, tl: dict[str, dict[str, sm.Book]], when: str, tables: list[pd.Series]) -> pd.DataFrame:
    """One row per game with a quote and rating at the decision time: predicted move, side, offer and value at the
    close. frame: event_id, kickoff, week, mt1..mt3 (model totals), intercept, slope and week_ends in attrs."""
    a, b, ends = frame.attrs["intercept"], frame.attrs["slope"], frame.attrs["week_ends"]
    rows = []
    for g in frame.itertuples():
        books = tl.get(g.event_id)
        if not books:
            continue
        t = opener_time(books, g.kickoff) if when == "opener" else tuesday_time(g.kickoff)
        if t is None:
            continue
        k = weeks_behind(t, g.week, ends)
        line = consensus(books, t)
        if line is None or k > 3 or not np.isfinite(getattr(g, f"mt{k}")):
            continue
        rows.append({"event_id": g.event_id, "week": g.week, "t": t, "lag": k, "line": line,
                     "model": getattr(g, f"mt{k}"), "days_out": (g.kickoff - t) / pd.Timedelta(days=1),
                     "kickoff": g.kickoff, "actual": g.actual_total})
    d = pd.DataFrame(rows)
    d["pred"] = a + b * (d["model"] - d["line"])
    return price(d, tl, tables)


def price(d: pd.DataFrame, tl: dict[str, dict[str, sm.Book]], tables: list[pd.Series],
          delay: pd.Timedelta = pd.Timedelta(0)) -> pd.DataFrame:
    """Offer, value at the close, closing-line value and result for the predicted side `delay` after the decision."""
    d = d.copy()
    d["side"] = np.where(d["pred"] > 0, "over", "under")
    out = []
    for r in d.itertuples():
        books = tl[r.event_id]
        o = best_offer(books, r.side, r.t + delay)
        if o is None:
            out.append((None, np.nan, np.nan, np.nan, np.nan, np.nan))
            continue
        book, line, pr = o
        v = ot.total_value(books, r.kickoff, tables, r.side, line, pr)
        c = sm.close_line(books.get("pinnacle"), r.kickoff)
        diff = (r.actual - line) * (1 if r.side == "over" else -1)
        ret = ot.ml.profit(pr) if diff > 0 else (-1.0 if diff < 0 else 0.0)
        out.append((book, line, pr, np.nan if v is None else v, np.nan if c is None else sm.clv(r.side, line, c), ret))
    d[["book", "bet_line", "price", "value", "clv", "ret"]] = pd.DataFrame(out, index=d.index)
    return d


def shuffled(d: pd.DataFrame, a: float, b: float, rng: np.random.Generator) -> pd.Series:
    """The predicted move with the model's gap permuted within each week."""
    gap = (d["model"] - d["line"]).groupby(d["week"]).transform(lambda x: rng.permutation(x.to_numpy()))
    return a + b * gap
