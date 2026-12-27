"""MS-151: would limit orders, or a computer watching, get better prices on exchanges? 2026 (Addendum BC). Read-only: it never places an order.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.exchange_orders --out reports/exchange-orders.md

The history holds prices and sizes, not trades, so only fills where the market came to our price can be seen. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import provenance
from .data import _frame, connect
from .exchanges import EXCHANGES, KALSHI_RATE, PROPHETX_FEE
from .good_prices import fair
from .lake import store
from .run_early_totals import table

REPO = Path(__file__).resolve().parents[3]
NAMES = {"novig": "Novig", "prophetx": "ProphetX", "kalshi": "Kalshi", "kalshi, no fee": "Kalshi, no fee"}
FEED = {"novig": "novig.us", "prophetx": "prophetx", "kalshi": "kalshi", "kalshi, no fee": "kalshi"}
SIDES = {"spreads": ("1", "2"), "totals": ("Over", "Under"), "moneyline": ("1", "2")}
SECOND, HOUR = 10**9, 3600 * 10**9
POSTED = (24.0, 6.0, 1.5)
GAPS, GAP, MOST = (0.01, 0.02, 0.03), 0.02, 0.10
WATCH_FROM, STOP = 72 * HOUR, HOUR // 4
CLOSE = HOUR
WAITS = {"computer": 5 * SECOND, "person": 300 * SECOND}
LATER = {f"{n} s": n * SECOND for n in (15, 30, 60, 120)}  # looked at after the result: how fast is fast enough
SPLIT, LEVEL, RESAMPLES, SEED = 9, 0.975, 5000, 2026
BIG = 100.0


# --- prices after fees ---------------------------------------------------------------------------------------------------

def net(book: str, price):
    """Decimal odds after the exchange's fee."""
    price = np.asarray(price, float)
    if book == "prophetx":
        return 1 + (price - 1) * (1 - PROPHETX_FEE)
    if book == "kalshi":
        p = 1 / price
        return 1 / (p + KALSHI_RATE * p * (1 - p))
    return price


def gross(book: str, wanted: float) -> float:
    """The posted price that is worth `wanted` after the fee."""
    if book == "prophetx":
        return 1 + (wanted - 1) / (1 - PROPHETX_FEE)
    if book == "kalshi":
        b = 1 + KALSHI_RATE
        return 2 * KALSHI_RATE / (b - np.sqrt(b * b - 4 * KALSHI_RATE / wanted))
    return wanted


# --- series ----------------------------------------------------------------------------------------------------------------

class Side:
    """One book's price for one side of one line. Prices that were off are blank."""

    def __init__(self, t: np.ndarray, price: np.ndarray, active: np.ndarray, size: np.ndarray):
        o = np.argsort(t, kind="stable")
        self.t, self.price, self.size = t[o], np.where(active[o] & (price[o] > 1), price[o], np.nan), size[o]

    def at(self, when, values: np.ndarray | None = None) -> np.ndarray:
        v = self.price if values is None else values
        i = np.searchsorted(self.t, when, side="right") - 1
        return np.where(i >= 0, v[np.maximum(i, 0)], np.nan)


def sharp(one: Side, two: Side) -> Side:
    """Pinnacle's no-vig chance of the first side over time, blank while either side is off."""
    t = np.union1d(one.t, two.t)
    a, b = one.at(t), two.at(t)
    ok = ~np.isnan(a) & ~np.isnan(b)
    p = np.full(len(t), np.nan)
    p[ok] = fair(a[ok], b[ok])
    out = Side(t, np.full(len(t), 2.0), np.ones(len(t), bool), np.zeros(len(t)))
    out.price = p
    return out


def last(p: Side, kickoff: int) -> float:
    """The chance in effect at kickoff, or the last one in the hour before if Pinnacle had taken the line down."""
    i = np.flatnonzero((p.t < kickoff) & ~np.isnan(p.price))
    if not len(i):
        return np.nan
    k = i[-1]
    ends = p.t[k + 1] if k + 1 < len(p.t) else kickoff
    return float(p.price[k]) if min(ends, kickoff) >= kickoff - CLOSE else np.nan


