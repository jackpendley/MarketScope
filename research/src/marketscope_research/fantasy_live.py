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
        seen = {}
        for q in got.assign(far=(got["line"] - r.line).abs()).sort_values("far").drop_duplicates("book").itertuples():
            p = moved(q.p, q.line, r.line, r.market)
            if p is not None:
                seen[q.book] = (p if r.side == "more" else 1 - p, q.line)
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
