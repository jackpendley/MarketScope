"""MS-094: crossed prices and Pinnacle leans at every Arizona book, 2026 (research/PREREGISTRATION.md
Addendum AC). Reads the research lake (core and `arizona` add-on) and the database read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_arizona_value --phase discovery \
        --out reports/arizona-value-discovery.md

Analysis of value at the sharp books' close; not betting advice. Reports carry summaries, never prices.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import arizona_value as av
from . import cross_market as cm
from . import evaluation as evl
from . import provenance, quant, results
from .data import _frame, connect
from .lake import addons, store
from .run_football_studies import table

# Addendum AC's merge time on `main`: the confirmation's forward-only subset starts here.
REGISTERED_AT = pd.Timestamp("2026-12-22T00:39:12Z")
NEEDED = {"AC-1": 29, "AC-2": 87}
THRESHOLDS = (0.0, 0.02, 0.03)
NAMES = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "caesars": "Caesars",
         "hardrockbet": "Hard Rock", "bet365": "bet365", "fanatics": "Fanatics", "thescore": "theScore",
         "betrivers": "BetRivers", "ballybet": "Bally Bet", "desertdiamond": "Desert Diamond", "betfred": "Betfred",
         "kalshi": "Kalshi", "prophetx": "ProphetX"}
# Our collector's keys for the books it also records (corroboration).
OBSERVED = {"draftkings": ("draftkings",), "fanduel": ("fanduel",), "betmgm": ("betmgm",),
            "hardrockbet": ("hardrockbet", "hardrockbet_az"), "thescore": ("espnbet",), "betrivers": ("betrivers",),
            "ballybet": ("ballybet",)}
SNAPSHOT_WINDOW = pd.Timedelta(hours=3)


def study_fixture(job: tuple[str, pd.Timestamp]) -> dict:
    fixture, kickoff = job
    con = store.connect()
    books = av.BOOKS + av.EXCHANGES + av.SHARP
    lad = con.execute(f"SELECT * FROM ladder_all WHERE fixture_id = ? AND book IN ({','.join('?' * len(books))})",
                      [fixture, *books]).df()
    lad["created_at"] = pd.to_datetime(lad["created_at"], utc=True)
    c = av.Board(cm.book_candidates(lad))
    out: dict = {}
    out["AC-1"], out["errors"] = av.crossed(c, kickoff)
    for e in THRESHOLDS:
        out[f"edge {e:.0%}"] = av.crossed(c, kickoff, e)[0]
    out["added only"] = av.crossed(c, kickoff, books=av.ADDED_BOOKS)[0]
    out["old only"] = av.crossed(c, kickoff, books=av.OLD_BOOKS)[0]
    out["with exchanges"] = av.crossed(c, kickoff, books=av.BOOKS + av.EXCHANGES)[0]
    out["AC-2"] = av.leans(c, kickoff)
    out["AC-2 with exchanges"] = av.leans(c, kickoff, av.BOOKS + av.EXCHANGES)
    out["kaunitz"], out["kaunitz_checked"] = av.kaunitz(c, kickoff)
    out["holds"] = av.holds(c, kickoff)
    out["holds old"] = av.holds(c, kickoff, av.OLD_BOOKS)
    return {"fixture": fixture, "kickoff": kickoff, **out}


def frame(runs: list[dict], key: str) -> pd.DataFrame:
    return pd.DataFrame([{**r, "event_id": x["fixture"], "kickoff": x["kickoff"]} for x in runs for r in x[key]])


def pct(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{100 * b.value:+.2f}% ({100 * b.low:+.2f} to {100 * b.high:+.2f})"


def boot(d: pd.DataFrame, cluster: str = "event_id") -> evl.Boot | None:
    d = d.dropna(subset=["value"]) if len(d) else d
    return evl.mean_bootstrap(d, "value", cluster) if len(d) and d[cluster].nunique() > 1 else None


def summary_row(label: str, d: pd.DataFrame) -> list:
    if not len(d):
        return [label, 0, 0, "–", "–"]
    k = d.dropna(subset=["value"])
    return [label, len(k), k["event_id"].nunique(), f"{100 * k['value_d'].mean():+.2f}%", pct(boot(d))]


def seen(d: pd.DataFrame, obs: pd.DataFrame, events: pd.Series) -> pd.Series:
    """Did our own collector record the same book, line and price within 3 hours of the decision?
    NA where it doesn't record the book or has no snapshot of it then."""
    out = pd.Series(pd.NA, index=d.index, dtype="boolean")
    for i, r in d.iterrows():
        keys = OBSERVED.get(r["book"])
        if keys is None:
            continue
        o = obs[(obs["event_id"] == events.get(r["event_id"])) & obs["bookmaker_key"].isin(keys)
                & (obs["market_type"] == cm.OBS_MARKET[r["market"]]) & (obs["selection"] == r["side"].upper())
                & ((obs["observed_at"] - r["decided_at"]).abs() <= SNAPSHOT_WINDOW)]
        if not len(o):
            continue
        point = -r["line"] if r["side"] == "away" else r["line"]
        same = o["american_price"] == r["price"]
        out[i] = bool((same if r["market"] == "moneyline" else same & (o["point"] == point)).any())
    return out