# --- BC-1 and BC-2 on one line ---------------------------------------------------------------------------------------------

def rest(x: Side, p: Side, flip: bool, book: str, kickoff: int, hour: float, gap: float) -> dict | None:
    """An order left at the price worth `gap` at Pinnacle's price then. None if it can't be placed."""
    t = kickoff - int(hour * HOUR)
    q = float(p.at(t))
    q = 1 - q if flip else q
    now = float(x.at(t))
    if np.isnan(q) or q <= 0 or np.isnan(now):
        return None
    price = float(gross(book, (1 + gap) / q))
    out = {"hour": hour, "gap": gap, "worth": (1 + gap) / q, "once": now >= price - 1e-9, "filled": False, "wait": np.nan, "size": np.nan}
    if not out["once"]:
        hit = np.flatnonzero((x.t >= t + WAITS["computer"]) & (x.t <= kickoff - STOP) & (x.price >= price - 1e-9))
        if len(hit):
            out |= {"filled": True, "wait": (x.t[hit[0]] - t) / HOUR, "size": x.size[hit[0]]}
    return out


def watch(x: Side, p: Side, flip: bool, book: str, kickoff: int, gap: float, wait: int) -> dict | None:
    """The first price worth `gap` to MOST that is still up `wait` later."""
    t = np.union1d(x.t, p.t)
    t = t[(t >= kickoff - WATCH_FROM) & (t <= kickoff - STOP)]
    if not len(t):
        return None
    q = p.at(t)
    q = 1 - q if flip else q
    price = x.at(t)
    worth = net(book, price)
    v = q * worth - 1
    good = (v >= gap) & (v <= MOST)
    hit = np.flatnonzero(good & (x.at(t + wait) >= price - 1e-9))
    if not len(hit):
        return None
    k = hit[0]
    ends = np.flatnonzero(~good[k:])
    since = [t[k] - s[np.searchsorted(s, t[k], side="right") - 1] for s in (p.t, x.t)]
    return {"gap": gap, "why": "Pinnacle moved" if since[0] < since[1] else "the exchange moved", "worth": float(worth[k]), "claimed": float(v[k]), "lead": (kickoff - t[k]) / HOUR, "size": float(x.at(t[k], x.size)),
            "stood": ((t[k + ends[0]] if len(ends) else t[-1]) - t[k]) / SECOND}


def study(ladder: pd.DataFrame, kickoff: int) -> tuple[list[dict], list[dict]]:
    """Every order and every price seen by the watcher in one game. ladder: book, market_type, handicap, outcome_name, t, price, active, limit."""
    series = {k: Side(*(g[c].to_numpy() for c in ("t", "price", "active", "limit"))) for k, g in ladder.groupby(["book", "market_type", "handicap", "outcome_name"], sort=False)}
    orders, seen = [], []
    for market, (one, two) in SIDES.items():
        lines = {h: sharp(series[("pinnacle", market, h, one)], series[("pinnacle", market, h, two)])
                 for b, m, h, o in series if b == "pinnacle" and m == market and o == one and ("pinnacle", market, h, two) in series}
        main = {}
        for hour in POSTED:
            now = {h: abs(float(p.at(kickoff - int(hour * HOUR))) - 0.5) for h, p in lines.items()}
            now = {h: v for h, v in now.items() if not np.isnan(v)}
            if now:
                main[hour] = min(now, key=lambda h: (now[h], abs(h)))
        for h, p in lines.items():
            end = last(p, kickoff)
            for book, feed in FEED.items():
                for name, flip in ((one, False), (two, True)):
                    x = series.get((feed, market, h, name))
                    if x is None:
                        continue
                    at = {"book": book, "market": market, "line": h, "side": name, "close": 1 - end if flip else end}
                    for hour in (a for a, b in main.items() if b == h):
                        for gap in GAPS:
                            if r := rest(x, p, flip, book, kickoff, hour, gap):
                                orders.append(at | r)
                    for gap in GAPS:
                        for who, wait in (WAITS | (LATER if gap == GAP else {})).items():
                            if r := watch(x, p, flip, book, kickoff, gap, wait):
                                seen.append(at | {"who": who} | r)
    return orders, seen


