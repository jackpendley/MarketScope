"""MS-119 early lines, 2021-24 (research/PREREGISTRATION.md Addendum AM). Read-only, runs once.

    (once) cd apps/football && PYTHONPATH=src .venv/bin/python -m marketscope_football.ratings.export_early
    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_early_lines --out reports/early-lines.md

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
from . import provenance
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_good_prices import READ, history_before, load_games
from .run_props_v2 import BOOKS, boot, pct

REPO = Path(__file__).resolve().parents[3]
OURS = Path(os.environ.get("EARLY_RATINGS", REPO / "fixtures/model/local/ms119_early.parquet"))
RECORD = api.root_dir() / "studies" / "early-lines.json"
FIRST, SEASONS = 2020, (2021, 2022, 2023, 2024)
LEAST, OTHERS, MIN_BETS, SHUFFLES = 0.01, (0.0, 0.02, 0.03), 100, 200
TESTS = {"AM-1": "spreads", "AM-2": "totals"}
NAMES = {"spreads": "Spreads", "totals": "Totals"}


def load_season(job: tuple) -> dict:
    """One season's quotes at each moment, and Pinnacle's closes. A fourth item in `job` says whether this is the final test."""
    season, kickoff, moments, *sealed = job
    d = api.load("main", [season], columns=READ, final_test=any(sealed))
    ids = d["game_id"].astype(str)
    lead = ids.map(kickoff) - d["at"]
    near = np.zeros(len(d), bool)
    for m in moments.values():
        gap = ids.map(m) - d["at"]
        near |= ((gap >= pd.Timedelta(0)) & (gap <= el.MAX_AGE)).to_numpy()
    ends = ((d["book"].astype(str) == "pinnacle") & (lead > pd.Timedelta(0)) & (lead <= pd.Timedelta(hours=2))).to_numpy()
    q = gp.quotes(d[near | ends])
    out = {}
    for name, m in moments.items():
        now = el.at_moment(q, m)
        out[name] = (now, el.market_line(now))
    return {"season": season, "now": out, "close": el.closing(q, kickoff)}


def bets(got: dict[int, dict], when: str, ours: pd.DataFrame, games: pd.DataFrame, least: float | None = LEAST,
         ratings: bool = True, slopes: dict | None = None) -> pd.DataFrame:
    """The rule over the test seasons. `ours`: game_id, market, ours. least None keeps every positive-or-not best price."""
    lines = {s: g["now"][when][1].merge(ours, on=el.ON).merge(g["close"], on=el.ON, how="left") for s, g in got.items()}
    scores = games.set_index("game_id")[["margin", "points"]]
    out = []
    for s in SEASONS:
        past, now = pd.concat([lines[y] for y in range(FIRST, s)]), lines[s]
        history = history_before(games, s)
        conv, sd = gp.Converter(history), el.spread_of_results(history)
        move = np.zeros(len(now))
        for market in el.MARKETS:
            here = (now["market"] == market).to_numpy()
            if ratings:
                a, b = el.fit_blend(past[past["market"] == market])
                move[here] = a + b * (now["ours"] - now["point"]).to_numpy()[here]
                if slopes is not None:
                    slopes[(s, market)] = b
        now = now.assign(fair=el.shifted(now["p"].to_numpy(), now["market"].to_numpy(), move, sd))
        b = el.best(el.offers(got[s]["now"][when][0], now, conv), -1.0 if least is None else least)
        out.append(el.settle(b, got[s]["close"], scores, conv).assign(season=s))
    return pd.concat(out, ignore_index=True).dropna(subset=["value"])


def long(d: pd.DataFrame, when: str, suffix: str = "") -> pd.DataFrame:
    """Our estimates as lines in the market's frame: the home spread is minus the margin."""
    d = d[d["when"] == when]
    return pd.concat([pd.DataFrame({"game_id": d["game_id"], "market": "spreads", "ours": -d[f"margin{suffix}"]}),
                      pd.DataFrame({"game_id": d["game_id"], "market": "totals", "ours": d[f"total{suffix}"]})], ignore_index=True)


def shuffled(got: dict, ours: pd.DataFrame, games: pd.DataFrame, n: int) -> dict[str, np.ndarray]:
    """Mean value when our lines are dealt to the wrong games of the same season."""
    rng = np.random.default_rng(evl.SEED)
    group = ours["game_id"].str[:4] + ours["market"]
    out: dict[str, list[float]] = {m: [] for m in el.MARKETS}
    for _ in range(n):
        x = ours.assign(ours=ours.groupby(group)["ours"].transform(lambda v: rng.permutation(v.to_numpy())))
        b = bets(got, "monday", x, games)
        for m in el.MARKETS:
            out[m].append(float(b.loc[b["market"] == m, "value"].mean()))
    return {m: np.array(v) for m, v in out.items()}


