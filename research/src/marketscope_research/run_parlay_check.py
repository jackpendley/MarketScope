"""MS-177: is a boosted parlay across games worth what the finder says? (research/PREREGISTRATION.md Addendum BP-1). Read-only.

    STUDY_DATABASE_URL=... ODDS_HISTORY_DIR=... python -m marketscope_research.run_parlay_check --out reports/boosted-parlays.md

Opened 2020-24 game lines only. Hypothetical results, not betting advice; the report carries no prices.
"""

from __future__ import annotations

import argparse
import math
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from . import good_prices as gp
from . import provenance
from . import real_value as rv
from . import run_final_test as ft
from . import run_good_prices as rg
from . import run_real_value as rr
from .data import connect
from .run_early_totals import table

LEAD, LATE = pd.Timedelta(minutes=90), pd.Timedelta(minutes=30)
GAMES, MOST_LEGS, BOOST = 3, 4, 0.25
TOP = 30
DRAWS, SEED = 5000, 2026
BOOKS = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "williamhill_us": "Caesars", "hardrockbet": "Hard Rock"}
WAYS = {"value": "The finder's value", "corrected": "Step 1 alone", "raw": "The plain gap to Pinnacle"}
SETS = {k: {n: np.array(list(combinations(range(k), n))) for n in range(1, MOST_LEGS + 1)} for k in range(1, TOP * 2 + 1)}


# --- legs ---------------------------------------------------------------------------------------------------------------