# --- all games ---------------------------------------------------------------------------------------------------------------

def one_game(job: tuple[str, pd.Timestamp]) -> tuple[pd.DataFrame, pd.DataFrame]:
    fixture, kickoff = job
    con = store.connect()
    con.execute("SET threads = 1")
    books = ["pinnacle", *dict.fromkeys(FEED.values())]
    d = con.execute(f"""SELECT book, market_type, handicap::DOUBLE AS handicap, outcome_name, epoch_ns(created_at::TIMESTAMP) AS t, price, active, "limit"
                        FROM ladder WHERE fixture_id = ? AND book IN ({','.join('?' * len(books))}) AND created_at < ?""", [fixture, *books, kickoff.to_pydatetime()]).df()
    d["limit"] = d["limit"].astype(float)
    orders, seen = study(d, kickoff.value)
    return pd.DataFrame(orders).assign(game_id=fixture), pd.DataFrame(seen).assign(game_id=fixture)


def fills(o: pd.DataFrame) -> pd.DataFrame:
    """One fill per game, exchange, market, line and side: the earliest that fills."""
    f = o[o["filled"]].assign(at=lambda d: d["hour"] - d["wait"]).sort_values("at", ascending=False, kind="stable")
    return f.drop_duplicates(["game_id", "book", "market", "line", "side", "gap"])


def interval(d: pd.DataFrame, level: float = LEVEL) -> tuple[float, float, float] | None:
    d = d.dropna(subset=["value"])
    g = d.groupby("game_id")["value"].agg(["sum", "count"]).to_numpy(float)
    if len(g) < 10:
        return None
    i = np.random.default_rng(SEED).integers(0, len(g), (RESAMPLES, len(g)))
    low, high = np.quantile(g[i, 0].sum(1) / g[i, 1].sum(1), [(1 - level) / 2, (1 + level) / 2])
    return float(g[:, 0].sum() / g[:, 1].sum()), float(low), float(high)


def pct(x) -> str:
    return "–" if x is None else f"{100 * x[0]:+.1f}% ({100 * x[1]:+.1f} to {100 * x[2]:+.1f})"


def holds(d: pd.DataFrame) -> bool:
    halves = [interval(d[d["week"] <= SPLIT]), interval(d[d["week"] > SPLIT])]
    return all(x is not None and x[1] > 0 for x in halves)


