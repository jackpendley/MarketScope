"""MS-128 chooses the one props rule for the final test, on 2023-24 (research/PREREGISTRATION.md Addendum AP). Read-only.

    STUDY_DATABASE_URL=... .venv/bin/python -m marketscope_research.run_prop_gaps --out reports/prop-gaps.md

Development on opened seasons: it makes no claim. 2025 and 2026 are sealed. Reports never carry prices.
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import player_features as pf
from . import prop_gaps as pg
from . import props_v2 as pv
from . import provenance
from .data import connect
from .lake import store
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import BOOKS, NAMES, SEASONS, _project, boot, football, lines_24h, load_games, pct

REPO = Path(__file__).resolve().parents[3]
RULE = Path(__file__).parent / "prop_rule.json"
PER_WEEK, PER_GAME = 15, 2
SURE = 0.90
CANDIDATES = {"C1": "Corrected price", "C2": "Ridge model of results", "C3": "Boosted trees on line moves"}


def main_moves(d: pd.DataFrame, kickoff: pd.Series, looks: tuple[float, ...]) -> pd.DataFrame:
    """How far Pinnacle's home spread and total moved in the six hours before each look."""
    d = d[(d["book"] == "pinnacle") & (((d["market"] == "spreads") & (d["side"] == "HOME")) | ((d["market"] == "totals") & (d["side"] == "OVER")))]
    d = d.astype({"game_id": str, "market": str}).sort_values("at", kind="stable")
    ask = pd.DataFrame([(g, h, k - pd.Timedelta(hours=h + back), back) for g, k in kickoff.items() for h in looks for back in (0, 6)], columns=["game_id", "h", "at", "back"])
    ask = ask.sort_values("at", kind="stable").assign(at=lambda x: x["at"].astype("datetime64[ms, UTC]"))
    out = []
    for m, name in (("spreads", "spread_move"), ("totals", "total_move")):
        x = pd.merge_asof(ask, d[d["market"] == m][["game_id", "at", "point"]], on="at", by="game_id", tolerance=pd.Timedelta(hours=2))
        x = x.pivot(index=["game_id", "h"], columns="back", values="point")
        out.append((x[0] - x[6]).rename(name))
    return pd.concat(out, axis=1).reset_index()


def with_football(d: pd.DataFrame, f: pd.DataFrame, models: dict[str, dict], moves: pd.DataFrame) -> pd.DataFrame:
    """Adds the inputs that come from football data. Team news counts from 24 hours out, once the final report is known."""
    own = f.drop_duplicates(["game_id", "key"], keep=False)[["game_id", "key", "home_team", "expected_snaps", "absent_targets", "absent_carries"]]
    d = d.merge(own, on=["game_id", "key"], how="left").merge(moves, on=["game_id", "h"], how="left")
    d["spread_move"] = d["spread_move"] * np.where(d["team"] == d["home_team"], 1.0, -1.0)
    late = d["h"] <= 24
    d[["absent_targets", "absent_carries"]] = d[["absent_targets", "absent_carries"]].where(late)
    on = ["game_id", "key", "stat", "line"]
    m = pv.chances(d[on].drop_duplicates(), models)[[*on, "model"]]
    d = d.merge(m, on=on, how="left")
    d["our_gap"] = (np.where(d["side"] == "over", d["model"], 1 - d["model"]) - d["p_side"]).astype(float)
    d["our_gap"] = d["our_gap"].where(late)
    return d.drop(columns=["home_team", "model"])


def finish(b: pd.DataFrame, q: pd.DataFrame, r: dict) -> pd.DataFrame:
    """Settled bets, with value at Pinnacle's last price."""
    b = b.assign(real=pv.profit(b["side"], b["line"], b["price"], b["actual"]))
    b["value"] = pg.closing(b, q, r) * b["price"] - 1 if len(b) else np.nan
    return b.dropna(subset=["real"])


