"""MS-074: locks, middles and best-price hold, 2026 (research/PREREGISTRATION.md Addendum Z; descriptive).

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_middles --out reports/middles-2026.md

Read-only: the research lake (prices) and the study database (results, our collector's snapshots for
corroboration). No claim rule (Addendum Z). Committed reports carry summaries, never raw prices.
"""

from __future__ import annotations

import argparse
import itertools
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

from marketscope_research import cross_market as cm
from marketscope_research import fair_value as fv
from marketscope_research import provenance, quant
from marketscope_research.data import _frame, connect

HORIZONS = (48, 24, 6, 1)
LOCK_BOOKS = cm.RETAIL + ("pinnacle", "circasports", "bookmaker.eu")
MAX_FROM_PINNACLE = 3.0
KEY_MARGINS = (-7, -3, 3, 7)
KEY_TOTALS = tuple(range(41, 48))
RESAMPLES = 2000
SEED = 2026
BOOK_LABELS = {"draftkings": "DraftKings", "fanduel": "FanDuel", "caesars": "Caesars", "hardrockbet": "Hard Rock",
               "pinnacle": "Pinnacle", "circasports": "Circa", "bookmaker.eu": "Bookmaker"}


# --- pure pieces (unit-tested) -------------------------------------------------------------------------

def best_price_hold(lines: list[cm.Line]) -> tuple[float, int, int]:
    """Margin left after taking the best price on each side of one exact line: Σ 1/best − 1, with the
    indexes of the books holding each best price."""
    i = int(np.argmax([x.d1 for x in lines]))
    j = int(np.argmax([x.d2 for x in lines]))
    return 1 / lines[i].d1 + 1 / lines[j].d2 - 1, i, j


def middle_gap(market: str, a: cm.Line, b: cm.Line) -> float:
    """Width of the middle when side 1 (home / over) is taken at `a` and side 2 (away / under) at `b`.
    Spreads are home points: home +x at A and away −y at B leave a gap of x − y."""
    return a.point - b.point if market == "spreads" else b.point - a.point


def both_win_region(market: str, a_point: float, b_point: float) -> tuple[float, float]:
    """Open interval of results (home margin, or total points) where side 1 at `a_point` and side 2 at
    `b_point` both win."""
    return (-a_point, -b_point) if market == "spreads" else (a_point, b_point)


def both_can_win(market: str, a_point: float, b_point: float) -> bool:
    """Addendum Z's candidate rule: some whole-number result lies strictly inside the region. A 0.5-point
    gap (over 44.5 and under 45) is not a middle: on 45 the under pushes, so both can never win."""
    lo, hi = both_win_region(market, a_point, b_point)
    return math.floor(lo) + 1 < hi


def spans_key(market: str, a_point: float, b_point: float) -> bool:
    """Whether the region where both sides win contains a key number: margins ±3, ±7 for spreads
    (home margin strictly between −a and −b), totals 41–47."""
    if market == "spreads":
        lo, hi = -a_point, -b_point
        return any(lo < k < hi for k in KEY_MARGINS)
    return any(a_point < k < b_point for k in KEY_TOTALS)


def leg_outcome(market: str, side: str, point: float, margin: float, total: float) -> int:
    """+1 win, 0 push, −1 loss. `point` is the market's point (home spread or total)."""
    if market == "spreads":
        x = margin + point if side == "home" else -(margin + point)
    else:
        x = total - point if side == "over" else point - total
    return int(np.sign(x))


def leg_return(outcome: int, decimal: float) -> float:
    return decimal - 1 if outcome > 0 else 0.0 if outcome == 0 else -1.0


def cluster_ci(frame: pd.DataFrame, col: str, cluster: str = "fixture_id", resamples: int = RESAMPLES,
               seed: int = SEED) -> tuple[float, float] | None:
    """Game-clustered 95% percentile interval of the mean of `col`."""
    d = frame.dropna(subset=[col])
    if d[cluster].nunique() < 2:
        return None
    sums = d.groupby(cluster)[col].agg(["sum", "count"])
    s, n = sums["sum"].to_numpy(), sums["count"].to_numpy()
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(s), (resamples, len(s)))
    means = s[pick].sum(axis=1) / n[pick].sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


