"""MS-127 smaller markets priced better than Pinnacle, 2023-24 (research/PREREGISTRATION.md Addendum AO). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_small_markets --out reports/small-markets.md

Runs once. 2025 and 2026 are sealed. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import player_data as data
from . import player_features as pf
from . import provenance
from . import small_markets as sm
from .data import _frame, connect
from .lake import theoddsapi as api
from .props_v2 import player_key
from .run_early_totals import table
from .run_props_v2 import BOOKS, boot, pct, verdict

REPO = Path(__file__).resolve().parents[3]
RECORD = api.root_dir() / "studies" / "small-markets.json"
SEASONS = (2023, 2024)
LEAST, OTHER = 0.02, (0.01, 0.03)
ENOUGH = 100
NAMES = {"longest": "Longest reception", "touchdown": "Anytime touchdown", "team": "Team totals", "half": "First half", "alternate": "Alternate game lines"}


def load(conn) -> tuple[pd.DataFrame, dict[str, str]]:
    g = _frame(conn, """SELECT game_id, season, kickoff_utc AS kickoff, home_team, away_team, home_score::float, away_score::float
                        FROM nfl_games WHERE season = ANY(%s) AND home_score IS NOT NULL""", (list(SEASONS),))
    t = _frame(conn, "SELECT abbr, odds_api_name FROM nfl_teams")
    return g.assign(kickoff=pd.to_datetime(g["kickoff"], utc=True)), dict(zip(t["abbr"], t["odds_api_name"]))


def played() -> pd.DataFrame:
    snaps = data.read("snaps", SEASONS)
    snaps["player"] = snaps["player"].map(player_key)  # the stats spell some names differently
    d = pf.played(data.read("stats", SEASONS), snaps)
    return d[["game_id", "player_id", "key"]].drop_duplicates(["game_id", "key"], keep=False)


def goes_on(d: pd.DataFrame) -> bool:
    """Addendum AO's filter for the final test."""
    by = d.groupby(d["game_id"].str[:4])["value"].mean()
    return len(d) >= ENOUGH and len(by) == len(SEASONS) and bool((by > 0).all()) and d["real"].mean() > 0


def row(label: str, d: pd.DataFrame) -> list:
    if d.empty:
        return [label, 0, "–", "–", "–"]
    return [label, len(d), f"{100 * d['claimed'].mean():+.1f}%", pct(boot(d, "real")), pct(boot(d, "value"))]


HEAD = ["Bets", "Count", "Value expected", "Profit per unit (95%)", "Value at Pinnacle's last price"]


def study(q: pd.DataFrame, actual: pd.DataFrame) -> dict:
    def take(least: float, books: tuple[str, ...] = sm.MINE) -> pd.DataFrame:
        return sm.settle(sm.better(q, least, books), q, actual)

    every = take(LEAST)
    bets = every.dropna(subset=["real"])
    main = boot(bets, "real")
    return {"bets": bets, "void": len(every) - len(bets), "main": main, "verdict": verdict(main, True),
            "on": [g for g in NAMES if goes_on(bets[bets["group"] == g])],
            "beside": {**{f"At least {100 * t:.0f}%": take(t).dropna(subset=["real"]) for t in OTHER}, "All seven US books": take(LEAST, sm.US).dropna(subset=["real"]),
                       "Without the last look": bets[bets["h"] > 0.25]}}


def report(s: dict, commit: str, now: str) -> str:
    b = s["bets"]
    year, side = b["game_id"].str[:4], b["side1"].map({True: "Over, yes or home", False: "Under, no or away"})
    L = ["# Smaller markets priced better than Pinnacle: 2023–24 (MS-127)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_small_markets`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AO, before any of these prices was compared with a result. "
         "Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", "Profit per unit (95%)", "Bets", "Verdict"], [["AO-1: all five groups", pct(s["main"]), len(b), f"**{s['verdict']}**"]]), "",
         f"{s['void']:,} more bets were void or had no result: mostly players without an offensive snap.", "",
         "## By group", "", table(HEAD, [row(f"**{n}**" + (" (goes on)" if g in s["on"] else ""), b[b["group"] == g]) for g, n in NAMES.items()]), "",
         f"A group goes on to the final test with {ENOUGH} bets, a positive mean value at Pinnacle's last price in each season, and a positive profit. "
         f"**Going on: {', '.join(NAMES[g].lower() for g in s['on']) or 'none'}.**", "",
         "## Beside it (never claimed)", "",
         table(HEAD, [*[row(f"{NAMES[g]}, {y}", x) for (g, y), x in b.groupby(["group", year])], *[row(f"{NAMES[g]}: {k.lower()}", x) for (g, k), x in b.groupby(["group", side])],
                      *[row(BOOKS.get(k, k), x) for k, x in b.groupby("book")], *[row(k, x) for k, x in s["beside"].items()]]), "",
         "## What this can't see", "", "Stake limits, which are low in these markets; refused bets; and a price that was gone minutes later.", "",
         "_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("the test has already been run once (Addendum AO)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, teams = load(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pd.concat([sm.quotes(api.load(pull, SEASONS), kickoff) for pull in ("props", "extra")], ignore_index=True)
    s = study(q, sm.results(data.plays(SEASONS), games, played(), teams))
    commit, _ = provenance.git_state(REPO)
    text = report(s, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    args.out.write_text(text)
    record = {"AO-1": {**s["main"].__dict__, "verdict": s["verdict"]}, "goes_on": s["on"]}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms127-small-markets", inputs=[
        {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api props and extra", "rows": len(q)}], extra=record))
    print("\n".join(text.splitlines()[:26]))


if __name__ == "__main__":
    main()
