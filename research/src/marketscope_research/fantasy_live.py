"""MS-184: fantasy-app picks that sharp prices say are worth more than the app charges, right now (ADR-190). Writes nothing to the database.

    ODDS_API_KEY=... python -m marketscope_research.fantasy_live --hours 72 --cap 600

An app pays a fixed table, so a pick's cost is the chance it needs: 55% in three picks that must all win, less when the app adds a
multiplier. The fair chance is the middle of the sharp books' no-margin chances. At the app's own line they are used as they are; at a nearby
line they are moved with the spread seen in 2023 results. PrizePicks' multipliers aren't in the feed, so check them in the app.
**An estimate, not proven** (Addendum BS tests the idea). It prints prices: never commit its output.
"""

from __future__ import annotations

import argparse
import json
import math
import os

import numpy as np
import pandas as pd
from scipy.stats import norm

from .lake import theoddsapi as api
from .live_props import LIVE
from .props_v2 import MARKETS, player_key

SHARP = ("pinnacle", "circasports", "novig", "prophetx", "betonlineag")
OTHERS = ("draftkings", "fanduel")  # shown as agreement, never used for the chance
APPS = ("prizepicks", "underdog", "pick6")
NEED = 0.55  # each pick of three that must all win at 6x
# PrizePicks' table of 2026-12-10, standard picks (research/reports/fantasy-apps.md): what an entry pays by how many picks win
ALL_WIN = {2: 3.0, 3: 6.0, 4: 10.0, 5: 20.0, 6: 37.5}
FLEXIBLE = {3: {3: 3.0, 2: 1.0}, 4: {4: 6.0, 3: 1.5}, 5: {5: 10.0, 4: 2.0, 3: 0.4}, 6: {6: 25.0, 5: 2.0, 4: 0.4}}
STATS = (*api.HOURLY, "player_reception_longest", "player_rush_longest", "player_pass_longest_completion", "player_rush_reception_yds", "player_pass_rush_yds",
         "player_pass_interceptions", "player_kicking_points", "player_field_goals", "player_tackles_assists", "player_sacks")
TOUCHDOWN, APP_TOUCHDOWN = "player_anytime_td", "player_rush_reception_tds_alternate"
ALTERNATE = ("player_receptions_alternate", "player_reception_yds_alternate", "player_rush_yds_alternate", "player_pass_yds_alternate")
ASKED = (*STATS, TOUCHDOWN, APP_TOUCHDOWN, *ALTERNATE)
# spread = a * line ** b around Pinnacle's line, fitted on 2023 results only
SPREAD = {"receptions": (1.2102, 0.467), "receiving_yards": (5.9086, 0.4602), "rushing_yards": (4.8373, 0.4659), "passing_yards": (115.1598, -0.084),
          "attempts": (19.1601, -0.2399), "completions": (7.9542, -0.0984)}
SMALLEST = {"receiving_yards": 8, "rushing_yards": 8, "receptions": 1.5}  # below these the spread is a poor guide
FARTHEST = 0.35  # the most a line may be moved, in spreads
SHORTEST = 0.30  # longer shots are left out: a small error in the chance looks like a large value, and they lost money in 2023-24
SHARPS = 2  # how many sharp books must price it
MARGIN, FRESH = 0.10, pd.Timedelta(minutes=30)
COLUMNS = ["game", "kickoff", "book", "market", "key", "player", "side", "line", "price", "multiplier", "updated"]


def read(event: dict) -> list[tuple]:
    game, kickoff = f"{event['away_team'].split()[-1]} at {event['home_team'].split()[-1]}", pd.Timestamp(event["commence_time"])
    sides = {"Over": "more", "Yes": "more", "Under": "less", "No": "less"}
    out = []
    for b in event.get("bookmakers", []):
        for m in b["markets"]:
            market = TOUCHDOWN if m["key"] == APP_TOUCHDOWN else m["key"].removesuffix("_alternate")
            for o in m["outcomes"]:
                if o["name"] in sides and o.get("description") and o["price"] > 1:
                    out.append((game, kickoff, b["key"], market, player_key(o["description"]), o["description"], sides[o["name"]], float(o.get("point") or 0.5), o["price"], o.get("multiplier"), pd.Timestamp(m["last_update"])))
    return out


