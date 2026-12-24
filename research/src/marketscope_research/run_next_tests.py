"""MS-143: two follow-up tests, kept apart from the final test (research/PREREGISTRATION.md Addendum AV). Read-only.

    STUDY_DATABASE_URL=... python -m marketscope_research.run_next_tests --freeze      # AV-3's three numbers, from opened 2023-24; once
    STUDY_DATABASE_URL=... python -m marketscope_research.run_next_tests --rehearse    # opened seasons, any time
    STUDY_DATABASE_URL=... python -m marketscope_research.run_next_tests --final --out reports/next-tests.md   # AV-1 and AV-3, once

`--final` refuses to run before the final test has. AV-2, on wind, was withdrawn: run_rain_totals answers it on history (Addendum AW). Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from . import run_final_test as ft
from . import touchdown_prices as td
from .data import connect
from .evaluation import Boot
from .run_early_totals import table

BLEND = Path(__file__).parent / "touchdown_blend.json"
STUDIES = ft.RECORD.parent
BOOKS = ("betmgm", "hardrockbet")
LEAST = 0.04
WORSE = 0.04          # the price paid is this much below the one listed, in decimal odds
MIN_BOOKS = 2
LEVEL = 0.975


# --- AV-1: bigger gaps at BetMGM and Hard Rock, at a worse price ----------------------------------------------------------

def big_gaps(q: pd.DataFrame) -> pd.DataFrame:
    """The rule's bets. `price` is what is paid: 0.04 below the listed price."""
    b = pv.better_than_sharp(q[q["h"].isin(ft.LOOKS) & q["book"].isin([*BOOKS, pv.SHARP])], LEAST)
    return b.assign(price=b["price"] - WORSE)


# --- AV-3: anytime touchdowns, Pinnacle and the US books together ---------------------------------------------------------

def both(t: pd.DataFrame, actual: pd.DataFrame) -> pd.DataFrame:
    """One row per look and player with Pinnacle's two sides and at least two other books' yes prices."""
    us = t[(t["market"] == "any") & t["yes"] & (t["book"] != td.SHARP)]
    us = us.assign(us=1 / us["price"]).groupby(td.KEY)["us"].agg(["median", "size"]).reset_index()
    us = us[us["size"] >= MIN_BOOKS].rename(columns={"median": "us"})[[*td.KEY, "us"]]
    d = td.sharp(t, "any").merge(us, on=td.KEY).merge(actual[["game_id", "who", "any"]], on=["game_id", "who"])
    return d.assign(w=1 / d.groupby(["game_id", "who"])["h"].transform("size"))


def fit_blend(d: pd.DataFrame) -> dict[str, float]:
    loss = lambda p: float((d["w"] * td.loss(p, d["any"])).sum())  # noqa: E731
    return {"margin_share": round(td._best(lambda c: loss(d["raw"] - c * d["margin"]), 0.0, 1.5), 4),
            "power": round(td._best(lambda k: loss(d["us"] ** k), 0.8, 2.5), 4), "pinnacle_weight": 0.5}


def gain(d: pd.DataFrame, rule: dict[str, float]) -> pd.DataFrame:
    """Adds `better`: how much the blend changes the log loss, times 10,000. Below zero is better."""
    alone = td._chance(d["raw"] - rule["margin_share"] * d["margin"])
    mixed = pg.expit(rule["pinnacle_weight"] * pg.logit(alone) + (1 - rule["pinnacle_weight"]) * pg.logit(d["us"] ** rule["power"]))
    return d.assign(better=1e4 * (td.loss(mixed, d["any"]) - td.loss(alone, d["any"])))


def weighted(d: pd.DataFrame, col: str, level: float) -> Boot | None:
    """A mean in which each player-game counts once, resampling games."""
    g = pd.DataFrame({"g": d["game_id"], "x": d[col] * d["w"], "w": d["w"]}).groupby("g").sum().to_numpy(float)
    if len(g) < 10:
        return None
    s = g[ft._draws(len(g))].sum(axis=1)
    return ft._boot(g[:, 0].sum() / g[:, 1].sum(), s[:, 0] / s[:, 1], int(round(d["w"].sum())), len(g), level)


# --- the run ----------------------------------------------------------------------------------------------------------

def below(b: Boot | None) -> bool:
    return b is not None and b.high < 0


def plain(b: Boot | None, digits: int = 1) -> str:
    return "too few games" if b is None else f"{b.value:+.{digits}f} ({b.low:+.{digits}f} to {b.high:+.{digits}f})"


