"""MS-177: do the measured links between bets in one game give the right joint chances? (Addendum BP-2). Free nflverse data only, no prices but closing lines.

    python -m marketscope_research.run_same_game --out reports/same-game.md

Fits on 2018-21, checks on 2022-24, and writes `same_game_rule.json` and the site's copy once. A rerun must give the same rule. Analysis, not betting advice.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import mos_forecasts as mos
from . import player_data as data
from . import player_features as pf
from . import player_model as pm
from . import provenance
from . import same_game as sg
from . import scoring_model as sc
from .props_v2 import player_key
from .run_early_totals import table
from .run_scoring_model import read_plays

REPO = Path(__file__).resolve().parents[3]
RULE = Path(__file__).parent / "same_game_rule.json"
SITE = REPO / "packages/shared/src/generated/same-game-rule.json"
SEASONS = range(2016, 2025)
SEED = 2026
TREES = {"receiving_yards": (7, 200, 150, 0.10), "rushing_yards": (7, 200, 150, 0.05), "passing_yards": (7, 50, 75, 0.05)}  # Addendum AG's settings


# --- legs --------------------------------------------------------------------------------------------------------------

def week_number(season, week) -> np.ndarray:
    return np.asarray(season) * 30 + np.asarray(week)


def implied(o) -> np.ndarray:
    o = np.asarray(o, float)
    with np.errstate(divide="ignore"):  # the branch that isn't used
        return np.where(o > 0, 100 / (o + 100), -o / (100 - o))


def fair(a, b) -> np.ndarray:
    """The first side's chance without the margin (Shin's method for two outcomes)."""
    q1, q2 = implied(a), implied(b)
    return np.where(q1 + q2 > 1, 0.5 + (q1 - q2) / 2, np.nan)


def game_legs(g: pd.DataFrame) -> pd.DataFrame:
    """Home win, home cover, over, and each team over the points its lines imply. g: every season since 2010."""
    g = g[(g["season"] >= 2010) & g["home_score"].notna() & g["spread_line"].notna()].reset_index(drop=True)
    margin, points = g["home_score"] - g["away_score"], g["home_score"] + g["away_score"]
    base = pd.DataFrame({"game_id": g["game_id"], "season": g["season"], "week": g["week"], "who": "game", "team": g["home_team"], "home": True,
                         "favorite": np.where(g["spread_line"] >= 0, 1, -1), "first": True})
    beat = lambda x: np.select([x > 0, x < 0], [1.0, 0.0], np.nan)  # noqa: E731  a push voids the leg
    rows = [base.assign(kind="margin", leg="win", raw=fair(g["home_moneyline"], g["away_moneyline"]), y=beat(margin), beyond=margin - g["spread_line"], first=False),
            base.assign(kind="margin", leg="cover", raw=fair(g["home_spread_odds"], g["away_spread_odds"]), y=beat(margin - g["spread_line"]), beyond=margin - g["spread_line"]),
            base.assign(kind="total", leg="over", raw=fair(g["over_odds"], g["under_odds"]), y=beat(points - g["total_line"]), beyond=points - g["total_line"])]
    for home in (True, False):
        want = (g["total_line"] + (1 if home else -1) * g["spread_line"]) / 2
        miss = (g["home_score"] if home else g["away_score"]) - want
        line = np.floor(want) + 0.5
        rows.append(base.assign(kind="points", leg="points", who=np.where(home, g["home_team"], g["away_team"]), team=np.where(home, g["home_team"], g["away_team"]), home=home,
                                raw=np.nan, need=line - want, y=beat(miss - (line - want)), beyond=miss))
    d = pd.concat(rows, ignore_index=True)
    at = d["kind"] == "points"
    for y in range(SEASONS.start, SEASONS.stop):  # earlier seasons' misses give the chance
        past = np.sort(d.loc[at & (d["season"] < y), "beyond"].to_numpy())
        now = at & (d["season"] == y)
        d.loc[now, "raw"] = 1 - np.searchsorted(past, d.loc[now, "need"], side="right") / len(past)
    return d[d["season"].between(sg.FIT[0], sg.CHECK[-1])].drop(columns="need")


def yard_legs(job: tuple[str, pd.DataFrame]) -> pd.DataFrame:
    """One line per player and game. The chance uses games of earlier seasons; the normal score, for fitting only, the other fitting seasons."""
    stat, d = job
    e = pf.eligible(d, stat)
    e = e[e["position"] == {"passing_yards": "QB", "rushing_yards": "RB"}[stat]] if stat != "receiving_yards" else e
    leaves, smallest, trees, width = TREES[stat]
    past = pm.rolling(pf.eligible(d, stat), stat, {"max_leaf_nodes": leaves, "min_samples_leaf": smallest, "max_iter": trees}, range(sg.FIT[0], sg.CHECK[-1] + 1))
    now = past[past["player_id"].isin(e["player_id"]) & past["position"].isin(e["position"].unique())].reset_index(drop=True)
    pick = np.random.default_rng([SEED, len(stat)]).integers(0, len(sg.MULTIPLES), len(now))
    now["line"] = np.maximum(np.floor(np.array(sg.MULTIPLES)[pick] * now["mean"]), 0) + 0.5
    now["raw"] = now["beyond"] = np.nan
    for y, g in now.groupby("season"):
        library = past[past["season"] < y]
        if len(library):
            now.loc[g.index, "raw"] = pm.p_over(library, stat, g["mean"].to_numpy(), g["line"].to_numpy(), width)
        if y in sg.FIT:
            library = past[past["season"].isin(sg.FIT) & (past["season"] != y)]
            over, tie = (pm.p_over(library, stat, g["mean"].to_numpy(), g[stat].to_numpy() - x, width) for x in (0.0, 0.5))
            now.loc[g.index, "beyond"] = 1 - (over + tie) / 2
    now["y"] = (now[stat] > now["line"]).astype(float)
    kind = sg.YARDS[stat]
    kinds = np.where(now["mean"] >= sg.MAIN_RECEIVER, "rec1", "rec2") if kind == "rec" else kind
    return now[["game_id", "season", "week", "player_id", "team", "raw", "y", "beyond"]].rename(columns={"player_id": "who"}).assign(kind=kinds, leg=kinds, first=True)


def touchdown_legs(stats: pd.DataFrame, snaps: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """Addendum AT's model, as `run_scoring_model.model` runs it, one season earlier and without a database."""
    plays, snaps = read_plays(SEASONS), snaps.assign(player=snaps["player"].map(player_key))
    games = g[g["season"].isin(SEASONS)].assign(spread=lambda x: -x["spread_line"], total=lambda x: x["total_line"])[["game_id", "season", "home_team", "away_team", "spread", "total"]]
    d = sc.past(sc.player_games(pf.played(stats, snaps), plays))
    t = sc.expected_team(sc.team_games(games, plays))
    other = t[["game_id", "team", "mu_all"]].rename(columns={"team": "opponent", "mu_all": "other_all"})
    d = d.merge(t[["game_id", "team", "opponent", "mu", "mu_all"]].merge(other, on=["game_id", "opponent"]), on=["game_id", "team"])
    scored = plays[(plays["touchdown"] == 1) & plays["td_player_id"].notna()].drop_duplicates("game_id").set_index("game_id")["td_player_id"]
    d["first"] = (d["game_id"].map(scored) == d["player_id"]).astype(int)
    d, _ = sc.predict(sc.shares(d, first=2019))
    d = d[d["p_any"] >= sg.LEAST_TD]
    kinds = d["position"].map({"QB": "td_qb", "RB": "td_run", "WR": "td_catch", "TE": "td_catch"})
    return d[["game_id", "season", "week", "player_id", "team"]].rename(columns={"player_id": "who"}).assign(raw=d["p_any"], y=(d["tds"] >= 1).astype(float), beyond=np.nan, kind=kinds, leg=kinds, first=True)


