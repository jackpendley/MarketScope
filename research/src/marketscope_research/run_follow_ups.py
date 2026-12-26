"""MS-132: the final test's follow-ups (research/PREREGISTRATION.md Addenda AR, AS, AU and AX). Read-only.

    (first) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_monday_totals --through 2026
    STUDY_DATABASE_URL=... python -m marketscope_research.run_follow_ups --rehearse     # opened seasons, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_follow_ups --names        # sealed seasons: names only, before the final test
    STUDY_DATABASE_URL=... python -m marketscope_research.run_follow_ups --final --out reports/follow-ups.md   # once, after the final test

Two branches, each at 97.5%: Monday totals; and the short list, then anytime touchdowns. Nothing is claimed unless AR-1 passed.
Analysis of historical prices, not betting advice; reports never carry prices.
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

from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from . import run_final_test as ft
from . import run_monday_totals as mt
from . import run_scoring_model as rs
from . import small_markets as sm
from . import touchdown_prices as td
from .data import connect
from .lake import theoddsapi as api
from .run_early_lines import load_season
from .run_early_totals import table
from .run_good_prices import history_before, load_games
from .run_props_v2 import BOOKS

RECORD = ft.RECORD.with_name("follow-ups.json")
SHORT = json.loads(Path(__file__).with_name("prop_rule.json").read_text())["short_list"]
TOTALS_RULE = json.loads(mt.RULE.read_text())
TOTALS_OPENED = mt.SEASONS
ANYTIME = "player_anytime_td"
NAMES = {"totals": "Monday totals", "short": "Player props, the short list", "anytime": "Anytime touchdowns"}
NEEDED = {"totals": 0.0, "short": ft.WORTH, "anytime": 0.0}  # what the lower limit of the value must beat


# --- the rules ----------------------------------------------------------------------------------------------------------

def short_list(q: pd.DataFrame) -> pd.DataFrame:
    """AR-1's rule with the higher cutoff, at most two bets a game."""
    b = ft.prop_bets(q, least=SHORT["least"])
    return pg.at_most(b.assign(score=b["claimed"]), SHORT["per_game"])


def anytime_bets(a: pd.DataFrame) -> pd.DataFrame:
    return sm.better(a, 0.02)


def settle_anytime(b: pd.DataFrame, a: pd.DataFrame, touchdowns: pd.DataFrame) -> pd.DataFrame:
    actual = touchdowns[["game_id", "who", "any"]].rename(columns={"any": "result"}).assign(market=ANYTIME)
    return sm.settle(b, a, actual.astype({"result": float}))


def monday_totals(got: dict[int, dict], ours: pd.Series, games: pd.DataFrame) -> pd.DataFrame:
    """AS-1 with its frozen blend."""
    scores = games.set_index("game_id")[["margin", "points"]]
    parts = [mt.bets(g, "monday", ours, history_before(games, s), scores, tuple(TOTALS_RULE["blend"]), tuple(TOTALS_RULE["books"]), TOTALS_RULE["least"]) for s, g in got.items()]
    return pd.concat(parts, ignore_index=True).dropna(subset=["value"])


def test(b: pd.DataFrame, above: float) -> dict:
    value, real = ft.mean(b.dropna(subset=["real"]), "value", ft.LEVEL), ft.mean(b, "real", ft.LEVEL)
    return {"value": value, "real": real, "passes": ft.passes(value, real, above)}


def claimed(tests: dict[str, dict], ar1: bool) -> dict[str, bool]:
    """Addendum AU: two branches behind AR-1, and anytime touchdowns behind the short list."""
    short = ar1 and tests["short"]["passes"]
    return {"totals": ar1 and tests["totals"]["passes"], "short": short, "anytime": short and tests["anytime"]["passes"]}


# --- data -----------------------------------------------------------------------------------------------------------------

def anytime_quotes(seasons: tuple[int, ...], kickoff: pd.Series, sealed: bool) -> pd.DataFrame:
    d = api.load("props", seasons, final_test=sealed)
    return sm.quotes(ft.untagged(d[d["market"] == ANYTIME]), kickoff)