def cut(d: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    real = d[d["book"].isin(EXCHANGES)]
    return [("All three", real), *((NAMES[b], d[d["book"] == b]) for b in NAMES), *((m.capitalize(), real[real["market"] == m]) for m in SIDES)]


def rows(d: pd.DataFrame) -> list[list[str]]:
    return [[n, f"{x['value'].notna().sum():,}", pct(interval(x)), pct(interval(x[x["week"] <= SPLIT])), pct(interval(x[x["week"] > SPLIT])),
             "–" if x.empty else f"${x['size'].median():,.0f}", "–" if x.empty else f"{(x['size'] >= BIG).mean():.0%}"] for n, x in cut(d)]


def report(o: pd.DataFrame, s: pd.DataFrame, commit: str, now: str) -> str:
    o, s = (d.assign(value=d["close"] * d["worth"] - 1) for d in (o, s))
    f, mine = fills(o), o["book"].isin(EXCHANGES)
    base, fast, slow = f[f["gap"] == GAP], s[(s["gap"] == GAP) & (s["who"] == "computer")], s[(s["gap"] == GAP) & (s["who"] == "person")]
    real = lambda d: d[d["book"].isin(EXCHANGES)]  # noqa: E731
    say = lambda d: "**holds**" if holds(real(d)) else "**doesn't hold**"  # noqa: E731
    head = ["", "Bets", "Value after fees", f"Weeks 1–{SPLIT}", f"Week {SPLIT + 1} on", "Median size shown", "$100 or more"]
    posted = o[mine & ~o["once"]]
    gaps = []
    for g in GAPS:
        x = posted[posted["gap"] == g]
        e = x.assign(value=np.where(x["filled"], x["value"], 0.0)).where(x["value"].notna())
        gaps.append([f"+{g:.0%}", f"{len(x):,}", f"{x['filled'].mean():.0%}", pct(interval(real(f[f["gap"] == g]))), pct(interval(x)), pct(interval(e.dropna(subset=["game_id"])))])
    watching = [[f"+{g:.0%}", who, f"{x['value'].notna().sum():,}", pct(interval(x)), f"{x['stood'].median():,.0f} s", f"{x['lead'].median():.0f} h"] for g in GAPS for who in WAITS for x in [real(s[(s["gap"] == g) & (s["who"] == who)])]]
    at = lambda who: real(s[(s["gap"] == GAP) & (s["who"] == who)])  # noqa: E731
    count = lambda x: f"{x['value'].notna().sum():,}"  # noqa: E731
    speed = [[label, count(at(who)), pct(interval(at(who)))] for who, label in [("computer", "5 s"), *((w, w) for w in LATER), ("person", "300 s")]]
    cause = [[w, count(x), pct(interval(x))] for w, x in at("computer").groupby("why")]
    return "\n".join(["# Limit orders and automatic watching on exchanges, 2026 (MS-151)", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.exchange_orders`._", "",
        f"Rules: `research/PREREGISTRATION.md`, Addendum BC. {o['game_id'].nunique()} games. Value is at Pinnacle's last price, after fees; 97.5% intervals, resampling games. **Analysis, not betting advice; no order was placed.**", "",
        f"- **BC-1, orders left at +2%:** {pct(interval(real(base)))}. It {say(base)}.", f"- **BC-2, a computer taking +2% within seconds:** {pct(interval(real(fast)))}. It {say(fast)}.",
        f"- **The same prices five minutes later, for a person:** {pct(interval(real(slow)))}.", "",
        "## BC-1: orders left at a price worth +2%", "", "Only fills where the market came to our price can be seen, so this is a floor.", "", table(head, rows(base)), "",
        "By how much better a price was asked. If every order filled whatever happened next, its value would be the ceiling:", "",
        table(["Asked", "Orders", "Filled", "Value of a fill (the floor)", "Value if all filled (the ceiling)", "Value per order posted, floor"], gaps), "",
        f"Orders that could be filled at once are prices taken and are left out: {o[mine & (o['gap'] == GAP)]['once'].mean():.1%} of those at +2%.", "",
        "## BC-2: watching for a price worth +2%", "", "Taken by a computer five seconds after it appears:", "", table(head, rows(fast)), "",
        table(["Asked", "Taken by", "Bets", "Value after fees", "Median time it stayed good", "Median time to kickoff"], watching), "",
        "## How fast is fast enough? (looked at after the result, never claimed)", "", "The same +2% prices, taken later:", "", table(["Taken after", "Bets", "Value after fees"], speed), "",
        "What made the price good, at five seconds:", "", table(["Cause", "Bets", "Value after fees"], cause), "",
        "A feed that shows the exchange a few seconds late would produce exactly this: value only right after Pinnacle moves, gone within half a minute. This history can't tell the two apart.", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    man = store.connect().execute("SELECT fixture_id, event_id::VARCHAR AS event_id, kickoff FROM manifest").df()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        g = _frame(conn, "SELECT event_id::text, week FROM nfl_games WHERE season = 2026 AND event_id IS NOT NULL AND home_score IS NOT NULL")
    man = man.merge(g, on="event_id").assign(kickoff=lambda d: pd.to_datetime(d["kickoff"], utc=True).dt.as_unit("ns"))
    with ProcessPoolExecutor(6) as pool:
        got = list(pool.map(one_game, list(zip(man["fixture_id"], man["kickoff"]))))
    week = man.set_index("fixture_id")["week"]
    o, s = (pd.concat([x[i] for x in got], ignore_index=True).assign(week=lambda d: d["game_id"].map(week)) for i in (0, 1))
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(o, s, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))
    provenance.write_run_record(args.out, provenance.run_record("ms151-exchange-orders", inputs=[{"table": "lake ladder", "rows": len(man)}], extra={"orders": len(o), "seen": len(s)}))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