# --- scanning the lake (prices only) --------------------------------------------------------------------

def scan_fixture(fixture_id: str, ladder: pd.DataFrame, kickoff: pd.Timestamp,
                 engine: fv.Engine) -> tuple[list, list, list, list]:
    """(holds, single-book margins, locks, middles) for one game at every decision time."""
    cands = cm.book_candidates(ladder)
    holds, margins, locks, middles = [], [], [], []
    for h in HORIZONS:
        t = kickoff - pd.Timedelta(hours=h)
        lines = {(b, m): cm.line_at(cands, b, m, t, coherent=True) for b in LOCK_BOOKS for m in cm.MARKETS}
        for (book, market), line in lines.items():
            if line is not None:
                margins.append({"fixture_id": fixture_id, "h": h, "book": book, "market": market,
                                "margin": 1 / line.d1 + 1 / line.d2 - 1})
        for market in cm.MARKETS:
            by_point: dict[float, list[tuple[str, cm.Line]]] = {}
            for book in LOCK_BOOKS:
                line = lines[(book, market)]
                if line is not None:
                    by_point.setdefault(line.point, []).append((book, line))
            for point, quoted in by_point.items():
                if len(quoted) < 2:
                    continue
                hold, i, j = best_price_hold([q for _, q in quoted])
                holds.append({"fixture_id": fixture_id, "h": h, "market": market, "books": len(quoted), "hold": hold})
                if hold < 0:
                    (b1, l1), (b2, l2) = quoted[i], quoted[j]
                    s1, u1 = cm.in_effect(cands, b1, market, t, kickoff, coherent=True)
                    s2, u2 = cm.in_effect(cands, b2, market, t, kickoff, coherent=True)
                    locks.append({"fixture_id": fixture_id, "h": h, "market": market, "point": point,
                                  "book1": b1, "book2": b2, "price1": cm.american(l1.d1), "price2": cm.american(l2.d2),
                                  "locked": 1 / (hold + 1) - 1, "since": max(s1, s2), "until": min(u1, u2),
                                  "since1": s1, "until1": u1, "since2": s2, "until2": u2})
        tot_h, spr_h = cm.hints(cands, t, coherent=True)
        for market, (side1, side2) in (("spreads", ("home", "away")), ("totals", ("over", "under"))):
            pin = lines[("pinnacle", market)]
            if pin is None:
                continue
            for a, b in itertools.permutations(cm.RETAIL, 2):
                la, lb = lines[(a, market)], lines[(b, market)]
                if la is None or lb is None:
                    continue
                gap = middle_gap(market, la, lb)
                if not both_can_win(market, la.point, lb.point) or max(abs(la.point - pin.point),
                                                                       abs(lb.point - pin.point)) > MAX_FROM_PINNACLE:
                    continue
                if not (cm.in_band(la.d1) and cm.in_band(lb.d2)):
                    continue
                sa, ua = cm.in_effect(cands, a, market, t, kickoff, coherent=True)
                sb, ub = cm.in_effect(cands, b, market, t, kickoff, coherent=True)
                engine_value = None
                if la.point % 1 and lb.point % 1:
                    ca = cm.consensus(engine, cands, market, side1, la.point, t, tot_h, spr_h, coherent=True)
                    cb = cm.consensus(engine, cands, market, side2, lb.point, t, tot_h, spr_h, coherent=True)
                    if ca is not None and cb is not None:
                        engine_value = cm.value(*ca, la.d1) + cm.value(*cb, lb.d2)
                close_t = kickoff - pd.Timedelta(microseconds=1)
                va = cm.value_direct(cands, market, side1, la.point, close_t, la.d1, coherent=True)
                vb = cm.value_direct(cands, market, side2, lb.point, close_t, lb.d2, coherent=True)
                middles.append({"fixture_id": fixture_id, "h": h, "market": market, "book_a": a, "book_b": b,
                                "point_a": la.point, "point_b": lb.point, "d_a": la.d1, "d_b": lb.d2, "gap": gap,
                                "key": spans_key(market, la.point, lb.point),
                                "break_even": quant.middle_break_even(la.d1, lb.d2),
                                "since": max(sa, sb), "until": min(ua, ub), "engine_value": engine_value,
                                "close_value": None if va is None or vb is None else (va + vb) / 2})
    return holds, margins, locks, middles