def one_way(d: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, train: int, test: int) -> dict:
    """Fits every candidate on `train` and bets `test`."""
    in_season = lambda x, y: x[x["game_id"].str[:4] == str(y)].reset_index(drop=True)  # noqa: E731
    a, b, qa, qb = in_season(d, train), in_season(d, test), in_season(q, train), in_season(q, test)
    r = pg.ratios(actual[actual["game_id"].str[:4] == str(train)], pg.last_prices(qa))
    shift = pg.shifts(qa, actual)
    base = {"a": pg.corrected(a, shift), "b": pg.corrected(b, shift)}
    count = len(pg.choose(a, a["claimed"].to_numpy(), pg.LEAST))
    bets = {"plain": pg.choose(b, b["claimed"].to_numpy(), pg.LEAST)}

    def take(name: str, chance_a: np.ndarray, chance_b: np.ndarray) -> None:
        cut = pg.cutoff(a, chance_a * a["price"].to_numpy() - 1, count)
        bets[name] = pg.choose(b, chance_b * b["price"].to_numpy() - 1, cut)

    take("C1", base["a"], base["b"])
    known = (a["actual"].notna() & (a["actual"] != a["line"])).to_numpy()
    won = np.where(a["side"] == "over", a["actual"] > a["line"], a["actual"] < a["line"]).astype(float)
    ridge = pg.fit_ridge(a[known].reset_index(drop=True), base["a"][known], won[known])

    def refit(rows: np.ndarray) -> pg.Ridge:
        x = rows & known
        return pg.Ridge(ridge.strength).fit(a[x], base["a"][x], won[x], pg.weights(a[x]))

    take("C2", pg.held_out(a, refit, base["a"]), ridge.chance(b, base["b"]))
    move = pg.closing(a, qa, pg.ratios(actual[actual["game_id"].str[:4] == str(test)], pg.last_prices(qb))) - a["p_side"].to_numpy()
    take("C3", pg.held_out(a, lambda rows: pg.Trees().fit(a[rows], move[rows]), base["a"]), pg.Trees().fit(a, move).chance(b, base["b"]))
    out = {k: finish(x, qb, r) for k, x in bets.items()}
    six = pg.choose(b[b["h"].isin(pg.SIX)], b.loc[b["h"].isin(pg.SIX), "claimed"].to_numpy(), pg.LEAST)
    return {"bets": out, "six": finish(six, qb, r), "shift": shift, "ridge": ridge.strength}


def _one_way(job: tuple) -> dict:
    return one_way(*job)


def added(hourly: pd.DataFrame, six: pd.DataFrame) -> pd.DataFrame:
    x = hourly.merge(six[pg.ONCE], on=pg.ONCE, how="left", indicator=True)
    return x[x["_merge"] == "left_only"].drop(columns="_merge")


def decide(ways: dict[int, dict]) -> tuple[str, dict[str, dict]]:
    """Addendum AP's choice: the lowest-numbered candidate that beats the plain rule in both seasons and in 90% of resamples."""
    both = lambda k: pd.concat([w["bets"][k] for w in ways.values()], ignore_index=True)  # noqa: E731
    facts, winner = {}, "plain"
    for k in CANDIDATES:
        better = [w["bets"][k]["real"].mean() > w["bets"]["plain"]["real"].mean() for w in ways.values()]
        facts[k] = {"both": all(better), "sure": pg.compare(both(k), both("plain"))}
        if winner == "plain" and all(better) and facts[k]["sure"] >= SURE:
            winner = k
    return winner, facts


def who_moves(b: pd.DataFrame, q: pd.DataFrame) -> list[list]:
    """For bets whose line both still post at the last look: how far each had moved. A gap closes when the book comes to
    Pinnacle or Pinnacle comes to the book."""
    on = [*pg.PROP, "line", "book"]
    pin = q[q["book"] == pv.SHARP]
    at = b.merge(q[[*on, "h", "p"]].rename(columns={"p": "book_then"}), on=[*on, "h"])
    at = at.merge(q[q["h"] == pg.SIX[-1]][[*on, "p"]].rename(columns={"p": "book_last"}), on=on)
    at = at.merge(pin[pin["h"] == pg.SIX[-1]][[*pg.PROP, "line", "p"]].rename(columns={"p": "pin_last"}), on=[*pg.PROP, "line"])
    at = at[at["h"] > pg.SIX[-1]]
    sign = np.where(at["side"] == "over", 1, -1)
    gap = (at["p"] - at["book_then"]) * sign
    out = []
    for name, x in (("The book moved toward Pinnacle", (at["book_last"] - at["book_then"]) * sign), ("Pinnacle moved toward the book", (at["p"] - at["pin_last"]) * sign)):
        out.append([name, f"{100 * x.sum() / gap.sum():.0f}%"])
    left = (at["pin_last"] - at["book_last"]) * sign
    return [*out, ["Still there at the last look", f"{100 * left.sum() / gap.sum():.0f}%"], ["Bets counted", len(at)]]


HEAD = ["Bets", "Count", "Unders", "Profit per unit (95%)", "Value at Pinnacle's last price"]


