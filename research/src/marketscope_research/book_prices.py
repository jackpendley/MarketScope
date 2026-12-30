"""MS-171: which Arizona book has the best price, and what a missing one would add (ADR-179). Prices only, read-only.

    python -m marketscope_research.book_prices --out reports/book-prices-2026.md

Uses the research lake and its `arizona` add-on: every 2026 game, at six times before kickoff, at Pinnacle's most even line. It reads no
closing price and no result, so nothing registered is scored. Reports carry shares, never prices.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from .lake import store
from .run_early_totals import table

HOURS = (72, 48, 24, 12, 6, 2)
STALE = pd.Timedelta(hours=24)          # a book silent this long may be a dead feed
ODDS = (1.2, 6.0)
JACKS = ["draftkings", "fanduel", "betmgm", "caesars", "hardrockbet"]
FEED = [*JACKS, "thescore", "betrivers", "ballybet", "fanatics"]
MISSING = ["bet365", "desertdiamond", "bookmaker.eu"]
NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "caesars": "Caesars", "hardrockbet": "Hard Rock Bet", "thescore": "theScore Bet",
         "betrivers": "BetRivers", "ballybet": "Bally Bet", "fanatics": "Fanatics", "bet365": "bet365", "desertdiamond": "Desert Diamond",
         "bookmaker.eu": "Bookmaker.eu (stands in for BetCris)"}
KEY = ["fixture_id", "hours", "market_id", "outcome_id"]


def standing(job: tuple[str, pd.Timestamp]) -> pd.DataFrame:
    """Each book's active price for every line of one game, at each time."""
    fixture, kickoff = job
    books = [*FEED, *MISSING, "pinnacle"]
    d = store.connect().execute(f"SELECT * FROM ladder_all WHERE fixture_id = ? AND book IN ({','.join('?' * len(books))})", [fixture, *books]).df()
    d["created_at"] = pd.to_datetime(d["created_at"], utc=True)
    out = []
    for h in HOURS:
        t = kickoff - pd.Timedelta(hours=h)
        past = d[d["created_at"] <= t]
        x = past.sort_values("created_at", kind="stable").drop_duplicates(["book", "market_id", "outcome_id"], keep="last")
        out.append(x[x["active"] & (x["book"].map(past.groupby("book")["created_at"].max()) >= t - STALE)].assign(hours=h))
    return pd.concat(out)


def at_main_line(d: pd.DataFrame) -> pd.DataFrame:
    """One row per side of Pinnacle's most even line, one column per book."""
    game = ["fixture_id", "hours", "market_type"]
    pin = d[d["book"] == "pinnacle"].groupby([*game, "market_id"])["price"].agg(["min", "max", "size"]).reset_index()
    pin = pin[pin["size"] == 2].assign(gap=lambda x: x["max"] - x["min"]).sort_values("gap", kind="stable").drop_duplicates(game)
    x = d.merge(pin[[*game, "market_id"]], on=[*game, "market_id"])
    return x[x["price"].between(*ODDS)].pivot_table(index=KEY, columns="book", values="price")


def adds(w: pd.DataFrame, base: list[str], more: list[str]) -> tuple[float, float]:
    """How much `more` improves the best price in `base` on average, and on what share of sides."""
    before, after = w[base].max(axis=1), w[[*base, *more]].max(axis=1)
    return float((after / before - 1).mean()), float((after > before + 1e-9).mean())


def same(w: pd.DataFrame, a: str, b: str) -> tuple[int, float]:
    """Sides both books price at that line, and the share with the same price (feeds round to two decimals)."""
    q = w[[a, b]].dropna()
    return len(q), float(((q[a] - q[b]).abs() < 0.0055).mean())


def report(w: pd.DataFrame, games: int) -> str:
    every = [*FEED, *MISSING]
    best = w[every].max(axis=1)
    shares = [[NAMES[b], f"{w[b].notna().mean():.0%}", f"{(w[b] >= best - 1e-9).mean():.0%}"] for b in every]
    shares.sort(key=lambda r: -int(r[2][:-1]))
    def gain(base: list[str], more: list[str]) -> list[str]:
        g, n = adds(w, base, more)
        return [" + ".join(NAMES[m] for m in more), f"{g:+.2%}", f"{n:.0%}"]
    twins = [[NAMES[a], NAMES[b], f"{n:,}", f"{s:.0%}"] for a, b in (("desertdiamond", "betrivers"), ("ballybet", "betrivers"), ("fanduel", "betrivers"), ("draftkings", "betrivers"), ("bet365", "betrivers"))
             for n, s in [same(w, a, b)]]
    return "\n".join(["# Which Arizona book has the best price, 2026 (MS-171)", "",
        f"_{games} games, at {', '.join(map(str, HOURS))} hours before kickoff, at Pinnacle's most even line: {len(w):,} sides that at least three of the first five books price. "
        "Reproduce with `marketscope_research.book_prices`. Prices only: no closing value and no result was read. **Analysis, not betting advice.**_", "",
        "## Who has the best price", "", "Ties count for every book in them, so the shares add to more than 100%.", "", table(["Book", "Prices that line", "Has the best price"], shares), "",
        "## What more books add", "", "Starting from DraftKings, FanDuel, BetMGM, Caesars and Hard Rock:", "",
        table(["Added", "Best price improves by", "Sides improved"], [gain(JACKS, [m]) for m in [*FEED[5:], *MISSING]] + [gain(JACKS, FEED[5:])]), "",
        "Starting from all nine books with a live feed:", "", table(["Added", "Best price improves by", "Sides improved"], [gain(FEED, [m]) for m in MISSING] + [gain(FEED, MISSING)]), "",
        "## Books that post the same odds", "", table(["Book", "Compared with", "Sides both price", "Same price"], twins), "",
        "A better price isn't always worth more than it costs. This says only where the best one is.", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    m = store.read_manifest()
    with ProcessPoolExecutor(8) as pool:
        d = pd.concat(pool.map(standing, [(r.fixture_id, pd.Timestamp(r.kickoff)) for r in m.itertuples()], chunksize=4), ignore_index=True)
    w = at_main_line(d)
    w = w[w["pinnacle"].notna() & (w[JACKS].notna().sum(axis=1) >= 3)]
    out = report(w, w.index.get_level_values("fixture_id").nunique())
    if args.out:
        args.out.write_text(out)
    print(out)


if __name__ == "__main__":
    main()
