"""MS-134 first-touchdown and 2+ touchdown prices, 2023-24 (research/PREREGISTRATION.md Addendum AQ). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_touchdown_prices --out reports/touchdown-prices.md
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_touchdown_prices --freeze

The study runs once. `--freeze` writes the first-touchdown rule, fitted on both seasons, to touchdown_rule.json, also once. 2025 and 2026 are sealed. Analysis of historical prices, not betting advice; reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import player_data as data
from . import provenance
from . import small_markets as sm
from . import touchdown_prices as td
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import BOOKS, boot, pct
from .run_small_markets import SEASONS, load, played

REPO = Path(__file__).resolve().parents[3]
RULE = Path(__file__).parent / "touchdown_rule.json"
RECORD = api.root_dir() / "studies" / "touchdown-prices.json"
ENOUGH = 100
OTHER = (0.02, 0.10)
BANDS = ((1.0, 5.0), (5.0, 10.0), (10.0, 26.0))
NAMES = {"any": "Anytime", "direct": "First, direct", "share": "First, from anytime", "two": "2+, from anytime"}


def totals(kickoff: pd.Series, seasons: tuple[int, ...] = SEASONS) -> pd.DataFrame:
    """Pinnacle's main total as it stood at each look: game_id, h, total."""
    out = []
    for y in seasons:
        files = sorted((api.root_dir() / "main" / f"season={y}").glob("*.parquet"))
        for f in files:
            d = pd.read_parquet(f, columns=["game_id", "at", "book", "market", "side", "point"])
            out.append(d[(d["book"] == td.SHARP) & (d["market"] == "totals") & (d["side"] == "OVER")][["game_id", "at", "point"]].astype({"game_id": str}))
    d = pd.concat(out, ignore_index=True)
    lead = (d["game_id"].map(kickoff) - d["at"]) / pd.Timedelta(hours=1)
    return pd.concat([d[(lead >= h) & (lead <= h + 1)].sort_values("at").drop_duplicates("game_id", keep="last").assign(h=h) for h in td.HOURS],
                     ignore_index=True).rename(columns={"point": "total"})[["game_id", "h", "total"]].astype({"total": float})


def estimates(q: pd.DataFrame, total: pd.DataFrame, actual: pd.DataFrame, per_point: float, train: tuple[int, ...]) -> tuple[dict[str, pd.DataFrame], dict]:
    """Fair chances for every game, fitted on the last look of the seasons in `train` only. Returns name -> game_id, h, who, p."""
    here = lambda d: d[(d["h"] == td.LAST) & d["game_id"].str[:4].isin([str(y) for y in train])].merge(actual, on=["game_id", "who"])  # noqa: E731
    fits: dict[str, float] = {}
    a, f = td.sharp(q, "any"), td.sharp(q, "first")
    x = here(a)
    fits["any"] = td.fit_share(x["raw"], x["margin"], x["any"])
    a["p"] = a["raw"] - fits["any"] * a["margin"]
    x = here(f)
    fits["direct"] = td.fit_share(x["raw"], x["margin"], x["first"])
    f["p"] = f["raw"] - fits["direct"] * f["margin"]
    s = a.merge(total, on=["game_id", "h"])
    s["shape"] = td.first_shape(s["p"], s["total"] * per_point)
    x = here(s)
    fits["share"] = td.fit_scale(x["shape"], x["first"])
    s["p"] = fits["share"] * s["shape"]
    t = a.assign(shape=td.two_shape(a["p"]))
    x = here(t)
    fits["two"] = td.fit_scale(x["shape"], x["two"])
    t["p"] = fits["two"] * t["shape"]
    return {"any": a, "direct": f, "share": s, "two": t}, fits


HIT = {"any": "any", "direct": "first", "share": "first", "two": "two"}
PRICE = {"direct": "first", "share": "first", "two": "two", "any": "any"}