def study(f: ft.Football, q: pd.DataFrame, t: pd.DataFrame, ratios: dict[str, np.ndarray], rule: dict[str, float]) -> dict:
    b = ft.settle_props(big_gaps(q), q, f.actual, ratios)
    lost = ft.unmatched(b, "key", f.known)
    if len(b) and lost.mean() > ft.MOST_UNMATCHED:
        raise SystemExit(f"AV-1: {lost.sum()} of {len(b)} bets have a name that is on no roster. Fix the names first.")
    value, real = ft.mean(b.dropna(subset=["real"]), "value", LEVEL), ft.mean(b, "real", LEVEL)
    d = gain(both(t, f.touchdowns), rule)
    better = weighted(d, "better", LEVEL)
    return {"bets": b, "touchdowns": d, "AV-1": {"value": value, "real": real, "passes": ft.passes(value, real, 0.0)}, "AV-3": {"better": better, "passes": below(better)}}


def report(s: dict, title: str, commit: str, now: str) -> str:
    say = lambda k: "**passes**" if s[k]["passes"] else "**not proven**"  # noqa: E731
    b, d = s["bets"], s["touchdowns"]
    season = lambda x: x["game_id"].str[:4]  # noqa: E731
    by = [["All", f"{b['real'].notna().sum():,}", ft.text(ft.mean(b.dropna(subset=["real"]), "value")), ft.text(ft.mean(b, "real"))]]
    by += [[n, f"{x['real'].notna().sum():,}", ft.text(ft.mean(x.dropna(subset=["real"]), "value")), ft.text(ft.mean(x, "real"))]
           for n, x in [*b.groupby(season(b)), *((ft.BOOKS.get(k, k), x) for k, x in b.groupby("book"))]]
    return "\n".join([f"# {title}", "", f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_next_tests`._", "",
        "Rules and measures: `research/PREREGISTRATION.md`, Addendum AV. Intervals in the first table: 97.5%, elsewhere 95%, resampling games. **Analysis, not betting advice.**", "",
        table(["Test", "Result", "Needed", "Sample", "Verdict"],
              [["AV-1 gaps of 4% or more at BetMGM and Hard Rock, paid 0.04 worse", f"value {ft.text(s['AV-1']['value'])}, profit {ft.text(s['AV-1']['real'])}", "value's lower limit and profit above 0", f"{b['real'].notna().sum():,} bets", say("AV-1")],
               ["AV-3 anytime touchdowns, Pinnacle with the US books", f"{plain(s['AV-3']['better'])} log loss ×10,000", "upper limit below 0", f"{int(round(d['w'].sum())):,} players", say("AV-3")]]), "",
        "## Beside it (never claimed)", "", table(["AV-1 bets", "Count", "Value at Pinnacle's last price (95%)", "Profit per unit (95%)"], by), "",
        table(["AV-3 season", "Change in log loss ×10,000 (95%)"], [[y, plain(weighted(x, "better", 0.95))] for y, x in d.groupby(season(d))]), "",
        "_Plays, player stats and scores: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""])


def once(path: Path, out: Path | None, ap: argparse.ArgumentParser) -> None:
    if path.exists() or not out:
        ap.error("this test has already been run once" if path.exists() else "--out is needed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    for m in ("freeze", "rehearse", "final"):
        mode.add_argument(f"--{m}", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    now, commit = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), provenance.git_state(ft.REPO)[0]
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        if args.final:
            if not ft.RECORD.exists():
                ap.error("the final test runs first (Addendum AV)")
            once(STUDIES / "next-tests.json", args.out, ap)
        old = ft.football(conn, ft.OPENED)
        f = ft.football(conn, ft.SEALED) if args.final else old
    old_q, old_t = ft.load(ft.OPENED, old.kickoff, False)
    if args.freeze:
        if BLEND.exists():
            ap.error("the blend is already frozen")
        BLEND.write_text(json.dumps({**fit_blend(both(old_t, old.touchdowns)), "min_books": MIN_BOOKS}, indent=2) + "\n")
        print(BLEND.read_text())
        return
    rule = json.loads(BLEND.read_text())
    if args.final:
        f.games = f.games[(f.games["season"] < ft.SEALED[1]) | (f.games["game_type"] == "REG")]
    q, t = ft.load(ft.SEALED, f.kickoff, True) if args.final else (old_q, old_t)
    q, t = (x[x["game_id"].isin(set(f.games["game_id"]))] for x in (q, t))
    s = study(f, q, t, pg.ratios(old.actual, pg.last_prices(old_q)), rule)
    out = report(s, "Follow-up tests on 2025–26 (MS-143)" if args.final else "Rehearsal of the follow-up tests on opened seasons, 2023–24 (MS-143)", commit, now)
    if args.rehearse:
        out += "\nAV-3 is fitted on these seasons, so its figure here is flattering.\n"
    if args.out:
        args.out.write_text(out)
    if args.final:
        (STUDIES / "next-tests.json").write_text(json.dumps({"AV-1": {"passes": s["AV-1"]["passes"], "value": s["AV-1"]["value"].__dict__, "real": s["AV-1"]["real"].__dict__},
                                                             "AV-3": {"passes": s["AV-3"]["passes"], "better": s["AV-3"]["better"].__dict__}}, indent=1))
    print(out)


if __name__ == "__main__":
    main()