def verdict(d: pd.DataFrame, b: evl.Boot | None, holm: bool) -> str:
    if b is not None and b.low > 0 and holm and d["real"].mean() > 0:
        return "passes"
    return "inconclusive" if len(d) < MIN_BETS else "fails"


HEAD = ["Bets", "Count", "Value expected", "Value at Pinnacle's close (95%)", "Actual profit (95%)"]


def row(label: str, d: pd.DataFrame) -> list:
    return [label, len(d), "–" if d.empty else f"{100 * d['claimed'].mean():+.1f}%", pct(boot(d, "value")), pct(boot(d, "real"))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("the test has already been run once (Addendum AM)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn, 2003, SEASONS[-1])
    d = pd.read_parquet(OURS)
    kickoff = games.set_index("game_id")["kickoff"]
    moments = {w: g.set_index("game_id")["t"] for w, g in d.groupby("when")}
    with ProcessPoolExecutor(5) as pool:
        got = {x["season"]: x for x in pool.map(load_season, [(s, kickoff, moments) for s in range(FIRST, SEASONS[-1] + 1)])}
    monday, slopes = long(d, "monday", "_no_qb"), {}
    main_ = bets(got, "monday", monday, games, slopes=slopes)
    by = {k: main_[main_["market"] == m] for k, m in TESTS.items()}
    tests = {k: boot(x, "value") for k, x in by.items()}
    holm = evl.holm({k: b.p if b else 1.0 for k, b in tests.items()})
    verdicts = {k: verdict(by[k], tests[k], holm[k]) for k in TESTS}
    random = shuffled(got, monday, games, SHUFFLES)
    beside = {"No ratings, best price alone": bets(got, "monday", monday, games, ratings=False),
              "Tuesday 15:00 UTC": bets(got, "tuesday", long(d, "tuesday", "_no_qb"), games),
              "With the quarterback term": bets(got, "monday", long(d, "monday"), games),
              **{f"At least {100 * t:.0f}%": bets(got, "monday", monday, games, least=t) for t in OTHERS},
              "Every game, best side whatever its value": bets(got, "monday", monday, games, least=None)}
    commit, _ = provenance.git_state(REPO)
    L = ["# Early lines: our ratings and the best price together, 2021–24 (MS-119)", "",
         f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_early_lines`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AM, before any of these prices was compared with our ratings. "
         "Bets are placed on Monday at 12:00 UTC. Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", *HEAD[1:], "Verdict"], [[f"{k}: {m}", *row("", by[k])[1:], f"**{verdicts[k]}**"] for k, m in TESTS.items()]), ""]
    seen = {m: sum(int((got[s]["now"]["monday"][1]["market"] == m).sum()) for s in SEASONS) for m in el.MARKETS}
    total = int(games["season"].isin(SEASONS).sum())
    L += [f"A usable line stood on Monday in {seen['spreads']} (spreads) and {seen['totals']} (totals) of {total} games.", "",
          "## How far lines move toward our ratings", "", "Fitted on earlier seasons only, and used for the season shown: points of line move per point of disagreement.", "",
          table(["Market", *map(str, SEASONS)], [[NAMES[m], *[f"{slopes[(s, m)]:+.3f}" for s in SEASONS]] for m in el.MARKETS]), "",
          "## Where the value is (never claimed)", ""]
    for k, m in TESTS.items():
        x = by[k]
        rows = [row("**All (registered)**", x), *[row(str(s), g) for s, g in x.groupby("season")],
                *[row({("spreads", True): "Home", ("spreads", False): "Away", ("totals", True): "Over", ("totals", False): "Under"}[(m, bool(s))], g) for s, g in x.groupby("side1")],
                *[row(BOOKS.get(b, {"pointsbetus": "PointsBet", "barstool": "Barstool"}.get(b, b)), g) for b, g in x.groupby("book")],
                *[row(n, b[b["market"] == m]) for n, b in beside.items()]]
        r = random[m]
        some = r[~np.isnan(r)]
        average = f"In the {len(some)} deals with any bet, the value averaged {100 * some.mean():+.1f}%. " if len(some) else ""
        L += [f"### {NAMES[m]}", "", table(HEAD, rows), "",
              f"Our lines were also dealt to the wrong games {len(r)} times. {average}"
              f"{100 * (r >= x['value'].mean()).mean():.0f}% of the deals did at least as well as the real ones.", ""]
    L += ["## What this can't see", "", "Limits on early lines, which are low, and refused bets.", "", "_Results and closing lines before 2020: nflverse (CC-BY 4.0)._", ""]
    args.out.write_text("\n".join(L))
    record = {k: {**(b.__dict__ if b else {}), "holm": bool(holm[k]), "verdict": verdicts[k], "bets": len(by[k])} for k, b in tests.items()}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms119-early-lines", inputs=[{"table": "nfl_games", "rows": len(games)}, {"table": "ms119_early", "rows": len(d)}], extra=record))
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
