"""MS-175: the side Pinnacle has moved toward by noon on game day (research/PREREGISTRATION.md Addendum BN). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_pinnacle_leans --out reports/pinnacle-leans.md    # 2020-24, once

Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import good_prices as gp
from . import pinnacle_leans as pl
from . import provenance
from . import run_good_prices as rg
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_next_tests import once
from .small_markets import MINE

SEASONS = (2020, 2021, 2022, 2023, 2024)
RECORD = rg.LOCAL / "pinnacle-leans.json"
WORKERS = 3
MARKET = {"spreads": "Spreads", "totals": "Totals", "h2h": "Moneylines"}


def season(job: tuple[int, pd.DataFrame]) -> dict:
    year, games = job
    kickoff = games[games["season"] == year].set_index("game_id")["kickoff"].dt.as_unit("ns")
    times = pl.read_times(kickoff)
    d = api.load("main", [year], columns=rg.READ)
    d = d[d["book"].astype(str).isin({"pinnacle", *MINE, *pl.RETAIL})]
    q = gp.quotes(d)
    q = q[q["at"] < q["game_id"].map(kickoff)]
    conv = gp.Converter(rg.history_before(games, year))
    s, looks, errors = pl.sides(q, times["ask"], conv)
    # Pinnacle's own price at the exact line 15 minutes before kickoff, as in good_prices.settle's other callers.
    x = api.load("extra", [year], columns=rg.READ)
    if len(x):
        lead = x["game_id"].astype(str).map(kickoff) - x["at"]
        x = x[(x["book"].astype(str) == "pinnacle") & x["market"].isin(list(gp.ALTERNATE)) & (lead <= pd.Timedelta(hours=1))]
    pin = q[q["book"] == "pinnacle"]
    main = pin[(pin["game_id"].map(kickoff) - pin["at"]).between(pd.Timedelta(minutes=15), pd.Timedelta(minutes=35))]
    exact = pd.concat([gp.quotes(x) if len(x) else q.iloc[:0], main.sort_values("at").drop_duplicates(pl.ON, keep="last")], ignore_index=True)
    s = gp.settle(s, pin, exact, kickoff, conv).assign(season=year)
    s["early"] = s["game_id"].map(times["early"])
    return {"sides": s, "looks": looks.assign(season=year), "errors": errors, "games": len(kickoff)}


def cuts(s: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    lean = s[s["leaned"]]
    d = lean[lean["steady"]]
    size = d["move"].abs()
    out = [("**All steady leans (BN-1)**", d), ("4 or more books followed", d[d["followed"] >= pl.FOLLOWED]), ("Fewer than 4 followed", d[d["followed"] < pl.FOLLOWED]),
           ("Best price beats Pinnacle's fair price at noon", d[d["value"] > 0]), ("Best price doesn't", d[d["value"] <= 0])]
    out += [(MARKET[m], d[d["market"] == m]) for m in MARKET]
    out += [("Moneylines from −200 to +200", d[(d["market"] == "h2h") & d["decimal"].between(gp.LEAST - 1e-6, gp.MOST + 1e-6)])]
    out += [(str(y), d[d["season"] == y]) for y in sorted(d["season"].unique())]
    out += [("Moved under 1.5 points", d[size < 0.015]), ("Moved 1.5 to 3 points", d[(size >= 0.015) & (size < 0.03)]), ("Moved 3 points or more", d[size >= 0.03]),
            ("Games read before noon", d[d["early"]]), ("Leans that had flipped", lean[~lean["steady"]]),
            ("The other side of each steady lean", s[s["steady"] & ~s["leaned"]])]
    return out


def verdict(s: pd.DataFrame) -> dict:
    d = s[s["leaned"] & s["steady"]]
    b = rg.interval(d, "converted")
    return {"passes": bool(b and b.low > 0), "bets": len(d), "valued": int(d["converted"].notna().sum()), "games": int(d["game_id"].nunique()),
            "value": b.__dict__ if b else None}


def report(s: pd.DataFrame, looks: pd.DataFrame, v: dict, counts: dict, commit: str, now: str) -> str:
    rows = []
    for label, d in cuts(s):
        b = rg.interval(d, "converted")
        rows.append([label, f"{len(d):,}", f"{100 * d['value'].mean():+.2f}%" if len(d) else "–", rg.show(b), rg.show(rg.interval(d, "exact")), rg.show(rg.interval(d, "result"))])
    deal = []
    for label, col in (("Value at the last pregame price", "converted"), ("Actual profit", "result")):
        true, mean, low, high, n = pl.dealt(s, col)
        deal.append([label, f"{n:,}", f"{100 * true:+.2f}%", f"{100 * mean:+.2f}% ({100 * low:+.2f} to {100 * high:+.2f})"])
    main = s[s["leaned"] & s["steady"]]
    return "\n".join(["# The side Pinnacle has moved toward by noon, 2020–24 (MS-175)", "",
        f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_pinnacle_leans`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BN, committed before the code. At noon Eastern on game day, take the side Pinnacle has moved toward since its first price in our files, "
        "if that side never flipped, at the best price among DraftKings, FanDuel, BetMGM, Caesars and Hard Rock. Values are expected profit per unit at Pinnacle's no-vig last pregame price; "
        "95% intervals, resampling games. The first stored price is not the opening line, and the last pregame price is not the closing line. **Analysis, not betting advice.**", "",
        f"**BN-1, steady leans in all three markets: {rg.show(rg.interval(main, 'converted'))} per unit on {v['valued']:,} prices in {v['games']:,} games. {'It passes.' if v['passes'] else 'Not proven.'}** "
        f"Actual profit: {rg.show(rg.interval(main, 'result'))}.", "",
        table(["Steady leans", "Count", "Value at noon", "Value at the last pregame price", "At the exact line, 15 minutes before", "Actual profit"], rows), "",
        "Only the bold row is a test. The rest is shown beside it and never claimed. A lean's size is in percentage points of chance at Pinnacle's noon line.", "",
        "## Counts", "",
        f"- **Games:** {counts['games']:,}, of which {counts['usable']:,} have a usable Pinnacle look at their reading time. {counts['early']} were read 2 hours before kickoff because they start at or before noon.",
        f"- **Games and markets looked at:** {len(looks):,}. {int((looks['move'] == 0).sum()):,} had no move, {int((looks['move'] != 0).sum()):,} a lean, {int(looks['steady'].sum()):,} of them steady.",
        f"- **Steady leans without a usable price at the five books:** {counts['unpriced']:,}. **Without a last pregame price:** {v['bets'] - v['valued']:,}.",
        f"- **Left out as errors** (worth more than 10% at noon)**:** {counts['errors']:,}.",
        f"- **How far back the first stored price is:** a median of {(looks['at'] - looks['first_at']).median() / pd.Timedelta(days=1):.1f} days before the noon look.",
        "- **Circa agreeing:** not tested. The files have no Circa price for these seasons.", "",
        "## Lean directions dealt to the wrong games", "",
        "Each steady lean's direction is given to another game of the same market and season, 1,000 times. That should show only what betting costs.", "",
        table(["Measure", "Games and markets", "True leans", "Dealt leans, mean and 95% range"], deal), "",
        "_Closing lines and scores for the conversion and results: nflverse (CC-BY 4.0)._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    once(RECORD, args.out, ap)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = rg.load_games(conn, 2003, SEASONS[-1])
    with ProcessPoolExecutor(WORKERS, mp_context=mp.get_context("spawn")) as pool:
        got = list(pool.map(season, [(y, games) for y in SEASONS]))
    s = pd.concat([g["sides"] for g in got], ignore_index=True)
    s["result"] = gp.result(s, games.set_index("game_id")[["margin", "points"]])
    looks = pd.concat([g["looks"] for g in got], ignore_index=True)
    v = verdict(s)
    counts = {"games": sum(g["games"] for g in got), "usable": looks["game_id"].nunique(), "early": int(s.drop_duplicates("game_id")["early"].sum()),
              "errors": sum(g["errors"] for g in got), "unpriced": int(looks["steady"].sum()) - v["bets"]}
    commit, now = provenance.git_state(rg.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(s, looks, v, counts, commit, now)
    args.out.write_text(out)
    RECORD.write_text(json.dumps({**v, **counts, "commit": commit, "at": now}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