def our_totals(seasons: tuple[int, ...], games: pd.DataFrame) -> tuple[pd.Series, dict[str, pd.Series]]:
    d = pd.read_parquet(mt.OURS)
    d = d[(d["when"] == "monday") & d["season"].isin(seasons)]
    missing = set(games.loc[games["season"].isin(seasons), "game_id"]) - set(d["game_id"])
    if missing:
        raise SystemExit(f"{mt.OURS} lacks {len(missing)} games, such as {min(missing)}: run export_monday_totals --through {max(seasons)} first.")
    d = d.set_index("game_id")
    return d[TOTALS_RULE["estimate"]], {"monday": d["t"]}


def load_totals(conn, seasons: tuple[int, ...], keep: set[str] | None, sealed: bool) -> pd.DataFrame:
    games = load_games(conn, 2003, seasons[-1], final_test=sealed)
    if keep is not None:
        games = games[(games["season"] < seasons[0]) | games["game_id"].isin(keep)]
    games = games.dropna(subset=["points"])
    ours, moments = our_totals(seasons, games)
    kickoff = games.set_index("game_id")["kickoff"]
    moments = {k: m[m.index.isin(kickoff.index)] for k, m in moments.items()}
    with ProcessPoolExecutor(len(seasons)) as pool:
        got = {x["season"]: x for x in pool.map(load_season, [(s, kickoff, moments, sealed) for s in seasons])}
    return monday_totals(got, ours, games)


def check_names(bets: dict[str, tuple[pd.DataFrame, str]], known: set[tuple[str, str]]) -> dict[str, list]:
    """Bets, bets on a name that is on no roster, and those names. More than 1% of them stops the test."""
    out = {}
    for k, (b, who) in bets.items():
        bad = b[ft.unmatched(b, who, known)]
        out[k] = [len(b), len(bad), bad[who].value_counts().to_dict()]
    return out


# --- the run --------------------------------------------------------------------------------------------------------------