def dedupe_middles(m: pd.DataFrame) -> pd.DataFrame:
    """Each pair once, at its earliest decision time (Addendum Z)."""
    if m.empty:
        return m
    keys = ["fixture_id", "market", "book_a", "book_b", "point_a", "point_b", "d_a", "d_b"]
    return m.sort_values("h", ascending=False).drop_duplicates(keys).reset_index(drop=True)


def grade_middles(m: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """Join results and grade both legs: landed = both win; return per unit staked over the two legs."""
    m = m.merge(results[["fixture_id", "margin", "total"]], on="fixture_id")
    side1 = np.where(m["market"] == "spreads", "home", "over")
    side2 = np.where(m["market"] == "spreads", "away", "under")
    oa = [leg_outcome(r.market, s, r.point_a, r.margin, r.total) for r, s in zip(m.itertuples(), side1)]
    ob = [leg_outcome(r.market, s, r.point_b, r.margin, r.total) for r, s in zip(m.itertuples(), side2)]
    m["landed"] = [(x > 0 and y > 0) for x, y in zip(oa, ob)]
    m["return"] = [(leg_return(x, da) + leg_return(y, db)) / 2 for x, y, da, db in zip(oa, ob, m["d_a"], m["d_b"])]
    return m


# --- report ---------------------------------------------------------------------------------------------

def pct(x: float | None, digits: int = 1) -> str:
    return "–" if x is None or pd.isna(x) else f"{100 * x:.{digits}f}%"


def spct(x: float | None, digits: int = 1) -> str:
    return "–" if x is None or pd.isna(x) else f"{100 * x:+.{digits}f}%"


def ci(c: tuple[float, float] | None, f=spct) -> str:
    return "–" if c is None else f"{f(c[0])} to {f(c[1])}"


def table(rows: list[list[str]], header: list[str]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    return "\n".join(out + ["| " + " | ".join(r) + " |" for r in rows])


def gap_bucket(g: float) -> str:
    return "0.5" if g == 0.5 else "1" if g == 1 else "1.5–3" if g <= 3 else "over 3"


def render(holds: pd.DataFrame, margins: pd.DataFrame, locks: pd.DataFrame, mids: pd.DataFrame, games: int,
           first: str, last: str, sha: str) -> str:
    out = [f"# MS-074 locks, middles and best-price hold, 2026 ({games} games, {first} to {last})", "",
           f"Pre-registered in research/PREREGISTRATION.md Addendum Z (commit {sha}), **descriptive: no claim "
           "rule**. Research lake prices at 48, 24, 6 and 1 hours before kickoff, each book's main line under the "
           "dead-market rules. Intervals: 2,000 game-clustered bootstrap resamples (seed 2026). Hypothetical "
           "analysis, not advice; a lock or middle on paper says nothing about limits, fills or delays.", "",
           "## Z1 best-price hold", "",
           "Margin left after taking the best price on each side of the same exact line, against each book's own "
           "margin.", ""]
    rows = []
    for market in cm.MARKETS:
        hm = holds[holds["market"] == market]
        own = margins[margins["market"] == market]
        rows.append([market, f"{len(hm):,}", pct(hm["hold"].median(), 2), ci(cluster_ci(hm, "hold"), pct),
                     pct((hm["hold"] < 0).mean(), 2), pct(own["margin"].median(), 2)])
    out += [table(rows, ["Market", "Line-times", "Median best-price hold", "Mean, 95%", "Below 0 (a lock)",
                         "Median single-book margin"]), "", "By horizon (all markets):", "",
            table([[f"{h} h", f"{len(g):,}", pct(g["hold"].median(), 2)] for h, g in holds.groupby("h", sort=False)],
                  ["Before kickoff", "Line-times", "Median best-price hold"]), "",
            "Single-book margins by book (median, all markets):", "",
            table([[BOOK_LABELS[b], pct(g["margin"].median(), 2)] for b, g in margins.groupby("book")],
                  ["Book", "Median margin"]), "",
            "## Z2 locks (best-price hold below 0)", ""]
    if locks.empty:
        out += ["None.", ""]
    else:
        lk = locks.copy()
        lk["minutes"] = (lk["until"] - lk["since"]).dt.total_seconds() / 60
        out += [f"{len(lk)} lock-times in {lk['fixture_id'].nunique()} games "
                f"({lk.drop_duplicates(['fixture_id', 'market', 'book1', 'book2', 'price1', 'price2']).shape[0]} "
                "distinct). Prices are not listed (provider terms).", "",
                table([[r.market, f"{r.h} h", f"{BOOK_LABELS[r.book1]} + {BOOK_LABELS[r.book2]}", pct(r.locked, 2),
                        f"{r.minutes:,.0f}", {True: "yes", False: "no"}.get(r.corroborated, "can't check")]
                       for r in lk.sort_values(["fixture_id", "h"], ascending=[True, False]).itertuples()],
                      ["Market", "At", "Books", "Locked return", "Minutes both prices stood", "Our collector saw both"]),
                ""]
    out += ["## Z3 middles", ""]
    if mids.empty:
        return "\n".join(out + ["None."]) + "\n"
    out += [f"{len(mids):,} distinct pairs in {mids['fixture_id'].nunique()} games (retail legs, lines within 3 points "
            "of Pinnacle's, prices −200 to +200, each pair once at its earliest decision time).", "",
            "A pair counts only if both sides can win, as Addendum Z defines a candidate: a whole-number result must "
            "lie strictly between the two lines. The addendum's coverage count (3,677 pair-horizons) also counted "
            "0.5-point gaps, where one side can at best push; those are not middles. A 6-game smoke run of the first "
            "runner counted them too, which is how the error was found; it was fixed before this run.", ""]
    rows = []
    for (market, bucket), g in mids.groupby(["market", mids["gap"].map(gap_bucket)]):
        rows.append([market, bucket, f"{len(g):,}", pct(g["key"].mean(), 0), pct(g["break_even"].median()),
                     f"{((g['until'] - g['since']).dt.total_seconds() / 3600).median():.1f}"])
    out += [table(rows, ["Market", "Gap (points)", "Pairs", "Spans a key number", "Median break-even",
                         "Median hours open"]), "", "Scored once, after the tables above:", ""]
    rows = []
    for label, g in (("All pairs", mids), ("Spanning a key number", mids[mids["key"]]),
                     ("Not spanning one", mids[~mids["key"]])):
        if g.empty:
            continue
        rows.append([label, f"{len(g):,}", pct(g["landed"].mean()), pct(g["break_even"].mean()),
                     spct(g["return"].mean()), ci(cluster_ci(g, "return")),
                     f"{g['close_value'].notna().sum():,}", spct(g["close_value"].mean()),
                     ci(cluster_ci(g, "close_value"))])
    out += [table(rows, ["Pairs", "n", "Landed", "Mean break-even", "Return per unit", "95%",
                         "Scorable at the close", "Value at the sharp same-line close", "95%"]), ""]
    sel = mids[mids["engine_value"].fillna(-1) > 0]
    out += [f"Engine-selected pairs (the frozen engine's value of the pair above 0 at the decision time): {len(sel)} "
            f"in {sel['fixture_id'].nunique()} games.", ""]
    if len(sel):
        out += [table([[r["market"], f"{r['h']} h", f"{BOOK_LABELS[r['book_a']]} / {BOOK_LABELS[r['book_b']]}",
                        f"{r['gap']:g}", "yes" if r["key"] else "no", pct(r["break_even"]),
                        spct(r["engine_value"] / 2), spct(r["close_value"]), "landed" if r["landed"] else "no",
                        spct(r["return"])]
                       for _, r in sel.iterrows()],
                      ["Market", "At", "Books (side 1 / side 2)", "Gap", "Key number", "Break-even",
                       "Engine value", "Value at close", "Result", "Return"]), ""]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=None, help="first N games only (development)")
    args = ap.parse_args(argv)
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    from marketscope_research.lake import store
    con = store.connect()
    manifest = con.execute("SELECT fixture_id, event_id, kickoff FROM manifest").df()
    manifest["kickoff"] = pd.to_datetime(manifest["kickoff"], utc=True)
    with connect(dsn) as conn:
        history = _frame(conn, """
            SELECT season, nflverse_close_home_spread::float8 AS home_line, nflverse_close_total::float8 AS total,
                   (home_score - away_score)::float8 AS margin, (home_score + away_score)::float8 AS points
            FROM nfl_games WHERE season BETWEEN 2016 AND 2025 AND home_score IS NOT NULL
              AND nflverse_close_home_spread IS NOT NULL AND nflverse_close_total IS NOT NULL""")
        results = _frame(conn, """
            SELECT event_id::text AS event_id, (home_score - away_score)::float8 AS margin,
                   (home_score + away_score)::float8 AS total
            FROM nfl_games WHERE season = 2026 AND game_type = 'REG' AND home_score IS NOT NULL
              AND event_id = ANY(%s::uuid[])""", (list(manifest["event_id"].dropna()),))
        obs = _frame(conn, """
            SELECT event_id::text, bookmaker_key, market_type::text, selection::text, point::float8 AS point,
                   american_price, observed_at
            FROM odds_observations WHERE source = 'the-odds-api' AND event_id = ANY(%s::uuid[])
              AND bookmaker_key IN ('draftkings', 'fanduel', 'hardrockbet')""", (list(results["event_id"]),))
    obs["observed_at"] = pd.to_datetime(obs["observed_at"], utc=True)
    engine = fv.load_engine(history, v3=True)
    manifest = manifest[manifest["event_id"].isin(results["event_id"])].sort_values("kickoff")
    if args.limit:
        manifest = manifest.head(args.limit)
    results = results.merge(manifest[["fixture_id", "event_id"]], on="event_id")

    holds, margins, locks, mids = [], [], [], []
    for f in manifest.itertuples():
        lad = con.execute("SELECT * FROM ladder WHERE fixture_id = ? AND market_type IN ('spreads', 'totals', "
                          "'moneyline')", [f.fixture_id]).df()
        lad["created_at"] = pd.to_datetime(lad["created_at"], utc=True)
        h, mg, lk, md = scan_fixture(f.fixture_id, lad, f.kickoff, engine)
        holds += h
        margins += mg
        locks += lk
        mids += md
    holds, margins, locks = pd.DataFrame(holds), pd.DataFrame(margins), pd.DataFrame(locks)
    mids = dedupe_middles(pd.DataFrame(mids))

    if len(locks):  # Addendum S: did our collector see both prices while they stood?
        ev = manifest.set_index("fixture_id")["event_id"]
        legs = []
        for k, r in locks.iterrows():
            side1, side2 = {"spreads": ("home", "away"), "totals": ("over", "under"),
                            "moneyline": ("home", "away")}[r["market"]]
            for book, side, price, since, until in ((r["book1"], side1, r["price1"], r["since1"], r["until1"]),
                                                    (r["book2"], side2, r["price2"], r["since2"], r["until2"])):
                legs.append({"lock": k, "event_id": ev[r["fixture_id"]], "book": book, "market": r["market"],
                             "side": side, "line": r["point"], "price": price, "since": since, "until": until})
        legs = pd.DataFrame(legs)
        legs["seen"] = cm.corroborated(legs, obs)
        locks["corroborated"] = legs.groupby("lock")["seen"].agg(
            lambda s: pd.NA if s.isna().any() else bool(s.all()))
    if len(mids):
        mids = grade_middles(mids, results)

    sha, _ = provenance.git_state()
    Path(args.out).write_text(render(holds, margins, locks, mids, len(manifest),
                                     str(manifest["kickoff"].min().date()), str(manifest["kickoff"].max().date()),
                                     sha[:7] if sha else "?"))
    provenance.write_run_record(args.out, provenance.run_record(
        "ms074-middles", inputs=[{"lake": "research lake 2026", "games": len(manifest)}],
        extra={"locks": len(locks), "middles": len(mids)}, variants_tested=0))
    print(f"{len(manifest)} games, {len(locks)} lock-times, {len(mids)} middle pairs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