def study(q: pd.DataFrame, total: pd.DataFrame, actual: pd.DataFrame, per_point: pd.Series) -> dict:
    fair: dict[str, list] = {k: [] for k in NAMES}
    fits = {}
    for train, test in (SEASONS, SEASONS[::-1]):
        got, fits[train] = estimates(q, total, actual, per_point[train], (train,))
        for k, d in got.items():
            fair[k].append(d[d["game_id"].str[:4] == str(test)][["game_id", "h", "who", "p"]])
    held = {k: pd.concat(v, ignore_index=True) for k, v in fair.items()}
    last = {k: d[d["h"] == td.LAST].merge(actual, on=["game_id", "who"]) for k, d in held.items()}
    check = {k: td.ratio(d if k != "two" else d[d["game_id"].str[:4] == "2024"], "p", HIT[k]) for k, d in last.items()}
    both = last["direct"].merge(last["share"][["game_id", "who", "p"]], on=["game_id", "who"], suffixes=("", "_share"))
    both["gain"] = td.loss(both["p"], both["first"]) - td.loss(both["p_share"], both["first"])
    best = "share" if both["gain"].mean() > 0 else "direct"

    def take(k: str, **kw) -> pd.DataFrame:
        return td.settle(td.bets(q, PRICE[k], held[k], **kw), actual, HIT[k])

    main = {k: take(k) for k in ("direct", "share", "two")}
    every = {k: take(k, least=-1.0, most=99.0, max_price=1e9) for k in ("any", "direct", "share", "two")}
    beside = {f"{NAMES[k]}: at least {100 * t:.0f}%": take(k, least=t) for k in ("share", "direct", "two") for t in OTHER}
    beside["Anytime at AO-1's rule, fitted margin"] = take("any", least=0.02, most=0.10, min_price=sm.LEAST, max_price=sm.MOST_TD)

    def on(k: str) -> bool:
        d = main[k].dropna(subset=["real"])
        by = d.groupby(d["game_id"].str[:4])["value"].mean()
        return td.usable(check[k]) and len(d) >= ENOUGH and len(by) == (1 if k == "two" else 2) and bool((by > 0).all()) and d["real"].mean() > 0

    return {"fits": fits, "check": check, "last": last, "best": best, "gain": boot(both, "gain"), "pairs": len(both), "main": main, "every": every, "beside": beside,
            "on": [k for k in (best, "two") if on(k)]}


def row(label: str, d: pd.DataFrame) -> list:
    d = d.dropna(subset=["real"])
    if d.empty:
        return [label, 0, "–", "–", "–"]
    return [label, f"{len(d):,}", f"{100 * d['claimed'].mean():+.1f}%", pct(boot(d, "value")), pct(boot(d, "real"))]


HEAD = ["Bets", "Count", "Value expected", "Value at the last look", "Profit per unit (95%)"]


def ratio_text(b) -> str:
    return "–" if b is None else f"{b.value:.2f} ({b.low:.2f} to {b.high:.2f})"


