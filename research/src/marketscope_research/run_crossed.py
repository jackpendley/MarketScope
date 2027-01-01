"""MS-174: prices crossed against Pinnacle's opposite price (research/PREREGISTRATION.md Addendum BM). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_crossed --rehearse [--out reports/crossed-prices-rehearsal.md]   # 2023-24, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_crossed --names                                                   # sealed seasons: names only
    STUDY_DATABASE_URL=... python -m marketscope_research.run_crossed --final --out reports/crossed-prices.md                    # once

`--names` and `--final` refuse to run before the final test and every test behind it have written their records, and `--final` runs once.
Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import crossed as cr
from . import player_data as data
from . import player_features as pf
from . import provenance
from . import run_final_test as ft
from . import small_markets as sm
from .data import _frame, connect
from .lake import theoddsapi as api
from .props_v2 import MARKETS, player_key
from .run_early_totals import table
from .run_next_tests import once
from .run_props_v2 import BOOKS
from .run_props_v2 import NAMES as STATS
from .run_small_markets import NAMES

STUDIES = ft.RECORD.parent
RECORD = STUDIES / "crossed-prices.json"
BEFORE = {"the final test": "final-test.json", "its follow-ups": "follow-ups.json", "the next tests": "next-tests.json",
          "the rain unders": "rain-unders.json", "the short first touchdowns": "short-firsts.json"}
WORTH, LEVEL = 0.005, 0.95
GROUP = {"stats": "Player stats", **NAMES}
LABELS = {**{m: STATS[s] for m, s in MARKETS.items()}, "alternate_spreads": "Alternate spreads", "alternate_totals": "Alternate totals"}
BANDS = {"Locked profit up to 0.5%": (0, 0.005), "0.5% to 1%": (0.005, 0.01), "1% to 2%": (0.01, 0.02), "2% to 6%": (0.02, 0.0601)}


# --- data -------------------------------------------------------------------------------------------------------------

def results(conn, seasons: tuple[int, ...]) -> tuple[ft.Football, pd.DataFrame]:
    """The final test's football data, and every market's result: game_id, market, who, result."""
    f = ft.football(conn, seasons)
    g = _frame(conn, """SELECT game_id, home_team, away_team, home_score::float, away_score::float FROM nfl_games
                        WHERE season = ANY(%s) AND home_score IS NOT NULL""", (list(seasons),))
    t = _frame(conn, "SELECT abbr, odds_api_name FROM nfl_teams")
    snaps = data.read("snaps", seasons)
    snaps["player"] = snaps["player"].map(player_key)
    d = pf.played(data.read("stats", seasons), snaps)[["game_id", "player_id", "key"]].drop_duplicates(["game_id", "key"], keep=False)
    stats = f.actual.rename(columns={"key": "who", "actual": "result"})
    stats["market"] = stats["stat"].map({s: m for m, s in MARKETS.items()})
    small = sm.results(data.plays(seasons), g, d, dict(zip(t["abbr"], t["odds_api_name"])))
    return f, pd.concat([stats[["game_id", "market", "who", "result"]], small], ignore_index=True)


def load(seasons: tuple[int, ...], games: pd.DataFrame, sealed: bool) -> pd.DataFrame:
    kickoff = games.set_index("game_id")["kickoff"]
    q = pd.concat([cr.quotes(ft.untagged(api.load(pull, seasons, final_test=sealed)), kickoff) for pull in ("props", "extra")], ignore_index=True)
    return q[q["game_id"].isin(set(games["game_id"]))].reset_index(drop=True)


def unmatched(b: pd.DataFrame, known: set[tuple[str, str]]) -> np.ndarray:
    """Player bets on a name that is on no roster that season."""
    return b["market"].isin(cr.PLAYERS).to_numpy() & ft.unmatched(b, "who", known)


# --- the study --------------------------------------------------------------------------------------------------------

def study(q: pd.DataFrame, actual: pd.DataFrame, spread: dict[str, np.ndarray], known: set[tuple[str, str]]) -> dict:
    """The rule's bets, settled, and everything shown beside them."""
    found = cr.bets(q)
    lost = unmatched(found, known)
    if len(found) and lost.mean() > ft.MOST_UNMATCHED:
        raise SystemExit(f"{lost.sum()} of {len(found)} bets have a name that is on no roster: {found[lost]['who'].value_counts().to_dict()}. Fix the names first (Addendum BM).")

    def take(books: tuple[str, ...] = sm.MINE, shortest: float = cr.SHORTEST, longest: float = cr.LONGEST) -> pd.DataFrame:
        return cr.settle(cr.bets(q, books, shortest, longest), q, actual, spread)

    b = cr.settle(found, q, actual, spread)
    b["still"] = cr.still_there(b, q)
    b["whole"] = cr.locked(cr.american(b["price"]), cr.american(b["opposite"]))
    value, real = ft.mean(b.dropna(subset=["real"]), "value", LEVEL), ft.mean(b, "real", LEVEL)
    return {"bets": b, "value": value, "real": real, "passes": ft.passes(value, real, WORTH), "void": int(b["real"].isna().sum()), "unmatched": int(lost.sum()), "yardstick": ft.yardstick(b),
            "beside": {"+400 to +1000": take(longest=11.0, shortest=cr.LONGEST + 1e-3), "Over +1000": take(shortest=11.0 + 1e-3, longest=1e6), "Seven US books": take(sm.US)}}


