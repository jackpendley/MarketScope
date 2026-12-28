"""MS-159: first touchdowns at +1000 or shorter, on the sealed seasons (research/PREREGISTRATION.md Addendum BG, test BG-1). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_short_firsts --rehearse                              # 2023-24, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_short_firsts --final --out reports/short-firsts.md   # once, after the final test

The bets are AR-2's, made and settled by the final test's own code; this only keeps the short prices. Analysis of historical prices, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import provenance
from . import run_final_test as ft
from . import run_touchdown_prices as rt
from . import touchdown_prices as td
from .data import connect
from .run_early_totals import table
from .run_next_tests import once

RECORD = ft.RECORD.parent / "short-firsts.json"
SHORT, LEVEL = 11.0, 0.95


def study(bets: pd.DataFrame) -> dict:
    """bets: settled first-touchdown bets with price, value and real."""
    short = bets[bets["price"] <= SHORT + 1e-9]
    r = ft.mean(short, "real", LEVEL)
    return {"short": short, "long": bets[bets["price"] > SHORT + 1e-9], "real": r, "passes": r is not None and r.low > 0}


def report(s: dict, title: str, commit: str, now: str, final: bool = True) -> str:
    row = lambda n, d: [n, f"{d['real'].notna().sum():,}", ft.text(ft.mean(d, "real", LEVEL)), ft.text(ft.mean(d.dropna(subset=["value", "real"]), "value", LEVEL))]  # noqa: E731
    b = s["short"]
    verdict = ("It passes" if s["passes"] else "Not proven") if final else "Rehearsal only: this proves nothing"
    rows = [row("+1000 or shorter (the test)", b), *(row(f"+1000 or shorter, {y}", x) for y, x in b.groupby(b["game_id"].str[:4])), row("Longer than +1000", s["long"])]
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_short_firsts`._", "",
        "Rules: `research/PREREGISTRATION.md`, Addendum BG. 95% intervals, resampling games. **Analysis, not betting advice.**", "",
        f"**BG-1, AR-2's first-touchdown bets at +1000 or shorter: {ft.text(s['real'])} per unit on {b['real'].notna().sum():,} bets. {verdict}.**", "",
        table(["Bets", "Count", "Profit per unit", "Value at Pinnacle's last price"], rows), "", "Only the first row is a test. The rest is shown beside it and never claimed.", "",
        "_Plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("rehearse", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    seasons = ft.SEALED if args.final else ft.OPENED
    if args.final:
        if not ft.RECORD.exists():
            ap.error("the final test runs first (Addendum BG)")
        once(RECORD, args.out, ap)
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        f = ft.football(conn, seasons)
    if args.final:
        f.games = f.games[(f.games["season"] < ft.SEALED[1]) | (f.games["game_type"] == "REG")]
    _, t = ft.load(seasons, f.kickoff, args.final)
    bets = ft.touchdown_bets(t, rt.totals(f.kickoff, seasons))
    lost = ft.unmatched(bets, "who", f.known)
    if lost.size and lost.mean() > ft.MOST_UNMATCHED:
        raise SystemExit(f"{lost.sum()} of {lost.size} bets have a name that is on no roster. Fix the names first.")
    s = study(td.settle(bets, f.touchdowns, "first"))
    commit, now = provenance.git_state(ft.REPO)[0], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = report(s, "First touchdowns at short prices, 2025–26 (MS-159)" if args.final else "Rehearsal of short first-touchdown prices on opened seasons, 2023–24 (MS-159)", commit, now, args.final)
    if args.rehearse:
        out += "\nThe cutoff was chosen on these seasons, so this figure is flattering.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        RECORD.write_text(json.dumps({"BG-1": {"passes": s["passes"], "bets": int(s["short"]["real"].notna().sum()), "real": s["real"].__dict__}}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