def row(label: str, d: pd.DataFrame) -> list:
    if d.empty:
        return [label, 0, "–", "–", "–"]
    return [label, len(d), f"{100 * (d['side'] == 'under').mean():.0f}%", pct(boot(d, "real")), pct(boot(d, "value"))]


def short_list(d: pd.DataFrame, score: np.ndarray, weeks: int) -> float:
    """The cutoff that averages PER_WEEK bets with at most PER_GAME in a game."""
    lo, hi = 0.0, 0.3
    for _ in range(20):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if len(pg.at_most(pg.choose(d, score, mid), PER_GAME)) > PER_WEEK * weeks else (lo, mid)
    return hi


def report(s: dict, commit: str, now: str) -> str:
    ways, looks = s["ways"], s["looks"]
    every = lambda k: pd.concat([w["bets"][k] for w in ways.values()], ignore_index=True)  # noqa: E731
    plain, six, more = every("plain"), pd.concat([w["six"] for w in ways.values()]), s["added"]
    L = ["# Which prop price gaps are real: choosing one rule on 2023–24 (MS-128)", "",
         f"_Generated {now} · commit `{commit[:7]}` · reproduce with `marketscope_research.run_prop_gaps`._", "",
         "Procedure registered in `research/PREREGISTRATION.md`, Addendum AP. **Development on opened seasons: nothing here is a claim.** "
         "The rule it ends with is tested once, on sealed 2025 and 2026 (MS-132). Intervals: 95%, resampling games. Analysis, not betting advice.", "",
         f"**The rule that goes forward: {'the plain rule' if s['winner'] == 'plain' else CANDIDATES[s['winner']].lower()}, at {looks} looks.**", "",
         "## Step 1: more looks", "",
         table(HEAD, [row("Six looks", six), row("Hourly looks", plain) if s["hourly"] else row("Hourly looks", s["hourly_plain"]),
                      *[row(f"Added by hourly looks, {y}", x) for y, x in more.groupby(more["game_id"].str[:4])]]), "",
         "The hourly version is used if the added bets are worth more than zero at Pinnacle's last price in both seasons.", "",
         "## Step 2: the plain rule or a model", "", "Each candidate is fitted on one season and bets the other.", "",
         table([*HEAD, "Better in both seasons", "Better in resamples"],
               [[*row("**Plain rule**", plain), "–", "–"], *[[*row(n, every(k)), "yes" if s["facts"][k]["both"] else "no", f"{100 * s['facts'][k]['sure']:.0f}%"] for k, n in CANDIDATES.items()]]), "",
         table(HEAD, [row(f"{n}, {y}", w["bets"][k]) for k, n in {"plain": "Plain rule", **CANDIDATES}.items() for y, w in ways.items()]), "",
         f"A candidate needs a higher profit in both seasons and in {100 * SURE:.0f}% of resamples.", "",
         "## Pinnacle's lean, by stat", "", "How far Pinnacle's price for the over was from what happened, in points of chance near even odds. Below zero: overs priced too high. "
         "Zero: odd and even weeks disagreed.", "",
         table(["Stat", *[str(y) for y in SEASONS]], [[NAMES[k], *[f"{25 * s['by_season'][y].get(k, 0):+.1f}" for y in SEASONS]] for k in NAMES]), "",
         "## Who closes a gap?", "", table(["The plain rule's bets", "Share of the gap"], s["who"]), "",
         "## Step 3: the short list", "", f"The same rule at {100 * s['short_cut']:.1f}% or better, at most {PER_GAME} per game: about {PER_WEEK} bets a week.", "",
         table(HEAD, [row("**Short list**", s["short"]), *[row(y, x) for y, x in s["short"].groupby(s["short"]["game_id"].str[:4])]]), "",
         "Its cutoff was chosen on these same seasons.", "",
         "## The rule that goes forward, in parts", "",
         table(HEAD, [*[row(NAMES[k], x) for k, x in s["final"].groupby("stat")], *[row(BOOKS[k], x) for k, x in s["final"].groupby("book")],
                      *[row(n, x) for n, x in s["final"].groupby(pd.cut(s["final"]["h"], [0, 0.5, 3, 12, 24, 48], labels=["Last half hour", "1 to 3 hours before", "4 to 12", "13 to 24", "48"]), observed=True)]]), "",
         "_Player stats and injuries: nflverse (CC-BY 4.0); snap counts: PFR via nflverse._", ""]
    return "\n".join(L)


