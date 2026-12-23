"""MS-131: the frozen props rule on current prices, as a short list to check by hand in the sportsbook apps.

    ODDS_API_KEY=... python -m marketscope_research.live_props --hours 24 --cap 200
    python -m marketscope_research.live_props --record 3 -115 250     # number 3 was -115 in the app, most allowed $250
    python -m marketscope_research.live_props --record 4 gone

Then the same for first touchdowns (ADR-143). Each price comes with the lowest price that still fits the rule and, if the game was looked at before, why the gap opened (ADR-150). Costs at most 11 credits a game (one per market) and refuses to pass --cap. Listing the games is free. It prints prices, so its output is for
the owner's own screen: never commit or publish it. Raw answers and the list go to <ODDS_HISTORY_DIR>/live (gitignored). It reads no
results and suggests no stakes: it exists to learn whether a price is really there and how much can be bet on it.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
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
HELD = ("betmgm", "hardrockbet")  # where gaps kept their value on 2023-24 (ADR-150, exploratory): checked first
SAME = 1e-4
LIST = ["n", "seen", "kickoff", "game", "key", "stat", "side", "line", "book", "price", "fair", "gap", "lowest", "why"]


def american(price: float) -> str:
    return f"+{round(100 * (price - 1))}" if price >= 2 else f"-{round(100 / (price - 1))}"


def decimal(american_price: int) -> float:
    if abs(american_price) < 100:
        raise ValueError("American odds are +100 or longer, or -100 or shorter")
    return 1 + (american_price / 100 if american_price > 0 else 100 / -american_price)


def at_least(price: float) -> str:
    """The first whole American price that pays at least `price`."""
    return f"+{math.ceil(100 * (price - 1) - 1e-9)}" if price > 2 else f"-{math.floor(100 / (price - 1) + 1e-9)}"


def soon(events: list[dict], now: pd.Timestamp, hours: float) -> list[dict]:
    """Games that haven't started and will within `hours`, soonest first."""
    lead = lambda e: pd.Timestamp(e["commence_time"]) - now  # noqa: E731
    return sorted((e for e in events if pd.Timedelta(0) < lead(e) <= pd.Timedelta(hours=hours)), key=lambda e: e["commence_time"])


def board(event: dict, now: pd.Timestamp) -> pd.DataFrame:
    """Every price on the rule's books at a line Pinnacle also posts, with its gap."""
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
    return s.assign(gap=s["fair"] * s["price"] - 1)


def gaps(event: dict, now: pd.Timestamp, earlier: list[pd.DataFrame] | None = None) -> pd.DataFrame:
    """The frozen rule's prices in one live answer, best first. earlier: the boards of past looks at this game, oldest first."""
    every = board(event, now)
    if every.empty:
        return every
    s = every[every["gap"].between(RULE["least"], RULE["most"])].sort_values(["gap", "book"], ascending=[False, True], kind="stable").drop_duplicates(["key", "stat", "side"])
    s = s.assign(lowest=(1 + RULE["least"]) / s["fair"], why=[why(r, earlier or []) for r in s.itertuples()])
    return s.assign(game=f"{event['away_team']} at {event['home_team']}", kickoff=event["commence_time"], seen=now.isoformat(timespec="seconds"))


def why(now, earlier: list[pd.DataFrame]) -> str:
    """What changed when this gap opened, as far as our looks can tell."""
    if not earlier:
        return "first look"
    after = now
    for b in reversed(earlier):
        x = b if b.empty else b[(b["key"] == now.key) & (b["stat"] == now.stat) & (b["side"] == now.side) & (b["line"] == now.line) & (b["book"] == now.book)]
        if x.empty:
            return "new price or line"
        before = next(x.itertuples())
        if not RULE["least"] <= before.gap <= RULE["most"]:
            sharp, book = abs(after.fair - before.fair) > SAME, abs(after.price - before.price) > SAME
            return "both moved" if sharp and book else "Pinnacle moved" if sharp else "book moved"
        after = before
    return "open since our first look"


def looks(folder: Path, event_id: str) -> list[pd.DataFrame]:
    """The boards of the answers already saved for this game, oldest first. Answers without Pinnacle's props say nothing and are left out."""
    out = []
    for f in sorted(folder.glob(f"{event_id}_*.json.gz")):
        at = pd.to_datetime(f.name.removesuffix(".json.gz").rsplit("_", 1)[1], format="%Y%m%dT%H%M", utc=True)
        b = board(json.loads(gzip.decompress(f.read_bytes())), at)
        if not b.empty:
            out.append(b)
    return out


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
    s = s.rename(columns={"who": "key", "p": "fair", "claimed": "gap"}).assign(stat="first_td", side="yes", line=0.0, why="")
    s["lowest"] = (1 + TD_RULE["least"]) / s["fair"]
    return s.sort_values("gap", ascending=False, kind="stable").assign(game=f"{event['away_team']} at {event['home_team']}", kickoff=event["commence_time"],
                                                                      seen=now.isoformat(timespec="seconds"))


