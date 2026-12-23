"""MS-121 prices after injury news, 2020-24 (research/PREREGISTRATION.md Addendum AN). Read-only, runs once.

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.value_history
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_injury_lag --out reports/injury-lag.md

2025 is sealed. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import early_lines as el
from . import evaluation as evl
from . import good_prices as gp
from . import injury_lag as il
from . import player_data as data
from . import provenance
from .data import _frame, connect
from .lake import theoddsapi as api
from .run_early_lines import HEAD, row, verdict
from .run_early_totals import table
from .run_good_prices import READ, history_before, load_games
from .run_props_v2 import BOOKS, boot

REPO = Path(__file__).resolve().parents[3]
VALUES = Path(os.environ.get("VALUE_HISTORY", REPO / "fixtures/model/local/value_history.parquet"))
RECORD = api.root_dir() / "studies" / "injury-lag.json"
SEASONS = (2020, 2021, 2022, 2023, 2024)
TESTS = {"AN-1": "A US price at least 1% better than Pinnacle's within 6 hours", "AN-2": "The best US spread at the first look after the news"}


def study_season(job: tuple) -> dict:
    season, games, ev = job
    kickoff = games.set_index("game_id")["kickoff"]
    d = api.load("main", [season], columns=READ)
    d = d[d["game_id"].astype(str).isin(set(ev["game_id"]))]
    ids = d["game_id"].astype(str)
    lead = ids.map(kickoff) - d["at"]
    first, last = ev.groupby("game_id")["T"].min() - pd.Timedelta(hours=7), ev.groupby("game_id")["T"].max() + pd.Timedelta(hours=7)
    near = (d["at"] >= ids.map(first)) & (d["at"] <= ids.map(last)) & (lead > pd.Timedelta(0))
    ends = (d["book"].astype(str) == "pinnacle") & (lead > pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=2))
    q = gp.quotes(d[near | ends])
    conv = gp.Converter(history_before(games, season))
    r = gp.with_pinnacle(q, conv)
    c = q[(q["book"] == "pinnacle") & (q["game_id"].map(kickoff) - q["at"] <= pd.Timedelta(hours=2))].sort_values("at", kind="stable").drop_duplicates(el.ON, keep="last")
    close = c.assign(p_close=gp.fair(c["d1"], c["d2"])).dropna(subset=["p_close"])[[*el.ON, "point", "p_close"]].rename(columns={"point": "close"})
    scores = games.set_index("game_id")[["margin", "points"]]
    done = {}
    for name, b in (("AN-1", il.lagging(r, ev, kickoff)), ("AN-2", il.at_once(r, ev, kickoff))):
        b = b.drop(columns=[x for x in ("p", "p_close") if x in b])
        done[name] = el.settle(b, close, scores, conv).assign(season=season)
    return {**done, "response": il.response(q, ev, kickoff)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("the test has already been run once (Addendum AN)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, 2003, SEASONS[-1])
        home = _frame(conn, "SELECT game_id, home_team FROM nfl_games WHERE season BETWEEN %s AND %s", (SEASONS[0], SEASONS[-1])).set_index("game_id")["home_team"]
    kickoff = games[games["season"].isin(SEASONS)].set_index("game_id")["kickoff"]
    values = pd.read_parquet(VALUES)
    news = il.newly_missing(values, data.read("injuries", SEASONS), kickoff)
    if not set(news["team"]) <= set(home):
        raise RuntimeError(f"team codes differ: {sorted(set(news['team']) - set(home))}")
    ev = il.events(news, home)
    with ProcessPoolExecutor(5) as pool:
        parts = list(pool.map(study_season, [(s, games, ev[ev["game_id"].str[:4] == str(s)]) for s in SEASONS]))
    got = {k: pd.concat([p[k] for p in parts], ignore_index=True).dropna(subset=["value"]) for k in TESTS}
    move = pd.concat([p["response"] for p in parts], ignore_index=True)
    tests = {k: boot(x, "value") for k, x in got.items()}
    holm = evl.holm({k: b.p if b else 1.0 for k, b in tests.items()})
    verdicts = {k: verdict(got[k], tests[k], holm[k]) for k in TESTS}
    commit, _ = provenance.git_state(REPO)
    L = ["# Prices after injury news, 2020–24 (MS-121)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_injury_lag`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AN, before any of these prices was compared with a report's time. "
         "Every bet is against the team that lost a player. Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", *HEAD[1:], "Verdict"], [[f"{k}: {n}", *row("", got[k])[1:], f"**{verdicts[k]}**"] for k, n in TESTS.items()]), "",
         f"{len(ev)} pieces of news in {ev['game_id'].nunique()} games: {(ev['source'] == 'report').sum()} from injury reports and {(ev['source'] == 'inactives').sum()} at the inactives.", ""]
    for k, n in TESTS.items():
        x = got[k]
        cuts = [("**All (registered)**", x), *[({"report": "Injury reports", "inactives": "Inactives"}[s], g) for s, g in x.groupby("source")],
                ("Players worth at least 1 point", x[x["worth"] >= 1]), ("Players worth at least 2 points", x[x["worth"] >= 2]), ("Quarterbacks", x[x["qb"]]), ("Everyone else", x[~x["qb"]]),
                *[(str(s), g) for s, g in x.groupby("season")], *[({"spreads": "Spreads", "h2h": "Moneylines"}[m], g) for m, g in x.groupby("market")],
                *[(BOOKS.get(b, {"pointsbetus": "PointsBet", "barstool": "Barstool"}.get(b, b)), g) for b, g in x.groupby("book")]]
        L += [f"## {k} in parts (never claimed)", "", table(HEAD, [row(a, g) for a, g in cuts]), ""]
    who = move.groupby(["source", "minutes", "who"])["move"].agg(["mean", "size"]).unstack("who")
    L += ["## How fast the spread moves", "", "Average points toward the helped team, from the last look before the news. A negative time is before it: a negative number there means the line had already been moving that way.", "",
          table(["News", "Minutes after", "Events", "Pinnacle", "US books (median)"],
                [[{"report": "Injury reports", "inactives": "Inactives"}[s], m, int(r[("size", "Pinnacle")]) if not np.isnan(r[("size", "Pinnacle")]) else 0,
                  f"{r[('mean', 'Pinnacle')]:+.2f}", f"{r[('mean', 'US books')]:+.2f}"] for (s, m), r in who.iterrows()]), "",
          "## What this can't see", "", "News that broke on social media before the report, limits, and refused bets. A report's time is its last edit.", "",
          "_Injury reports: nflverse (CC-BY 4.0). Player values derived from FTN Data via nflverse (CC-BY-SA 4.0)._", ""]
    args.out.write_text("\n".join(L))
    record = {k: {**(b.__dict__ if b else {}), "holm": bool(holm[k]), "verdict": verdicts[k], "bets": len(got[k])} for k, b in tests.items()}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms121-injury-lag", inputs=[{"table": "nfl_games", "rows": len(games)}, {"table": "value_history", "rows": len(values)}, {"table": "events", "rows": len(ev)}], extra=record))
    print("\n".join(L[:14]))


if __name__ == "__main__":
    main()