def all_legs() -> pd.DataFrame:
    g = mos.schedule()
    stats, snaps, injuries = (data.read(k, SEASONS) for k in ("stats", "snaps", "injuries"))
    snaps["player"] = snaps["player"].map(player_key)
    injuries = injuries.rename(columns={"gsis_id": "player_id"})
    use = g[g["season"].isin(SEASONS)].assign(neutral_site=lambda x: x["location"] == "Neutral", spread=lambda x: -x["spread_line"], total=lambda x: x["total_line"])
    d = pf.build(pf.played(stats, snaps), use[["game_id", "home_team", "neutral_site", "roof", "spread", "total"]], injuries)
    with ProcessPoolExecutor(4, mp_context=mp.get_context("spawn")) as pool:
        yards = [pool.submit(yard_legs, (s, d)) for s in sg.YARDS]
        td = pool.submit(touchdown_legs, stats, snaps, g)
        players = pd.concat([*(y.result() for y in yards), td.result()], ignore_index=True)
    where = g.assign(home_team=g["home_team"].replace(pf.MOVED)).set_index("game_id")
    players["home"] = players["team"] == players["game_id"].map(where["home_team"])
    players["favorite"] = np.where(players["game_id"].map(where["spread_line"]) >= 0, 1, -1)
    game = game_legs(g)
    game[["who", "team"]] = game[["who", "team"]].replace(pf.MOVED)
    legs = pd.concat([game, players], ignore_index=True)
    legs["t"] = week_number(legs["season"], legs["week"])
    return finish(legs)


