"""MS-120 player props version 2, on paid 2023-24 prices (research/PREREGISTRATION.md Addendum AL). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_props_v2 --out reports/props-v2.md

Runs once. 2025 is sealed. Analysis of historical prices, not betting advice; reports never carry prices.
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

from . import evaluation as evl
from . import player_data as data
from . import player_features as pf
from . import player_model as pm
from . import props_v2 as pv
from . import provenance
from .data import connect
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_model import BLEND_FILE, CLIP, blended, logit, offset_boot

REPO = Path(__file__).resolve().parents[3]
RECORD = api.root_dir() / "studies" / "props-v2.json"
SEASONS = (2023, 2024)
LEAST, OTHER_BLEND, OTHER_SHARP = 0.02, (0.0, 0.04), (0.01, 0.03)
WORTH = 0.03  # an interval holding 0 is inconclusive if it reaches this
NAMES = {"receptions": "Receptions", "receiving_yards": "Receiving yards", "rushing_yards": "Rushing yards",
         "passing_yards": "Passing yards", "carries": "Rushing attempts", "attempts": "Passing attempts",
         "completions": "Completions", "passing_tds": "Passing touchdowns"}


def load_games(conn) -> pd.DataFrame:
    g = data.games(conn)
    return g[g["season"] <= SEASONS[-1]].assign(kickoff=lambda x: pd.to_datetime(x["kickoff"], utc=True))


def lines_24h(d: pd.DataFrame, kickoff: pd.Series) -> pd.DataFrame:
    """Pinnacle's main home spread and total a day before kickoff."""
    d = d[(d["book"] == "pinnacle") & (((d["market"] == "spreads") & (d["side"] == "HOME")) | ((d["market"] == "totals") & (d["side"] == "OVER")))]
    d = d.astype({"game_id": str, "market": str})
    d = d[d["at"] <= d["game_id"].map(kickoff) - pd.Timedelta(hours=24)]
    d = d.sort_values("at", kind="stable").drop_duplicates(["game_id", "market"], keep="last")
    return d.pivot(index="game_id", columns="market", values="point").rename(columns={"spreads": "spread", "totals": "total"}).astype(float)