def no_margin(more: float, less: float) -> float:
    """The chance of `more` once the margin is out, by the power method: it takes more from the long side, where books keep more."""
    lo, hi = 0.5, 3.0
    for _ in range(50):
        k = (lo + hi) / 2
        lo, hi = (k, hi) if more**-k + less**-k > 1 else (lo, k)
    return more**-lo


def fair(d: pd.DataFrame) -> pd.DataFrame:
    """Each sharp book's no-margin chance of `more`, at every line it prices both ways."""
    d = d[d["book"].isin([*SHARP, *OTHERS])]
    two = d.pivot_table(index=["game", "market", "key", "book", "line"], columns="side", values="price", aggfunc="first").reindex(columns=["more", "less"]).dropna().reset_index()
    total = 1 / two["more"] + 1 / two["less"]
    two = two[(total - 1).between(-0.01, MARGIN)]
    return two.assign(p=[no_margin(m, n) for m, n in zip(two["more"], two["less"])]).drop(columns=["more", "less"])


def moved(p: float, at: float, to: float, market: str) -> float | None:
    """The chance at another line, or nothing when the stat or the distance can't be trusted."""
    if at == to:
        return p
    stat = MARKETS.get(market)
    if stat not in SPREAD or min(at, to) < SMALLEST.get(stat, 0):
        return None
    a, b = SPREAD[stat]
    step = (at - to) / (a * at**b)
    return float(norm.cdf(norm.ppf(p) + step)) if abs(step) <= FARTHEST else None


def at_line(got: pd.DataFrame, market: str, side: str, line: float) -> dict[str, tuple[float, float]]:
    """Each book's chance of this side at this line, and the line it was read at: the book's nearest one."""
    seen = {}
    for q in got.assign(far=(got["line"] - line).abs()).sort_values("far").drop_duplicates("book").itertuples():
        p = moved(q.p, q.line, line, market)
        if p is not None:
            seen[q.book] = (p if side == "more" else 1 - p, q.line)
    return seen


# What can be valued in Arizona: PrizePicks pays at least its table, Pick6 guarantees at least 3x, 6x and 10x for two to four right, and
# Underdog's entries there share a pool, so nothing says beforehand what one pays (research/reports/fantasy-apps.md)
SIZES = {"prizepicks": (ALL_WIN, FLEXIBLE), "pick6": ({n: ALL_WIN[n] for n in (2, 3, 4)}, {})}


def returns(chances: list[float], pays: dict[int, float]) -> float:
    """What an entry returns on average for each 1 paid, less that 1. Picks are taken to be independent."""
    wins = np.array([1.0])
    for p in chances:
        wins = np.convolve(wins, [1 - p, p])
    return float(sum(pays.get(k, 0.0) * q for k, q in enumerate(wins)) - 1)


def entry(p: pd.DataFrame, app: str = "prizepicks") -> dict | None:
    """The best entry at one app: two to six picks, one per game, whichever size and kind returns the most. None when nothing is worth its cost."""
    p = p.assign(times=p["multiplier"].fillna(1.0)).assign(worth=lambda x: x["chance"] * x["times"]).sort_values("worth", ascending=False)
    best = None
    for kind, table in zip(("all must win", "flexible"), SIZES[app]):
        x = (p if kind == "all must win" else p[p["times"] == 1]).drop_duplicates("game")
        for n, pays in table.items():
            if len(x) < n:
                continue
            top = x.head(n)
            value = pays * math.prod(top["worth"]) - 1 if kind == "all must win" else returns(list(top["chance"]), pays)
            if value > 0 and (best is None or value > best["value"]):
                best = {"kind": kind, "picks": top, "value": value}
    return best


