"""MS-146: AD-1, prices better than Pinnacle's in our own snapshots (research/PREREGISTRATION.md Addenda AD and AY).

    STUDY_DATABASE_URL=... python -m marketscope_research.own_prices --counts
    STUDY_DATABASE_URL=... python -m marketscope_research.own_prices --final --out reports/own-prices-2026.md

`--final` runs once, after the last game of the season, on a research lake (core and `arizona` add-on) that covers
every game with a position. `--counts` says how many positions there are so far and reads no closing price or result.
Analysis of value at the sharp books' close, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import arizona_value as av
from . import cross_market as cm
from . import evaluation as evl
from . import provenance, results
from . import run_arizona_value as ac
from .data import _frame, connect
from .lake import addons, store
from .lake import theoddsapi as api
from .prop_check import decimal, same
from .run_football_studies import table

# Our feed's key -> the history's.
BOOKS = {"draftkings": "draftkings", "fanduel": "fanduel", "betmgm": "betmgm", "hardrockbet": "hardrockbet",
         "espnbet": "thescore", "betrivers": "betrivers", "ballybet": "ballybet"}
EXCHANGES = {"kalshi": "kalshi", "prophetx": "prophetx"}
MARKETS = {"spreads": "spreads", "totals": "totals", "h2h": "moneyline"}
FIRST, LAST = pd.Timedelta(days=7), pd.Timedelta(minutes=10)
BOOK_AGE, PINNACLE_AGE = pd.Timedelta(hours=24), pd.Timedelta(minutes=60)
MIN_EDGE, MAX_EDGE = 0.01, 0.10
NEEDED = 29
WITHIN = pd.Timedelta(minutes=5)
RECORD = api.root_dir() / "studies" / "own-prices-2026.json"
SPOT = ["event_id", "observed_at", "market", "line"]
BET = ["event_id", "market", "side"]


def load(conn) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(games, quotes): every pregame quote in a snapshot that includes Pinnacle."""
    games = _frame(conn, """
        SELECT event_id::text, week, game_type, kickoff_utc AS kickoff, (home_score - away_score)::float8 AS margin,
               (home_score + away_score)::float8 AS points
        FROM nfl_games WHERE season = 2026 AND event_id IS NOT NULL""")
    q = _frame(conn, """
        SELECT event_id::text, bookmaker_key AS feed, market_type::text AS market, lower(selection::text) AS side,
               point::float8 AS point, american_price, bookmaker_updated_at, observed_at
        FROM odds_observations o
        WHERE source = 'the-odds-api' AND NOT is_live AND bookmaker_key = ANY(%s) AND observed_at >= (
            SELECT min(observed_at) FROM odds_observations
            WHERE source = 'the-odds-api' AND bookmaker_key = 'pinnacle')""", (["pinnacle", *BOOKS, *EXCHANGES],))
    return games, prepare(q, games)