def price_check(d: pd.DataFrame, obs: pd.DataFrame, events: pd.Series) -> pd.DataFrame:
    """Post hoc: our collector's first snapshot of the same book and side while the lake says the price stood
    (within 3 hours of the decision). `same` = same line and price; `value` = what the collector's price was
    worth at the decision's fair price, where its line was the same."""
    rows = []
    for r in d.itertuples():
        o = obs[(obs["event_id"] == events.get(r.event_id)) & obs["bookmaker_key"].isin(OBSERVED.get(r.book, ()))
                & (obs["market_type"] == cm.OBS_MARKET[r.market]) & (obs["selection"] == r.side.upper())
                & (obs["observed_at"] >= r.since) & (obs["observed_at"] < r.until)
                & ((obs["observed_at"] - r.decided_at).abs() <= SNAPSHOT_WINDOW)]
        if not len(o):
            continue
        q = o.sort_values("observed_at").iloc[0]
        line = r.market == "moneyline" or q["point"] == (-r.line if r.side == "away" else r.line)
        a = q["american_price"]
        decimal = 1 + (a / 100 if a > 0 else 100 / -a)
        rows.append({"same": bool(line and a == r.price), "line": bool(line),
                     "value": r.p_fair * decimal - 1 if line else np.nan})
    return pd.DataFrame(rows, columns=["same", "line", "value"])


