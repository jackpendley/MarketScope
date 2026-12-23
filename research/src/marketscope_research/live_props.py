"""MS-131: the frozen props rule on current prices, as a short list to check by hand in the sportsbook apps.

    ODDS_API_KEY=... python -m marketscope_research.live_props --hours 24 --cap 200

Then the same for first touchdowns (ADR-143). Costs at most 11 credits a game (one per market) and refuses to pass --cap. Listing the games is free. It prints prices, so its output is for
the owner's own screen: never commit or publish it. Raw answers and the list go to <ODDS_HISTORY_DIR>/live (gitignored). It reads no
results and suggests no stakes: it exists to learn whether a price is really there and how much can be bet on it.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
from pathlib import Path

import pandas as pd

from . import prop_gaps as pg
from . import props_v2 as pv
from . import touchdown_prices as td
from .lake import theoddsapi as api
from .run_early_totals import table
from .run_props_v2 import BOOKS, NAMES

LIVE = api.BASE.replace("/historical", "")
RULE = json.loads((Path(__file__).parent / "prop_rule.json").read_text())
TD_RULE = json.loads((Path(__file__).parent / "touchdown_rule.json").read_text())
MARKETS = (*api.HOURLY, "player_anytime_td", "player_1st_td", "totals")
MOST_PER_GAME = len(MARKETS)  # live prices cost one credit per market
KEEP = 20


def american(price: float) -> str:
    return f"+{round(100 * (price - 1))}" if price >= 2 else f"-{round(100 / (price - 1))}"


def soon(events: list[dict], now: pd.Timestamp, hours: float) -> list[dict]:
    """Games that haven't started and will within `hours`, soonest first."""
    lead = lambda e: pd.Timestamp(e["commence_time"]) - now  # noqa: E731
    return sorted((e for e in events if pd.Timedelta(0) < lead(e) <= pd.Timedelta(hours=hours)), key=lambda e: e["commence_time"])


def gaps(event: dict, now: pd.Timestamp) -> pd.DataFrame:
    """The frozen rule's prices in one live answer, best first."""
    rows = api.parse({"timestamp": now.isoformat(), "data": event}, lambda *_: event["id"])
    if not rows:
        return pd.DataFrame()
    d = api.frame(rows)
    kickoff = pd.Series({event["id"]: pd.Timestamp(event["commence_time"])})
    q = pv.quotes(d, kickoff, ((kickoff.iloc[0] - now) / pd.Timedelta(hours=1),))
    if q.empty:
        return pd.DataFrame()
    s = pv.sides(q[q["book"].isin([*RULE["books"], pv.SHARP])]).merge(q[q["book"] == pv.SHARP][["key", "stat", "line", "p"]], on=["key", "stat", "line"])
    s["fair"] = s["p"].where(s["side"] == "over", 1 - s["p"])
    s["gap"] = s["fair"] * s["price"] - 1
    s = s[s["gap"].between(RULE["least"], RULE["most"])].sort_values(["gap", "book"], ascending=[False, True], kind="stable").drop_duplicates(["key", "stat", "side"])
    return s.assign(game=f"{event['away_team']} at {event['home_team']}", kickoff=event["commence_time"], seen=now.isoformat(timespec="seconds"))


def first_touchdowns(event: dict, now: pd.Timestamp) -> pd.DataFrame:
    """Prices for the game's first scorer that beat the chance built from Pinnacle's anytime price and total, best first."""
    rows = api.parse({"timestamp": now.isoformat(), "data": event}, lambda *_: event["id"])
    if not rows:
        return pd.DataFrame()
    d = api.frame(rows)
    kickoff = pd.Series({event["id"]: pd.Timestamp(event["commence_time"])})
    q = td.quotes(d, kickoff, ((kickoff.iloc[0] - now) / pd.Timedelta(hours=1),))
    a = td.sharp(q, "any")
    total = d[(d["book"] == td.SHARP) & (d["market"] == "totals") & (d["side"] == "OVER")]["point"]
    if a.empty or total.empty:
        return pd.DataFrame()
    a["p"] = TD_RULE["scale"] * td.first_shape(a["raw"] - TD_RULE["margin_share"] * a["margin"], float(total.iloc[0]) * TD_RULE["touchdowns_per_point"])
    s = td.bets(q, "first", a, TD_RULE["least"], TD_RULE["most"], tuple(TD_RULE["books"]), TD_RULE["max_price"])
    s = s.rename(columns={"who": "key", "p": "fair", "claimed": "gap"}).assign(stat="first_td", side="yes", line=0.0)
    return s.sort_values("gap", ascending=False, kind="stable").assign(game=f"{event['away_team']} at {event['home_team']}", kickoff=event["commence_time"],
                                                                      seen=now.isoformat(timespec="seconds"))


def shown(s: pd.DataFrame) -> str:
    rows = [[r.game, r.key.title(), "first touchdown" if r.stat == "first_td" else f"{r.side} {r.line:g} {NAMES[r.stat].lower()}", BOOKS[r.book], american(r.price), american(1 / r.fair), f"{100 * r.gap:.1f}%"] for r in s.itertuples()]
    return table(["Game", "Player", "Prop", "Book", "Price", "Fair price (from Pinnacle)", "Better by"], rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24, help="games starting within this many hours")
    ap.add_argument("--cap", type=int, required=True, help="the most credits this run may cost")
    args = ap.parse_args()
    client = api.Client(os.environ["ODDS_API_KEY"], base=LIVE)
    now = pd.Timestamp.now(tz="UTC")
    games = soon(json.loads(client.get("/events", ())[0]), now, args.hours)
    out, spent, posted, left = api.root_dir() / "live", 0, 0, None
    out.mkdir(parents=True, exist_ok=True)
    found = []
    for e in games:
        if spent + MOST_PER_GAME > args.cap:
            print(f"Stopped: another game could pass the cap of {args.cap} credits.")
            break
        body, cost, left = client.get(f"/events/{e['id']}/odds", (("bookmakers", ",".join(api.BOOKS)), ("markets", ",".join(MARKETS)), ("oddsFormat", "decimal")))
        spent += MOST_PER_GAME if cost is None else cost
        now = pd.Timestamp.now(tz="UTC")
        (out / f"{e['id']}_{api.stamp(now)}.json.gz").write_bytes(gzip.compress(body, 6))
        event = json.loads(body)
        posted += any(b["key"] == pv.SHARP and any(m["key"].startswith("player_") for m in b["markets"]) for b in event["bookmakers"])
        found += [gaps(event, now), first_touchdowns(event, now)]
    print(f"{len(games)} games start within {args.hours:g} hours. This cost {spent} credits; {left if left is not None else 'unknown'} left.\n")
    s = pd.concat(found, ignore_index=True) if found else pd.DataFrame()
    if s.empty:
        print(f"No price fits the rule now. Pinnacle had props up in {posted} of these games; without it there is nothing to compare.")
        return
    s = s.sort_values("gap", ascending=False, kind="stable")
    log = out / "list.csv"
    s[["seen", "kickoff", "game", "key", "stat", "side", "line", "book", "price", "fair", "gap"]].to_csv(log, mode="a", header=not log.exists(), index=False)
    for name, x in (("yardage and catch props", s[s["stat"] != "first_td"]), ("first touchdowns", s[s["stat"] == "first_td"])):
        print(f"{len(x)} prices on {name} fit the rule." + (f" The best {min(KEEP, len(x))}:\n\n{shown(x.head(KEEP))}\n" if len(x) else ""))


if __name__ == "__main__":
    main()