def every_side(d: pd.DataFrame, first: dict, conv: gp.Converter) -> pd.DataFrame:
    """Both sides of every quote with step 1's value, the plain gap and the chance of a push. `rv.sides` without its lower bound."""
    p, parts = rv.fair_price(d, first), []
    for market, m in d.assign(corrected_p=p).groupby("market"):
        for side1 in (True, False):
            dec, v = m["d1"] if side1 else m["d2"], {}
            for name, col in (("raw", "p_pin"), ("corrected", "corrected_p")):
                win, push = conv.side1(market, m["point_pin"], m[col], m["point"])
                v[name] = gp.value(win, push, np.full(len(m), side1), dec)
            parts.append(m.assign(side1=side1, decimal=dec, push=push, **v))
    s = pd.concat(parts, ignore_index=True)
    return s[s["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6) & (s["corrected"] <= rv.MOST_VALUE) & (s["raw"] <= rv.MOST_VALUE)].reset_index(drop=True)


def looks(kickoff: pd.Series, at: pd.Series) -> dict[pd.Timestamp, pd.Timestamp]:
    """Eastern day -> the last snapshot at least 90 minutes before its first kickoff. Days with three games or more."""
    day, seen, out = kickoff.dt.tz_convert("America/New_York").dt.normalize(), pd.DatetimeIndex(np.sort(at.unique())), {}
    for d, k in kickoff.groupby(day):
        i = seen.searchsorted(k.min() - LEAD, side="right") - 1
        if len(k) >= GAMES and i >= 0 and k.min() - LEAD - seen[i] <= LATE:
            out[d] = seen[i]
    return out


def season_legs(job: tuple) -> pd.DataFrame:
    """The legs at each day's look, with what Pinnacle's close said of them and how they ended."""
    s, first, scores = job
    conv, at = gp.Converter(s["history"]), looks(s["kickoff"], s["rows"]["at"])
    d = s["rows"].merge(pd.DataFrame({"day": list(at), "at": list(at.values())}), on="at")
    x = gp.settle(every_side(d, first, conv).assign(p=0.0), s["pin"], s["exact"], s["kickoff"], conv)
    return x.assign(close=x["exact"].fillna(x["converted"]), result=gp.result(x, scores)).dropna(subset=["close", "result"]).reset_index(drop=True)


def leg_value(x: pd.DataFrame, second: dict) -> np.ndarray:
    return np.minimum(x["corrected"], rv.predict(x, second))


# --- parlays --------------------------------------------------------------------------------------------------------------

def win_chance(value, push, decimal):
    return (value + 1 - push) / decimal


def average(value, push, decimal, boost: float):
    """Average profit per dollar of parlays (rows) of legs (columns). A pushed leg drops out; the boost multiplies winnings only."""
    w = win_chance(value, push, decimal)
    return (1 + boost) * np.prod(w * decimal + push, axis=-1) - boost * np.prod(w + push, axis=-1) - 1


def best(games: np.ndarray, value: np.ndarray, push: np.ndarray, decimal: np.ndarray, boost: float) -> dict[int, np.ndarray]:
    """For each number of legs, the rows with the highest average, one per game. Looks at the 30 best by value and by boosted single."""
    single = average(value[:, None], push[:, None], decimal[:, None], boost)
    keep = np.union1d(np.argsort(-value, kind="stable")[:TOP], np.argsort(-single, kind="stable")[:TOP])
    out = {}
    for n, sets in SETS[len(keep)].items():
        rows = keep[sets] if len(sets) else np.empty((0, n), int)
        g = np.sort(games[rows], axis=1)
        rows = rows[(np.diff(g, axis=1) != 0).all(axis=1)]
        if len(rows):
            out[n] = rows[np.argmax(average(value[rows], push[rows], decimal[rows], boost))]
    return out


def paid(result: np.ndarray, decimal: np.ndarray, boost: float) -> float:
    if (result < 0).any():
        return -1.0
    return float((np.prod(np.where(result > 0, decimal, 1.0)) - 1) * (1 + boost))


def choose(job: tuple[pd.DataFrame, str, float]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Every day's and book's best parlay of each size, ranked by the values in `way`."""
    x, way, boost = job
    rows, legs = [], []
    for (day, book), g in x.groupby(["day", "book"]):
        v, u, d, c, r = (g[k].to_numpy(float) for k in (way, "push", "decimal", "close", "result"))
        for n, i in best(pd.factorize(g["game_id"])[0], v, u, d, boost).items():
            rows.append({"day": day, "book": book, "legs": n, "predicted": average(v[i], u[i], d[i], boost), "close": average(c[i], u[i], d[i], boost), "real": paid(r[i], d[i], boost),
                         "chance": float(np.prod(win_chance(v[i], u[i], d[i])))})
            legs += [{"day": day, "book": book, "legs": n, "predicted": v[k], "close": c[k]} for k in i]
    return pd.DataFrame(rows), pd.DataFrame(legs)


# --- results ----------------------------------------------------------------------------------------------------------------

def mean(d: pd.DataFrame, col: str) -> tuple[float, float, float]:
    g = d.groupby("day")[col].agg(["sum", "size"]).to_numpy(float)
    ix = np.random.default_rng(SEED).integers(0, len(g), (DRAWS, len(g)))
    t = g[ix].sum(axis=1)
    return float(d[col].mean()), *(float(q) for q in np.quantile(t[:, 0] / t[:, 1], [0.025, 0.975]))


def pct(r: tuple[float, float, float]) -> str:
    return f"{100 * r[0]:+.1f}% ({100 * r[1]:+.1f} to {100 * r[2]:+.1f})"


def shortfall(legs: pd.DataFrame) -> tuple[tuple[float, float, float], float]:
    """How much the 3-leg choices' legs fell short, and the finder's correction: rounded up to 0.1 points, never below zero."""
    x = legs[legs["legs"] == 3]
    gap = mean(x.assign(gap=x["predicted"] - x["close"]), "gap")
    return gap, max(0.0, math.ceil(round(1000 * gap[0], 6)) / 1000)


def fewer_better(d: pd.DataFrame, col: str) -> str:
    w = d.pivot_table(index=["day", "book"], columns="legs", values=col).dropna()
    top = w.idxmax(axis=1).value_counts(normalize=True)
    return ", ".join(f"{n} {'leg' if n == 1 else 'legs'} {100 * top.get(n, 0):.0f}%" for n in range(1, MOST_LEGS + 1))


def report(got: dict, commit: str) -> str:
    main, legs = got[("value", BOOST)]
    gap, fix = shortfall(legs)
    row = lambda name, d: [name, f"{len(d):,}", f"{100 * d['chance'].mean():.0f}%", f"{100 * d['predicted'].mean():+.1f}%", pct(mean(d, "close")), pct(mean(d, "real"))]  # noqa: E731
    head = ["Bets", "Count", "Wins (estimate)", "Predicted average", "Average at Pinnacle's close", "What happened"]
    size = lambda n: f"{n} leg" if n == 1 else f"{n} legs"  # noqa: E731
    three = main[main["legs"] == 3]
    beside = [*((f"3 legs, {y}", x) for y, x in three.groupby((three["day"] - pd.Timedelta(days=90)).dt.year)), *((f"3 legs, {BOOKS[b]}", x) for b, x in three.groupby("book"))]
    others = [(f"{WAYS[w]}, {100 * b:.0f}% boost, {size(n)}", d[0][d[0]["legs"] == n]) for (w, b), d in got.items() if (w, b) != ("value", BOOST) for n in range(1, MOST_LEGS + 1)]
    return "\n".join(["# Boosted parlays across games, 2020–24 (MS-177)", "", f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_parlay_check`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BP-1, committed first. Opened seasons only. Profit per dollar staked, 95% intervals, resampling days. **A check of a tool: no claim, hypothetical results, and not betting advice.**", "",
        f"{main['day'].nunique()} days with three games or more, 90 minutes before the first kickoff, at each of five books: the best 1 to 4 bets in different games with a **25% boost**.", "",
        "## 1. The finder's best choice for each number of legs", "", table(head, [row(f"**{size(n)}**", main[main["legs"] == n]) for n in range(1, MOST_LEGS + 1)]), "",
        "## 2. The correction", "", f"The legs of the 3-leg choices were predicted to be worth {100 * legs[legs['legs'] == 3]['predicted'].mean():+.2f}% each and were worth {100 * legs[legs['legs'] == 3]['close'].mean():+.2f}% at the close: "
        f"a shortfall of {100 * gap[0]:+.2f} points ({100 * gap[1]:+.2f} to {100 * gap[2]:+.2f}).", "",
        f"**{f'Every leg in the finder is lowered by {100 * fix:.1f} points.' if fix else 'No correction: the legs were worth at least what was predicted.'}**", "",
        f"The number of legs with the highest average: {fewer_better(main, 'predicted')} as predicted, {fewer_better(main, 'close')} at the close.", "",
        "## 3. Seasons and books (never claimed)", "", table(head, [row(n, x) for n, x in beside]), "", "## 4. Other boosts, and other ways to value a leg (never claimed)", "", table(head, [row(n, x) for n, x in others]), "",
        "## What this can't see", "", "Whether the app showed the same price or allowed the full stake; a boost's own rules, such as minimum odds; and what a boost lasts for. The five books often have the same legs on the same day, so their results aren't independent, "
        "and actual parlay results are very noisy: the close is the better guide.", "", "_Prices: The Odds API. Closing lines and scores: nflverse (CC-BY 4.0)._", ""])


def study(s: dict[int, dict], scores: pd.DataFrame, pool: ProcessPoolExecutor) -> dict:
    """Each season valued with both steps fitted on the other four."""
    first = {y: rv.fit_first(pd.concat([s[o]["rows"] for o in s if o != y])) for y in s}
    c = dict(zip(s, pool.map(pool_candidates, [(s[y], first[y], scores) for y in s])))
    x = dict(zip(s, pool.map(season_legs, [(s[y], first[y], scores) for y in s])))
    legs = pd.concat([x[y].assign(value=leg_value(x[y], rv.fit_second(pd.concat([c[o] for o in s if o != y])))) for y in s], ignore_index=True)
    jobs = [("value", BOOST), ("value", 0.0), ("value", 0.50), ("corrected", BOOST), ("raw", BOOST)]
    return dict(zip(jobs, pool.map(choose, [(legs, *j) for j in jobs])))


def pool_candidates(job: tuple) -> pd.DataFrame:
    return rr.candidates(*job)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, rr.OPENED[-1])
    s = rr.seasons(rr.OPENED, games)
    with ProcessPoolExecutor(rr.WORKERS, mp_context=mp.get_context("spawn")) as pool:
        got = study(s, games.set_index("game_id")[["margin", "points"]], pool)
    args.out.write_text(report(got, provenance.git_state(ft.REPO)[0]))
    provenance.write_run_record(args.out, provenance.run_record("ms177-boosted-parlays", inputs=[{"table": "the-odds-api main", "rows": sum(len(x["rows"]) for x in s.values())}, {"table": "nfl_games", "rows": len(games)}], params=[rr.RULE]))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