def settle(d: pd.DataFrame, scores: pd.DataFrame, events: pd.Series) -> pd.Series:
    """Actual return per unit (a push returns 0); NaN until the game is final."""
    s = scores.set_index("event_id")
    out = []
    for r in d.itertuples():
        e = events.get(r.event_id)
        if e not in s.index or pd.isna(s.at[e, "margin"]):
            out.append(np.nan)
            continue
        m, p = s.at[e, "margin"], s.at[e, "points"]
        x = {"home": m + r.line, "away": -(m + r.line), "over": p - r.line, "under": r.line - p}[r.side]
        out.append(r.net - 1 if x > 0 else 0.0 if x == 0 else -1.0)
    return pd.Series(out, index=d.index)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["discovery", "confirmation"], default="discovery")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    dsn = os.environ.get("STUDY_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set STUDY_DATABASE_URL (read-only use).")
    con = store.connect()
    man = con.execute("SELECT fixture_id, event_id, kickoff FROM manifest").df()
    man["kickoff"] = pd.to_datetime(man["kickoff"], utc=True)
    with connect(dsn) as conn:
        games = _frame(conn, """
            SELECT event_id::text, week, game_type, (home_score - away_score)::float8 AS margin,
                   (home_score + away_score)::float8 AS points
            FROM nfl_games WHERE season = 2026 AND event_id IS NOT NULL""")
        obs = _frame(conn, """
            SELECT event_id::text, bookmaker_key, market_type::text, selection::text, point::float8 AS point,
                   american_price, observed_at
            FROM odds_observations WHERE source = 'the-odds-api' AND NOT is_live AND event_id = ANY(%s::uuid[])""",
                     (list(man["event_id"].dropna()),))
    obs["observed_at"] = pd.to_datetime(obs["observed_at"], utc=True)
    man = man.merge(games[["event_id", "week", "game_type"]], on="event_id", how="left")
    unlinked = int(man["week"].isna().sum())
    early = (man["week"] <= 9) & (man["game_type"] == "REG")
    if args.phase == "confirmation" and not (games["game_type"].eq("SB") & games["margin"].notna()).any():
        raise SystemExit("Confirmation runs once, after the last game (Addendum AC).")
    man = man[early if args.phase == "discovery" else man["week"].notna() & ~early]
    have = set(addons.read_manifest("arizona")["fixture_id"])
    man = man[man["fixture_id"].isin(have)].sort_values("kickoff")
    events = man.set_index("fixture_id")["event_id"]
    week = man.set_index("fixture_id")["week"]

    with ProcessPoolExecutor(5) as ex:
        runs = list(ex.map(study_fixture, list(man[["fixture_id", "kickoff"]].itertuples(index=False, name=None))))

    verdicts, parts, record = {}, [], {}
    for key, title in (("AC-1", "crossed prices"), ("AC-2", "Pinnacle leans")):
        d = frame(runs, key)
        d["week"] = d["event_id"].map(week)
        b, w = boot(d), boot(d, "week")
        k = d.dropna(subset=["value"])
        forward = boot(d[d["kickoff"] > REGISTERED_AT])
        if b is None or len(k) < NEEDED[key]:
            verdict = f"inconclusive: {len(k)} positions, fewer than the {NEEDED[key]} it needs"
        elif args.phase == "discovery":
            verdict = "**passes discovery**" if b.low > 0 else (
                "**fails discovery** (the interval lies below 0)" if b.high < 0 else "**fails discovery**")
        else:
            verdict = "**claim**" if b.low > 0 and forward is not None and forward.value > 0 else "no claim"
        verdicts[key] = verdict
        d["seen"], d["realized"] = seen(d, obs, events), settle(d, games, events)
        real = boot(d.assign(value=d["realized"]))
        check = d[d["seen"].notna()]
        rows = [summary_row("**All (registered)**", d)]
        rows += [summary_row(m, x) for m, x in d.groupby("market")]
        rows += [summary_row(NAMES[x], y) for x, y in d.groupby("book")]
        if key == "AC-1":
            rows += [summary_row(f"{h} h before", d[d["h"] == h]) for h in av.HORIZONS]
            rows += [summary_row(f"Minimum value {e:.0%}", frame(runs, f"edge {e:.0%}")) for e in THRESHOLDS]
            rows += [summary_row("The added books alone", frame(runs, "added only")),
                     summary_row("The four old books alone", frame(runs, "old only")),
                     summary_row("Without Betfred (post hoc)", d[d["book"] != "betfred"]),
                     summary_row("With Kalshi and ProphetX (no size check)", frame(runs, "with exchanges"))]
        else:
            rows += [summary_row("Value above 0 at the decision", d[d["value_d"] > 0]),
                     summary_row("Value 0 or below", d[d["value_d"] <= 0]),
                     summary_row("With Kalshi and ProphetX (no size check)", frame(runs, "AC-2 with exchanges"))]
        rows += [summary_row("Our collector saw the same price", d[d["seen"].fillna(False).astype(bool)])]
        pc = price_check(d, obs, events)
        worth = int((pc["value"] >= av.MIN_EDGE).sum())
        stood = (d["until"] - d["decided_at"]).dt.total_seconds() / 3600
        age = (d["decided_at"] - d["since"]).dt.total_seconds() / 3600
        sd = float(k["value"].sub(k["value_d"]).std()) if len(k) > 2 else float("nan")
        parts += [f"## {key}: {title}", "",
                  f"**Result:** {verdict}. Mean value at the close {pct(b)} over {len(k)} positions in "
                  f"{k['event_id'].nunique()} games.", "",
                  table(rows, ["Positions", "Count", "Games", "Value at the decision", "Value at the close (95%)"]), "",
                  f"- **Weeks resampled instead of games:** {pct(w)}.",
                  f"- **Left out:** {len(d) - len(k)} positions whose line no sharp book quoted at the close"
                  + (f"; {sum(x['errors'] for x in runs)} prices worth more than 10%, treated as errors." if key == "AC-1"
                     else "."),
                  f"- **Our own collector:** it could check {len(check)} positions and saw the same line and price in "
                  f"{int(check['seen'].sum())}.",
                  f"- **Were the prices real? (post hoc)** {len(pc)} positions have one of our snapshots taken while the "
                  f"lake says the price stood. {int(pc['same'].sum())} show the same line and price, "
                  f"{int((~pc['line']).sum())} a different line, {int((pc['line'] & ~pc['same']).sum())} the same line at "
                  f"another price"
                  + (f". At our recorded prices, {worth} of the {len(pc)} would have qualified." if key == "AC-1" else "."),
                  f"- **How long prices stood:** median {stood.median():.1f} hours after the decision (middle half "
                  f"{stood.quantile(.25):.1f} to {stood.quantile(.75):.1f}); median age at the decision "
                  f"{age.median():.1f} hours.",
                  f"- **Actual results, never a claim:** {pct(real)} per unit.",
                  f"- **Noise found:** {100 * sd:.1f}% per position from decision to close.", ""]
        if args.phase == "confirmation":
            parts += [f"- **Games after registration only:** {pct(forward)}.", ""]
        if b is not None:
            card = key if args.phase == "discovery" else f"{key}-confirmation"
            did = addons.dataset_id("arizona")
            results.record_result(card, b.value, b.low, b.high, positions=b.n, games=b.clusters,
                                  weeks=w.clusters if w else None, dataset=did, report=args.out)
            record[key] = {"value": b.value, "low": b.low, "high": b.high, "p": b.p, "n": b.n, "games": b.clusters,
                           "verdict": verdict.replace("*", "")}
            if args.phase == "confirmation":
                evl.record_family(f"MS-094 {key}", study="MS-094", primary=title, addendum="AC", p=b.p, value=b.value,
                                  low=b.low, high=b.high, claimed="claim" in verdict and "no" not in verdict,
                                  report=args.out, games=b.clusters, weeks=w.clusters if w else None)

    kau = [r for x in runs for r in x["kaunitz"]]
    checked = sum(x["kaunitz_checked"] for x in runs)
    hold, old = frame(runs, "holds"), frame(runs, "holds old")
    hold_rows = [[m, len(x), f"{100 * x['hold'].median():.2f}%", f"{100 * old[old['market'] == m]['hold'].median():.2f}%",
                  f"{100 * (x['hold'] < 0).mean():.2f}%"] for m, x in hold.groupby("market")]
    tease = [[f"−{o}", f"{100 * np.sqrt(o / (o + 100)):.1f}%"] for o in (110, 120, 125, 130, 135)]
    reading = [] if args.phase == "confirmation" else [
        "## How to read this", "",
        "AC-1 met its registered rule, and that is not yet evidence of a usable edge. A price missing from our own "
        "snapshots, taken while the lake says it stood, points to an error in the history feed. Such an error looks "
        "like value at the decision and again at the close. That is what undid MS-054 B. The next step is the same "
        "rule on prices we collect ourselves, before kickoff.", "",
        "Betfred supplies the largest share of AC-1 positions, and sources disagree on whether it still operates in "
        "Arizona.", ""]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    commit, dirty = provenance.git_state()
    head = [f"# Crossed prices and Pinnacle leans at Arizona books: {args.phase} (MS-094)", "",
            f"_Generated {now} · commit `{commit[:7]}`{' (uncommitted changes)' if dirty else ''} · reproduce with "
            f"`marketscope_research.run_arizona_value --phase {args.phase}`._", "",
            "Pre-registered in `research/PREREGISTRATION.md`, Addendum AC, merged before this code. Values are per unit "
            "decided, against the mean Shin no-vig price of Pinnacle, Circa and Bookmaker at the same exact line just "
            "before kickoff. Intervals: 5,000 game bootstrap resamples, seed 2026. **Analysis, not betting advice.**", "",
            f"**Sample:** {len(man)} games, {man['kickoff'].min():%Y-%m-%d} to {man['kickoff'].max():%Y-%m-%d}"
            + (f"; {unlinked} lake games without a schedule link left out" if unlinked else "") + ".", "",
            *evl.seen_first(args.phase, "main")]
    tail = ["## Descriptive (no claim possible)", "",
            f"**AC-D1, the published soccer rule:** {len(kau)} bets from {checked} moneyline sides checked.", "",
            "**AC-D2, Wong teasers:** the leg win rate a two-leg, 6-point teaser needs at each price. The backtest's "
            "legs won 75.7% (72.5% to 78.9%).", "", table(tease, ["Teaser price", "Leg win rate to break even"]), "",
            "**AC-D3, margin left** after the best price on each side of the same line:", "",
            table(hold_rows, ["Market", "Line-times", "All twelve books", "Four old books", "Below 0"]), "",
            "## What this can't see", "",
            "Stake limits, refused bets and limited accounts; whether a book's feed was slower than its app.", ""]
    Path(args.out).write_text("\n".join(head + reading + parts + tail))
    rec = provenance.run_record(
        "MS-094 crossed prices and Pinnacle leans",
        [provenance.lake_dataset(man["fixture_id"]), {"kind": "lake add-on", "dataset_id": addons.dataset_id("arizona")},
         {"kind": "db", "table": "odds_observations (the-odds-api)", "rows": len(obs)}], [], [], {"phase": args.phase})
    provenance.write_run_record(args.out, {**rec, "results": record})
    for k, v in verdicts.items():
        print(k, v, record.get(k))


if __name__ == "__main__":
    main()