def parts(b: pd.DataFrame) -> dict[str, dict[str, pd.DataFrame]]:
    early, there = b["h"] > cr.LAST, b["listed"]
    moved = early & b["exact"].isna() & b["value"].notna()
    look = lambda h: f"{h:g} hours" if h >= 1 else "15 minutes"  # noqa: E731
    return {"Season": {k: d for k, d in ft.blocks(b).items() if len(d)},
            "Group": {n: b[b["group"] == g] for g, n in GROUP.items()},
            "Player stat": {LABELS[k]: d for k, d in b[b["group"] == "stats"].groupby("market")},
            "Book": {BOOKS.get(k, k): d for k, d in b.groupby("book")},
            "First crossed at": {look(h): d for h, d in sorted(b.groupby("h"), reverse=True)},
            "Side": {"Over, yes or home": b[b["side1"]], "Under, no or away": b[~b["side1"]]},
            "Size": {k: b[(b["locked"] > lo) & (b["locked"] <= hi)] for k, (lo, hi) in BANDS.items()},
            "Odds": {"-200 to +200": b[b["price"] <= 3 + 1e-6], "+200 to +400": b[b["price"] > 3 + 1e-6]},
            "How it was judged": {"Same line still posted at the last look": b[early & b["exact"].notna()], "Line moved": b[moved],
                                  "Gone, with no line to move": b[early & b["value"].isna() & there], "Whole market gone at Pinnacle": b[early & ~there],
                                  "Without the last look": b[early], "Made at the last look": b[~early]},
            "Next look": {"Still up at that price or better": b[early & b["still"]], "Worse or gone": b[early & ~b["still"]]},
            "Exact American odds": {"Still crossed": b[b["whole"] > cr.ZERO], "Crossed only by rounding": b[b["whole"] <= cr.ZERO]}}


def row(name: str, d: pd.DataFrame) -> list:
    n = d.dropna(subset=["real"])
    return [name, f"{len(d):,}", f"{len(n):,}", f"{n['value'].notna().sum():,}", ft.text(ft.mean(n, "value", LEVEL)), ft.text(ft.mean(n, "real", LEVEL))]


HEAD = ["Bets", "Found", "Settled", "With a value", "Value at Pinnacle's last price (95%)", "Profit per unit (95%)"]