def football(games: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(features for every player-game, actual results of every stat). Football data only, through the last test season."""
    years = range(2016, SEASONS[-1] + 1)
    stats, snaps = data.read("stats", years), data.read("snaps", years)
    inj = data.read("injuries", years).rename(columns={"gsis_id": "player_id"})
    snaps["player"] = snaps["player"].map(pv.player_key)  # the stats spell some names differently
    d = pf.played(stats, snaps)
    f = pf.build(d, games[["game_id", "home_team", "neutral_site", "roof", "spread", "total"]], inj)
    f = pv.add_expected_snaps(f, snaps)
    more = pd.concat([pd.read_parquet(data.path("stats", y), columns=["game_id", "player_id", "completions", "passing_tds"]) for y in SEASONS])
    a = d[d["season"].isin(SEASONS)].merge(more, on=["game_id", "player_id"], how="left").fillna({"completions": 0, "passing_tds": 0})
    a = a.drop_duplicates(["game_id", "key"], keep=False)
    actual = a.melt(["game_id", "key"], list(pv.MARKETS.values()), "stat", "actual").astype({"actual": float})
    return f, actual


def _project(job: tuple) -> tuple[str, bool, dict]:
    f, stat, lines, extra = job
    return stat, bool(extra), pv.project(f, stat, lines, SEASONS, extra)


def boot(d: pd.DataFrame, col: str) -> evl.Boot | None:
    d = d.dropna(subset=[col])
    return evl.mean_bootstrap(d, col, "game_id") if d["game_id"].nunique() >= 10 else None


def pct(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{100 * b.value:+.1f}% ({100 * b.low:+.1f} to {100 * b.high:+.1f})"


def num(b: evl.Boot | None) -> str:
    return "–" if b is None else f"{b.value:+.3f} ({b.low:+.3f} to {b.high:+.3f})"


def verdict(b: evl.Boot | None, holm: bool, money: bool = True) -> str:
    """Addendum AL's three outcomes."""
    if b is None:
        return "inconclusive"
    if b.low > 0:
        return "passes" if holm else "fails"
    return "inconclusive" if money and b.high >= WORTH else "fails"


def row(label: str, d: pd.DataFrame) -> list:
    if d.empty:
        return [label, 0, "–", "–", "–", "–"]
    return [label, len(d), f"{100 * (d['side'] == 'under').mean():.0f}%", f"{100 * d['claimed'].mean():+.1f}%", pct(boot(d, "real")), pct(boot(d, "value"))]


HEAD = ["Bets", "Count", "Unders", "Value expected", "Profit per unit (95%)", "Value at Pinnacle's last price, never a claim"]


def groups(label: str, d: pd.DataFrame, books: dict[str, str]) -> list[list]:
    out = [row(f"**{label}**", d)]
    out += [row(str(k), x) for k, x in d.groupby(d["game_id"].str[:4])]
    out += [row(NAMES[k], x) for k, x in d.groupby("stat")]
    out += [row(k.capitalize() + "s", x) for k, x in d.groupby("side")]
    return out + [row(books.get(k, k), x) for k, x in d.groupby("book")]


BOOKS = {"draftkings": "DraftKings", "fanduel": "FanDuel", "betmgm": "BetMGM", "betrivers": "BetRivers", "williamhill_us": "Caesars",
         "hardrockbet": "Hard Rock", "espnbet": "theScore/ESPN Bet"}


def study(q: pd.DataFrame, models: dict[bool, dict[str, dict]], actual: pd.DataFrame, a: float, b: float) -> dict:
    """Everything the report shows. `models[True]` has expected snaps; `models[False]` is AG's inputs."""
    close = pv.last_sharp(q)
    q4 = q[q["stat"].isin(list(pf.STATS))]
    now, day = pv.props(q4, pv.AT), pv.props(q4, pv.DAY)

    def ready(d: pd.DataFrame, m: dict[str, dict]) -> pd.DataFrame:
        d = pv.chances(d, m)
        d = d.assign(diff=logit(d["model"].to_numpy()) - logit(d["market"].to_numpy()), won=d["actual"] > d["line"], event_id=d["game_id"])
        return blended(d, a, b)

    main = ready(now, models[True])
    take = lambda d, least: pv.settle(pv.bets(d, "blend", least), actual, close).dropna(subset=["real"])  # noqa: E731
    one = take(main, LEAST)
    three = pv.settle(pv.better_than_sharp(q, LEAST), actual, close).dropna(subset=["real"])
    decided = main[main["actual"] != main["line"]]  # a push says nothing about over or under
    tests = {"AL-1": boot(one, "real"), "AL-2": offset_boot(decided), "AL-3": boot(three, "real")}
    p = {k: x.p if x else 1.0 for k, x in tests.items()}
    holm = evl.holm(p)
    return {"tests": tests, "holm": holm, "verdicts": {k: verdict(x, holm[k], k != "AL-2") for k, x in tests.items()},
            "offered": len(now), "main": main, "decided": decided, "one": one, "three": three,
            "blend": {t: take(main, t) for t in OTHER_BLEND}, "old": take(ready(now, models[False]), LEAST), "day": take(ready(day, models[True]), LEAST),
            "sharp": {t: pv.settle(pv.better_than_sharp(q, t), actual, close).dropna(subset=["real"]) for t in OTHER_SHARP}}


def errors(models: dict[bool, dict[str, dict]]) -> list[list]:
    out = []
    for stat in pf.STATS:
        new, old = models[True][stat], models[False][stat]
        x = new["rows"].merge(old["rows"][["game_id", "key", "mean"]], on=["game_id", "key"], suffixes=("", "_old"))
        dev = [float(pm.mean_poisson_deviance(x["actual"].clip(lower=0), x[c])) for c in ("mean", "mean_old")]
        s = new["params"]
        out.append([NAMES[stat], len(x), f"{(x['actual'] - x['mean']).abs().mean():.2f}", f"{(x['actual'] - x['mean_old']).abs().mean():.2f}",
                    f"{100 * (dev[0] / dev[1] - 1):+.1f}%", f"{s['max_leaf_nodes']} / {s['min_samples_leaf']} / {s['max_iter']}", new["width"]])
    return out


def loss(d: pd.DataFrame, c: str) -> str:
    return f"{pm.log_loss(np.clip(d[c].to_numpy(float), *CLIP), d['won'].to_numpy(bool)):.4f}"


def report(s: dict, models: dict, commit: str, now: str) -> str:
    t, v = s["tests"], s["verdicts"]
    d = s["decided"]
    cal = d.assign(q=pd.qcut(d["model"], 5, labels=False)).groupby("q").agg(n=("won", "size"), model=("model", "mean"), market=("market", "mean"), won=("won", "mean"))
    three = s["three"]
    L = ["# Player props, version 2: 2023–24 (MS-120)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_props_v2`._", "",
         "Registered in `research/PREREGISTRATION.md`, Addendum AL, before any of these prices was compared with a projection or a result. "
         "Intervals: 95%, resampling games. **Analysis, not betting advice.**", "",
         table(["Test", "Result (95%)", "Bets or props", "Verdict"], [
             ["AL-1: profit from betting the blend of model and market", pct(t["AL-1"]), len(s["one"]), f"**{v['AL-1']}**"],
             ["AL-2: weight the model earns beside the market", num(t["AL-2"]), len(d), f"**{v['AL-2']}**"],
             ["AL-3: profit from prices 2% better than Pinnacle's", pct(t["AL-3"]), len(three), f"**{v['AL-3']}**"]]), "",
         f"Of {s['offered']:,} props with a market price 1.5 hours before kickoff, {len(s['main']):,} belong to a player who played and had enough "
         "recent opportunities to project.", "",
         "## AL-1: betting the blend", "", table(HEAD, groups("All (registered)", s["one"], BOOKS)), "",
         "### Beside it (never claimed)", "",
         table(HEAD, [*[row(f"At least {100 * k:.0f}%", x) for k, x in s["blend"].items()], row("Without expected snaps (version 1's inputs)", s["old"]),
                      row("24 hours before kickoff", s["day"])]), "",
         "## AL-2: does the model know something?", "",
         table(["Props", "Count", "Weight (95%)", "Log loss: market", "Model alone", "Blend"],
               [[n, len(x), num(offset_boot(x)), loss(x, "market"), loss(x, "model"), loss(x, "blend")] for n, x in
                [("**All (registered)**", d), *[(str(k), x) for k, x in d.groupby("season")], *[(NAMES[k], x) for k, x in d.groupby("stat")]]]), "",
         "Chance of going over against what happened, in fifths of the model's probability:", "",
         table(["Props", "Model", "Market", "Went over"], [[int(r.n), f"{100 * r.model:.1f}%", f"{100 * r.market:.1f}%", f"{100 * r.won:.1f}%"] for r in cal.itertuples()]), "",
         "## AL-3: prices better than Pinnacle's", "", table(HEAD, groups("All (registered)", three, BOOKS)), "",
         "### Beside it (never claimed)", "",
         table(HEAD, [*[row(f"At least {100 * k:.0f}%", x) for k, x in s["sharp"].items()], *[row(f"First seen {k:g} hours before", x) for k, x in three.groupby("h")]]), "",
         "## The projection", "", "Error on 2023–24 with and without expected snaps. Settings were chosen on 2020–22.", "",
         table(["Stat", "Player-games", "Mean error", "Without expected snaps", "Change in deviance", "Leaves / smallest leaf / trees", "Kernel width"], errors(models)), "",
         "## What this can't see", "", "Prop limits, whether a price could be bet, and news after the final injury report.", "",
         "_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RECORD.exists():
        ap.error("the test has already been run once (Addendum AL)")
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pv.quotes(api.load("props", SEASONS), kickoff)
    lines = lines_24h(api.load("main", SEASONS, columns=["game_id", "at", "book", "market", "side", "point"]), kickoff)
    f, actual = football(games)
    jobs = [(f, s, lines, extra) for s in pf.STATS for extra in (pv.SNAPS, ())]
    models: dict[bool, dict[str, dict]] = {True: {}, False: {}}
    with ProcessPoolExecutor(6) as pool:
        for stat, new, m in pool.map(_project, jobs):
            models[new][stat] = m
    w = json.loads(BLEND_FILE.read_text())
    s = study(q, models, actual, w["a"], w["b"])
    commit, _ = provenance.git_state(REPO)
    text = report(s, models, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    args.out.write_text(text)
    record = {k: {**b.__dict__, "holm": bool(s["holm"][k]), "verdict": s["verdicts"][k]} for k, b in s["tests"].items() if b}
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=1))
    provenance.write_run_record(args.out, provenance.run_record("ms120-props-v2", inputs=[
        {"table": "nfl_games", "rows": len(games)}, {"table": "the-odds-api props", "rows": len(q)}], extra=record))
    print("\n".join(text.splitlines()[:14]))


if __name__ == "__main__":
    main()