def finish(legs: pd.DataFrame) -> pd.DataFrame:
    """Drops void legs, moves each kind's chances by its last 17 weeks, and turns results into normal scores for the fit."""
    legs = legs[legs["y"].notna() & (legs["raw"].notna() | legs["beyond"].notna())].reset_index(drop=True)
    known = legs["raw"].notna()
    legs["raw"] = legs["raw"].clip(0.01, 0.99)
    legs.loc[known, "p"] = sg.shifted(legs[known])
    legs["z"] = np.nan
    fits = legs["season"].isin(sg.FIT) & legs["beyond"].notna()
    for _, g in legs[fits].groupby("kind"):
        legs.loc[g.index, "z"] = norm.ppf(g["beyond"].clip(0.005, 0.995)) if g["kind"].iloc[0] in ("pass", "rec1", "rec2", "rush") else sg.normal_score(g["beyond"])
    return sg.ordered(legs)


# --- the study -------------------------------------------------------------------------------------------------------------

def study(legs: pd.DataFrame) -> dict:
    pr = sg.pairs(legs)
    fits = sg.fit(pr)
    check = pr[pr["season"].isin(sg.CHECK) & pr["p1"].notna() & pr["p2"].notna()]
    s = sg.sides(check, fits)
    families = {f: sg.judge(x) for f, x in s.groupby("family")}
    passed = {f for f, x in families.items() if x["passes"]}
    held = legs["season"].isin(sg.CHECK)
    drawn = {k: sg.slips(legs, check, fits, passed, k) for k in (3, 4)} if passed else {}
    sizes = {k: sg.judge(x) for k, x in drawn.items() if len(x)}
    wrong = {f: sg.judge(x) for f, x in sg.sides(sg.elsewhere(check), fits).groupby("family")}
    beside = {}
    for name, p in (("Without the 17-week shift", legs["raw"]), ("Each season right on average", sg.season_right(legs))):
        x = check.assign(p1=p.to_numpy()[check["i"]], p2=p.to_numpy()[check["j"]])
        beside[name] = {f: sg.judge(v) for f, v in sg.sides(x, fits).groupby("family")}
    for y in sg.CHECK:
        beside[str(y)] = {f: sg.judge(v) for f, v in s[s["season"] == y].groupby("family")}
    return {"fits": fits, "families": families, "sizes": sizes, "wrong": wrong, "beside": beside, "sides": s, "kinds": {k: by_kind(x) for k, x in s.groupby("key")}, "legs": legs[held & legs["p"].notna()], "drawn": drawn}


def by_kind(x: pd.DataFrame) -> list[str]:
    """Hits over expected for one pair of kinds: pairs that help, then pairs that hurt."""
    return [span(sg.ratio(v, "hit", "est", 1000, SEED)) if len(v) else "–" for v in (x[x["est"] > x["flat"]], x[x["est"] < x["flat"]])]


def rule(s: dict) -> dict:
    keep = lambda x: {"passes": x["passes"], "low": round(min(1.0, x["helps"][1]), 3)}  # noqa: E731
    return {"addendum": "BP", "fitted": list(sg.FIT), "checked": list(sg.CHECK), "mainReceiver": sg.MAIN_RECEIVER, "links": {k: v["r"] for k, v in s["fits"].items()},
            "families": {str(k): {"name": sg.FAMILIES[k], **keep(v)} for k, v in s["families"].items()}, "sizes": {str(k): keep(v) for k, v in s["sizes"].items()}}


def span(r, digits: int = 2) -> str:
    return "–" if np.isnan(r[0]) else f"{r[0]:.{digits}f} ({r[1]:.{digits}f} to {r[2]:.{digits}f})"


def small(r) -> str:
    return f"{1000 * r[0]:+.2f} ({1000 * r[1]:+.2f} to {1000 * r[2]:+.2f})"