def report(s: dict, bare: dict[int, int], title: str, commit: str, now: str, final: bool) -> str:
    b, y = s["bets"], s["yardstick"]
    result = ("**passes**" if s["passes"] else "**not proven**") if final else "rehearsal: meets its bar, proves nothing" if s["passes"] else "rehearsal: misses its bar"
    L = [f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_crossed`._", "",
         "Rule and measures: `research/PREREGISTRATION.md`, Addendum BM. 95% intervals, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", "Value at Pinnacle's last price", "Needed", "Actual profit per unit", "Settled bets", "Result"],
               [["BM-1 crossed prices", ft.text(s["value"]), "lower limit above +0.5%, and a profit above 0", ft.text(s["real"]), f"{b['real'].notna().sum():,}", result]]), "",
         f"Void bets: {s['void']:,}, of which names on no roster: {s['unmatched']}. Games with no price in these markets: {', '.join(f'{n} in {k}' for k, n in bare.items())}.", ""]
    if y:
        g = y["gap"]
        L += [f"Pinnacle's last price said the bets made before the last look win {100 * y['said']:.1f}% of the time, and they won {100 * y['won']:.1f}%: {100 * g.value:+.1f} points ({100 * g.low:+.1f} to {100 * g.high:+.1f}). This decides nothing.", ""]
    L += ["## Beside it (never claimed)", "", table(HEAD, [row("**All (the test)**", b), *[row(k, d) for k, d in s["beside"].items()]]), ""]
    for name, by in parts(b).items():
        L += [table([name, *HEAD[1:]], [row(k, d) for k, d in by.items()]), ""]
    return "\n".join([*L, "## What this can't see", "", "Stake limits, which are low in these markets; refused bets; whether the app showed the price; and what happens between looks.", "",
                      "_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])


def waiting(studies: Path = STUDIES) -> list[str]:
    """The registered runs that must come first and haven't written their record."""
    return [k for k, f in BEFORE.items() if not (studies / f).exists()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "names", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    sealed, seasons = not args.rehearse, ft.OPENED if args.rehearse else ft.SEALED
    if sealed and waiting():
        ap.error(f"{', '.join(waiting())} must run first (Addendum BM)")
    if args.final:
        once(RECORD, args.out, ap)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if sealed and not ft.season_over(conn):
            ap.error("2026 regular-season games are still to be played (Addendum BM)")
        f, actual = results(conn, seasons)
        old_f, old = (f, actual) if args.rehearse else results(conn, ft.OPENED)
    if sealed:  # week 18 is the last week tested in 2026
        f.games = f.games[(f.games["season"] < ft.SEALED[1]) | (f.games["game_type"] == "REG")]
    q = load(seasons, f.games, sealed)
    if args.names:
        b = cr.bets(q)
        bad = b[unmatched(b, f.known)]
        print(f"{len(b)} bets, {len(bad)} with a name on no roster: {bad['who'].value_counts().to_dict()}")
        return
    old_q = q if args.rehearse else load(ft.OPENED, old_f.games, False)
    s = study(q, actual, cr.spread_out(old_q, old), f.known)
    quoted = set(q["game_id"])
    bare = {int(y): int((~g["game_id"].isin(quoted)).sum()) for y, g in f.games.groupby("season")}
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(s, bare, "Crossed prices against Pinnacle, 2025–26 (MS-174)" if args.final else "Rehearsal of crossed prices on opened seasons, 2023–24 (MS-174)", commit, now, args.final)
    if args.rehearse:
        out += "\nThe rule was chosen on these seasons, so these figures flatter it.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        record = {"BM-1": {"passes": s["passes"], "bets": int(s["bets"]["real"].notna().sum()), "value": s["value"] and s["value"].__dict__, "real": s["real"] and s["real"].__dict__}}
        RECORD.write_text(json.dumps(record, indent=1))
        provenance.write_run_record(args.out, provenance.run_record("ms174-crossed-prices", inputs=[
            {"table": "nfl_games", "rows": len(f.games)}, {"table": "the-odds-api props and extra", "rows": len(q)}], extra=record))
    print(out)


if __name__ == "__main__":
    main()