def split(first: pd.DataFrame, m: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """AR-2's bets by whether the touchdown model also finds the price good."""
    m = m.rename(columns={"key": "who"}).drop_duplicates(["game_id", "who"], keep=False)
    b = first.dropna(subset=["real"]).merge(m[["game_id", "who", "p_first"]], on=["game_id", "who"])
    agrees = b["p_first"] * b["price"] >= 1
    return {"The model agrees": b[agrees], "It doesn't": b[~agrees]}


def verdict(k: str, tests: dict, claims: dict[str, bool]) -> str:
    return "**passes**" if claims[k] else "meets its bar, not claimed" if tests[k]["passes"] else "**not proven**"


def report(bets: dict[str, pd.DataFrame], tests: dict, ar1: bool | None, parts: dict[str, pd.DataFrame], title: str, commit: str, now: str) -> str:
    claims = claimed(tests, bool(ar1))
    n = lambda d: f"{d['real'].notna().sum():,}"  # noqa: E731
    row = lambda name, d: [name, n(d), ft.text(ft.mean(d.dropna(subset=["real"]), "value")), ft.text(ft.mean(d, "real"))]  # noqa: E731
    needed = {k: "lower limit above " + (f"+{100 * v:.1f}%" if v else "0") for k, v in NEEDED.items()}
    say = {True: "AR-1 passed, so these can be claimed in their registered order.", False: "**AR-1 did not pass, so nothing here is claimed.**", None: "A rehearsal on seasons already seen: **nothing here is claimed.**"}[ar1]
    head = ["Bets", "Count", "Value at Pinnacle's last price (95%)", "Profit per unit (95%)"]
    L = [f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_follow_ups`._", "",
         "Rules and measures: `research/PREREGISTRATION.md`, Addenda AR, AS, AU and AX. Intervals in the first table: 97.5%, elsewhere 95%, resampling games. **Analysis, not betting advice.**", "", say, "",
         table(["Branch", "Test", "Value at Pinnacle's last price", "Needed", "Actual profit per unit", "Bets", "Result"],
               [[b, NAMES[k], ft.text(tests[k]["value"]), needed[k], ft.text(tests[k]["real"]), n(bets[k]), verdict(k, tests, claims)] for b, k in (("1", "totals"), ("2, first", "short"), ("2, second", "anytime"))]), "",
         "Each test also needs a profit above zero. Anytime touchdowns can be claimed only if the short list is.", "", "## In parts (never claimed)", ""]
    for k, d in bets.items():
        by = [(y, x) for y, x in d.groupby(d["game_id"].str[:4])] + [(BOOKS.get(b, b), x) for b, x in d.groupby("book")]
        L += [table(head, [row(f"**{NAMES[k]}**", d), *[row(a, x) for a, x in by]]), ""]
    L += ["The final test's first-touchdown bets, split by whether the touchdown model of Addendum AT also finds the price good:", "",
          table(["Bets", "Count", "Profit per unit (95%)"], [[a, n(x), ft.text(ft.mean(x, "real"))] for a, x in parts.items()]), "",
          "_Plays, player stats, closing lines and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "names", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.final and (RECORD.exists() or not args.out or not ft.RECORD.exists()):
        ap.error("the follow-ups have already been run once" if RECORD.exists() else "the final test runs first (Addendum AX)" if args.out else "--final needs --out")
    sealed, seasons = not args.rehearse, ft.OPENED if args.rehearse else ft.SEALED
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if sealed and not ft.season_over(conn):
            ap.error("2026 regular-season games are still to be played (Addendum AR)")
        f = ft.football(conn, seasons)
        if sealed:  # week 18 is the last week tested in 2026
            f.games = f.games[(f.games["season"] < ft.SEALED[1]) | (f.games["game_type"] == "REG")]
        keep = set(f.games["game_id"])
        q, t = (d[d["game_id"].isin(keep)] for d in ft.load(seasons, f.kickoff, sealed))
        a = anytime_quotes(seasons, f.kickoff, sealed)
        a = a[a["game_id"].isin(keep)]
        short, anytime = short_list(q), anytime_bets(a)
        names = check_names({"short": (short, "key"), "anytime": (anytime, "who")}, f.known)
        if args.names:
            for k, (n, bad, who) in names.items():
                print(f"{NAMES[k]}: {n} bets, {bad} with a name on no roster: {who}")
            return
        for k, (n, bad, _) in names.items():
            if n and bad / n > ft.MOST_UNMATCHED:
                raise SystemExit(f"{NAMES[k]}: {bad} of {n} bets have a name that is on no roster. Fix the names first (Addendum AX).")
        old = f if args.rehearse else ft.football(conn, ft.OPENED)
        totals = load_totals(conn, TOTALS_OPENED if args.rehearse else ft.SEALED, keep if sealed else None, sealed)
        m, _ = rs.model(conn, range(2016, seasons[-1] + 1))
    old_q = q if args.rehearse else pv.quotes(ft.untagged(api.load("props", ft.OPENED)), old.kickoff, pg.SIX)
    bets = {"totals": totals, "short": ft.settle_props(short, q, f.actual, pg.ratios(old.actual, pg.last_prices(old_q))), "anytime": settle_anytime(anytime, a, f.touchdowns)}
    tests = {k: test(b, NEEDED[k]) for k, b in bets.items()}
    first = td.settle(ft.touchdown_bets(t, ft.rt.totals(f.kickoff, seasons)), f.touchdowns, "first")
    ar1 = None if args.rehearse else bool(json.loads(ft.RECORD.read_text())["AR-1"]["passes"])
    commit, _ = provenance.git_state(ft.REPO)
    title = "Rehearsal of the final test's follow-ups on opened seasons (MS-132)" if args.rehearse else "The final test's follow-ups, 2025–26 (MS-132)"
    out = report(bets, tests, ar1, split(first, m), title, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    if args.rehearse:
        out += "\nProps and touchdowns are from 2023–24, totals from 2021–24. The totals blend, the short list's cutoff and the choice of anytime touchdowns were all made on these seasons, so these figures flatter them.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        claims = claimed(tests, ar1)
        record = {k: {"meets_its_bar": v["passes"], "claimed": claims[k], "bets": len(bets[k]), **{x: v[x].__dict__ if v[x] else None for x in ("value", "real")}} for k, v in tests.items()}
        RECORD.write_text(json.dumps(record, indent=1))
        provenance.write_run_record(args.out, provenance.run_record("ms132-follow-ups", inputs=[
            {"table": "nfl_games", "rows": len(f.games)}, {"table": "the-odds-api props, touchdowns and main", "rows": len(q) + len(t) + len(a)}], extra=record))
    print(out)


if __name__ == "__main__":
    main()