def report(s: dict, commit: str) -> str:
    row = lambda name, x: [name, f"{x['n']:,}", small(x["gain"]), span(x["helps"]), f"{x['helps_flat']:.2f}", span(x["hurts"]), f"{x['hurts_flat']:.2f}", "**passes**" if x["passes"] else "doesn't pass"]  # noqa: E731
    head = ["Bets", "Combinations", "Change in log loss × 1,000", "Pairs that help: hits ÷ expected", "if multiplied", "Pairs that hurt: hits ÷ expected", "if multiplied", "Result"]
    legs = s["legs"]
    fifths = []
    for f, x in s["sides"].groupby("family"):
        q = x.groupby(pd.qcut(x["est"], 5, labels=False, duplicates="drop"))
        fifths.append([sg.FAMILIES[f], *(f"{100 * v['est'].mean():.1f}% → {100 * v['hit'].mean():.1f}%" for _, v in q)])
    names = {1: "Result, total, points", 2: "QB + receivers", 3: "Scorer + game", 4: "Runner + game", 5: "Passing + game", 6: "Scorer + yards", 7: "Two scorers", 8: "Other"}
    L = ["# How bets in one NFL game move together, 2018–24 (MS-177)", "", f"_Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC · commit `{commit[:7]}` · reproduce with `marketscope_research.run_same_game`._", "",
         "Rules: `research/PREREGISTRATION.md`, Addendum BP-2, committed first. Links fitted on 2018–21 and checked on 2022–24. 95% intervals, resampling games. "
         "**A check of a tool on closing lines and our own player estimates, not on sportsbook prices for these bets, and not betting advice.**", "",
         "## 1. The check", "", "A family passes when its log loss beats multiplying the chances, and hits divided by expected hits is within 5% with an interval inside 0.90 to 1.10, for pairs that help each other and pairs that hurt.", "",
         table(head, [row(sg.FAMILIES[f], x) for f, x in s["families"].items()] + [row(f"{k} legs", x) for k, x in s["sizes"].items()]), "",
         "## 2. The proof: each second bet taken from another game", "", "Nothing links them, so the links must lose to multiplying (a change above zero).", "",
         table(["Bets", "Change in log loss × 1,000"], [[sg.FAMILIES[f], small(x["gain"])] for f, x in s["wrong"].items()]), "",
         "## 3. Estimate → what happened, by fifths of the estimate", "", table(["Bets", "Lowest", "Second", "Middle", "Fourth", "Highest"], fifths), "",
         "## 4. Hits ÷ expected for pairs that help each other, other ways (never claimed)", "",
         table(["Way", *(names[f] for f in s["families"])], [[n, *(span(x["helps"]) for x in v.values())] for n, v in s["beside"].items()]), "",
         "## 5. Each kind of bet on its own, 2022–24", "",
         table(["Kind", "Bets", "Expected", "Happened"], [[k, f"{len(x):,}", f"{100 * x['p'].mean():.1f}%", f"{100 * x['y'].mean():.1f}%"] for k, x in legs.groupby("leg")]), "",
         "## 6. The links", "", "0 is no link, 1 is moving in lockstep. The last two columns are hits ÷ expected in the check, each kind apart, never claimed. Margins are from the player's team's side, or the favorite's with a total. `rec1` is a receiver projected for 50 yards or more, `rec2` for fewer.", "",
         table(["First", "Second", "Who", "Link", "Pairs, 2018–21", "2022–24, pairs that help", "Pairs that hurt"], [[*k.split("|"), f"{v['r']:+.2f}", f"{v['n']:,}", *s["kinds"].get(k, ["–", "–"])] for k, v in s["fits"].items()]), "",
         "## What this can't see", "",
         "What sportsbooks charge for these slips: no past price is free. Our own estimates of each player know less than a sportsbook's, so links between two players' yards may be a little too high for use with market prices. The closing line has no time stamp.", "",
         "_Schedules, closing lines, plays and player stats: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    legs = all_legs()
    s = study(legs)
    if RULE.exists() and json.loads(RULE.read_text()) != rule(s):
        ap.error(f"{RULE.name} is frozen (Addendum BP), and this run gives another rule")
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(s, commit))
    if not RULE.exists():
        for f in (RULE, SITE):
            f.write_text(json.dumps(rule(s), indent=2) + "\n")
    provenance.write_run_record(args.out, provenance.run_record("ms177-same-game", inputs=[{"table": "nflverse legs", "rows": len(legs)}], params=[RULE]))
    print(args.out.read_text())


if __name__ == "__main__":
    main()