def picks(d: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    d = d[(now - d["updated"] <= FRESH) & (d["kickoff"] > now)]
    f = {k: v for k, v in fair(d).groupby(["game", "market", "key"])}
    app = d[d["book"].isin(APPS)].drop_duplicates(["game", "book", "market", "key", "side", "line", "multiplier"])
    sides = app.groupby(["game", "book", "market", "key", "line"])["side"].transform("nunique")
    out = []
    for r, both in zip(app.itertuples(), sides):
        if r.book == "prizepicks" and both < 2:  # a one-sided line there always has its own payout, which the feed doesn't say
            continue
        got = f.get((r.game, r.market, r.key))
        if got is None:
            continue
        seen = at_line(got, r.market, r.side, r.line)
        sharp = {b: v for b, v in seen.items() if b in SHARP}
        if len(sharp) < SHARPS:
            continue
        chance = float(np.median([p for p, _ in sharp.values()]))
        if chance < SHORTEST:
            continue
        needs = NEED / (1.0 if pd.isna(r.multiplier) else r.multiplier)
        out.append((r.game, r.kickoff, r.book, r.player, r.market, r.side, r.line, r.multiplier, chance, needs, chance / needs - 1, len(sharp), sum(line == r.line for _, line in sharp.values()),
                    min(p for p, _ in sharp.values()), sum(p >= needs for b, (p, _) in seen.items() if b in OTHERS), sum(b in OTHERS for b in seen)))
    return pd.DataFrame(out, columns=["game", "kickoff", "app", "player", "market", "side", "line", "multiplier", "chance", "needs", "value", "sharps", "same_line", "lowest", "agree", "others"]).sort_values("value", ascending=False).reset_index(drop=True)


def show(d: pd.DataFrame, now: pd.Timestamp, least: float) -> None:
    p = picks(d, now)
    print(f"{len(p):,} sides priced by {SHARPS} or more sharp books; {(p['value'] > 0).sum()} worth more than they cost. Estimates, not proven.")
    with pd.option_context("display.width", 250):
        print(p[p["value"] > least].drop(columns="kickoff").round(3).to_string(index=False))
    for app in APPS:
        if app not in SIZES:
            print(f"\n{app}: entries share a pool in Arizona, so their value can't be worked out.")
            continue
        e = entry(p[p["app"] == app], app)
        note = "" if app == "prizepicks" else ", at the least it guarantees"
        if e is None:
            print(f"\n{app}: no entry is worth more than it costs.")
            continue
        print(f"\n{app}: best entry {e['value']:+.1%} on average, {len(e['picks'])} picks, {e['kind']}{note}:")
        for x in e["picks"].itertuples():
            print(f"  {x.player} {x.side} than {x.line:g} {x.market.removeprefix('player_')} ({x.game}) {x.chance:.1%}{'' if x.multiplier in (None, 1) or pd.isna(x.multiplier) else f' at {x.multiplier}x'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hours", type=float, default=72)
    ap.add_argument("--cap", type=int, default=0, help="the most credits to spend: at most 24 a game")
    ap.add_argument("--read", help="use lines saved earlier instead, free (with --at, when they were read)")
    ap.add_argument("--at")
    ap.add_argument("--least", type=float, default=0.0, help="smallest value to show")
    ap.add_argument("--save", help="keep every line read, as Parquet")
    args = ap.parse_args()
    if args.read:
        show(pd.read_parquet(args.read), pd.Timestamp(args.at), args.least)
        return
    client, now, spent, rows = api.Client(os.environ["ODDS_API_KEY"], base=LIVE), pd.Timestamp.now(tz="UTC"), 0, []
    for e in sorted(json.loads(client.get("/events", [])[0]), key=lambda x: x["commence_time"]):
        if not now < pd.Timestamp(e["commence_time"]) < now + pd.Timedelta(hours=args.hours):
            continue
        if spent + len(ASKED) > args.cap:
            print("Stopped at the cap.")
            break
        body, cost, _ = client.get(f"/events/{e['id']}/odds", [("bookmakers", ",".join([*SHARP, *OTHERS, *APPS])), ("markets", ",".join(ASKED)), ("oddsFormat", "decimal"), ("includeMultipliers", "true")])
        spent += cost or 0
        rows += read(json.loads(body))
    d = pd.DataFrame(rows, columns=COLUMNS)
    if args.save:
        d.to_parquet(args.save)
    print(f"{spent} credits.")
    show(d, pd.Timestamp.now(tz="UTC"), args.least)


if __name__ == "__main__":
    main()