def prepare(q: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Home-oriented lines, decimal odds, and only quotes between 7 days and 10 minutes before kickoff."""
    q = q[q["market"].isin(MARKETS)].merge(games[["event_id", "kickoff"]], on="event_id")
    for c in ("bookmaker_updated_at", "observed_at", "kickoff"):
        q[c] = pd.to_datetime(q[c], utc=True)
    wait = q["kickoff"] - q["observed_at"]
    q = q[(wait >= LAST) & (wait <= FIRST)].copy()
    q["market"] = q["market"].map(MARKETS)
    q["line"] = np.where(q["market"] == "moneyline", 0.0, np.where(q["side"] == "away", -q["point"], q["point"])) + 0.0
    q["decimal"] = q["american_price"].map(decimal)
    q["age"] = q["observed_at"] - q["bookmaker_updated_at"]
    return q


def fair(q: pd.DataFrame) -> pd.DataFrame:
    """Pinnacle's Shin no-vig probability of each side, where it quotes both sides and is at most an hour old."""
    p = q[(q["feed"] == "pinnacle") & (q["age"] <= PINNACLE_AGE)]
    out = []
    for key, g in p.groupby(SPOT):
        d = dict(zip(g["side"], g["decimal"]))
        one, two = av.SIDES[key[2]]
        if one in d and two in d:
            first = cm.shin(cm.Line(0, d[one], d[two]))
            out += [(*key, one, first), (*key, two, 1 - first)]
    f = pd.DataFrame(out, columns=[*SPOT, "side", "p_fair"])
    return f if len(f) else f.astype({k: q[k].dtype for k in SPOT})


def positions(q: pd.DataFrame, min_edge: float = MIN_EDGE, feeds=tuple(BOOKS)) -> tuple[pd.DataFrame, int]:
    """AD-1. Each game, market and side once, at its first qualifying snapshot; and how many quotes were set aside
    as errors. Ties go to the first book in alphabetical order."""
    b = q[q["feed"].isin(feeds) & (q["age"] <= BOOK_AGE) & q["american_price"].between(*cm.PRICE_BAND)]
    b = b.merge(fair(q), on=[*SPOT, "side"])
    b["net"] = [av.net_decimal(f, d) for f, d in zip(b["feed"], b["decimal"])]
    b["value_d"] = b["p_fair"] * b["net"] - 1
    errors = int((b["value_d"] > MAX_EDGE).sum())
    b = b[b["value_d"].between(min_edge, MAX_EDGE)].sort_values(["observed_at", "value_d", "feed"], ascending=[True, False, True])
    b = b.drop_duplicates(BET).rename(columns={"observed_at": "decided_at"}).reset_index(drop=True)
    b["book"] = b["feed"].map({**BOOKS, **EXCHANGES})
    return b, errors


def stood(d: pd.DataFrame, q: pd.DataFrame) -> pd.Series:
    """Was the same price still there in the book's next snapshot of the game? NA when there is none."""
    out = pd.Series(pd.NA, index=d.index, dtype="boolean")
    for i, r in d.iterrows():
        later = q[(q["event_id"] == r["event_id"]) & (q["feed"] == r["feed"]) & (q["observed_at"] > r["decided_at"])]
        if len(later):
            n = later[later["observed_at"] == later["observed_at"].min()]
            out[i] = bool(((n["market"] == r["market"]) & (n["side"] == r["side"]) & (n["line"] == r["line"])
                           & (n["american_price"] == r["american_price"])).any())
    return out


def close(d: pd.DataFrame, ladder: pd.DataFrame, kickoff: pd.Timestamp) -> pd.DataFrame:
    """One game's positions with their value at the sharp books' close, and whether the history shows the price too."""
    c = av.Board(cm.book_candidates(ladder))
    value, seen = [], []
    for r in d.itertuples():
        p1 = av.fair(c, r.market, r.line, kickoff - av.EPS)
        first = r.side == av.SIDES[r.market][0]
        value.append(np.nan if p1 is None else (p1 if first else 1 - p1) * r.net - 1)
        cs = c.get((r.book, r.market), [])
        sides = [k.side1 if first else k.side2 for k in cs if r.market == "moneyline" or k.handicap == r.line]
        found = any(s.active[k] and same(r.book, r.american_price, float(s.prices[k])) for s in sides
                    for k in range(max(s.at(r.decided_at - WITHIN), 0), s.at(r.decided_at + WITHIN) + 1))
        seen.append(found if cs else pd.NA)
    return d.assign(value=value, in_history=pd.array(seen, dtype="boolean"))


def score(d: pd.DataFrame, ladders: dict[str, pd.DataFrame], games: pd.DataFrame) -> pd.DataFrame:
    if not len(d):
        return d.assign(value=[], in_history=pd.array([], dtype="boolean"), realized=[])
    out = pd.concat([close(x, ladders[e], x["kickoff"].iloc[0]) for e, x in d.groupby("event_id")], ignore_index=True)
    out["realized"] = ac.settle(out, games, pd.Series(games["event_id"].values, index=games["event_id"].values))
    return out


def verdict(d: pd.DataFrame) -> tuple[str, evl.Boot | None]:
    n, b = int(d["value"].notna().sum()), ac.boot(d)
    if b is None or n < NEEDED:
        return f"inconclusive: {n} positions, fewer than the {NEEDED} it needs; the rule goes on through 2027", b
    return ("claim" if b.low > 0 else "no claim"), b


def share(x: pd.Series) -> str:
    k = x.dropna()
    return f"{int(k.sum())} of {len(k)}"


def report(d: pd.DataFrame, beside: dict[str, pd.DataFrame], errors: int, commit: str, now: str) -> str:
    said, b = verdict(d)
    days = np.ceil((d["kickoff"] - d["decided_at"]).dt.total_seconds() / 86_400).astype(int)
    rows = [ac.summary_row("**All (registered)**", d)]
    rows += [ac.summary_row(m, x) for m, x in d.groupby("market")]
    rows += [ac.summary_row(ac.NAMES[k], x) for k, x in d.groupby("book")]
    rows += [ac.summary_row(label, d[(days >= lo) & (days <= hi)])
             for label, lo, hi in (("Last day", 0, 1), ("2 or 3 days before", 2, 3), ("4 to 7 days before", 4, 7))]
    rows += [ac.summary_row(label, x) for label, x in beside.items()]
    rows += [ac.summary_row("Same price in the book's next snapshot", d[d["stood"].fillna(False).astype(bool)])]
    k = d["value"].notna()
    return "\n".join([
        "# Prices better than Pinnacle's in our own snapshots, 2026 (MS-146)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.own_prices`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addenda AD and AY. Value is per unit decided, against the mean Shin no-vig price of "
        "Pinnacle, Circa and Bookmaker at the same exact line just before kickoff. Intervals: 95%, resampling games. "
        "**Analysis, not betting advice.**", "",
        f"**AD-1:** {said}. Mean value at the close {ac.pct(b)} over {int(k.sum())} positions in {d.loc[k, 'event_id'].nunique()} games.", "",
        table(rows, ["Positions", "Count", "Games", "Value at the decision", "Value at the close (95%)"]), "",
        f"- **Left out:** {int((~k).sum())} positions whose line no sharp book quoted at the close; {errors} quotes worth more than 10%, treated as errors.",
        f"- **Still there in the book's next snapshot:** {share(d['stood'])}.",
        f"- **The free history shows the same price within five minutes:** {share(d['in_history'])}.",
        f"- **Actual results, never a claim:** {ac.pct(ac.boot(d.assign(value=d['realized'])))} per unit.", "",
        "## What this can't see", "",
        "Prices between snapshots, stake limits, refused bets, and whether the price in the app matched the feed.", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--counts", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final and (RECORD.exists() or not args.out):
        ap.error("this test has already been run once" if RECORD.exists() else "--final needs --out")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, q = load(conn)
    if args.final and not (games["game_type"].eq("SB") & games["margin"].notna()).any():
        ap.error("it is scored once, after the last game of the season (Addendum AD)")
    d, errors = positions(q)
    if args.counts:
        print(json.dumps({"event": "own_prices.counts", "snapshots": q["observed_at"].nunique(), "games": q["event_id"].nunique(),
                          "positions": len(d), "games_with_one": d["event_id"].nunique(), "needed": NEEDED, "errors": errors}))
        return
    beside = {f"Minimum value {e:.0%}": positions(q, e)[0] for e in (0.0, 0.02, 0.03)}
    beside["With Kalshi and ProphetX, after fees"] = positions(q, feeds=(*BOOKS, *EXCHANGES))[0]
    con = store.connect()
    fixtures = con.execute("SELECT event_id, fixture_id FROM manifest").df().dropna().set_index("event_id")["fixture_id"]
    needed = set(d["event_id"]).union(*(x["event_id"] for x in beside.values()))
    have = set(addons.read_manifest("arizona")["fixture_id"])
    if lacking := [e for e in needed if fixtures.get(e) not in have]:
        ap.error(f"the research lake or its arizona add-on lacks {len(lacking)} games: build both first")
    wanted = [*cm.DIRECT, *BOOKS.values(), *EXCHANGES.values()]
    ladders = {}
    for e in needed:
        x = con.execute(f"SELECT * FROM ladder_all WHERE fixture_id = ? AND book IN ({','.join('?' * len(wanted))})", [fixtures[e], *wanted]).df()
        ladders[e] = x.assign(created_at=pd.to_datetime(x["created_at"], utc=True))
    d = score(d, ladders, games).assign(stood=lambda x: stood(x, q))
    beside = {k: score(x, ladders, games) for k, x in beside.items()}
    said, b = verdict(d)
    now, commit = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), provenance.git_state()[0]
    out = report(d, beside, errors, commit, now)
    args.out.write_text(out)
    if b is not None and not said.startswith("inconclusive"):
        results.record_result("AD-1", b.value, b.low, b.high, positions=b.n, games=b.clusters, dataset=addons.dataset_id("arizona"), report=str(args.out))
        evl.record_family("MS-094 AD-1", study="MS-094", primary="crossed prices, our own snapshots", addendum="AD", p=b.p, value=b.value,
                          low=b.low, high=b.high, claimed=said == "claim", report=str(args.out), games=b.clusters)
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps({"at": now, "verdict": said, "result": b.__dict__ if b else None}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