def study(d: pd.DataFrame, q: pd.DataFrame, actual: pd.DataFrame, pool=None) -> dict:
    d = d.merge(actual, on=pg.PROP, how="left")
    run = lambda x, y: dict(zip(reversed(SEASONS), (pool.map if pool else map)(_one_way, [(x, y, actual, a, b) for a, b in (SEASONS, SEASONS[::-1])])))  # noqa: E731
    ways = run(d, q)
    hourly_plain = pd.concat([w["bets"]["plain"] for w in ways.values()], ignore_index=True)
    more = added(hourly_plain, pd.concat([w["six"] for w in ways.values()]))
    by = more.groupby(more["game_id"].str[:4])["value"].mean()
    hourly = len(by) == len(SEASONS) and bool((by > 0).all())
    if not hourly:
        d, q = d[d["h"].isin(pg.SIX)].reset_index(drop=True), q[q["h"].isin(pg.SIX)].reset_index(drop=True)
        ways = run(d, q)
    ways = dict(sorted(ways.items()))
    winner, facts = decide(ways)
    shift = pg.shifts(q, actual)
    plain = pd.concat([w["bets"]["plain"] for w in ways.values()], ignore_index=True)
    # A model that wins is scored out of season for the short list; the plain rule has nothing to fit.
    final = pd.concat([w["bets"][winner] for w in ways.values()], ignore_index=True)
    weeks = d["game_id"].str[:7].nunique()
    score = d["claimed"].to_numpy() if winner == "plain" else pg.corrected(d, shift) * d["price"].to_numpy() - 1
    cut = short_list(d, score, weeks)
    r = pg.ratios(actual, pg.last_prices(q))
    return {"ways": ways, "winner": winner, "facts": facts, "hourly": hourly, "hourly_plain": hourly_plain, "looks": len(pg.LOOKS if hourly else pg.SIX), "added": more,
            "shift": shift, "by_season": {y: pg.shifts(q[q["game_id"].str[:4] == str(y)], actual) for y in SEASONS}, "who": who_moves(plain, q), "final": final,
            "short_cut": cut, "short": finish(pg.at_most(pg.choose(d, score, cut), PER_GAME), q, r)}


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, int]:
    with connect(os.environ["STUDY_DATABASE_URL"]) as conn:
        games = load_games(conn)
    kickoff = games.set_index("game_id")["kickoff"]
    q = pd.concat([pv.quotes(api.load(p, SEASONS), kickoff, pg.LOOKS) for p in ("props", "hourly")], ignore_index=True)
    lines = api.load("main", SEASONS, columns=["game_id", "at", "book", "market", "side", "point"])
    f, actual = football(games)
    saved = store.lake_dir().parents[2] / "model" / "local" / "ms128_projections.pkl"  # our own file: the projections take minutes
    if saved.exists():
        models = pickle.loads(saved.read_bytes())
    else:
        with ProcessPoolExecutor(4) as pool:
            models = {s: m for s, _, m in pool.map(_project, [(f, s, lines_24h(lines, kickoff), pv.SNAPS) for s in pf.STATS])}
        saved.write_bytes(pickle.dumps(models))
    mine = kickoff[kickoff.index.isin(set(q["game_id"]))]
    d = with_football(pg.prices(q, f.drop_duplicates(["game_id", "key"], keep=False)[["game_id", "key", "team"]]), f, models, main_moves(lines, mine, pg.LOOKS))
    return d, q, actual, len(games)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if RULE.exists():
        ap.error("the rule is frozen (Addendum AP)")
    d, q, actual, games = load()
    with ProcessPoolExecutor(2) as pool:
        s = study(d, q, actual, pool)
    commit, _ = provenance.git_state(REPO)
    args.out.write_text(report(s, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")))
    rule = {"rule": s["winner"], "looks": list(pg.LOOKS if s["hourly"] else pg.SIX), "books": list(pg.MINE), "least": pg.LEAST, "most": pv.MAX_EDGE,
            "shift": s["shift"] if s["winner"] != "plain" else {}, "short_list": {"least": round(s["short_cut"], 4), "per_game": PER_GAME}}
    RULE.write_text(json.dumps(rule, indent=1) + "\n")
    provenance.write_run_record(args.out, provenance.run_record("ms128-prop-gaps", inputs=[
        {"table": "nfl_games", "rows": games}, {"table": "the-odds-api props and hourly", "rows": len(q)}], extra=rule))
    print("\n".join(args.out.read_text().splitlines()[:70]))


if __name__ == "__main__":
    main()