def ordered(s: pd.DataFrame) -> pd.DataFrame:
    """BetMGM and Hard Rock first, then the biggest gaps."""
    return s.assign(_held=s["book"].isin(HELD)).sort_values(["_held", "gap"], ascending=False, kind="stable").drop(columns="_held")


def shown(s: pd.DataFrame) -> str:
    rows = [[r.n, r.game, r.key.title(), "first touchdown" if r.stat == "first_td" else f"{r.side} {r.line:g} {NAMES[r.stat].lower()}", BOOKS[r.book], american(r.price), at_least(r.lowest),
             american(1 / r.fair), f"{100 * r.gap:.1f}%", r.why or "–"] for r in s.itertuples()]
    return table(["#", "Game", "Player", "Prop", "Book", "Price", "Skip below", "Fair price (from Pinnacle)", "Better by", "Why"], rows)


def record(folder: Path, args: list[str]) -> str:
    """Saves what the owner found in the app for one numbered price, and sums up every check so far."""
    listed = pd.read_csv(folder / "list.csv").set_index("n") if (folder / "list.csv").exists() else pd.DataFrame()
    n, found = int(args[0]), args[1]
    if n not in listed.index:
        raise ValueError(f"no price number {n} on the list")
    r = listed.loc[n]
    price = None if found == "gone" else decimal(int(found))
    most = float(args[2]) if len(args) > 2 else None
    log = folder / "checks.csv"
    row = pd.DataFrame([{"n": n, "checked": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"), "book": r["book"], "listed": r["price"], "found": price,
                         "fits": price is not None and price >= r["lowest"] - 1e-9, "most": most}])
    row.to_csv(log, mode="a", header=not log.exists(), index=False)
    every = pd.read_csv(log).drop_duplicates("n", keep="last")
    same = (every["found"] >= every["listed"] - 0.005).sum()
    limits = every["most"].dropna()
    return (f"{len(every)} checked: {same} at the listed price or better, {int(every['fits'].sum())} still fit the rule, {int(every['found'].isna().sum())} gone."
            + (f" Median largest bet: ${limits.median():.0f}." if len(limits) else ""))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24, help="games starting within this many hours")
    ap.add_argument("--cap", type=int, help="the most credits this run may cost")
    ap.add_argument("--record", nargs="+", metavar=("NUMBER", "PRICE"), help="a list number, the American price in the app or 'gone', and the largest bet allowed")
    # argparse would take a price such as -115 for an option.
    argv = sys.argv[1:]
    if "--record" in argv:
        rest = argv[argv.index("--record") + 1:]
        if not 2 <= len(rest) <= 3:
            ap.error("--record needs a number, a price or 'gone', and optionally the largest bet")
        print(record(api.root_dir() / "live", rest))
        return
    args = ap.parse_args(argv)
    if args.cap is None:
        ap.error("--cap is required")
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
        earlier = looks(out, e["id"])
        (out / f"{e['id']}_{api.stamp(now)}.json.gz").write_bytes(gzip.compress(body, 6))
        event = json.loads(body)
        posted += any(b["key"] == pv.SHARP and any(m["key"].startswith("player_") for m in b["markets"]) for b in event["bookmakers"])
        found += [gaps(event, now, earlier), first_touchdowns(event, now)]
    print(f"{len(games)} games start within {args.hours:g} hours. This cost {spent} credits; {left if left is not None else 'unknown'} left.\n")
    s = pd.concat(found, ignore_index=True) if found else pd.DataFrame()
    if s.empty:
        print(f"No price fits the rule now. Pinnacle had props up in {posted} of these games; without it there is nothing to compare.")
        return
    log = out / "list.csv"
    start = 1 + (int(pd.read_csv(log, usecols=["n"])["n"].max()) if log.exists() else 0)
    s = ordered(s)
    s["n"] = range(start, start + len(s))
    s[LIST].to_csv(log, mode="a", header=not log.exists(), index=False)
    for name, x in (("yardage and catch props", s[s["stat"] != "first_td"]), ("first touchdowns", s[s["stat"] == "first_td"])):
        print(f"{len(x)} prices on {name} fit the rule." + (f" The best {min(KEEP, len(x))}:\n\n{shown(x.head(KEEP))}\n" if len(x) else ""))
    print("Recheck the price in the app before anything else. Below \"Skip below\" it no longer fits the rule; on 2023-24 even prices just above that line were worth about zero.")


if __name__ == "__main__":
    main()