def report(s: dict, commit: str, now: str) -> str:
    calib = [[f"**{n}**", f"{s['check'][k].n:,}", ratio_text(s["check"][k]), "yes" if td.usable(s["check"][k]) else "no",
              ", ".join(f"{y}: {s['fits'][y][k]:.2f}" for y in SEASONS)] for k, n in NAMES.items()]
    groups = []
    for k in ("direct", "share", "two"):
        d = s["main"][k]
        groups += [row(f"{NAMES[k]}, {y}", x) for y, x in d.groupby(d["game_id"].str[:4])]
        groups += [row(f"{NAMES[k]}, {BOOKS.get(b, b)}", x) for b, x in d.groupby("book")]
        groups += [row(f"{NAMES[k]}, price {lo:g} to {hi:g}", d[(d["price"] >= lo) & (d["price"] < hi + (hi == 26))]) for lo, hi in BANDS]
    bins = []
    for k in NAMES:
        d = s["last"][k]
        d = d if k != "two" else d[d["game_id"].str[:4] == "2024"]
        for i, x in d.groupby(pd.qcut(d["p"], 4, labels=False, duplicates="drop")):
            bins.append([NAMES[k], ["lowest quarter", "second", "third", "highest quarter"][int(i)], f"{100 * x['p'].mean():.1f}%", f"{100 * x[HIT[k]].mean():.1f}%", f"{len(x):,}"])
    L = ["# First-touchdown and 2+ touchdown prices: 2023–24 (MS-134)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_touchdown_prices`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AQ, before any of these prices was compared with a result. Every estimate is fitted on one season "
         "and scored on the other. Intervals: 95%, resampling games. **Development on opened seasons: no claim, and not betting advice.**", "",
         "## 1. Is the fair price right?", "", table(["Estimate", "Players", "Touchdowns ÷ expected", "Usable", "Fitted on each season"], calib), "",
         f"On {s['pairs']:,} players with both first-touchdown estimates, the one built from anytime prices "
         f"{'has the lower' if s['best'] == 'share' else 'does not have a lower'} log loss (gain {s['gain'].value:+.5f}, {s['gain'].low:+.5f} to {s['gain'].high:+.5f}).", "",
         table(["Estimate", "Players by chance", "Expected", "Happened", "Players"], bins), "",
         "## 2. Do the five books pay more than that?", "", f"Bets worth {100 * td.LEAST:.0f}% to {100 * td.MOST:.0f}% at the held-out estimate, first look, best price.", "",
         table(HEAD, [row(f"**{NAMES[k]}**", d) for k, d in s["main"].items()]), "",
         f"**Goes on: {', '.join(NAMES[k].lower() for k in s['on']) or 'none'}.**", "",
         "## Beside it (never claimed)", "", "Betting every listed player the estimate covers, at the best of five prices:", "",
         table(HEAD, [row(NAMES[k], d) for k, d in s["every"].items()]), "", table(HEAD, [row(k, d) for k, d in s["beside"].items()] + groups), "",
         "## What this can't see", "",
         "Stake limits, which are lowest in these markets; refused bets; a price that was gone minutes later; and each book's own rule for a player who "
         "enters after the first touchdown.", "", "_Plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    ap.add_argument("--freeze", action="store_true")
    args = ap.parse_args()
    if args.freeze == bool(args.out):
        ap.error("give --out or --freeze")
    if args.freeze and RULE.exists():
        ap.error("the rule is frozen (ADR-143)")
    if args.out and RECORD.exists():
        ap.error("the study has already been run once (Addendum AQ)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games, _ = load(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pd.concat([td.quotes(api.load(p, SEASONS), kickoff) for p in ("props", "touchdowns")], ignore_index=True)
    pbp = data.plays(SEASONS)
    points = (games["home_score"] + games["away_score"]).groupby(games["season"]).sum()
    scored = pbp[pbp["touchdown"] == 1].groupby(pbp["game_id"].str[:4].astype(int)).size()
    actual = td.outcomes(pbp, played())
    if args.freeze:
        per_point = float(scored.sum() / points.sum())
        _, fits = estimates(q, totals(kickoff), actual, per_point, SEASONS)
        RULE.write_text(json.dumps({"margin_share": round(fits["any"], 4), "scale": round(fits["share"], 4), "touchdowns_per_point": round(per_point, 5), "looks": list(td.HOURS),
                                    "books": list(sm.MINE), "least": td.LEAST, "most": td.MOST, "max_price": td.MAX_PRICE}, indent=2) + "\n")
        print(RULE.read_text())
        return
    s = study(q, totals(kickoff), actual, scored / points)
    commit, _ = provenance.git_state(REPO)
    text = report(s, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    args.out.write_text(text)
    record = {"goes_on": s["on"], "best_first": s["best"], "fits": s["fits"], "check": {k: v.__dict__ for k, v in s["check"].items() if v}}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1, default=float))
    provenance.write_run_record(args.out, provenance.run_record("ms134-touchdown-prices", inputs=[
        {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api props and touchdowns", "rows": len(q)}], extra=json.loads(json.dumps(record, default=float))))
    print(text)


if __name__ == "__main__":
    main()
